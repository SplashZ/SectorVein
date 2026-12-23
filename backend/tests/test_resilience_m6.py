"""M6 tests: thread-safe proxy ctx, HostThrottle, 3-state CircuitBreaker, Eastmoney rejection,
NFKC/BSE normalization, broad-board filter, legacy SQLite migration, async SSE tasks & diagnostics."""

from __future__ import annotations

import os
from pathlib import Path
import sqlite3
import sys
import threading
import time

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.config import cn_data_network_context
from app.database import create_db_engine, get_db, init_db
from app.main import create_app
from app.models import AsyncTaskRecord, MarketSnapshot, SectorCatalog
from app.seed_loader import DEFAULT_SEED_PATH, load_seed_file
from app.services import data_providers, task_manager
from app.services.catalog_service import (
    is_broad_hotspot_board,
    list_catalog_sectors,
    refresh_sector_catalog,
)
from app.services.data_providers import (
    MarketQuoteRecord,
    _parse_tencent_quote_line,
    normalize_stock_name,
    resolve_stock_industry,
    stock_code_to_em_secid,
    stock_code_to_market_prefix,
)
from app.services.http_client import (
    CircuitBreaker,
    HostThrottle,
    datacenter_rejection,
    reset_http_runtime_state,
    sanitize_diagnostic_text,
)


def test_threadsafe_proxy_bypass_preserves_env_under_concurrency(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:7890")
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:7890")
    monkeypatch.delenv("NO_PROXY", raising=False)

    barrier = threading.Barrier(4)
    errors: list[Exception] = []

    def _worker(sleep_s: float) -> None:
        try:
            with cn_data_network_context(force_bypass=True):
                barrier.wait(timeout=3.0)
                assert "HTTP_PROXY" not in os.environ
                assert os.environ.get("NO_PROXY") == "*"
                time.sleep(sleep_s)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=_worker, args=(0.02 * i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5.0)

    assert not errors
    assert os.environ.get("HTTP_PROXY") == "http://127.0.0.1:7890"
    assert os.environ.get("HTTPS_PROXY") == "http://127.0.0.1:7890"
    assert "NO_PROXY" not in os.environ


def test_host_throttle_spacing_and_deadline_guard():
    throttle = HostThrottle(jitter_max_s=0.0)
    t0 = time.monotonic()
    s1 = throttle.wait("bucket_a", 0.08)
    s2 = throttle.wait("bucket_a", 0.08)
    elapsed = time.monotonic() - t0
    assert s1 == 0.0
    assert s2 >= 0.05
    assert elapsed >= 0.05

    # Distinct bucket does not block on bucket_a
    assert throttle.wait("bucket_b", 0.06) == 0.0

    # Exceeding caller deadline raises TimeoutError immediately without sleeping
    with pytest.raises(TimeoutError):
        throttle.wait("bucket_a", 5.0, deadline=time.monotonic() + 0.05)


def test_circuit_breaker_three_state_lifecycle():
    cb = CircuitBreaker("eastmoney_test", failure_threshold=2, cooldown_seconds=10.0)
    assert cb.allow_request(now=100.0) is True
    cb.record_failure("timeout 1", now=100.0)
    assert cb.snapshot(now=100.0)["state"] == CircuitBreaker.CLOSED

    cb.record_failure("timeout 2", now=101.0)
    assert cb.snapshot(now=101.0)["state"] == CircuitBreaker.OPEN
    assert cb.allow_request(now=105.0) is False
    assert cb.retry_after_seconds(now=105.0) == pytest.approx(6.0)

    # Cooldown elapsed -> enters HALF_OPEN and permits only ONE probe at a time
    assert cb.allow_request(now=112.0) is True
    assert cb.snapshot(now=112.0)["state"] == CircuitBreaker.HALF_OPEN
    assert cb.allow_request(now=112.1) is False

    # Failed probe re-opens immediately
    cb.record_failure("probe failed", now=112.5)
    assert cb.snapshot(now=113.0)["state"] == CircuitBreaker.OPEN
    assert cb.allow_request(now=120.0) is False

    # Next cooldown elapsed -> probe succeeds -> returns to CLOSED
    assert cb.allow_request(now=123.0) is True
    cb.record_success()
    snap = cb.snapshot(now=123.5)
    assert snap["state"] == CircuitBreaker.CLOSED
    assert snap["consecutive_failures"] == 0


def test_datacenter_rejection_and_diagnostic_redaction():
    assert datacenter_rejection({"success": True, "result": {"data": []}}) is None
    assert datacenter_rejection({"success": False, "code": 9201, "message": "返回数据为空"}) is None
    rej = datacenter_rejection({"success": False, "code": 9501, "message": "字段不存在"})
    assert rej is not None and "9501" in rej
    assert datacenter_rejection({"success": False, "code": 9501, "message": "返回数据为空"}) is not None

    dirty = (
        "Failed calling https://api.example.com?token=secret123 "
        "Authorization: Bearer abc.def.ghi "
        "path=C:\\Users\\alice\\secret.db api_key=sk-12345"
    )
    clean = sanitize_diagnostic_text(dirty)
    assert "secret123" not in clean
    assert "abc.def.ghi" not in clean
    assert "sk-12345" not in clean
    assert "alice" not in clean
    assert "<redacted" in clean


def test_nfkc_normalization_bse_prefix_tencent_fields_and_industry(monkeypatch: pytest.MonkeyPatch):
    assert normalize_stock_name("京东方Ａ") == "京东方A"
    assert normalize_stock_name("五 粮 液") == "五粮液"
    assert stock_code_to_market_prefix("920748") == "bj"
    assert stock_code_to_market_prefix("830799") == "bj"
    assert stock_code_to_market_prefix("600519") == "sh"
    assert stock_code_to_market_prefix("000034") == "sz"
    assert stock_code_to_em_secid("600519") == "1.600519"
    assert stock_code_to_em_secid("920748") == "0.920748"

    # Synthetic Tencent qt payload with 48 tilde-separated fields
    fields = [""] * 48
    fields[1] = "神州 数码"
    fields[2] = "000034"
    fields[3] = "32.50"
    fields[4] = "31.00"
    fields[30] = "20261223150000"
    fields[32] = "4.84"
    fields[37] = "125000"  # 125000 万元 = 12.50 亿元
    fields[38] = "5.62"  # turnover_rate %
    fields[39] = "-18.5"  # negative PE must sanitize to None
    fields[44] = "210.45"  # circ_mv 亿元
    fields[45] = "285.10"  # total_mv 亿元
    fields[46] = "2.41"  # pb
    raw_line = f'v_sz000034="{"~".join(fields)}";'

    name, rec = _parse_tencent_quote_line(raw_line)
    assert name == "神州数码"
    assert rec is not None
    assert rec.close_price == 32.5
    assert rec.amount == 12.5
    assert rec.turnover_rate == 5.62
    assert rec.pe_ttm is None
    assert rec.circ_mv == 210.45
    assert rec.total_mv == 285.1
    assert rec.provider_timestamp == "2026-12-23 15:00:00"

    # Industry resolver success & graceful error fallback
    monkeypatch.setattr(
        data_providers,
        "throttled_get_json",
        lambda *args, **kwargs: {
            "data": {"diff": [{"f12": "000034", "f13": 0, "f14": "神州数码"}, {"f12": "BK0737", "f13": 90, "f14": "软件开发"}]}
        },
    )
    assert resolve_stock_industry("000034") == "软件开发"

    def _boom(*args, **kwargs):
        raise ConnectionError("network down")

    monkeypatch.setattr(data_providers, "throttled_get_json", _boom)
    assert resolve_stock_industry("000034") is None


def test_broad_board_filter_and_stale_pruning():
    assert is_broad_hotspot_board("融资融券") is True
    assert is_broad_hotspot_board("昨日涨停") is True
    assert is_broad_hotspot_board("广东板块") is True
    assert is_broad_hotspot_board("白酒Ⅱ") is True
    assert is_broad_hotspot_board("百元股") is True
    assert is_broad_hotspot_board("标准普尔") is True
    assert is_broad_hotspot_board("深成500") is True
    assert is_broad_hotspot_board("网络安全") is False
    assert is_broad_hotspot_board("液冷产业链") is False
    assert is_broad_hotspot_board("华为昇腾") is False

    eng = create_engine("sqlite:///:memory:", future=True)
    init_db(eng)
    Session = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)
    with Session() as db:
        load_seed_file(db, DEFAULT_SEED_PATH, skip_if_exists=True)
        # Seed a noisy pre-M6 catalog item manually to verify pruning
        db.add(
            SectorCatalog(
                name="融资融券",
                normalized_name="融资融券",
                category="CONCEPT",
                is_hot=False,
                status="AVAILABLE",
            )
        )
        db.commit()

        refresh_sector_catalog(
            db,
            board_fetcher=lambda: [
                ("融资融券", "CONCEPT"),
                ("昨日连板", "CONCEPT"),
                ("广东板块", "CONCEPT"),
                ("固态电池", "CONCEPT"),
                ("半导体", "INDUSTRY"),
            ],
            hot_fetcher=lambda fwd: (
                [{"code": "0055", "name": "算力租赁", "stock_count": 40}] if not fwd else []
            ),
        )
        cat = list_catalog_sectors(db)
        names = {item.name for item in cat.items}
        assert "融资融券" not in names
        assert "昨日连板" not in names
        assert "广东板块" not in names
        assert "固态电池" in names
        assert "半导体" in names
        assert "算力租赁" in names


def test_legacy_m5_sqlite_lossless_migration(tmp_path: Path):
    """Simulate upgrading an existing M5 SQLite DB without the 7 new market_snapshots columns."""
    db_file = tmp_path / "legacy_m5.db"
    with sqlite3.connect(str(db_file)) as conn:
        conn.executescript(
            """
            CREATE TABLE themes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                slug VARCHAR(80) UNIQUE NOT NULL,
                name VARCHAR(120) NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                core_entity_id INTEGER,
                catalyst_summary TEXT NOT NULL DEFAULT '',
                created_at DATETIME,
                updated_at DATETIME
            );
            CREATE TABLE entities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entity_type VARCHAR(20) NOT NULL,
                stock_code VARCHAR(16) UNIQUE,
                name VARCHAR(120) NOT NULL,
                industry VARCHAR(120),
                created_at DATETIME,
                updated_at DATETIME
            );
            CREATE TABLE market_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                entity_id INTEGER NOT NULL,
                trade_date VARCHAR(20) NOT NULL,
                close_price FLOAT,
                pct_chg FLOAT,
                total_mv FLOAT,
                pe_ttm FLOAT,
                pb FLOAT,
                data_source VARCHAR(40) NOT NULL DEFAULT 'tencent_qt',
                updated_at DATETIME,
                UNIQUE(entity_id, trade_date)
            );
            INSERT INTO entities (id, entity_type, stock_code, name) VALUES (1, 'A_SHARE', '000034', '神州数码');
            INSERT INTO market_snapshots (entity_id, trade_date, close_price, pct_chg, total_mv, pe_ttm, pb, data_source)
            VALUES (1, '2026-12-06', 31.2, 2.15, 290.5, 42.1, 2.5, 'tencent_qt');
            """
        )

    eng = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    init_db(eng)

    Session = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)
    with Session() as db:
        snap = db.scalar(select(MarketSnapshot).where(MarketSnapshot.entity_id == 1))
        assert snap is not None
        assert snap.close_price == 31.2
        assert snap.total_mv == 290.5
        assert snap.is_stale is False
        assert snap.turnover_rate is None
        assert snap.fallback_from is None
        # Verify async_tasks table was created cleanly
        assert db.scalars(select(AsyncTaskRecord)).all() == []


def test_async_sync_tasks_409_sse_recovery_and_diagnostics(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    reset_http_runtime_state()
    db_file = tmp_path / "test_m6_tasks.db"
    eng = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    SessionFactory = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)
    init_db(eng)

    with SessionFactory() as db:
        load_seed_file(db, DEFAULT_SEED_PATH, skip_if_exists=True)

    # Use a controlled slow market provider so we can test 409 dedup + SSE streaming deterministically
    release_gate = threading.Event()
    started_gate = threading.Event()

    class _SlowMarketProvider:
        name = "stub_tencent"

        def fetch_quotes(self, stock_codes: list[str]) -> dict[str, MarketQuoteRecord]:
            started_gate.set()
            release_gate.wait(timeout=3.0)
            return {
                code: MarketQuoteRecord(
                    stock_code=code,
                    trade_date="2026-12-23",
                    close_price=25.0,
                    pct_chg=1.5,
                    total_mv=180.0,
                    pe_ttm=30.0,
                    pb=2.1,
                    turnover_rate=3.2,
                    amount=5.4,
                    circ_mv=160.0,
                    provider_timestamp="2026-12-23 15:00:00",
                    data_source=self.name,
                )
                for code in stock_codes
            }

    from app.services import sync_service

    monkeypatch.setattr(sync_service, "default_market_providers", lambda: [_SlowMarketProvider()])

    app = create_app()

    def _override_get_db():
        db = SessionFactory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    client = TestClient(app)

    # 1. Enqueue async market sync -> 202 Accepted
    res = client.post(
        "/api/tasks/sync",
        json={"task_type": "MARKET", "theme_slug": "huawei-ascend", "stock_codes": ["000034", "688629"]},
    )
    assert res.status_code == 202
    task_id = res.json()["task_id"]
    assert started_gate.wait(timeout=3.0)

    # 2. Duplicate concurrent submit -> 409 with active_task_id
    dup = client.post(
        "/api/tasks/sync",
        json={"task_type": "MARKET", "theme_slug": "huawei-ascend", "stock_codes": ["000034"]},
    )
    assert dup.status_code == 409
    assert dup.json()["active_task_id"] == task_id

    # 3. Diagnostics endpoint lists active task & healthy checks
    diag = client.get("/api/system/diagnostics")
    assert diag.status_code == 200
    diag_body = diag.json()
    assert diag_body["overall_status"] in {"OK", "WARN"}
    assert any(t["task_id"] == task_id for t in diag_body["active_tasks"])

    # 4. Release provider and consume SSE stream to terminal completed event
    release_gate.set()
    with client.stream("GET", f"/api/tasks/{task_id}/stream") as stream_resp:
        assert stream_resp.status_code == 200
        assert "text/event-stream" in stream_resp.headers["content-type"]
        body_text = "".join(stream_resp.iter_text())

    assert "event: snapshot" in body_text
    assert "event: completed" in body_text

    # 5. Snapshot polling confirms completed state & persisted extra quote fields
    final_snap = client.get(f"/api/tasks/{task_id}").json()
    assert final_snap["status"] == "SUCCESS"
    assert final_snap["success_count"] == 2

    graph = client.get("/api/themes/huawei-ascend/graph").json()
    by_code = {n["stock_code"]: n for n in graph["nodes"] if n["stock_code"]}
    assert by_code["000034"]["market"]["turnover_rate"] == 3.2
    assert by_code["000034"]["market"]["amount"] == 5.4
    assert by_code["000034"]["market"]["circ_mv"] == 160.0

    # 6. Startup interrupted task recovery
    with SessionFactory() as db:
        db.add(
            AsyncTaskRecord(
                task_id="market_stale_crash",
                task_type="MARKET",
                theme_slug="huawei-ascend",
                status="RUNNING",
                message="running before crash",
            )
        )
        db.commit()
        recovered = task_manager.recover_interrupted_tasks(db)
        assert recovered == 1
        rec = db.get(AsyncTaskRecord, "market_stale_crash")
        assert rec is not None and rec.status == "FAILED"
