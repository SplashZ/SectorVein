"""Backend M1 integration tests: seed loading, read API contracts, and 404 boundaries."""

from __future__ import annotations

from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

from app.database import create_db_engine, get_db, init_db
from app.main import create_app
from app.seed_loader import DEFAULT_SEED_PATH, load_seed_file


@pytest.fixture()
def client(tmp_path: Path):
    db_file = tmp_path / "test_m1.db"
    test_engine = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    TestSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)
    init_db(test_engine)

    with TestSessionLocal() as db:
        load_seed_file(db, DEFAULT_SEED_PATH, skip_if_exists=True)
        # Idempotency check: second load must not duplicate
        load_seed_file(db, DEFAULT_SEED_PATH, skip_if_exists=True)

    app = create_app()

    def _override_get_db():
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    return TestClient(app)


def test_health_and_themes_list(client: TestClient):
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["themes_count"] == 1
    assert body["entities_count"] == 13

    themes_res = client.get("/api/themes")
    assert themes_res.status_code == 200
    themes = themes_res.json()
    assert len(themes) == 1
    assert themes[0]["slug"] == "huawei-ascend"
    assert themes[0]["a_share_count"] == 11
    assert themes[0]["entity_count"] == 13


def test_graph_contract_and_core_anchor(client: TestClient):
    res = client.get("/api/themes/huawei-ascend/graph")
    assert res.status_code == 200
    data = res.json()

    assert [layer["code"] for layer in data["layers"]] == ["upstream", "midstream", "downstream"]
    assert len(data["nodes"]) == 13
    assert len(data["edges"]) == 15

    core_id = data["theme"]["core_entity_id"]
    core_nodes = [n for n in data["nodes"] if n["entity_id"] == core_id]
    assert len(core_nodes) == 1
    assert core_nodes[0]["entity_type"] == "CORE_ANCHOR"
    assert core_nodes[0]["name"] == "华为昇腾"

    # Verify Sichuan Changhong -> Huakun relay -> Core exists in edges
    node_by_name = {n["name"]: n for n in data["nodes"]}
    changhong_id = node_by_name["四川长虹"]["entity_id"]
    huakun_id = node_by_name["华鲲振宇"]["entity_id"]
    assert any(
        e["source_entity_id"] == changhong_id
        and e["target_entity_id"] == huakun_id
        and e["relation_type"] == "EQUITY"
        for e in data["edges"]
    )
    assert any(
        e["source_entity_id"] == core_id
        and e["target_entity_id"] == huakun_id
        and e["relation_type"] == "DIRECT_SUPPLY"
        for e in data["edges"]
    )


def test_entity_detail_and_not_found(client: TestClient):
    graph = client.get("/api/themes/huawei-ascend/graph").json()
    huafeng = next(n for n in graph["nodes"] if n["stock_code"] == "688629")

    detail_res = client.get(f"/api/themes/huawei-ascend/entities/{huafeng['entity_id']}")
    assert detail_res.status_code == 200
    detail = detail_res.json()
    assert detail["name"] == "华丰科技"
    assert detail["credibility"] == "CONFIRMED"
    assert detail["status_tier"] == "CORE_LEADER"
    assert detail["segment_rank"] == 1
    assert detail["segment_total"] >= 1
    assert detail["layer_total"] >= 1
    assert len(detail["products"]) >= 1
    assert len(detail["evidences"]) >= 1
    assert len(detail["neighbors"]) >= 1
    assert detail["market"] is None  # M1 keeps market null until M2 AkShare live sync

    assert client.get("/api/themes/non-existent/graph").status_code == 404
    assert client.get("/api/themes/huawei-ascend/entities/999999").status_code == 404


def test_sync_status_empty_default(client: TestClient):
    res = client.get("/api/sync/status")
    assert res.status_code == 200
    assert res.json() == {"market": None, "financials": None}
