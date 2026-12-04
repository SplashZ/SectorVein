"""Backend M3 tests: entity/relation CRUD, cascade & multi-theme isolation, financial override lock/unlock, and jys-chain adapter."""

from __future__ import annotations

from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

from app.database import create_db_engine, get_db, init_db
from app.main import create_app
from app.models import Entity, Theme, ThemeEntity, ThemeLayer
from app.routers import mutations as mutations_router
from app.seed_loader import DEFAULT_SEED_PATH, load_seed_file
from app.services import sync_service
from app.services.data_providers import FinancialReportRecord, MarketQuoteRecord


@pytest.fixture()
def db_ctx(tmp_path: Path):
    db_file = tmp_path / "test_m3.db"
    test_engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    TestSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    init_db(test_engine)

    with TestSessionLocal() as db:
        load_seed_file(db, DEFAULT_SEED_PATH, skip_if_exists=True)

    app = create_app()

    def _override_get_db():
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    return TestSessionLocal, TestClient(app)


def test_stock_lookup_and_entity_crud_atomic_replace(db_ctx, monkeypatch: pytest.MonkeyPatch):
    _SessionFactory, client = db_ctx

    def _fake_lookup(code: str):
        if code == "002463":
            return (
                "沪电股份",
                MarketQuoteRecord(
                    stock_code="002463",
                    trade_date="2026-12-04",
                    close_price=41.2,
                    pct_chg=3.15,
                    total_mv=790.5,
                    pe_ttm=29.4,
                    pb=6.2,
                    data_source="tencent_qt",
                ),
            )
        return None, None

    monkeypatch.setattr(mutations_router, "lookup_stock_profile", _fake_lookup)

    # Invalid code rejected
    assert client.get("/api/stocks/lookup/12345").status_code == 400

    # Lookup returns official name + quote
    look = client.get("/api/stocks/lookup/002463")
    assert look.status_code == 200
    assert look.json()["name"] == "沪电股份"
    assert look.json()["market"]["total_mv"] == 790.5

    # Create A-share entity omitting name -> auto-filled via lookup + initial edge to core anchor
    create_res = client.post(
        "/api/themes/huawei-ascend/entities",
        json={
            "entity_type": "A_SHARE",
            "stock_code": "002463",
            "layer_code": "upstream",
            "sub_segment": "高频高速PCB",
            "relation_tier": "DIRECT",
            "status_tier": "KEY_PLAYER",
            "credibility": "HIGH",
            "moat_tags": ["高多层PCB", "数通交换机板"],
            "tech_barrier_md": "具备高速数通板与算力主板规模量产能力。",
            "revenue_exposure": "算力数通板占比持续提升",
            "products": [
                {
                    "product_name": "高速数通算力主板 PCB",
                    "target_customer": "华为及头部算力客户",
                    "market_share": "头部主力供应商（待草根调研补充精确份额）",
                    "description": "面向 AI 集群交换机与算力加速卡的高多层 PCB。",
                }
            ],
            "evidences": [
                {
                    "source_type": "REPORT",
                    "title": "头部券商 AI 算力 PCB 专题报告",
                    "excerpt": "明确列入国产高速数通 PCB 核心供应商。",
                    "published_date": "2026-10-15",
                }
            ],
            "initial_relation_type": "DIRECT_SUPPLY",
            "initial_edge_label": "高速数通 PCB",
        },
    )
    assert create_res.status_code == 201
    created = create_res.json()
    assert created["name"] == "沪电股份"
    assert created["market"]["total_mv"] == 790.5
    assert len(created["products"]) == 1
    assert len(created["evidences"]) == 1
    assert len(created["neighbors"]) == 1
    assert created["neighbors"][0]["edge_label"] == "高速数通 PCB"
    new_entity_id = created["entity_id"]

    # Duplicate creation returns 409
    dup_res = client.post(
        "/api/themes/huawei-ascend/entities",
        json={"entity_type": "A_SHARE", "stock_code": "002463", "layer_code": "upstream", "sub_segment": "高频高速PCB"},
    )
    assert dup_res.status_code == 409

    # Atomic PUT replacement of positioning, products, and evidences
    upd_res = client.put(
        f"/api/themes/huawei-ascend/entities/{new_entity_id}",
        json={
            "status_tier": "CORE_LEADER",
            "credibility": "CONFIRMED",
            "tech_barrier_md": "更新后的核心壁垒：高多层与 HDI 混合工艺良率领先。",
            "moat_tags": ["高多层良率领先"],
            "products": [
                {
                    "product_name": "超节点高速交换板 PCB",
                    "target_customer": "华为昇腾",
                    "market_share": "核心主供（待草根调研补充精确份额）",
                    "description": "更新后的产品描述。",
                }
            ],
            "evidences": [
                {
                    "source_type": "ANNOUNCEMENT",
                    "title": "2026 年三季报披露",
                    "excerpt": "AI 服务器及高速网络 PCB 订单同比高增。",
                    "published_date": "2026-10-28",
                }
            ],
        },
    )
    assert upd_res.status_code == 200
    updated = upd_res.json()
    assert updated["status_tier"] == "CORE_LEADER"
    assert updated["credibility"] == "CONFIRMED"
    assert updated["moat_tags"] == ["高多层良率领先"]
    assert len(updated["products"]) == 1
    assert updated["products"][0]["product_name"] == "超节点高速交换板 PCB"
    assert len(updated["evidences"]) == 1
    assert updated["evidences"][0]["source_type"] == "ANNOUNCEMENT"

    # Deleting CORE_ANCHOR must be rejected with 400
    graph = client.get("/api/themes/huawei-ascend/graph").json()
    core_id = graph["theme"]["core_entity_id"]
    assert client.delete(f"/api/themes/huawei-ascend/entities/{core_id}").status_code == 400


def test_multi_theme_isolation_and_non_destructive_delete(db_ctx):
    SessionFactory, client = db_ctx

    # Create a second independent theme: nvidia-chain
    with SessionFactory() as db:
        nv_core = Entity(entity_type="CORE_ANCHOR", name="英伟达 GB200")
        db.add(nv_core)
        db.flush()
        nv_theme = Theme(slug="nvidia-chain", name="英伟达算力链", core_entity_id=nv_core.id)
        db.add(nv_theme)
        db.flush()
        up_layer = ThemeLayer(theme_id=nv_theme.id, code="upstream", name="上游", sort_order=1)
        mid_layer = ThemeLayer(theme_id=nv_theme.id, code="midstream", name="中游", sort_order=2)
        db.add_all([up_layer, mid_layer])
        db.flush()
        db.add(
            ThemeEntity(
                theme_id=nv_theme.id,
                entity_id=nv_core.id,
                layer_id=mid_layer.id,
                sub_segment="核心算力锚点",
                relation_tier="CORE",
                status_tier="CORE_LEADER",
                credibility="CONFIRMED",
            )
        )
        db.commit()

    # Add existing A-share 002916 (深南电路) into nvidia-chain with DIFFERENT research profile
    add_nv = client.post(
        "/api/themes/nvidia-chain/entities",
        json={
            "entity_type": "A_SHARE",
            "stock_code": "002916",
            "name": "深南电路",
            "layer_code": "upstream",
            "sub_segment": "海外算力载板",
            "relation_tier": "INDIRECT",
            "status_tier": "ELASTIC",
            "credibility": "HIGH",
            "tech_barrier_md": "海外云厂商载板认证壁垒。",
            "products": [
                {
                    "product_name": "海外算力 FC-BGA 载板",
                    "target_customer": "海外芯片封测厂",
                    "market_share": "国内第一梯队",
                    "description": "仅用于英伟达主题隔离测试。",
                }
            ],
            "initial_relation_type": "INDIRECT_SUPPLY",
            "initial_edge_label": "FC-BGA 载板",
            "auto_sync_market": False,
        },
    )
    assert add_nv.status_code == 201
    sn_id = add_nv.json()["entity_id"]

    # Confirm huawei-ascend's 深南电路 profile is completely isolated & untouched
    ascend_detail = client.get(f"/api/themes/huawei-ascend/entities/{sn_id}").json()
    assert ascend_detail["sub_segment"] == "PCB·CCL·ABF载板"
    assert ascend_detail["status_tier"] == "CORE_LEADER"
    assert all("海外算力" not in p["product_name"] for p in ascend_detail["products"])

    # Delete 深南电路 from nvidia-chain -> must NOT delete global Entity or huawei-ascend membership!
    del_res = client.delete(f"/api/themes/nvidia-chain/entities/{sn_id}")
    assert del_res.status_code == 204
    assert client.get(f"/api/themes/nvidia-chain/entities/{sn_id}").status_code == 404

    ascend_after = client.get(f"/api/themes/huawei-ascend/entities/{sn_id}")
    assert ascend_after.status_code == 200
    assert ascend_after.json()["name"] == "深南电路"
    assert len(ascend_after.json()["neighbors"]) >= 1

    with SessionFactory() as db:
        assert db.scalar(select(Entity).where(Entity.stock_code == "002916")) is not None


def test_relation_crud_and_boundaries(db_ctx):
    _SessionFactory, client = db_ctx
    graph = client.get("/api/themes/huawei-ascend/graph").json()
    by_code = {n["stock_code"]: n["entity_id"] for n in graph["nodes"] if n["stock_code"]}
    huafeng_id = by_code["688629"]
    szsm_id = by_code["000034"]

    # Self-loop rejected
    assert (
        client.post(
            "/api/themes/huawei-ascend/relations",
            json={"source_entity_id": huafeng_id, "target_entity_id": huafeng_id, "relation_type": "DIRECT_SUPPLY"},
        ).status_code
        == 400
    )

    # Create new edge
    rel_res = client.post(
        "/api/themes/huawei-ascend/relations",
        json={
            "source_entity_id": huafeng_id,
            "target_entity_id": szsm_id,
            "relation_type": "INDIRECT_SUPPLY",
            "edge_label": "整机互联模组",
            "strength": "NORMAL",
        },
    )
    assert rel_res.status_code == 201
    rel_id = rel_res.json()["id"]

    # Duplicate rejected with 409
    dup = client.post(
        "/api/themes/huawei-ascend/relations",
        json={
            "source_entity_id": huafeng_id,
            "target_entity_id": szsm_id,
            "relation_type": "INDIRECT_SUPPLY",
            "edge_label": "重复边",
        },
    )
    assert dup.status_code == 409

    # Delete edge
    assert client.delete(f"/api/themes/huawei-ascend/relations/{rel_id}").status_code == 204
    assert client.delete(f"/api/themes/huawei-ascend/relations/{rel_id}").status_code == 404


def test_financial_manual_override_lock_and_unlock_flow(db_ctx):
    SessionFactory, client = db_ctx
    graph = client.get("/api/themes/huawei-ascend/graph").json()
    szsm_id = next(n["entity_id"] for n in graph["nodes"] if n["stock_code"] == "000034")

    # 1. Manually override & lock 2026Q3
    put_lock = client.put(
        f"/api/entities/{szsm_id}/financials",
        json={
            "report_period": "2026Q3",
            "period_type": "QUARTER",
            "revenue": 510.25,
            "revenue_yoy": 35.0,
            "net_profit": 3.1,
            "net_profit_yoy": 20.5,
            "gross_margin": 3.8,
            "rd_ratio": 0.45,
            "manual_override": True,
        },
    )
    assert put_lock.status_code == 200
    assert put_lock.json()["manual_override"] is True
    assert put_lock.json()["revenue"] == 510.25

    class _SyncStub:
        name = "stub_sync"

        def fetch_financials(self, stock_code: str):
            return [
                FinancialReportRecord(
                    stock_code=stock_code,
                    report_period="2026Q3",
                    period_type="QUARTER",
                    revenue=498.07,
                    revenue_yoy=33.57,
                    net_profit=2.84,
                    net_profit_yoy=16.41,
                    gross_margin=3.23,
                    net_margin=0.6,
                    rd_ratio=0.2,
                    roe=6.85,
                    data_source=self.name,
                )
            ]

    # 2. Auto sync MUST skip the locked record
    with SessionFactory() as db:
        sync_service.sync_financial_reports(db, stock_codes=["000034"], providers=[_SyncStub()], delay_seconds=0.0)
    detail_locked = client.get(f"/api/themes/huawei-ascend/entities/{szsm_id}").json()
    assert detail_locked["financials_quarterly"][0]["revenue"] == 510.25
    assert detail_locked["financials_quarterly"][0]["manual_override"] is True

    # 3. Unlock via PUT manual_override=False (preserving existing numbers until next sync)
    put_unlock = client.put(
        f"/api/entities/{szsm_id}/financials",
        json={"report_period": "2026Q3", "period_type": "QUARTER", "manual_override": False},
    )
    assert put_unlock.status_code == 200
    assert put_unlock.json()["manual_override"] is False
    assert put_unlock.json()["revenue"] == 510.25

    # 4. Now auto sync CAN overwrite the unlocked record
    with SessionFactory() as db:
        sync_service.sync_financial_reports(db, stock_codes=["000034"], providers=[_SyncStub()], delay_seconds=0.0)
    detail_synced = client.get(f"/api/themes/huawei-ascend/entities/{szsm_id}").json()
    assert detail_synced["financials_quarterly"][0]["revenue"] == 498.07
    assert detail_synced["financials_quarterly"][0]["data_source"] == "stub_sync"


def test_jys_import_adapter_preview_filtering_and_commit(db_ctx):
    _SessionFactory, client = db_ctx

    sample_jys_payload = {
        "chains": [
            {
                "name": "华为昇腾超节点",
                "tree": [
                    {
                        "name": "高速光通信与交换",
                        "stocks": [
                            {
                                "code": "sz002463",
                                "name": "沪电股份",
                                "logic": "高速数通 PCB 主力厂商",
                                "fake_count": 0,
                                "exaggerated_count": 0,
                            },
                            {
                                "code": "sz300001",
                                "name": "社区标假股测试",
                                "logic": "假线索",
                                "fake_count": 3,
                                "exaggerated_count": 0,
                            },
                            {
                                "code": "sh603019",
                                "name": "中科曙光",
                                "logic": "存在市场夸大争议线索",
                                "fake_count": 0,
                                "exaggerated_count": 2,
                            },
                            {
                                "code": "02513",
                                "name": "智谱",
                                "logic": "港股/非A股生态大模型伙伴",
                                "fake_count": 0,
                                "exaggerated_count": 0,
                            },
                            {
                                "code": "sh688629",
                                "name": "华丰科技",
                                "logic": "已在主题内",
                                "fake_count": 0,
                                "exaggerated_count": 0,
                            },
                        ],
                    }
                ],
            }
        ]
    }

    # Preview mode
    prev_res = client.post(
        "/api/themes/huawei-ascend/import-jys",
        json={"mode": "preview", "raw_payload": sample_jys_payload, "exclude_fake": True, "skip_non_a_share": False},
    )
    assert prev_res.status_code == 200
    prev = prev_res.json()
    assert prev["filtered_fake_count"] == 1
    assert prev["downgraded_unverified_count"] == 1
    assert prev["committed_count"] == 0
    by_name = {c["name"]: c for c in prev["candidates"]}
    assert "社区标假股测试" not in by_name
    assert by_name["沪电股份"]["entity_type"] == "A_SHARE"
    assert by_name["沪电股份"]["stock_code"] == "002463"
    assert by_name["沪电股份"]["credibility"] == "HIGH"
    assert by_name["中科曙光"]["credibility"] == "UNVERIFIED"
    assert by_name["智谱"]["entity_type"] == "UNLISTED"
    assert by_name["华丰科技"]["already_in_theme"] is True

    # Commit mode with skip_non_a_share=True -> adds 沪电股份 & 中科曙光 only
    commit_res = client.post(
        "/api/themes/huawei-ascend/import-jys",
        json={"mode": "commit", "raw_payload": sample_jys_payload, "exclude_fake": True, "skip_non_a_share": True},
    )
    assert commit_res.status_code == 200
    body = commit_res.json()
    assert body["skipped_non_a_share_count"] == 1
    assert body["committed_count"] == 2

    graph_after = client.get("/api/themes/huawei-ascend/graph").json()
    codes = {n["stock_code"] for n in graph_after["nodes"] if n["stock_code"]}
    assert {"002463", "603019"}.issubset(codes)


def test_financial_period_validation_and_sync_reentrancy_lock(db_ctx):
    SessionFactory, client = db_ctx
    graph = client.get("/api/themes/huawei-ascend/graph").json()
    szsm_id = next(n["entity_id"] for n in graph["nodes"] if n["stock_code"] == "000034")

    # Mismatched period_type vs report_period must be rejected (422)
    bad_annual = client.put(
        f"/api/entities/{szsm_id}/financials",
        json={"report_period": "2026Q3", "period_type": "ANNUAL", "revenue": 100.0},
    )
    assert bad_annual.status_code == 422

    bad_format = client.put(
        f"/api/entities/{szsm_id}/financials",
        json={"report_period": "2026-Q3", "period_type": "QUARTER", "revenue": 100.0},
    )
    assert bad_format.status_code == 422

    # Concurrent market sync lock returns 409 Conflict
    assert sync_service._MARKET_SYNC_LOCK.acquire(blocking=False)
    try:
        conflict_res = client.post("/api/sync/market", json={})
        assert conflict_res.status_code == 409
    finally:
        sync_service._MARKET_SYNC_LOCK.release()

    # Verify SQLite WAL mode is enabled on file-backed DB
    with SessionFactory() as db:
        from sqlalchemy import text

        mode = db.execute(text("PRAGMA journal_mode")).scalar()
        assert str(mode).lower() == "wal"
