"""M8 tests: text/CSV/Excel/Vision bulk smart import, magic-bytes guard, NFKC/ambiguity fail-fast & cross-themes."""

from __future__ import annotations

import codecs
import io
from pathlib import Path
import sys

from fastapi.testclient import TestClient
import openpyxl
import pytest
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.database import create_db_engine, get_db, init_db
from app.main import create_app
from app.models import Entity, Theme, ThemeEntity, ThemeLayer
from app.seed_loader import DEFAULT_SEED_PATH, load_seed_file
from app.services import import_service, intel_service
from app.services.data_providers import MarketQuoteRecord
from app.services.http_client import reset_http_runtime_state


@pytest.fixture()
def m8_ctx(tmp_path: Path):
    reset_http_runtime_state()
    db_file = tmp_path / "test_m8.db"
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


def _make_xlsx_bytes(rows: list[list[str]]) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_parsers_encodings_leading_zeros_and_forged_file_rejection():
    # Single-line Chinese enumeration comma list
    rows_flat = import_service.parse_raw_rows_from_text("000034、600519、002463")
    assert [r.raw_code for r in rows_flat] == ["000034", "600519", "002463"]

    # Whitespace pairs with leading zeros + segment
    rows_ws = import_service.parse_raw_rows_from_text("000034 神州数码 昇腾整机\n002463 沪电股份 PCB板")
    assert len(rows_ws) == 2
    assert rows_ws[0].raw_code == "000034" and rows_ws[0].raw_name == "神州数码" and rows_ws[0].sub_segment == "昇腾整机"
    assert rows_ws[1].raw_code == "002463" and rows_ws[1].sub_segment == "PCB板"

    # GBK CSV preserving leading zeros
    gbk_csv = "股票代码,股票名称,细分赛道\n000034,神州数码,昇腾整机\n002463,沪电股份,高频PCB\n".encode("gbk")
    rows_gbk = import_service.parse_raw_rows_from_file(gbk_csv, filename="stocks.csv")
    assert len(rows_gbk) == 2
    assert rows_gbk[0].raw_code == "000034"
    assert rows_gbk[1].raw_code == "002463" and rows_gbk[1].sub_segment == "高频PCB"

    # UTF-16 LE BOM CSV
    utf16_csv = codecs.BOM_UTF16_LE + "code,name\n000001,平安银行\n".encode("utf-16-le")
    rows_u16 = import_service.parse_raw_rows_from_file(utf16_csv, filename="u16.csv")
    assert len(rows_u16) == 1 and rows_u16[0].raw_code == "000001"

    # Real .xlsx preserving leading zeros
    xlsx_bytes = _make_xlsx_bytes([["代码", "简称", "赛道"], ["000034", "神州数码", "整机"], ["002463", "沪电股份", "PCB"]])
    rows_xlsx = import_service.parse_raw_rows_from_file(xlsx_bytes, filename="peers.xlsx")
    assert [r.raw_code for r in rows_xlsx] == ["000034", "002463"]

    # Forged .xlsx (plain text renamed .xlsx) -> rejected
    with pytest.raises(ValueError, match="文件头校验失败"):
        import_service.parse_raw_rows_from_file(b"not a real zip file", filename="forged.xlsx")

    # Legacy .xls -> rejected cleanly
    with pytest.raises(ValueError, match="暂不支持旧版 .xls"):
        import_service.parse_raw_rows_from_file(b"\xd0\xcf\x11\xe0", filename="old.xls")


def test_nfkc_resolution_ambiguity_fail_fast_and_image_magic_guard(m8_ctx, monkeypatch: pytest.MonkeyPatch):
    SessionFactory, _client = m8_ctx
    with SessionFactory() as db:
        theme = db.scalar(select(Theme).where(Theme.slug == "huawei-ascend"))
        assert theme is not None

        raw = [
            import_service.RawParsedRow(raw_name="京东方Ａ"),
            import_service.RawParsedRow(raw_name="歧义测试股"),
            import_service.RawParsedRow(raw_code="000034", raw_name="神州数码"),
            import_service.RawParsedRow(raw_code="BAD999"),
        ]
        preview = import_service.build_bulk_import_preview(
            db,
            theme,
            raw,
            quote_fetcher=lambda codes: {
                "000725": MarketQuoteRecord("000725", "2026-12-23", 4.5, 1.2, 1700.0, 25.0, 1.3, "stub")
            },
            remote_name_resolver=None,
            extra_name_map={
                "京东方A": [("000725", "京东方A")],
                "歧义测试股": [("600111", "歧义测试股A"), ("002111", "歧义测试股B")],
            },
        )
        assert preview.ready_count == 1
        assert preview.already_count == 1
        assert preview.ambiguous_count == 1
        assert preview.unresolved_count == 1

        by_raw = {(i.raw_code or i.raw_name): i for i in preview.items}
        assert by_raw["京东方Ａ"].status == "READY"
        assert by_raw["京东方Ａ"].stock_code == "000725"
        assert by_raw["歧义测试股"].status == "AMBIGUOUS"
        assert len(by_raw["歧义测试股"].candidates) == 2
        assert by_raw["000034"].status == "ALREADY_IN_THEME"
        assert by_raw["BAD999"].status == "UNRESOLVED"

        # Forged image Content-Type rejected by magic bytes
        with pytest.raises(ValueError, match="不匹配"):
            import_service.preview_image_import(db, theme, b"THIS IS NOT A PNG FILE", "image/png")

        # Valid PNG magic bytes with NO VISION_API_KEY configured -> graceful zero-key degradation
        monkeypatch.delenv("VISION_API_KEY", raising=False)
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)
        fake_png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
        img_unconf = import_service.preview_image_import(db, theme, fake_png, "image/png")
        assert img_unconf.vision_configured is False
        assert img_unconf.items == []
        assert "VISION_API_KEY" in img_unconf.message

        # Mocked Vision caller returning markdown-fenced JSON with trailing comma -> parsed cleanly
        img_ok = import_service.preview_image_import(
            db,
            theme,
            fake_png,
            "image/png",
            vision_caller=lambda _b, _m: '```json\n[{"code":"002463","name":"沪电股份","sub_segment":"高频PCB","confidence":"high",}]\n```',
            quote_fetcher=lambda _codes: {},
            remote_name_resolver=None,
        )
        assert img_ok.ready_count == 1
        assert img_ok.items[0].stock_code == "002463"
        assert img_ok.items[0].sub_segment == "高频PCB"


def test_http_bulk_import_preview_commit_and_cross_themes(m8_ctx, monkeypatch: pytest.MonkeyPatch):
    SessionFactory, client = m8_ctx

    # Avoid real network calls during HTTP test
    monkeypatch.setattr(import_service.TencentQuoteMarketProvider, "fetch_quotes", lambda self, codes: {})
    monkeypatch.setattr(import_service, "_lookup_eastmoney_suggest_name", lambda _q: [])

    cap = client.get("/api/import/capabilities")
    assert cap.status_code == 200
    assert cap.json()["max_rows"] == 120

    # 1. Text preview via HTTP
    pv = client.post(
        "/api/themes/huawei-ascend/import/preview-text",
        json={"text": "002463 沪电股份 PCB·CCL·ABF载板\n000034 神州数码\n"},
    )
    assert pv.status_code == 200
    body = pv.json()
    assert body["ready_count"] == 1
    assert body["already_count"] == 1

    # 2. File upload (.xlsx) via HTTP
    xlsx_bytes = _make_xlsx_bytes([["股票代码", "股票名称"], ["002463", "沪电股份"], ["300308", "中际旭创"]])
    fv = client.post(
        "/api/themes/huawei-ascend/import/preview-file",
        files={"file": ("batch.xlsx", xlsx_bytes, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert fv.status_code == 200
    assert fv.json()["ready_count"] == 2

    # 3. Commit batch (includes 1 valid new stock, 1 duplicate in theme, 1 invalid code for error isolation)
    cm = client.post(
        "/api/themes/huawei-ascend/import/commit",
        json={
            "auto_connect_anchor": True,
            "auto_sync_market": False,
            "items": [
                {
                    "stock_code": "002463",
                    "name": "沪电股份",
                    "layer_code": "upstream",
                    "sub_segment": "PCB·CCL·ABF载板",
                    "relation_tier": "DIRECT",
                    "status_tier": "KEY_PLAYER",
                    "credibility": "HIGH",
                    "logic": "高速算力板核心供应商",
                },
                {
                    "stock_code": "000034",
                    "name": "神州数码",
                    "layer_code": "midstream",
                    "sub_segment": "昇腾整机OEM",
                },
                {
                    "stock_code": "999999",
                    "name": "非法代码",
                    "layer_code": "upstream",
                    "sub_segment": "测试",
                },
            ],
        },
    )
    assert cm.status_code == 200
    cm_body = cm.json()
    assert cm_body["committed_count"] == 1
    assert cm_body["skipped_duplicate_count"] == 1
    assert len(cm_body["failed_items"]) == 1
    new_entity_id = cm_body["created_entity_ids"][0]

    # 4. Cross-theme lookup: add 002463 to a second local theme and verify both local & external boards
    with SessionFactory() as db:
        t2 = Theme(slug="ai-pcb", name="高速PCB", description="PCB 专题", source_type="AUTO")
        db.add(t2)
        db.flush()
        l2 = ThemeLayer(theme_id=t2.id, code="upstream", name="上游", sort_order=1)
        db.add(l2)
        db.flush()
        db.add(
            ThemeEntity(
                theme_id=t2.id,
                entity_id=new_entity_id,
                layer_id=l2.id,
                sub_segment="算力主板",
                relation_tier="DIRECT",
                status_tier="CORE_LEADER",
                credibility="CONFIRMED",
                moat_tags_json="[]",
                tech_barrier_md="高端算力 PCB 龙头",
                revenue_exposure="高占比",
            )
        )
        db.commit()

    # Local-only cross-themes (zero network)
    ct_local = client.get(f"/api/entities/{new_entity_id}/cross-themes")
    assert ct_local.status_code == 200
    assert ct_local.json()["external_status"] == "SKIPPED"
    slugs = {t["theme_slug"] for t in ct_local.json()["local_themes"]}
    assert slugs == {"huawei-ascend", "ai-pcb"}

    # External spt=3 boards (filters out broad boards & links matched local theme slugs)
    monkeypatch.setattr(
        intel_service,
        "throttled_get_json",
        lambda *args, **kwargs: {
            "data": {
                "diff": [
                    {"f12": "BK001", "f13": 90, "f14": "融资融券", "f3": 0.5},
                    {"f12": "BK002", "f13": 90, "f14": "高速PCB", "f3": 3.45},
                    {"f12": "BK003", "f13": 90, "f14": "算力概念", "f3": 2.1},
                ]
            }
        },
    )
    ct_ext = client.get(f"/api/entities/{new_entity_id}/cross-themes?include_external=true")
    assert ct_ext.status_code == 200
    ext_body = ct_ext.json()
    assert ext_body["external_status"] == "OK"
    board_names = [b["board_name"] for b in ext_body["external_boards"]]
    assert "融资融券" not in board_names  # broad pseudo-board filtered out
    assert "高速PCB" in board_names
    pcb_board = next(b for b in ext_body["external_boards"] if b["board_name"] == "高速PCB")
    assert pcb_board["existing_theme_slug"] == "ai-pcb"
