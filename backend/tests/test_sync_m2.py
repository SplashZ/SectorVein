"""Backend M2 resilience & API tests: fallback chain, NaN/neg-PE cleaning, isolation, and manual_override lock."""

from __future__ import annotations

import os
from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

from app.config import cn_data_network_context
from app.database import create_db_engine, get_db, init_db
from app.main import create_app
from app.models import Entity, FinancialReport, MarketSnapshot
from app.seed_loader import DEFAULT_SEED_PATH, load_seed_file
from app.services import sync_service
from app.services.data_providers import (
    FinancialReportRecord,
    MarketQuoteRecord,
    clean_float,
)


@pytest.fixture()
def db_ctx(tmp_path: Path):
    db_file = tmp_path / "test_m2.db"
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


class _FailingMarketProvider:
    name = "primary_fail_em"

    def fetch_quotes(self, stock_codes: list[str]) -> dict[str, MarketQuoteRecord]:
        raise RuntimeError("Simulated Push2RateLimitError")


class _StubMarketProvider:
    name = "fallback_tencent"

    def fetch_quotes(self, stock_codes: list[str]) -> dict[str, MarketQuoteRecord]:
        out: dict[str, MarketQuoteRecord] = {}
        for code in stock_codes:
            if code == "000034":
                out[code] = MarketQuoteRecord(
                    stock_code=code,
                    trade_date="2026-12-04",
                    close_price=28.01,
                    pct_chg=-1.13,
                    total_mv=284.79,
                    pe_ttm=45.0,
                    pb=2.43,
                    data_source=self.name,
                )
            elif code == "688629":
                # Deliberately inject negative PE & NaN PB to verify sanitization
                out[code] = MarketQuoteRecord(
                    stock_code=code,
                    trade_date="2026-12-04",
                    close_price=149.19,
                    pct_chg=4.52,
                    total_mv=698.59,
                    pe_ttm=-35.2,
                    pb=float("nan"),
                    data_source=self.name,
                )
        return out


class _PartialFailFinancialProvider:
    name = "primary_em_partial"

    def fetch_financials(self, stock_code: str) -> list[FinancialReportRecord]:
        if stock_code == "000034":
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
                    net_margin=0.60,
                    rd_ratio=float("inf"),  # must clean to None
                    roe=6.85,
                    data_source=self.name,
                ),
                FinancialReportRecord(
                    stock_code=stock_code,
                    report_period="2025Q4",
                    period_type="QUARTER",
                    revenue=413.86,
                    revenue_yoy=12.16,
                    net_profit=-1.47,  # negative net profit MUST be preserved
                    net_profit_yoy=-30.52,
                    gross_margin=3.40,
                    net_margin=-0.35,
                    rd_ratio=0.25,
                    roe=float("nan"),  # must clean to None
                    data_source=self.name,
                ),
                FinancialReportRecord(
                    stock_code=stock_code,
                    report_period="2025FY",
                    period_type="ANNUAL",
                    revenue=1437.51,
                    revenue_yoy=12.16,
                    net_profit=5.23,
                    net_profit_yoy=-30.52,
                    gross_margin=3.40,
                    net_margin=0.39,
                    rd_ratio=0.27,
                    roe=5.05,
                    data_source=self.name,
                ),
            ]
        raise ConnectionError(f"Primary timeout for {stock_code}")


class _BackupFinancialProvider:
    name = "backup_sina"

    def fetch_financials(self, stock_code: str) -> list[FinancialReportRecord]:
        if stock_code == "688629":
            return [
                FinancialReportRecord(
                    stock_code=stock_code,
                    report_period="2026Q3",
                    period_type="QUARTER",
                    revenue=5.12,
                    revenue_yoy=88.5,
                    net_profit=0.68,
                    net_profit_yoy=142.0,
                    gross_margin=34.2,
                    net_margin=13.3,
                    rd_ratio=None,
                    roe=4.9,
                    data_source=self.name,
                )
            ]
        # Simulate unrecoverable error for 002916 so single-stock failure isolation is tested
        raise TimeoutError(f"Backup also failed for {stock_code}")


def test_clean_float_sanitization():
    assert clean_float(None) is None
    assert clean_float("") is None
    assert clean_float("--") is None
    assert clean_float(float("nan")) is None
    assert clean_float(float("inf")) is None
    assert clean_float(float("-inf")) is None
    assert clean_float(-12.5, allow_negative=False) is None
    assert clean_float(0.0, allow_negative=False, allow_zero=False) is None
    assert clean_float(-1.47, allow_negative=True, round_digits=2) == -1.47
    assert clean_float("12.345%", round_digits=2) == 12.35


def test_proxy_bypass_context_restores_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("HTTP_PROXY", "http://127.0.0.1:10808")
    monkeypatch.setenv("HTTPS_PROXY", "http://127.0.0.1:10808")
    monkeypatch.delenv("NO_PROXY", raising=False)

    with cn_data_network_context(force_bypass=True):
        assert "HTTP_PROXY" not in os.environ
        assert "HTTPS_PROXY" not in os.environ
        assert os.environ.get("NO_PROXY") == "*"

    assert os.environ.get("HTTP_PROXY") == "http://127.0.0.1:10808"
    assert os.environ.get("HTTPS_PROXY") == "http://127.0.0.1:10808"
    assert "NO_PROXY" not in os.environ


def test_market_sync_fallback_sanitization_and_preserve_on_total_failure(db_ctx):
    SessionFactory, client = db_ctx

    with SessionFactory() as db:
        result = sync_service.sync_market_snapshots(
            db,
            stock_codes=["000034", "688629"],
            providers=[_FailingMarketProvider(), _StubMarketProvider()],
        )
        assert result.status == "SUCCESS"
        assert result.success_count == 2
        assert result.provider_used == "fallback_tencent"
        assert "自动降级" in result.message

    # Verify via API that NaN / negative PE were sanitized to None and JSON serializes cleanly
    graph = client.get("/api/themes/huawei-ascend/graph").json()
    by_code = {n["stock_code"]: n for n in graph["nodes"] if n["stock_code"]}
    assert by_code["000034"]["market"]["total_mv"] == 284.79
    assert by_code["000034"]["market"]["pe_ttm"] == 45.0
    assert by_code["688629"]["market"]["total_mv"] == 698.59
    assert by_code["688629"]["market"]["pe_ttm"] is None  # negative PE sanitized
    assert by_code["688629"]["market"]["pb"] is None  # NaN PB sanitized

    # Now simulate total provider outage: previous SQLite snapshots MUST remain intact
    with SessionFactory() as db:
        fail_res = sync_service.sync_market_snapshots(
            db,
            stock_codes=["000034", "688629"],
            providers=[_FailingMarketProvider()],
        )
        assert fail_res.status == "FAILED"
        assert fail_res.success_count == 0
        assert set(fail_res.failed_items) == {"000034", "688629"}
        snap_count = len(db.scalars(select(MarketSnapshot)).all())
        assert snap_count == 2  # untouched!


def test_financial_sync_isolation_fallback_and_manual_override_lock(db_ctx):
    SessionFactory, client = db_ctx

    # Pre-seed a manually locked 2025FY financial record for 000034
    with SessionFactory() as db:
        ent_000034 = db.scalar(select(Entity).where(Entity.stock_code == "000034"))
        assert ent_000034 is not None
        db.add(
            FinancialReport(
                entity_id=ent_000034.id,
                report_period="2025FY",
                period_type="ANNUAL",
                revenue=999.99,
                revenue_yoy=50.0,
                net_profit=88.88,
                net_profit_yoy=60.0,
                gross_margin=10.0,
                net_margin=8.8,
                rd_ratio=3.5,
                roe=15.0,
                manual_override=True,
                data_source="manual",
            )
        )
        db.commit()

        result = sync_service.sync_financial_reports(
            db,
            stock_codes=["000034", "688629", "002916"],
            providers=[_PartialFailFinancialProvider(), _BackupFinancialProvider()],
            delay_seconds=0.0,
            max_retries=0,
        )
        assert result.status == "PARTIAL"
        assert result.success_count == 2
        assert result.total_count == 3
        assert result.failed_items == ["002916"]
        assert "primary_em_partial" in result.provider_used
        assert "backup_sina" in result.provider_used
        assert "人工锁定" in result.message

    # Verify via HTTP detail API
    graph = client.get("/api/themes/huawei-ascend/graph").json()
    by_code = {n["stock_code"]: n["entity_id"] for n in graph["nodes"] if n["stock_code"]}

    detail_000034 = client.get(f"/api/themes/huawei-ascend/entities/{by_code['000034']}").json()
    # Locked 2025FY record MUST preserve manual values (999.99 / manual_override=True)
    annuals = detail_000034["financials_annual"]
    assert len(annuals) == 1
    assert annuals[0]["report_period"] == "2025FY"
    assert annuals[0]["revenue"] == 999.99
    assert annuals[0]["manual_override"] is True
    assert annuals[0]["data_source"] == "manual"

    # Quarterly records sorted oldest->newest: 2025Q4 (negative profit, NaN roe->None), 2026Q3 (Inf rd_ratio->None)
    quarters = detail_000034["financials_quarterly"]
    assert [q["report_period"] for q in quarters] == ["2025Q4", "2026Q3"]
    assert quarters[0]["net_profit"] == -1.47
    assert quarters[0]["roe"] is None
    assert quarters[1]["rd_ratio"] is None

    # 688629 came from backup_sina
    detail_688629 = client.get(f"/api/themes/huawei-ascend/entities/{by_code['688629']}").json()
    assert len(detail_688629["financials_quarterly"]) == 1
    assert detail_688629["financials_quarterly"][0]["data_source"] == "backup_sina"


def test_sync_http_endpoints(db_ctx, monkeypatch: pytest.MonkeyPatch):
    _SessionFactory, client = db_ctx
    monkeypatch.setattr(
        sync_service,
        "default_market_providers",
        lambda: [_FailingMarketProvider(), _StubMarketProvider()],
    )
    monkeypatch.setattr(
        sync_service,
        "default_financial_providers",
        lambda: [_PartialFailFinancialProvider(), _BackupFinancialProvider()],
    )
    monkeypatch.setattr(sync_service, "financial_sync_delay_seconds", lambda: 0.0)

    m_res = client.post("/api/sync/market", json={"stock_codes": ["000034", "688629"]})
    assert m_res.status_code == 200
    assert m_res.json()["status"] == "SUCCESS"
    assert m_res.json()["success_count"] == 2

    f_res = client.post("/api/sync/financials", json={"stock_codes": ["000034", "688629"]})
    assert f_res.status_code == 200
    assert f_res.json()["status"] == "SUCCESS"
    assert f_res.json()["success_count"] == 2

    status_res = client.get("/api/sync/status")
    assert status_res.status_code == 200
    body = status_res.json()
    assert body["market"]["status"] == "SUCCESS"
    assert body["financials"]["status"] == "SUCCESS"
