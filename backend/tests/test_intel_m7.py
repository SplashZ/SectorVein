"""M7 tests: TTL cache + stale fallback, broker reports + THS degradation, Eastmoney news
passportWeb retry, disclosure sub-module isolation, Pre-ST boundaries, evidence freshness & adoption."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
import sys
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.database import create_db_engine, get_db, init_db
from app.main import create_app
from app.models import Entity, EntityIntelCache, FinancialReport, MarketSnapshot
from app.seed_loader import DEFAULT_SEED_PATH, load_seed_file
from app.services import intel_service
from app.services.http_client import reset_http_runtime_state


@pytest.fixture()
def m7_ctx(tmp_path: Path):
    reset_http_runtime_state()
    db_file = tmp_path / "test_m7.db"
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


def test_evidence_freshness_boundaries():
    ref = date(2026, 12, 23)
    assert intel_service.compute_evidence_freshness(None, today=ref) == ("UNDATED", None)
    assert intel_service.compute_evidence_freshness("bad-date", today=ref) == ("UNDATED", None)
    assert intel_service.compute_evidence_freshness("2026-12-23", today=ref) == ("FRESH", 0)
    assert intel_service.compute_evidence_freshness("2027-01-10", today=ref) == ("FRESH", 0)
    assert intel_service.compute_evidence_freshness((ref - timedelta(days=89)).isoformat(), today=ref) == ("FRESH", 89)
    assert intel_service.compute_evidence_freshness((ref - timedelta(days=90)).isoformat(), today=ref) == ("AGING", 90)
    assert intel_service.compute_evidence_freshness((ref - timedelta(days=179)).isoformat(), today=ref) == ("AGING", 179)
    assert intel_service.compute_evidence_freshness((ref - timedelta(days=180)).isoformat(), today=ref) == ("STALE", 180)


def test_reports_ths_degradation_cache_hit_and_stale_fallback(m7_ctx, monkeypatch: pytest.MonkeyPatch):
    SessionFactory, client = m7_ctx
    with SessionFactory() as db:
        ent = db.scalar(select(Entity).where(Entity.stock_code == "002837"))
        assert ent is not None
        entity_id = ent.id

    call_counts = {"em": 0, "ths": 0}
    fail_all = {"flag": False}

    def _fake_get_json(url: str, **kwargs):
        if fail_all["flag"]:
            raise ConnectionError("upstream down")
        if "reportapi.eastmoney.com" in url:
            call_counts["em"] += 1
            return {
                "data": [
                    {
                        "title": "液冷龙头深度受益昇腾超节点放量",
                        "orgSName": "中信证券",
                        "researcher": "张三",
                        "publishDate": "2026-12-10 00:00:00",
                        "emRatingName": "买入",
                        "predictThisYearEps": 1.25,
                        "predictNextYearEps": 1.80,
                        "predictThisYearPe": 35.2,
                        "predictNextYearPe": 24.4,
                        "infoCode": "AP202612100001",
                    }
                ]
            }
        if "basic.10jqka.com.cn" in url:
            call_counts["ths"] += 1
            raise TimeoutError("THS timeout")
        raise AssertionError(f"Unexpected URL: {url}")

    monkeypatch.setattr(intel_service, "throttled_get_json", _fake_get_json)

    # 1. Live fetch: THS fails but Eastmoney reports succeed -> PARTIAL
    res1 = client.get(f"/api/entities/{entity_id}/intel?types=reports")
    assert res1.status_code == 200
    rep1 = res1.json()["reports"]
    assert rep1["status"] == "PARTIAL"
    assert rep1["from_cache"] is False
    assert len(rep1["data"]["reports"]) == 1
    assert rep1["data"]["reports"][0]["brokerage"] == "中信证券"
    assert rep1["data"]["reports"][0]["url"].endswith("AP202612100001")
    assert rep1["data"]["consensus_eps"] == []
    assert "一致预期" in (rep1["warning"] or "")
    assert call_counts == {"em": 1, "ths": 1}

    # 2. Second request hits fresh SQLite cache -> ZERO network calls
    res2 = client.get(f"/api/entities/{entity_id}/intel?types=reports")
    assert res2.status_code == 200
    assert res2.json()["reports"]["from_cache"] is True
    assert call_counts == {"em": 1, "ths": 1}

    # 3. Expire cache & simulate total upstream outage -> falls back to STALE_CACHE gracefully
    with SessionFactory() as db:
        row = db.scalar(
            select(EntityIntelCache).where(
                EntityIntelCache.stock_code == "002837",
                EntityIntelCache.intel_type == "reports",
            )
        )
        assert row is not None
        row.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
        db.commit()

    fail_all["flag"] = True
    res3 = client.get(f"/api/entities/{entity_id}/intel?types=reports")
    assert res3.status_code == 200
    rep3 = res3.json()["reports"]
    assert rep3["status"] == "STALE_CACHE"
    assert rep3["is_stale"] is True
    assert len(rep3["data"]["reports"]) == 1
    assert "历史缓存" in (rep3["warning"] or "")


def test_news_passport_degradation_retry_and_explicit_error(m7_ctx, monkeypatch: pytest.MonkeyPatch):
    SessionFactory, client = m7_ctx
    with SessionFactory() as db:
        ent = db.scalar(select(Entity).where(Entity.stock_code == "000034"))
        assert ent is not None
        entity_id = ent.id

    attempts = {"n": 0}

    def _fake_throttled_get(url: str, **kwargs):
        attempts["n"] += 1
        host_key = kwargs.get("host_key")
        if host_key == "eastmoney_search":
            # Eastmoney anti-scrape silent degradation (returns passportWeb instead of cmsArticleWebOld)
            return SimpleNamespace(text=json.dumps({"result": {"passportWeb": []}}))
        # Retry profile succeeds
        return SimpleNamespace(
            text=json.dumps(
                {
                    "result": {
                        "cmsArticleWebOld": [
                            {
                                "title": "神州数码发布新一代昇腾训推一体机",
                                "url": "https://finance.eastmoney.com/a/123.html",
                                "mediaName": "证券时报",
                                "date": "2026-12-20 09:30:00",
                                "content": "公司持续深化国产算力整机布局。",
                            }
                        ]
                    }
                },
                ensure_ascii=False,
            )
        )

    monkeypatch.setattr(intel_service, "throttled_get", _fake_throttled_get)
    res = client.get(f"/api/entities/{entity_id}/intel?types=news")
    assert res.status_code == 200
    news = res.json()["news"]
    assert news["status"] == "OK"
    assert news["source"] == "eastmoney_search_retry"
    assert attempts["n"] == 2
    assert len(news["data"]["items"]) == 1

    # Now both primary and retry degrade -> MUST return UNAVAILABLE, NOT fake empty OK!
    monkeypatch.setattr(
        intel_service,
        "throttled_get",
        lambda url, **kwargs: SimpleNamespace(text=json.dumps({"result": {"passportWeb": []}})),
    )
    res_fail = client.get(f"/api/entities/{entity_id}/intel?types=news&force_refresh=true")
    assert res_fail.status_code == 200
    # Has prior cache from first test -> degrades to STALE_CACHE with explicit degradation warning
    assert res_fail.json()["news"]["status"] == "STALE_CACHE"
    assert "反爬降级" in (res_fail.json()["news"]["warning"] or "")


def test_disclosures_subcard_isolation_and_lockup_graph_badge(m7_ctx, monkeypatch: pytest.MonkeyPatch):
    SessionFactory, client = m7_ctx
    with SessionFactory() as db:
        ent = db.scalar(select(Entity).where(Entity.stock_code == "002837"))
        assert ent is not None
        entity_id = ent.id
        db.add(
            MarketSnapshot(
                entity_id=entity_id,
                trade_date="2026-12-23",
                close_price=31.0,
                pct_chg=1.2,
                total_mv=390.0,
                pe_ttm=80.0,
                pb=10.0,
                data_source="tencent_qt",
            )
        )
        db.commit()

    soon_date = (intel_service._cn_today() + timedelta(days=12)).isoformat()

    def _fake_get_json(url: str, **kwargs):
        params = kwargs.get("params") or {}
        rpt = params.get("reportName")
        if rpt == "RPT_LIFT_STAGE":
            return {
                "success": True,
                "result": {
                    "data": [
                        {
                            "FREE_DATE": f"{soon_date} 00:00:00",
                            "FREE_SHARES_TYPE": "首发原股东限售股份",
                            "CURRENT_FREE_SHARES": 2000.0,
                            "LIFT_MARKET_CAP": 85000.0,  # 8.5 亿元
                            "TOTAL_RATIO": 0.052,
                        }
                    ]
                },
            }
        if rpt == "RPT_HOLDERNUM_DET":
            raise RuntimeError("Eastmoney datacenter rejected: code=9501")
        if "fflow/daykline" in url:
            return {
                "data": {
                    "klines": [
                        "2026-12-22,120000000,-30000000,-90000000,40000000,80000000",
                        "2026-12-23,250000000,-100000000,-150000000,100000000,150000000",
                    ]
                }
            }
        if rpt in {"RPT_PUBLIC_OP_NEWPREDICT", "RPT_FCI_PERFORMANCEE", "RPT_SHAREBONUS_DET"}:
            return {"success": True, "result": {"data": []}}
        raise AssertionError(f"Unexpected call {url} {params}")

    monkeypatch.setattr(intel_service, "throttled_get_json", _fake_get_json)

    res = client.get(f"/api/entities/{entity_id}/intel?types=disclosures")
    assert res.status_code == 200
    disc = res.json()["disclosures"]
    assert disc["status"] == "PARTIAL"
    assert "shareholders" in disc["data"]["sub_errors"]
    assert disc["data"]["lockups"]["has_large_upcoming_30d"] is True
    assert disc["data"]["fund_flow"]["latest_main_yi"] == 2.5
    assert disc["data"]["fund_flow"]["sum_5d_main_yi"] == 3.7

    # Verify latest_main_yi persisted to MarketSnapshot & LOCKUP_SOON badge surfaced on graph (zero network)
    with SessionFactory() as db:
        snap = db.scalar(select(MarketSnapshot).where(MarketSnapshot.entity_id == entity_id))
        assert snap is not None and snap.main_net_inflow == 2.5

    graph = client.get("/api/themes/huawei-ascend/graph").json()
    node = next(n for n in graph["nodes"] if n["entity_id"] == entity_id)
    assert node["risk_badge"] == "LOCKUP_SOON"


def test_pre_st_redline_boundaries_and_adopt_evidence_idempotency(m7_ctx):
    SessionFactory, client = m7_ctx
    with SessionFactory() as db:
        # 1. Main board loss + rev < 3亿 -> HIGH
        main_ent = Entity(entity_type="A_SHARE", stock_code="603999", name="样本主板")
        # 2. ChiNext loss + rev 2.0亿 (above 1亿 redline) + rd_ratio 8% -> MEDIUM + R3 note
        chinext_ent = Entity(entity_type="A_SHARE", stock_code="300999", name="样本创业")
        # 3. BSE 920xxx -> NOT_APPLICABLE
        bse_ent = Entity(entity_type="A_SHARE", stock_code="920748", name="样本北交")
        # 4. No financials & no quote -> INSUFFICIENT_DATA
        empty_ent = Entity(entity_type="A_SHARE", stock_code="002999", name="无数据股")
        db.add_all([main_ent, chinext_ent, bse_ent, empty_ent])
        db.flush()

        db.add(
            FinancialReport(
                entity_id=main_ent.id,
                report_period="2025FY",
                period_type="ANNUAL",
                revenue=2.1,
                net_profit=-0.8,
                data_source="akshare_em",
            )
        )
        db.add(
            FinancialReport(
                entity_id=chinext_ent.id,
                report_period="2025FY",
                period_type="ANNUAL",
                revenue=2.0,
                net_profit=-0.3,
                rd_ratio=8.5,
                data_source="akshare_em",
            )
        )
        db.commit()

        main_id, chinext_id, bse_id, empty_id = main_ent.id, chinext_ent.id, bse_ent.id, empty_ent.id

    r_main = client.get(f"/api/entities/{main_id}/intel?types=pre_st").json()["pre_st"]
    assert r_main["data"]["risk_level"] == "HIGH"
    assert r_main["data"]["board"] == "主板"

    r_chi = client.get(f"/api/entities/{chinext_id}/intel?types=pre_st").json()["pre_st"]
    assert r_chi["data"]["risk_level"] == "MEDIUM"
    assert r_chi["data"]["board"] == "创业板"
    assert any("研发豁免" in c["rule"] for c in r_chi["data"]["checks"])

    r_bse = client.get(f"/api/entities/{bse_id}/intel?types=pre_st").json()["pre_st"]
    assert r_bse["status"] == "NOT_APPLICABLE"

    r_empty = client.get(f"/api/entities/{empty_id}/intel?types=pre_st").json()["pre_st"]
    assert r_empty["data"]["risk_level"] == "INSUFFICIENT_DATA"

    # Adopt evidence idempotency + freshness field on entity detail
    with SessionFactory() as db:
        target = db.scalar(select(Entity).where(Entity.stock_code == "002837"))
        assert target is not None
        target_id = target.id

    payload = {
        "source_type": "REPORT",
        "title": "中信证券：英维克全链条液冷核心受益",
        "url": "https://data.eastmoney.com/report/zw_stock.jshtml?infocode=TEST001",
        "excerpt": "评级：买入；2026E EPS 1.25 元。",
        "published_date": "2026-12-10",
    }
    a1 = client.post(f"/api/themes/huawei-ascend/entities/{target_id}/evidences/adopt", json=payload)
    assert a1.status_code == 200
    assert a1.json()["adopted"] is True
    assert a1.json()["duplicate"] is False
    assert a1.json()["evidence"]["freshness"] == "FRESH"

    a2 = client.post(f"/api/themes/huawei-ascend/entities/{target_id}/evidences/adopt", json=payload)
    assert a2.status_code == 200
    assert a2.json()["adopted"] is False
    assert a2.json()["duplicate"] is True

    detail = client.get(f"/api/themes/huawei-ascend/entities/{target_id}").json()
    matched = [ev for ev in detail["evidences"] if ev["title"] == payload["title"]]
    assert len(matched) == 1
    assert matched[0]["freshness"] in {"FRESH", "AGING", "STALE", "UNDATED"}
