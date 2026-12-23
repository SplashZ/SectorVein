"""M10 tests: Anti-hallucination report_audit (1% tolerance, accounting negatives, placeholders, shares),
optional zero-key ai_extractor (draft-only, lock protection, tolerant JSON), and strict read-only MCP server."""

from __future__ import annotations

from decimal import Decimal
import json
from pathlib import Path
import subprocess
import sys

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app import mcp_server
from app.database import create_db_engine, get_db, init_db
from app.main import create_app
from app.models import Entity, FinancialReport, MarketSnapshot, SectorCatalog, Theme, ThemeEntity
from app.schemas import AiApplyDraftIn, AiExtractedDraftOut, SuppliedProductIn
from app.seed_loader import DEFAULT_SEED_PATH, load_seed_file
from app.services import ai_extractor, report_audit
from app.services.http_client import reset_http_runtime_state


@pytest.fixture()
def m10_ctx(tmp_path: Path):
    reset_http_runtime_state()
    db_file = tmp_path / "test_m10.db"
    eng = create_db_engine(f"sqlite:///{db_file.as_posix()}")
    SessionFactory = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)
    init_db(eng)
    with SessionFactory() as db:
        load_seed_file(db, DEFAULT_SEED_PATH, skip_if_exists=True)
        ent = db.scalar(select(Entity).where(Entity.stock_code == "002837"))
        assert ent is not None
        db.add(
            MarketSnapshot(
                entity_id=ent.id,
                trade_date="2026-12-23",
                close_price=42.50,
                pct_chg=2.35,
                total_mv=398.00,
                pe_ttm=80.90,
                pb=10.40,
                data_source="test",
            )
        )
        db.add(
            FinancialReport(
                entity_id=ent.id,
                report_period="2026Q3",
                period_type="QUARTER",
                revenue=15.00,
                revenue_yoy=33.0,
                net_profit=-2.50,
                net_profit_yoy=-15.0,
                gross_margin=27.8,
                roe=5.0,
                data_source="test",
            )
        )
        db.add(
            SectorCatalog(
                name="液冷服务器",
                normalized_name="液冷服务器",
                category="CONCEPT",
                is_hot=True,
                hot_rank=1,
                stock_count=32,
                status="AVAILABLE",
            )
        )
        db.commit()

    app = create_app()

    def _override_get_db():
        db = SessionFactory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    return SessionFactory, TestClient(app)


def test_report_audit_decimal_tolerance_accounting_negatives_placeholders_and_shares(m10_ctx):
    SessionFactory, _client = m10_ctx
    with SessionFactory() as db:
        ent = db.scalar(select(Entity).where(Entity.stock_code == "002837"))
        assert ent is not None

        # 1. Exact/within 1% tolerance + accounting parentheses negative `(2.5亿)` -> PASS
        claims = report_audit.extract_chinese_financial_claims(
            "公司总市值 399亿，PE(TTM) 81.2倍，2026Q3 实现营业收入 15.05亿元，归母净利润 (2.5亿)，毛利率 27.9%。"
        )
        by_metric = {c.metric: c.value for c in claims}
        assert by_metric["net_profit"] == Decimal("-2.5")
        assert by_metric["total_mv"] == Decimal("399")

        ok_res = report_audit.audit_research_payload(
            db,
            ent,
            raw_text="公司总市值 399亿，PE(TTM) 81.2倍，营业收入 15.05亿元，归母净利润 (2.5亿)，毛利率 27.9%。",
        )
        assert ok_res.status == "PASS"
        assert ok_res.fail_count == 0
        assert ok_res.passed_count >= 4

        # 2. >1% discrepancy -> one-vote veto FAIL
        bad_num = report_audit.audit_research_payload(
            db,
            ent,
            raw_text="公司总市值高达 520亿元，PE(TTM) 仅 20倍。",
        )
        assert bad_num.status == "FAIL"
        assert bad_num.fail_count == 2
        assert all(f.diff_pct is not None and f.diff_pct > 1.0 for f in bad_num.findings if f.level == "FAIL")

        # 3. Placeholder blacklist -> FAIL
        bad_stub = report_audit.audit_research_payload(
            db,
            ent,
            draft=AiExtractedDraftOut(tech_barrier_md="TODO 待补充壁垒"),
        )
        assert bad_stub.status == "FAIL"
        assert any(f.category == "PLACEHOLDER" for f in bad_stub.findings)

        # 4. Unverified exact percentage market share without official evidence -> WARN
        share_warn = report_audit.audit_research_payload(
            db,
            ent,
            draft=AiExtractedDraftOut(
                products=[
                    SuppliedProductIn(
                        product_name="冷板式液冷模组",
                        target_customer="华为昇腾",
                        market_share="65%",
                        description="核心主供",
                    )
                ]
            ),
        )
        assert share_warn.status == "WARN"
        assert any(f.category == "MARKET_SHARE" for f in share_warn.findings)


def test_ai_extractor_zero_key_degradation_draft_only_and_manual_lock_protection(
    m10_ctx, monkeypatch: pytest.MonkeyPatch
):
    SessionFactory, client = m10_ctx
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    cap = client.get("/api/ai/capabilities")
    assert cap.status_code == 200
    assert cap.json()["llm_configured"] is False
    assert cap.json()["audit_tolerance_pct"] == 1.0

    with SessionFactory() as db:
        theme = db.scalar(select(Theme).where(Theme.slug == "huawei-ascend"))
        ent = db.scalar(select(Entity).where(Entity.stock_code == "002837"))
        assert theme is not None and ent is not None
        te = db.scalar(select(ThemeEntity).where(ThemeEntity.theme_id == theme.id, ThemeEntity.entity_id == ent.id))
        assert te is not None
        orig_barrier = te.tech_barrier_md
        # Lock tech_barrier_md manually
        te.manual_fields_json = json.dumps(["tech_barrier_md"])
        db.commit()

    # 1. Zero-key HTTP call degrades gracefully & still runs free numeric audit
    unconf = client.post(
        f"/api/themes/huawei-ascend/entities/{ent.id}/ai-extract",
        json={"text": "公司总市值 398亿元，毛利率 27.8%。"},
    )
    assert unconf.status_code == 200
    ubody = unconf.json()
    assert ubody["configured"] is False
    assert ubody["draft"] is None
    assert ubody["audit"]["status"] == "PASS"

    # 2. Free standalone audit-text endpoint works cleanly
    audit_http = client.post(
        f"/api/themes/huawei-ascend/entities/{ent.id}/audit-text",
        json={"text": "总市值 999亿"},
    )
    assert audit_http.status_code == 200
    assert audit_http.json()["status"] == "FAIL"

    # 3. Mocked LLM returning fenced JSON with trailing comma -> parsed cleanly, NEVER auto-writes DB
    with SessionFactory() as db:
        theme = db.scalar(select(Theme).where(Theme.slug == "huawei-ascend"))
        ent = db.scalar(select(Entity).where(Entity.stock_code == "002837"))
        te = db.scalar(select(ThemeEntity).where(ThemeEntity.theme_id == theme.id, ThemeEntity.entity_id == ent.id))
        assert theme and ent and te

        fenced_json = (
            '```json\n'
            '{"tech_barrier_md": "AI提取的新壁垒", "revenue_exposure": "液冷业务高弹性", '
            '"moat_tags": ["全链条液冷",], "products": [], "evidences": []}\n'
            '```'
        )
        extracted = ai_extractor.extract_ai_research_draft(
            db,
            theme,
            te,
            ent,
            "总市值 398亿，公司为全链条液冷龙头。",
            llm_caller=lambda _s, _u: fenced_json,
        )
        assert extracted.configured is True
        assert extracted.draft is not None
        assert "tech_barrier_md" in extracted.blocked_by_lock_fields

        # Confirm DB was NOT modified by extract
        db.refresh(te)
        assert te.tech_barrier_md == orig_barrier

        # 4. Apply draft without force_override_locked -> skips locked tech_barrier_md, writes unlocked revenue_exposure
        applied = ai_extractor.apply_ai_research_draft(
            db,
            te,
            ent,
            AiApplyDraftIn(draft=extracted.draft, force_override_locked=False),
        )
        assert "tech_barrier_md" in applied.skipped_locked_fields
        assert "revenue_exposure" in applied.applied_fields
        db.refresh(te)
        assert te.tech_barrier_md == orig_barrier
        assert te.revenue_exposure == "液冷业务高弹性"

    # 5. Forged PDF rejected by magic-bytes check
    forged_pdf = client.post(
        f"/api/themes/huawei-ascend/entities/{ent.id}/ai-extract-pdf",
        files={"file": ("fake.pdf", b"NOT A PDF FILE", "application/pdf")},
    )
    assert forged_pdf.status_code == 400
    assert "魔数" in forged_pdf.json()["detail"]


def test_mcp_server_readonly_whitelist_protocol_redaction_and_stdout_purity(m10_ctx):
    SessionFactory, _client = m10_ctx

    # 1. Exact 6 read-only tools whitelist — strictly zero write/delete/sync tools
    expected_tools = {
        "list_themes",
        "get_theme_graph",
        "trace_entity_paths",
        "get_entity_detail",
        "compare_segment_peers",
        "search_sector_catalog",
    }
    assert mcp_server.READONLY_TOOL_NAMES == expected_tools
    forbidden_verbs = ("create", "update", "delete", "remove", "write", "sync", "import", "commit", "drop")
    for name in mcp_server.READONLY_TOOL_NAMES:
        assert not any(v in name.lower() for v in forbidden_verbs)

    # 2. Reject any attempted write tool with isError=True
    rejected = mcp_server.dispatch_readonly_tool(
        "delete_theme_entity",
        {"slug": "huawei-ascend", "entity_id": 1},
        session_factory=SessionFactory,
    )
    assert rejected["isError"] is True
    assert "read-only whitelist" in rejected["content"][0]["text"]

    # 3. Execute all 6 whitelisted read-only tools end-to-end against SQLite
    r_themes = mcp_server.dispatch_readonly_tool("list_themes", {}, session_factory=SessionFactory)
    assert r_themes["isError"] is False
    themes_data = json.loads(r_themes["content"][0]["text"])
    assert any(t["slug"] == "huawei-ascend" for t in themes_data)

    r_graph = mcp_server.dispatch_readonly_tool(
        "get_theme_graph", {"slug": "huawei-ascend"}, session_factory=SessionFactory
    )
    assert r_graph["isError"] is False
    graph_data = json.loads(r_graph["content"][0]["text"])
    target_node = next(n for n in graph_data["nodes"] if n["stock_code"] == "002837")

    r_paths = mcp_server.dispatch_readonly_tool(
        "trace_entity_paths",
        {"slug": "huawei-ascend", "entity_id": target_node["entity_id"]},
        session_factory=SessionFactory,
    )
    assert r_paths["isError"] is False
    paths_data = json.loads(r_paths["content"][0]["text"])
    assert len(paths_data["core_paths"]) >= 1

    r_detail = mcp_server.dispatch_readonly_tool(
        "get_entity_detail",
        {"slug": "huawei-ascend", "entity_id": target_node["entity_id"]},
        session_factory=SessionFactory,
    )
    assert r_detail["isError"] is False
    assert json.loads(r_detail["content"][0]["text"])["stock_code"] == "002837"

    r_comps = mcp_server.dispatch_readonly_tool(
        "compare_segment_peers",
        {"slug": "huawei-ascend", "sub_segment": "散热/液冷"},
        session_factory=SessionFactory,
    )
    assert r_comps["isError"] is False
    assert json.loads(r_comps["content"][0]["text"])["peer_count"] >= 1

    r_cat = mcp_server.dispatch_readonly_tool(
        "search_sector_catalog",
        {"query": "液冷", "limit": 10},
        session_factory=SessionFactory,
    )
    assert r_cat["isError"] is False
    assert json.loads(r_cat["content"][0]["text"])["total_matched"] >= 1

    # 4. Error redaction: missing theme returns isError=True with scrubbed message
    r_err = mcp_server.dispatch_readonly_tool(
        "get_theme_graph", {"slug": "missing-theme"}, session_factory=SessionFactory
    )
    assert r_err["isError"] is True
    assert "d:\\" not in r_err["content"][0]["text"].lower()

    # 5. Subprocess stdout purity check when optional mcp SDK is not installed
    if not ai_extractor.get_ai_capabilities().mcp_sdk_installed:
        proc = subprocess.run(
            [sys.executable, "-m", "app.mcp_server"],
            cwd=str(BACKEND_ROOT),
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert proc.returncode == 2
        assert proc.stdout == ""  # Zero stdout pollution!
        assert "pip install mcp" in proc.stderr
