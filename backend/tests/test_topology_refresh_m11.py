"""M11 tests: incremental topology refresh, SHA-256 short-circuit, sanity drop guard, 5D staleness & healing."""

from __future__ import annotations

import time

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import get_db, init_db
from app.main import create_app
from app.models import (
    Entity,
    FinancialReport,
    InvestmentThesis,
    MarketSnapshot,
    Theme,
    ThemeEntity,
    ThemeRelation,
)
from app.schemas import (
    SyncLogOut,
    TopologyAddedCommitItemIn,
    TopologyRefreshCommitIn,
    TopologyStaleActionIn,
)
from app.services.catalog_service import build_theme_summary, generate_theme_from_candidate
from app.services.data_providers import MarketQuoteRecord
from app.services.task_manager import get_task_snapshot, submit_sync_task
from app.services.topology_refresh_service import (
    build_topology_refresh_preview,
    clear_topology_preview_cache_for_tests,
    commit_topology_refresh,
    patch_theme_entity_health,
)


def _make_memory_session():
    eng = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    init_db(eng)
    Session = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)
    return eng, Session


def _jys_payload(items: list[dict]) -> dict:
    return {
        "chains": [
            {
                "name": "测试算力链",
                "tree": [
                    {
                        "name": s["segment"],
                        "stocks": [
                            {
                                "code": s["code"],
                                "name": s["name"],
                                "logic": s.get("logic", f"{s['name']}核心供应逻辑"),
                                "fake_count": s.get("fake_count", 0),
                                "exaggerated_count": s.get("exaggerated_count", 0),
                                "turnover_yi": s.get("turnover", 8.5),
                                "total_mv_yi": s.get("total_mv", 260.0),
                            }
                        ],
                    }
                    for s in items
                ],
            }
        ]
    }


def test_m11_incremental_preview_commit_and_fingerprint_short_circuit():
    clear_topology_preview_cache_for_tests()
    _eng, Session = _make_memory_session()

    initial_stocks = [
        {"code": "000034", "name": "神州数码", "segment": "整机服务器", "logic": "核心整机合作伙伴初始逻辑"},
        {"code": "300454", "name": "深信服", "segment": "云安全软件", "logic": "初始安全云桌面适配逻辑"},
        {"code": "688023", "name": "安恒信息", "segment": "数据安全", "logic": "初始安全服务合作线索"},
        {"code": "002837", "name": "英维克", "segment": "液冷散热", "logic": "机柜液冷温控核心供应商"},
    ]

    with Session() as db:
        gen_out = generate_theme_from_candidate(
            db,
            code="9001",
            name="测试算力链",
            sync_market=False,
            chain_fetcher=lambda *_a, **_kw: _jys_payload(initial_stocks),
        )
        theme = db.scalar(select(Theme).where(Theme.slug == gen_out.theme.slug))
        assert theme is not None
        assert theme.topology_updated_at is not None
        initial_topo_ts = theme.topology_updated_at
        initial_check_ts = theme.last_topology_check_at

        # Evolved upstream: 688023 dropped, 300454 got new dated logic, 002463 newly added
        evolved_stocks = [
            {"code": "000034", "name": "神州数码", "segment": "整机服务器", "logic": "核心整机合作伙伴初始逻辑"},
            {
                "code": "300454",
                "name": "深信服",
                "segment": "云安全软件",
                "logic": "2026年三季报披露公司智算云平台已完成全栈大模型推理一体机批量交付落地",
            },
            {"code": "002837", "name": "英维克", "segment": "液冷散热", "logic": "机柜液冷温控核心供应商"},
            {
                "code": "002463",
                "name": "沪电股份",
                "segment": "高频高速PCB",
                "logic": "高速高层AI服务器PCB核心主力供应商",
            },
        ]

        queried_quote_batches: list[list[str]] = []

        def _fake_quote_fetcher(codes: list[str]) -> dict[str, MarketQuoteRecord]:
            queried_quote_batches.append(list(codes))
            return {
                c: MarketQuoteRecord(
                    stock_code=c,
                    trade_date="2026-12-29",
                    close_price=38.6,
                    pct_chg=3.12,
                    total_mv=739.0,
                    pe_ttm=29.4,
                    pb=6.1,
                    turnover_rate=2.8,
                    amount=24.5,
                    circ_mv=735.0,
                    data_source="tencent_qt",
                )
                for c in codes
            }

        preview = build_topology_refresh_preview(
            db,
            theme,
            chain_fetcher=lambda *_a, **_kw: _jys_payload(evolved_stocks),
            quote_fetcher=_fake_quote_fetcher,
        )
        assert preview.decision == "HAS_DIFF"
        # HAS_DIFF preview must NOT prematurely claim verified-latest before user commits
        assert theme.last_topology_check_at == initial_check_ts
        # Efficiency check: ONLY the delta candidate 002463 should trigger live quote fetching!
        assert queried_quote_batches == [["002463"]]
        assert [c.stock_code for c in preview.added_candidates] == ["002463"]
        assert [u.stock_code for u in preview.updated_items] == ["300454"]
        assert [s.stock_code for s in preview.stale_items] == ["688023"]
        # Conservative anti-misdeletion default (2.A): DEMOTE rather than REMOVE
        assert preview.stale_items[0].recommended_action == "DEMOTE"

        stale_ent_id = preview.stale_items[0].entity_id
        upd_ent_id = preview.updated_items[0].entity_id

        commit_res = commit_topology_refresh(
            db,
            theme,
            TopologyRefreshCommitIn(
                preview_id=preview.preview_id,
                accept_added=[
                    TopologyAddedCommitItemIn(
                        stock_code="002463",
                        layer_code="upstream",
                        sub_segment="AI服务器PCB",
                        status_tier="CORE_LEADER",
                    )
                ],
                accept_updated_entity_ids=[upd_ent_id],
                stale_actions=[TopologyStaleActionIn(entity_id=stale_ent_id, action="DEMOTE")],
            ),
        )
        assert commit_res.added_count == 1
        assert commit_res.updated_count == 1
        assert commit_res.demoted_count == 1
        assert commit_res.persisted_quotes_count == 1
        assert commit_res.topology_updated_at >= initial_topo_ts

        # Verify prefetched quote was persisted directly without a second market sync
        hudian = db.scalar(select(Entity).where(Entity.stock_code == "002463"))
        assert hudian is not None
        snap = db.scalar(select(MarketSnapshot).where(MarketSnapshot.entity_id == hudian.id))
        assert snap is not None and snap.close_price == 38.6

        # Verify demoted node state
        demoted_te = db.scalar(
            select(ThemeEntity).where(ThemeEntity.theme_id == theme.id, ThemeEntity.entity_id == stale_ent_id)
        )
        assert demoted_te is not None
        assert demoted_te.status_tier == "ELASTIC"
        assert demoted_te.credibility == "UNVERIFIED"
        assert demoted_te.health_status == "STALE"

        # Replay of consumed preview_id must fail cleanly
        try:
            commit_topology_refresh(
                db,
                theme,
                TopologyRefreshCommitIn(preview_id=preview.preview_id),
            )
            raise AssertionError("Expected ValueError on replaying consumed preview_id")
        except ValueError:
            pass

        # Acknowledge 688023 as VERIFIED_KEEP, then verify SHA-256 fingerprint short-circuit -> UP_TO_DATE
        ack = patch_theme_entity_health(db, theme, stale_ent_id, "VERIFIED_KEEP")
        assert ack.health_status == "VERIFIED_KEEP"

        second_preview = build_topology_refresh_preview(
            db,
            theme,
            chain_fetcher=lambda *_a, **_kw: _jys_payload(evolved_stocks),
            quote_fetcher=_fake_quote_fetcher,
        )
        assert second_preview.decision == "UP_TO_DATE"
        assert len(queried_quote_batches) == 1  # 0 extra quote calls
        assert theme.last_topology_check_at is not None
        assert theme.last_topology_check_at >= theme.topology_updated_at


def test_m11_sanity_drop_guard_prevents_mass_wipeout():
    clear_topology_preview_cache_for_tests()
    _eng, Session = _make_memory_session()

    twelve_stocks = [
        {"code": f"6001{i:02d}", "name": f"样本公司{i}", "segment": "核心部件"}
        for i in range(12)
    ]
    truncated_two = twelve_stocks[:2]

    with Session() as db:
        gen_out = generate_theme_from_candidate(
            db,
            code="9002",
            name="大样本防断崖测试链",
            sync_market=False,
            chain_fetcher=lambda *_a, **_kw: _jys_payload(twelve_stocks),
        )
        theme = db.scalar(select(Theme).where(Theme.slug == gen_out.theme.slug))
        assert theme is not None

        preview = build_topology_refresh_preview(
            db,
            theme,
            chain_fetcher=lambda *_a, **_kw: _jys_payload(truncated_two),
            quote_fetcher=lambda _c: {},
        )
        assert preview.decision == "SANITY_GUARD_ABORTED"
        assert preview.stale_items == []
        assert preview.sanity_warning is not None
        assert theme.topology_fingerprint is None


def test_m11_origin_immunity_manual_locks_and_active_thesis_protection():
    clear_topology_preview_cache_for_tests()
    _eng, Session = _make_memory_session()

    base_stocks = [
        {"code": "000001", "name": "锁壁垒龙头", "segment": "芯片设计", "logic": "初始芯片逻辑"},
        {"code": "000002", "name": "活跃论点股", "segment": "光模块", "logic": "初始光模块逻辑"},
        {"code": "000003", "name": "*ST高危股", "segment": "边缘模组", "logic": "普通边缘逻辑"},
        {"code": "000004", "name": "精校种子股", "segment": "液冷部件", "logic": "精校种子不依赖外部源"},
    ]

    with Session() as db:
        gen_out = generate_theme_from_candidate(
            db,
            code="9003",
            name="双锁与白名单测试链",
            sync_market=False,
            chain_fetcher=lambda *_a, **_kw: _jys_payload(base_stocks),
        )
        theme = db.scalar(select(Theme).where(Theme.slug == gen_out.theme.slug))
        assert theme is not None

        tes = list(
            db.scalars(select(ThemeEntity).where(ThemeEntity.theme_id == theme.id)).all()
        )
        te_by_code = {
            db.get(Entity, te.entity_id).stock_code: te  # type: ignore[union-attr]
            for te in tes
            if db.get(Entity, te.entity_id) and db.get(Entity, te.entity_id).stock_code  # type: ignore[union-attr]
        }

        # 1) 000004 marked as SEED -> must be immune to SOURCE_DROPPED when absent upstream
        te_by_code["000004"].origin_source = "SEED"
        # Clear recent hard evidence date on 000003 so it has no fresh announcement protection
        for ev in te_by_code["000003"].evidences:
            ev.source_type = "JYS_CHAIN"

        # 2) 000001 has manual lock on tech_barrier_md
        te_by_code["000001"].tech_barrier_md = "人工精修核心护城河原文不可被覆写"
        te_by_code["000001"].manual_fields_json = '["tech_barrier_md"]'

        # 3) 000002 has an ACTIVE InvestmentThesis, even though upstream later posts a denial disclosure
        db.add(
            InvestmentThesis(
                theme_id=theme.id,
                entity_id=te_by_code["000002"].entity_id,
                title="跟踪800G放量",
                core_thesis="份额提升",
                invalidation_criteria="丢单",
                opened_date="2026-11-01",
                status="ACTIVE",
            )
        )
        db.commit()

        # Upstream snapshot: 000004 absent (SEED immune!), 000001 updated logic, 000002 denied, 000003 *ST
        upstream = [
            {
                "code": "000001",
                "name": "锁壁垒龙头",
                "segment": "芯片设计",
                "logic": "2026年最新研报披露新一代算力芯片流片成功并交付测试",
            },
            {
                "code": "000002",
                "name": "活跃论点股",
                "segment": "光模块",
                "logic": "互动易回复公司未直接供货且未产生营业收入",
            },
            {
                "code": "000003",
                "name": "*ST高危股",
                "segment": "边缘模组",
                "logic": "普通边缘逻辑",
            },
        ]

        preview = build_topology_refresh_preview(
            db,
            theme,
            chain_fetcher=lambda *_a, **_kw: _jys_payload(upstream),
            quote_fetcher=lambda _c: {},
        )
        assert preview.decision == "HAS_DIFF"

        stale_by_code = {s.stock_code: s for s in preview.stale_items}
        # SEED node 000004 must NOT be flagged SOURCE_DROPPED
        assert "000004" not in stale_by_code
        # Active thesis node 000002 flagged DISCLOSURE_DENIED, but protected -> KEEP!
        assert "000002" in stale_by_code
        assert stale_by_code["000002"].is_protected is True
        assert stale_by_code["000002"].recommended_action == "KEEP"
        # *ST node 000003 flagged DELIST_OR_ST_RISK, non-protected -> conservative DEMOTE (not REMOVE)
        assert "000003" in stale_by_code
        assert stale_by_code["000003"].is_protected is False
        assert stale_by_code["000003"].recommended_action == "DEMOTE"

        # Updated item 000001 must report tech_barrier_md in skipped_locked_fields and keep prose intact on commit
        upd_map = {u.stock_code: u for u in preview.updated_items}
        assert "000001" in upd_map
        assert "tech_barrier_md" in upd_map["000001"].skipped_locked_fields

        commit_topology_refresh(
            db,
            theme,
            TopologyRefreshCommitIn(
                preview_id=preview.preview_id,
                accept_updated_entity_ids=[upd_map["000001"].entity_id],
            ),
        )
        db.refresh(te_by_code["000001"])
        assert te_by_code["000001"].tech_barrier_md == "人工精修核心护城河原文不可被覆写"


def test_m11_orphan_healing_on_relay_removal_and_http_routes():
    clear_topology_preview_cache_for_tests()
    _eng, Session = _make_memory_session()

    app = create_app()

    def _override_db():
        with Session() as s:
            yield s

    app.dependency_overrides[get_db] = _override_db
    client = TestClient(app)

    stocks = [
        {"code": "000100", "name": "上游零部件股", "segment": "液冷板"},
        {"code": "000200", "name": "中继整机股", "segment": "整机代工"},
        {"code": "000300", "name": "核心直供股", "segment": "高速连接器"},
        {"code": "000400", "name": "下游算力股", "segment": "算力运营"},
    ]

    with Session() as db:
        gen_out = generate_theme_from_candidate(
            db,
            code="9004",
            name="连通性自愈测试链",
            sync_market=False,
            chain_fetcher=lambda *_a, **_kw: _jys_payload(stocks),
        )
        slug = gen_out.theme.slug
        theme = db.scalar(select(Theme).where(Theme.slug == slug))
        assert theme is not None

        ent_100 = db.scalar(select(Entity).where(Entity.stock_code == "000100"))
        ent_200 = db.scalar(select(Entity).where(Entity.stock_code == "000200"))
        assert ent_100 is not None and ent_200 is not None

        # Rewire 000100 so it ONLY connects through 000200 -> Core Anchor
        for rel in list(
            db.scalars(
                select(ThemeRelation).where(
                    ThemeRelation.theme_id == theme.id,
                    (ThemeRelation.source_entity_id == ent_100.id)
                    | (ThemeRelation.target_entity_id == ent_100.id),
                )
            ).all()
        ):
            db.delete(rel)
        db.add(
            ThemeRelation(
                theme_id=theme.id,
                source_entity_id=ent_100.id,
                target_entity_id=ent_200.id,
                relation_type="INDIRECT_SUPPLY",
                edge_label="供货中继",
                strength="NORMAL",
            )
        )
        db.commit()

        # Preview where 000200 was dropped from upstream
        kept_three = [s for s in stocks if s["code"] != "000200"]
        preview = build_topology_refresh_preview(
            db,
            theme,
            chain_fetcher=lambda *_a, **_kw: _jys_payload(kept_three),
            quote_fetcher=lambda _c: {},
        )
        assert any(s.entity_id == ent_200.id for s in preview.stale_items)

    # Commit via HTTP endpoint, explicitly removing relay 000200
    resp = client.post(
        f"/api/themes/{slug}/topology/refresh-commit",
        json={
            "preview_id": preview.preview_id,
            "accept_added": [],
            "accept_updated_entity_ids": [],
            "stale_actions": [{"entity_id": ent_200.id, "action": "REMOVE"}],
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["removed_count"] == 1
    assert body["healed_edges_count"] == 1

    # Verify graph endpoint has 0 dangling edges, 000100 is re-connected to core anchor, and global Entity 000200 still exists
    graph_resp = client.get(f"/api/themes/{slug}/graph")
    assert graph_resp.status_code == 200
    g = graph_resp.json()
    node_ids = {n["entity_id"] for n in g["nodes"]}
    assert ent_200.id not in node_ids
    assert ent_100.id in node_ids
    for edge in g["edges"]:
        assert edge["source_entity_id"] in node_ids
        assert edge["target_entity_id"] in node_ids
    assert any(
        e["source_entity_id"] == ent_100.id and e["target_entity_id"] == g["theme"]["core_entity_id"]
        for e in g["edges"]
    )

    with Session() as db:
        assert db.get(Entity, ent_200.id) is not None


def test_m11_legacy_sqlite_migration_backfills_origin_and_topology_timestamps():
    eng = create_engine("sqlite:///:memory:", future=True)
    with eng.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE themes ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "slug VARCHAR(80) NOT NULL UNIQUE, "
                "name VARCHAR(120) NOT NULL, "
                "description TEXT NOT NULL DEFAULT '', "
                "core_entity_id INTEGER, "
                "catalyst_summary TEXT NOT NULL DEFAULT '', "
                "source_type VARCHAR(24) NOT NULL DEFAULT 'CURATED', "
                "external_code VARCHAR(40), "
                "created_at DATETIME, "
                "updated_at DATETIME)"
            )
        )
        conn.execute(
            text(
                "CREATE TABLE theme_entities ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "theme_id INTEGER NOT NULL, "
                "entity_id INTEGER NOT NULL, "
                "layer_id INTEGER NOT NULL, "
                "sub_segment VARCHAR(80) NOT NULL, "
                "relation_tier VARCHAR(20) NOT NULL, "
                "status_tier VARCHAR(20) NOT NULL DEFAULT 'KEY_PLAYER', "
                "credibility VARCHAR(20) NOT NULL DEFAULT 'HIGH', "
                "moat_tags_json TEXT NOT NULL DEFAULT '[]', "
                "tech_barrier_md TEXT NOT NULL DEFAULT '', "
                "revenue_exposure TEXT NOT NULL DEFAULT '', "
                "jys_logic TEXT, "
                "jys_exaggerated_count INTEGER NOT NULL DEFAULT 0, "
                "manual_fields_json TEXT NOT NULL DEFAULT '[]', "
                "pos_x FLOAT, pos_y FLOAT, updated_at DATETIME)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO themes (id, slug, name, source_type, external_code, updated_at) VALUES "
                "(1, 'huawei-ascend', '华为昇腾', 'CURATED', '0018', '2026-12-04T08:00:00Z'), "
                "(2, 'sector-em-bk1', 'DeepSeek概念', 'AUTO', 'em:BK1188', '2026-12-10T09:00:00Z')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO theme_entities (theme_id, entity_id, layer_id, sub_segment, relation_tier) VALUES "
                "(1, 10, 1, '液冷', 'DIRECT'), "
                "(2, 11, 2, '一体机', 'DIRECT')"
            )
        )

    init_db(eng)

    with eng.connect() as conn:
        t_rows = conn.execute(
            text("SELECT slug, topology_updated_at FROM themes ORDER BY id")
        ).fetchall()
        assert t_rows[0] == ("huawei-ascend", "2026-12-04T08:00:00Z")
        assert t_rows[1] == ("sector-em-bk1", "2026-12-10T09:00:00Z")

        te_rows = conn.execute(
            text("SELECT theme_id, origin_source, health_status FROM theme_entities ORDER BY id")
        ).fetchall()
        assert te_rows[0] == (1, "SEED", "HEALTHY")
        assert te_rows[1] == (2, "AUTO_EM", "HEALTHY")


def test_m11_full_sync_chained_task_missing_financials_and_per_theme_timestamp():
    _eng, Session = _make_memory_session()

    stocks_a = [
        {"code": "000034", "name": "神州数码", "segment": "整机服务器"},
        {"code": "002837", "name": "英维克", "segment": "液冷散热"},
        {"code": "002463", "name": "沪电股份", "segment": "高速PCB"},
    ]
    stocks_b = [
        {"code": "300454", "name": "深信服", "segment": "云安全"},
        {"code": "688023", "name": "安恒信息", "segment": "数据安全"},
        {"code": "002439", "name": "启明星辰", "segment": "网安终端"},
    ]

    with Session() as db:
        out_a = generate_theme_from_candidate(
            db,
            code="9101",
            name="板块A算力",
            sync_market=False,
            chain_fetcher=lambda *_a, **_kw: _jys_payload(stocks_a),
        )
        out_b = generate_theme_from_candidate(
            db,
            code="9102",
            name="板块B网安",
            sync_market=False,
            chain_fetcher=lambda *_a, **_kw: _jys_payload(stocks_b),
        )
        theme_a = db.scalar(select(Theme).where(Theme.slug == out_a.theme.slug))
        theme_b = db.scalar(select(Theme).where(Theme.slug == out_b.theme.slug))
        assert theme_a is not None and theme_b is not None

        # Pre-populate financial reports ONLY for 000034 and 002837 in Theme A (002463 missing; Theme B has 0)
        for code in ("000034", "002837"):
            ent = db.scalar(select(Entity).where(Entity.stock_code == code))
            assert ent is not None
            db.add(
                FinancialReport(
                    entity_id=ent.id,
                    report_period="2026Q3",
                    period_type="QUARTER",
                    revenue=25.4,
                    net_profit=3.1,
                    data_source="akshare_em",
                )
            )
        db.commit()

        sum_a = build_theme_summary(db, theme_a)
        sum_b = build_theme_summary(db, theme_b)
        assert sum_a.missing_financials_count == 1
        assert sum_a.last_financial_sync_at is not None
        # Theme B must NOT inherit Theme A's financial sync timestamp!
        assert sum_b.missing_financials_count == 3
        assert sum_b.last_financial_sync_at is None

        market_calls: list[tuple[str | None, list[str] | None]] = []
        fin_calls: list[tuple[str | None, list[str] | None]] = []

        def _fake_market_runner(
            worker_db,
            *,
            theme_slug=None,
            stock_codes=None,
            progress_callback=None,
        ):
            market_calls.append((theme_slug, list(stock_codes) if stock_codes else None))
            if progress_callback:
                progress_callback(3, 3, 3, "沪电股份", "tencent_qt")
            return SyncLogOut(
                sync_type="MARKET",
                status="SUCCESS",
                total_count=3,
                success_count=3,
                failed_items=[],
                provider_used="tencent_qt",
                message="成功同步 3/3 家行情",
            )

        def _fake_fin_runner(
            worker_db,
            *,
            theme_slug=None,
            stock_codes=None,
            progress_callback=None,
        ):
            codes = list(stock_codes) if stock_codes else None
            fin_calls.append((theme_slug, codes))
            for c in codes or []:
                ent = worker_db.scalar(select(Entity).where(Entity.stock_code == c))
                if ent is not None:
                    worker_db.add(
                        FinancialReport(
                            entity_id=ent.id,
                            report_period="2026Q3",
                            period_type="QUARTER",
                            revenue=41.2,
                            net_profit=7.8,
                            data_source="akshare_em",
                        )
                    )
            worker_db.commit()
            cnt = len(codes) if codes else 3
            if progress_callback:
                progress_callback(cnt, cnt, cnt, "沪电股份", "akshare_em")
            return SyncLogOut(
                sync_type="FINANCIALS",
                status="SUCCESS",
                total_count=cnt,
                success_count=cnt,
                failed_items=[],
                provider_used="akshare_em",
                message=f"成功同步 {cnt}/{cnt} 家财报",
            )

        # Run 1: MISSING_ONLY should run market for Theme A, then ONLY fetch financials for missing ["002463"]!
        task1 = submit_sync_task(
            db,
            task_type="FULL_SYNC",
            theme_slug=theme_a.slug,
            include_market=True,
            financials_mode="MISSING_ONLY",
            session_factory=Session,
            market_runner=_fake_market_runner,
            financials_runner=_fake_fin_runner,
        )
        for _ in range(50):
            snap = get_task_snapshot(db, task1.task_id)
            if snap and snap.status in {"SUCCESS", "PARTIAL", "FAILED"}:
                break
            time.sleep(0.03)
        assert snap is not None and snap.status == "SUCCESS"
        assert market_calls == [(theme_a.slug, None)]
        assert fin_calls == [(theme_a.slug, ["002463"])]
        assert "行情 3/3 成功" in snap.message
        assert "补齐缺失财报 1/1 成功" in snap.message

        # Run 2: Now Theme A has 0 missing financials -> MISSING_ONLY must make 0 external financial calls!
        task2 = submit_sync_task(
            db,
            task_type="FULL_SYNC",
            theme_slug=theme_a.slug,
            include_market=True,
            financials_mode="MISSING_ONLY",
            session_factory=Session,
            market_runner=_fake_market_runner,
            financials_runner=_fake_fin_runner,
        )
        for _ in range(50):
            snap2 = get_task_snapshot(db, task2.task_id)
            if snap2 and snap2.status in {"SUCCESS", "PARTIAL", "FAILED"}:
                break
            time.sleep(0.03)
        assert snap2 is not None and snap2.status == "SUCCESS"
        assert len(fin_calls) == 1  # Still 1: zero redundant financial API calls!
        assert "0 家需补录" in snap2.message
