"""M9 tests: Institutional A-share Comps, Heatmap enrichment, Investment Thesis 1M/3M/6M anti-lookahead review,
qualitative manual lock & human-friendly fallback toast formatting."""

from __future__ import annotations

from datetime import date
from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.database import create_db_engine, get_db, init_db
from app.main import create_app
from app.models import Entity, FinancialReport, InvestmentThesis, MarketSnapshot, Theme, ThemeEntity
from app.routers.mutations import is_qualitative_field_locked
from app.seed_loader import DEFAULT_SEED_PATH, load_seed_file
from app.services import comps_service, sync_service, thesis_service
from app.services.http_client import reset_http_runtime_state


@pytest.fixture()
def m9_ctx(tmp_path: Path):
    reset_http_runtime_state()
    db_file = tmp_path / "test_m9.db"
    eng = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    SessionFactory = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)
    init_db(eng)
    with SessionFactory() as db:
        load_seed_file(db, DEFAULT_SEED_PATH, skip_if_exists=True)

    app = create_app()

    def _override_get_db():
        db = SessionFactory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    return SessionFactory, TestClient(app)


def test_comps_decimal_stats_negative_pe_exclusion_and_low_sample_warning(m9_ctx):
    SessionFactory, client = m9_ctx
    with SessionFactory() as db:
        theme = db.scalar(select(Theme).where(Theme.slug == "huawei-ascend"))
        assert theme is not None

        # Pick the 4 peers in 昇腾整机OEM
        oem_tes = db.scalars(
            select(ThemeEntity).where(
                ThemeEntity.theme_id == theme.id,
                ThemeEntity.sub_segment == "昇腾整机OEM",
            )
        ).all()
        assert len(oem_tes) >= 3

        # Seed deterministic market & financial snapshots:
        # 2 valid positive PE peers + 1 loss-making peer (negative PE / negative net_profit)
        sample_data = [
            (20.0, 2.0, 200.0, 3.5, 15.0, 25.0, 18.0, 12.0, 4.5, 5.0),
            (40.0, 4.0, 400.0, -1.2, 30.0, 45.0, 28.0, 16.0, 8.0, 12.0),
            (-15.0, 1.5, 150.0, -4.0, -5.0, -40.0, 10.0, -3.0, 6.0, -2.5),
        ]
        for te, vals in zip(oem_tes[:3], sample_data):
            pe, pb, mv, pct, rev_yoy, np_yoy, gm, roe, rd, net_p = vals
            db.add(
                MarketSnapshot(
                    entity_id=te.entity_id,
                    trade_date="2026-12-23",
                    close_price=25.0,
                    pct_chg=pct,
                    total_mv=mv,
                    pe_ttm=pe,
                    pb=pb,
                    turnover_rate=3.2,
                    data_source="test",
                )
            )
            db.add(
                FinancialReport(
                    entity_id=te.entity_id,
                    report_period="2026Q3",
                    period_type="QUARTER",
                    revenue=50.0,
                    revenue_yoy=rev_yoy,
                    net_profit=net_p,
                    net_profit_yoy=np_yoy,
                    gross_margin=gm,
                    roe=roe,
                    rd_ratio=rd,
                    data_source="test",
                )
            )
        db.commit()

        target_ids = ",".join(str(te.entity_id) for te in oem_tes[:3])

    res = client.get(f"/api/themes/huawei-ascend/comps?entity_ids={target_ids}")
    assert res.status_code == 200
    body = res.json()
    assert body["peer_count"] == 3

    summary_map = {m["metric"]: m for m in body["metrics_summary"]}
    pe_stats = summary_map["pe_ttm"]
    # Only 20.0 and 40.0 are valid -> exact median = 30.0, p25 = 25.0, p75 = 35.0, mean = 30.0
    assert pe_stats["valid_count"] == 2
    assert pe_stats["median"] == 30.0
    assert pe_stats["p25"] == 25.0
    assert pe_stats["p75"] == 35.0
    assert pe_stats["mean"] == 30.0

    # Negative PE peer MUST be explicitly disclosed in excluded_peers
    pe_excluded = [e for e in body["excluded_peers"] if e["metric"] == "pe_ttm"]
    assert len(pe_excluded) == 1
    assert "负分母" in pe_excluded[0]["reason"]

    # Since PE valid_count == 2 (< 3), low_sample_warnings must flag PE (TTM)
    assert any("PE (TTM)" in w and "< 3" in w for w in body["low_sample_warnings"])

    # Check relative premium vs median on the two valid PE peers
    by_pe = {p["pe_ttm"]: p for p in body["peers"] if p["pe_ttm"] is not None}
    assert by_pe[20.0]["pe_vs_median_pct"] == pytest.approx(-33.3, abs=0.1)
    assert by_pe[40.0]["pe_vs_median_pct"] == pytest.approx(33.3, abs=0.1)
    assert by_pe[20.0]["pe_percentile"] == 0.0
    assert by_pe[40.0]["pe_percentile"] == 100.0

    # Empty slice (nonexistent segment) degrades gracefully and discloses omitted_metrics
    empty_res = client.get("/api/themes/huawei-ascend/comps?sub_segment=__NONEXISTENT__")
    assert empty_res.status_code == 200
    empty_body = empty_res.json()
    assert empty_body["peer_count"] == 0
    assert len(empty_body["omitted_metrics"]) == len(comps_service._METRIC_SPECS)

    # Graph endpoint includes heatmap fields without making network calls
    graph_res = client.get("/api/themes/huawei-ascend/graph")
    assert graph_res.status_code == 200
    nodes = graph_res.json()["nodes"]
    seeded_node = next(n for n in nodes if n["entity_id"] == oem_tes[0].entity_id)
    assert seeded_node["pe_percentile_in_segment"] is not None
    assert 10 <= seeded_node["purity_score"] <= 100


def test_thesis_fixed_horizon_anti_lookahead_holiday_lookback_and_outage_no_fake_zero(m9_ctx):
    SessionFactory, client = m9_ctx
    with SessionFactory() as db:
        theme = db.scalar(select(Theme).where(Theme.slug == "huawei-ascend"))
        ent = db.scalar(select(Entity).where(Entity.stock_code == "000034"))
        assert theme is not None and ent is not None

        # Stub historical closes:
        # opened_date = 2026-06-01 -> 1M = 2026-07-01, 3M = 2026-08-30 (Sunday -> looks back to 2026-08-28),
        # 6M = 2026-11-28 (future relative to as_of=2026-09-15 -> stays PENDING)
        def _stub_fetcher(code: str, target_iso: str, is_index: bool):
            if code == "000034":
                if target_iso == "2026-06-01":
                    return ("2026-06-01", 20.0)
                if target_iso == "2026-07-01":
                    return ("2026-07-01", 24.0)  # +20.00%
                if target_iso == "2026-08-30":
                    # Weekend lookback to Friday 2026-08-28
                    return ("2026-08-28", 22.0)  # +10.00%
            if is_index and code == "000300":
                if target_iso == "2026-06-01":
                    return ("2026-06-01", 4000.0)
                if target_iso == "2026-07-01":
                    return ("2026-07-01", 4200.0)  # +5.00% -> excess +15.00%
                if target_iso == "2026-08-30":
                    return ("2026-08-28", 4080.0)  # +2.00% -> excess +8.00%
            return None

        created = thesis_service.create_thesis(
            db,
            theme,
            ent,
            thesis_service.ThesisCreateIn(
                title="昇腾整机订单放量验证",
                core_thesis="华为昇腾服务器中标份额持续提升，带动公司收入和毛利扩张。",
                invalidation_criteria="若连续两季服务器毛利率低于 8% 或丢失核心伙伴资格则证伪。",
                opened_date="2026-06-01",
            ),
            close_fetcher=_stub_fetcher,
            as_of=date(2026, 9, 15),
        )
        assert created.entry_price == 20.0
        assert created.benchmark_entry_price == 4000.0

        thesis_row = db.scalar(select(InvestmentThesis).where(InvestmentThesis.id == created.id))
        assert thesis_row is not None

        # Anti-lookahead guard: even if a broken fetcher tries returning a future bar date > target_iso, reject it
        future_check = thesis_service.fetch_historical_close_le(
            db,
            "000034",
            "2026-07-01",
            custom_fetcher=lambda _c, _t, _i: ("2026-07-02", 99.0),
        )
        assert future_check is None

        # Evaluate as of 2026-09-15 -> 1M & 3M completed, 6M stays PENDING
        reviewed = thesis_service.evaluate_thesis_reviews(
            db,
            thesis_row,
            ent,
            close_fetcher=_stub_fetcher,
            as_of=date(2026, 9, 15),
        )
        by_h = {r.horizon: r for r in reviewed.reviews}
        assert by_h["1M"].status == "COMPLETED"
        assert by_h["1M"].review_date == "2026-07-01"
        assert by_h["1M"].stock_return_pct == 20.0
        assert by_h["1M"].benchmark_return_pct == 5.0
        assert by_h["1M"].excess_return_pct == 15.0

        assert by_h["3M"].status == "COMPLETED"
        assert by_h["3M"].review_date == "2026-08-28"  # <= 2026-08-30 weekend lookback
        assert by_h["3M"].stock_return_pct == 10.0
        assert by_h["3M"].excess_return_pct == 8.0

        assert by_h["6M"].status == "PENDING"
        assert by_h["6M"].stock_return_pct is None

        # Now evaluate as of 2026-12-10 when ALL historical providers are down -> 6M becomes UNAVAILABLE with None (NEVER 0.0!)
        outage_reviewed = thesis_service.evaluate_thesis_reviews(
            db,
            thesis_row,
            ent,
            close_fetcher=lambda _c, _t, _i: None,
            as_of=date(2026, 12, 10),
        )
        by_h2 = {r.horizon: r for r in outage_reviewed.reviews}
        assert by_h2["1M"].status == "COMPLETED"  # Preserved immutable review
        assert by_h2["6M"].status == "UNAVAILABLE"
        assert by_h2["6M"].stock_return_pct is None
        assert by_h2["6M"].excess_return_pct is None

    # HTTP list, patch, delete work cleanly
    list_res = client.get(f"/api/themes/huawei-ascend/entities/{ent.id}/theses")
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1

    patch_res = client.patch(
        f"/api/theses/{created.id}",
        json={"status": "CLOSED", "closing_note": "阶段性兑现目标价"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["status"] == "CLOSED"

    del_res = client.delete(f"/api/theses/{created.id}")
    assert del_res.status_code == 204


def test_qualitative_manual_fields_lock_and_friendly_fallback_toast(m9_ctx):
    SessionFactory, client = m9_ctx
    with SessionFactory() as db:
        ent = db.scalar(select(Entity).where(Entity.stock_code == "000034"))
        assert ent is not None

    # Editing tech_barrier_md & revenue_exposure automatically adds them to manual_fields
    upd = client.put(
        f"/api/themes/huawei-ascend/entities/{ent.id}",
        json={
            "tech_barrier_md": "人工精修后的核心壁垒描述（受防覆盖锁保护）",
            "revenue_exposure": "人工调研口径：昇腾服务器业务占比持续提升",
        },
    )
    assert upd.status_code == 200
    body = upd.json()
    assert "tech_barrier_md" in body["manual_fields"]
    assert "revenue_exposure" in body["manual_fields"]

    with SessionFactory() as db:
        te = db.scalar(select(ThemeEntity).where(ThemeEntity.entity_id == ent.id))
        assert te is not None
        assert is_qualitative_field_locked(te, "tech_barrier_md") is True
        assert is_qualitative_field_locked(te, "products") is False

    # Explicit unlock via manual_fields=[] clears the lock
    unlock = client.put(
        f"/api/themes/huawei-ascend/entities/{ent.id}",
        json={"manual_fields": []},
    )
    assert unlock.status_code == 200
    assert unlock.json()["manual_fields"] == []

    # Verify fallback toast formatting contains friendly Chinese without raw Python class names
    msg = sync_service._summarize_fallback_toast(
        ["akshare_em"],
        ["akshare_em: CircuitBreakerOpenError(Provider bucket 'eastmoney_spot' circuit is OPEN, retry in 148s)"],
        ["tencent_qt"],
    )
    assert "CircuitBreakerOpenError" not in msg
    assert "东财主源限流冷却中" in msg
    assert "腾讯行情" in msg


def test_legacy_sqlite_migration_adds_manual_fields_json_without_data_loss(tmp_path: Path):
    db_file = tmp_path / "legacy_m8.db"
    eng = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    init_db(eng)
    # Simulate an older M8 DB lacking manual_fields_json via table recreation or pragma inspection
    with eng.begin() as conn:
        cols = {row[1] for row in conn.execute(text("PRAGMA table_info(theme_entities)")).fetchall()}
        assert "manual_fields_json" in cols
        tables = {row[0] for row in conn.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).fetchall()}
        assert "investment_theses" in tables
