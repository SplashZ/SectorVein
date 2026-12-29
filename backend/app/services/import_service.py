"""M8 Bulk smart import service: clipboard text, CSV, Excel (.xlsx) & optional Vision screenshot.

Features & guardrails:
- Zero-key default: text/CSV/Excel import + NFKC name resolution works 100% locally without any API key.
- Leading-zero preservation (`dtype=str`), UTF-16/UTF-8-SIG/GBK auto-detection, single-column fast path.
- Strict server-side magic-bytes verification for `.xlsx` (ZIP PK) and images (JPEG/PNG/GIF/WebP).
- Strict ambiguity fail-fast: a Chinese name matching >1 A-share code is flagged AMBIGUOUS with candidates,
  never silently guessed.
- Two-stage workflow: preview -> user review -> transactional commit with single-row error isolation.
"""

from __future__ import annotations

import base64
import codecs
import csv
from dataclasses import dataclass
from datetime import datetime, timezone
import io
import json
import logging
import re
from typing import Any, Callable

import pandas as pd
import requests
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..config import vision_api_base_url, vision_api_key, vision_model_name
from ..models import (
    Entity,
    MarketSnapshot,
    ResearchEvidence,
    SuppliedProduct,
    SyncLog,
    Theme,
    ThemeEntity,
    ThemeLayer,
    ThemeRelation,
)
from ..schemas import (
    BulkImportCandidateOptionOut,
    BulkImportCommitIn,
    BulkImportCommitOut,
    BulkImportPreviewItemOut,
    BulkImportPreviewOut,
    ImportCapabilitiesOut,
    MarketSnapshotOut,
)
from .data_providers import (
    MarketQuoteRecord,
    TencentQuoteMarketProvider,
    normalize_stock_name,
)
from .http_client import sanitize_diagnostic_text, throttled_get_json
from .sync_service import SyncInProgressError, sync_market_snapshots

logger = logging.getLogger(__name__)

MAX_FILE_BYTES = 2 * 1024 * 1024  # 2MB
MAX_TEXT_BYTES = 100 * 1024  # 100KB
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5MB
MAX_PREVIEW_ROWS = 120

A_SHARE_CODE_RE = re.compile(r"^(00|30|60|68|43|83|87|88|92)\d{4}$")

_CODE_ALIASES = frozenset({"code", "股票代码", "代码", "证券代码", "stock_code", "symbol"})
_NAME_ALIASES = frozenset({"name", "股票名称", "名称", "简称", "证券简称", "stock_name"})
_SEGMENT_ALIASES = frozenset({"sub_segment", "segment", "细分赛道", "细分环节", "赛道", "环节", "板块"})
_LOGIC_ALIASES = frozenset({"logic", "逻辑", "壁垒", "说明", "备注", "供货产品", "核心逻辑"})

_IMAGE_SIGNATURES: dict[str, tuple[bytes, ...]] = {
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/gif": (b"GIF87a", b"GIF89a"),
    "image/webp": (b"RIFF",),  # also checks bytes[8:12] == b"WEBP"
}

_VISION_EXTRACT_PROMPT = """请识别这张股票清单或产业链截图中的所有 A 股标的。
仅返回纯 JSON 数组，不要 Markdown 围栏或多余解释。
每项格式：{"code":"6位数字代码(若图中有)","name":"中文股票简称(若图中有)","sub_segment":"细分环节(可选)","confidence":"high|medium|low"}
若未识别出任何股票，返回 []。"""


@dataclass(slots=True)
class RawParsedRow:
    raw_code: str | None = None
    raw_name: str | None = None
    sub_segment: str | None = None
    logic: str | None = None
    confidence: str = "medium"


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def get_import_capabilities() -> ImportCapabilitiesOut:
    return ImportCapabilitiesOut(
        vision_configured=bool(vision_api_key()),
        max_file_mb=MAX_FILE_BYTES // (1024 * 1024),
        max_image_mb=MAX_IMAGE_BYTES // (1024 * 1024),
        max_rows=MAX_PREVIEW_ROWS,
    )


def normalize_a_share_code(raw: str | None) -> str | None:
    """Normalize SH/SZ/BJ prefixed or suffixed A-share codes into bare 6-digit string."""
    if not raw:
        return None
    s = str(raw).strip().upper()
    s = re.sub(r"^(SH|SZ|SS|BJ)\.?", "", s)
    if "." in s:
        base, suffix = s.rsplit(".", 1)
        if suffix in {"SH", "SZ", "SS", "BJ"}:
            s = base
    if A_SHARE_CODE_RE.match(s):
        return s
    return None


def _is_code_like(token: str) -> bool:
    return normalize_a_share_code(token) is not None or bool(re.fullmatch(r"\d{6}", token.strip()))


def verify_image_magic_bytes(image_bytes: bytes, mime_type: str) -> None:
    """Reject forged Content-Type headers by validating real binary image magic bytes."""
    if len(image_bytes) < 12:
        raise ValueError("图片文件过小或已损坏")
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise ValueError(f"图片超过 {MAX_IMAGE_BYTES // (1024 * 1024)}MB 上限")
    mime = (mime_type or "").split(";", 1)[0].strip().lower()
    if mime not in _IMAGE_SIGNATURES:
        raise ValueError(f"不支持的图片格式：{mime or 'unknown'}（仅支持 PNG / JPEG / WebP / GIF）")
    if mime == "image/webp":
        if image_bytes[:4] != b"RIFF" or image_bytes[8:12] != b"WEBP":
            raise ValueError("文件内容与声明类型 image/webp 不匹配，已拦截")
        return
    if not any(image_bytes.startswith(sig) for sig in _IMAGE_SIGNATURES[mime]):
        raise ValueError(f"文件内容与声明类型 {mime} 不匹配，已拦截")


def _detect_columns(headers: list[str]) -> dict[str, int]:
    mapping: dict[str, int] = {}
    for idx, col in enumerate(headers):
        low = col.strip().lower()
        if "code" not in mapping and low in _CODE_ALIASES:
            mapping["code"] = idx
        elif "name" not in mapping and low in _NAME_ALIASES:
            mapping["name"] = idx
        elif "sub_segment" not in mapping and low in _SEGMENT_ALIASES:
            mapping["sub_segment"] = idx
        elif "logic" not in mapping and low in _LOGIC_ALIASES:
            mapping["logic"] = idx
    return mapping


def _dataframe_to_raw_rows(df: pd.DataFrame) -> list[RawParsedRow]:
    if df is None or df.empty:
        return []
    df = df.fillna("")
    first_row = [str(v).strip() for v in df.iloc[0].tolist()]
    col_map = _detect_columns(first_row)
    start_row = 1 if ("code" in col_map or "name" in col_map) else 0

    rows: list[RawParsedRow] = []
    for i in range(start_row, len(df)):
        if len(rows) >= MAX_PREVIEW_ROWS:
            break
        cells = [str(v).strip() for v in df.iloc[i].tolist()]
        if not any(cells):
            continue

        if col_map:
            raw_code = cells[col_map["code"]] if "code" in col_map and col_map["code"] < len(cells) else ""
            raw_name = cells[col_map["name"]] if "name" in col_map and col_map["name"] < len(cells) else ""
            seg = cells[col_map["sub_segment"]] if "sub_segment" in col_map and col_map["sub_segment"] < len(cells) else ""
            logic = cells[col_map["logic"]] if "logic" in col_map and col_map["logic"] < len(cells) else ""
        else:
            raw_code = cells[0] if len(cells) >= 1 else ""
            raw_name = cells[1] if len(cells) >= 2 else ""
            seg = cells[2] if len(cells) >= 3 else ""
            logic = cells[3] if len(cells) >= 4 else ""

            # If col0 is actually Chinese name and col1 is 6-digit code, swap cleanly
            if raw_code and not _is_code_like(raw_code):
                if raw_name and _is_code_like(raw_name):
                    raw_code, raw_name = raw_name, raw_code
                elif not raw_name:
                    raw_name, raw_code = raw_code, ""

        # If code column was empty but name column holds a code
        if not raw_code and raw_name and _is_code_like(raw_name):
            raw_code, raw_name = raw_name, ""

        rows.append(
            RawParsedRow(
                raw_code=raw_code or None,
                raw_name=raw_name or None,
                sub_segment=seg[:80] if seg else None,
                logic=logic[:360] if logic else None,
                confidence="high" if raw_code else "medium",
            )
        )
    return rows


def _decode_text_bytes(data: bytes) -> str:
    is_utf16 = data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)) and not data.startswith(
        codecs.BOM_UTF32_LE
    )
    encodings = ("utf-16",) if is_utf16 else ("utf-8-sig", "gbk")
    for enc in encodings:
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    raise ValueError("无法识别文件编码，请使用 UTF-8、GBK 或带 BOM 的 UTF-16 文本")


def _should_use_single_column_fast_path(lines: list[str]) -> bool:
    if not lines:
        return False
    if any(re.search(r"[\t,;，、]", ln) for ln in lines):
        return False
    for ln in lines:
        parts = ln.split()
        if len(parts) >= 2 and (_is_code_like(parts[0]) or _is_code_like(parts[1])):
            return False
    return True


def parse_raw_rows_from_text(text: str) -> list[RawParsedRow]:
    raw_bytes = (text or "").encode("utf-8")
    if len(raw_bytes) > MAX_TEXT_BYTES:
        raise ValueError(f"粘贴文本超过 {MAX_TEXT_BYTES // 1024}KB 限制，请分批导入")
    stripped = (text or "").strip()
    if not stripped:
        return []

    lines = [ln.strip() for ln in stripped.splitlines() if ln.strip()]
    if not lines:
        return []

    # Case 1: Single line list separated by Chinese/English commas or Chinese enumeration comma (e.g. "000034、英维克、688629")
    if len(lines) == 1 and re.search(r"[，,、;；]", lines[0]):
        tokens = [t.strip() for t in re.split(r"[，,、;；]+", lines[0]) if t.strip()]
        # Distinguish "code,name" header/single-pair from a flat list of codes/names
        if len(tokens) > 2 or (len(tokens) == 2 and _is_code_like(tokens[0]) and _is_code_like(tokens[1])):
            df = pd.DataFrame([[t] for t in tokens[:MAX_PREVIEW_ROWS]])
            return _dataframe_to_raw_rows(df)

    # Case 2: Single-column lines (one code or one name per line)
    if _should_use_single_column_fast_path(lines):
        rows = [[row[0].strip()] for row in csv.reader(lines) if row and row[0].strip()]
        return _dataframe_to_raw_rows(pd.DataFrame(rows))

    # Case 3: Structured CSV / TSV (use dtype=str to protect leading zeros like 000034)
    if any(re.search(r"[\t,;]", ln) for ln in lines):
        try:
            df = pd.read_csv(io.StringIO(stripped), sep=None, engine="python", header=None, dtype=str)
            if df is not None and not df.empty:
                return _dataframe_to_raw_rows(df)
        except Exception:  # noqa: BLE001
            pass

    # Case 4: Whitespace / mixed delimited rows ("000034 神州数码 昇腾整机")
    parsed_grid: list[list[str]] = []
    for ln in lines[:MAX_PREVIEW_ROWS]:
        parts = [p.strip() for p in re.split(r"[\t,;，、\s]+", ln) if p.strip()]
        if parts:
            parsed_grid.append(parts)
    if not parsed_grid:
        return []
    max_cols = max(len(r) for r in parsed_grid)
    padded = [r + [""] * (max_cols - len(r)) for r in parsed_grid]
    return _dataframe_to_raw_rows(pd.DataFrame(padded))


def parse_raw_rows_from_file(data: bytes, filename: str | None = None) -> list[RawParsedRow]:
    if len(data) > MAX_FILE_BYTES:
        raise ValueError(f"文件大小超过 {MAX_FILE_BYTES // (1024 * 1024)}MB 限制")
    if not data:
        raise ValueError("上传文件为空")

    ext = ""
    if filename and "." in filename:
        ext = "." + filename.rsplit(".", 1)[-1].lower()

    if ext == ".xls":
        raise ValueError("暂不支持旧版 .xls 格式，请另存为 .xlsx 或 CSV 后再上传")

    looks_like_zip = len(data) >= 4 and data[:4] == b"PK\x03\x04"
    if ext == ".xlsx":
        if not looks_like_zip:
            raise ValueError("文件扩展名为 .xlsx 但文件头校验失败（非有效 Excel 容器），请确认文件未损坏")
        try:
            df = pd.read_excel(io.BytesIO(data), sheet_name=0, engine="openpyxl", header=None, dtype=str)
            return _dataframe_to_raw_rows(df)
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"Excel (.xlsx) 解析失败：{sanitize_diagnostic_text(exc, max_length=140)}") from exc

    if looks_like_zip:
        try:
            df = pd.read_excel(io.BytesIO(data), sheet_name=0, engine="openpyxl", header=None, dtype=str)
            return _dataframe_to_raw_rows(df)
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"无法解析压缩/表格文件：{sanitize_diagnostic_text(exc, max_length=140)}") from exc

    text = _decode_text_bytes(data)
    return parse_raw_rows_from_text(text)


def _lookup_eastmoney_suggest_name(name_query: str) -> list[tuple[str, str]]:
    """Resolve an unknown Chinese A-share stock name via Eastmoney suggest endpoint."""
    try:
        payload = throttled_get_json(
            "https://searchapi.eastmoney.com/api/suggest/get",
            host_key="eastmoney_search",
            operation="em_name_suggest",
            params={
                "input": name_query,
                "type": "14",
                "count": "8",
            },
            timeout=(4.0, 6.0),
        )
    except Exception as exc:  # noqa: BLE001
        logger.debug("Eastmoney suggest lookup failed for %r: %s", name_query, exc)
        return []

    table = payload.get("QuotationCodeTable") if isinstance(payload, dict) else None
    rows = table.get("Data") if isinstance(table, dict) else None
    if not isinstance(rows, list):
        return []

    target_norm = normalize_stock_name(name_query)
    exact_matches: list[tuple[str, str]] = []
    partial_matches: list[tuple[str, str]] = []
    seen: set[str] = set()
    for item in rows:
        if not isinstance(item, dict):
            continue
        code = normalize_a_share_code(str(item.get("Code") or ""))
        if not code or code in seen:
            continue
        # Only accept A-share security types (MarketType 1=SH, 2=SZ, 3=BJ or Classify=AStock)
        classify = str(item.get("Classify") or "")
        if classify and classify not in {"AStock", "A股"}:
            continue
        nm = normalize_stock_name(str(item.get("Name") or ""))
        if not nm:
            continue
        seen.add(code)
        if nm == target_norm:
            exact_matches.append((code, nm))
        elif target_norm and target_norm in nm:
            partial_matches.append((code, nm))

    return exact_matches if exact_matches else partial_matches[:5]


def _resolve_name_to_codes(
    raw_name: str,
    local_name_index: dict[str, list[tuple[str, str]]],
    remote_name_resolver: Callable[[str], list[tuple[str, str]]] | None,
) -> list[tuple[str, str]]:
    norm = normalize_stock_name(raw_name)
    if not norm:
        return []
    if norm in local_name_index:
        return local_name_index[norm]
    if remote_name_resolver is not None:
        return remote_name_resolver(norm)
    return []


def build_bulk_import_preview(
    db: Session,
    theme: Theme,
    raw_rows: list[RawParsedRow],
    *,
    source_kind: str = "text",
    quote_fetcher: Callable[[list[str]], dict[str, MarketQuoteRecord]] | None = None,
    remote_name_resolver: Callable[[str], list[tuple[str, str]]] | None = _lookup_eastmoney_suggest_name,
    extra_name_map: dict[str, list[tuple[str, str]]] | None = None,
) -> BulkImportPreviewOut:
    """Resolve raw parsed rows into audited preview items with single-batch quote enrichment."""
    # Existing entities in DB (build NFKC local name index)
    all_a_shares = list(
        db.scalars(select(Entity).where(Entity.entity_type == "A_SHARE", Entity.stock_code.is_not(None))).all()
    )
    entity_by_code = {e.stock_code: e for e in all_a_shares if e.stock_code}
    local_name_index: dict[str, list[tuple[str, str]]] = {}
    for ent in all_a_shares:
        if not ent.stock_code:
            continue
        norm = normalize_stock_name(ent.name)
        if norm:
            local_name_index.setdefault(norm, []).append((ent.stock_code, ent.name))

    if extra_name_map:
        for k, vals in extra_name_map.items():
            norm_k = normalize_stock_name(k)
            bucket = local_name_index.setdefault(norm_k, [])
            existing_c = {c for c, _ in bucket}
            for c, n in vals:
                if c not in existing_c:
                    bucket.append((c, n))
                    existing_c.add(c)

    # Already in current theme
    theme_members = db.scalars(
        select(ThemeEntity)
        .where(ThemeEntity.theme_id == theme.id)
        .options(selectinload(ThemeEntity.entity))
    ).all()
    in_theme_codes = {te.entity.stock_code for te in theme_members if te.entity.stock_code}

    # Pass 1: resolve each row into code / candidates
    resolved_rows: list[dict[str, Any]] = []
    seen_codes: set[str] = set()
    codes_to_quote: list[str] = []

    for idx, row in enumerate(raw_rows[:MAX_PREVIEW_ROWS], start=1):
        norm_code = normalize_a_share_code(row.raw_code)
        norm_name = normalize_stock_name(row.raw_name) or None

        if norm_code:
            if norm_code in seen_codes:
                continue
            seen_codes.add(norm_code)
            ent = entity_by_code.get(norm_code)
            status = "ALREADY_IN_THEME" if norm_code in in_theme_codes else "READY"
            codes_to_quote.append(norm_code)
            resolved_rows.append(
                {
                    "row_index": idx,
                    "raw_code": row.raw_code,
                    "raw_name": row.raw_name,
                    "stock_code": norm_code,
                    "resolved_name": ent.name if ent else norm_name,
                    "industry": ent.industry if ent else None,
                    "sub_segment": row.sub_segment,
                    "logic": row.logic,
                    "status": status,
                    "candidates": [],
                    "note": "已在当前板块中（将跳过）" if status == "ALREADY_IN_THEME" else "代码校验通过，可入图",
                    "confidence": row.confidence if row.confidence in {"high", "medium", "low"} else "high",
                }
            )
            continue

        # No valid 6-digit code -> try resolving Chinese name
        if norm_name:
            matches = _resolve_name_to_codes(norm_name, local_name_index, remote_name_resolver)
            if len(matches) == 1:
                c, nm = matches[0]
                if c in seen_codes:
                    continue
                seen_codes.add(c)
                ent = entity_by_code.get(c)
                status = "ALREADY_IN_THEME" if c in in_theme_codes else "READY"
                codes_to_quote.append(c)
                resolved_rows.append(
                    {
                        "row_index": idx,
                        "raw_code": row.raw_code,
                        "raw_name": row.raw_name,
                        "stock_code": c,
                        "resolved_name": ent.name if ent else nm,
                        "industry": ent.industry if ent else None,
                        "sub_segment": row.sub_segment,
                        "logic": row.logic,
                        "status": status,
                        "candidates": [],
                        "note": "已在当前板块中（将跳过）"
                        if status == "ALREADY_IN_THEME"
                        else f"已按名称解析为 {c}",
                        "confidence": "medium",
                    }
                )
            elif len(matches) > 1:
                resolved_rows.append(
                    {
                        "row_index": idx,
                        "raw_code": row.raw_code,
                        "raw_name": row.raw_name,
                        "stock_code": None,
                        "resolved_name": norm_name,
                        "industry": None,
                        "sub_segment": row.sub_segment,
                        "logic": row.logic,
                        "status": "AMBIGUOUS",
                        "candidates": [{"stock_code": c, "name": n} for c, n in matches[:6]],
                        "note": f"名称匹配到 {len(matches)} 个候选代码，请手动指定准确标的",
                        "confidence": "low",
                    }
                )
            else:
                resolved_rows.append(
                    {
                        "row_index": idx,
                        "raw_code": row.raw_code,
                        "raw_name": row.raw_name,
                        "stock_code": None,
                        "resolved_name": None,
                        "industry": None,
                        "sub_segment": row.sub_segment,
                        "logic": row.logic,
                        "status": "UNRESOLVED",
                        "candidates": [],
                        "note": f"未能解析「{row.raw_name}」对应的 6 位 A 股代码",
                        "confidence": "low",
                    }
                )
        else:
            resolved_rows.append(
                {
                    "row_index": idx,
                    "raw_code": row.raw_code,
                    "raw_name": row.raw_name,
                    "stock_code": None,
                    "resolved_name": None,
                    "industry": None,
                    "sub_segment": row.sub_segment,
                    "logic": row.logic,
                    "status": "UNRESOLVED",
                    "candidates": [],
                    "note": f"无效代码格式：{row.raw_code or '空行'}（需 6 位 A 股代码或有效简称）",
                    "confidence": "low",
                }
            )

    # Pass 2: Single fast batch quote enrichment (Tencent qt) with graceful fallback to DB snapshots
    live_quotes: dict[str, MarketQuoteRecord] = {}
    if codes_to_quote:
        fetcher = quote_fetcher or TencentQuoteMarketProvider().fetch_quotes
        try:
            live_quotes = fetcher(codes_to_quote) or {}
        except Exception as exc:  # noqa: BLE001
            logger.debug("Preview batch quote enrichment degraded cleanly: %s", exc)

    # Also grab cached DB snapshots for any codes already in DB
    cached_snaps: dict[str, MarketSnapshot] = {}
    if codes_to_quote:
        ent_ids = [entity_by_code[c].id for c in codes_to_quote if c in entity_by_code]
        if ent_ids:
            snaps = db.scalars(
                select(MarketSnapshot)
                .where(MarketSnapshot.entity_id.in_(ent_ids))
                .order_by(MarketSnapshot.entity_id, MarketSnapshot.trade_date.desc())
            ).all()
            id_to_code = {e.id: e.stock_code for e in all_a_shares if e.stock_code}
            for s in snaps:
                sc = id_to_code.get(s.entity_id)
                if sc and sc not in cached_snaps:
                    cached_snaps[sc] = s

    items_out: list[BulkImportPreviewItemOut] = []
    for item in resolved_rows:
        code = item["stock_code"]
        market_out: MarketSnapshotOut | None = None
        if code and code in live_quotes:
            q = live_quotes[code]
            market_out = MarketSnapshotOut(
                trade_date=q.trade_date,
                close_price=q.close_price,
                pct_chg=q.pct_chg,
                total_mv=q.total_mv,
                pe_ttm=q.pe_ttm,
                pb=q.pb,
                turnover_rate=q.turnover_rate,
                amount=q.amount,
                circ_mv=q.circ_mv,
                provider_timestamp=q.provider_timestamp,
                is_stale=q.is_stale,
                fallback_from=q.fallback_from,
                data_source=q.data_source,
                updated_at=_utcnow(),
            )
        elif code and code in cached_snaps:
            market_out = MarketSnapshotOut.model_validate(cached_snaps[code])

        items_out.append(
            BulkImportPreviewItemOut(
                row_index=item["row_index"],
                raw_code=item["raw_code"],
                raw_name=item["raw_name"],
                stock_code=code,
                resolved_name=item["resolved_name"],
                industry=item["industry"],
                sub_segment=item["sub_segment"],
                logic=item["logic"],
                status=item["status"],
                candidates=[BulkImportCandidateOptionOut(**c) for c in item["candidates"]],
                note=item["note"],
                confidence=item["confidence"],
                market=market_out,
            )
        )

    ready_cnt = sum(1 for i in items_out if i.status == "READY")
    already_cnt = sum(1 for i in items_out if i.status == "ALREADY_IN_THEME")
    ambig_cnt = sum(1 for i in items_out if i.status == "AMBIGUOUS")
    unres_cnt = sum(1 for i in items_out if i.status == "UNRESOLVED")

    return BulkImportPreviewOut(
        source_kind=source_kind,  # type: ignore[arg-type]
        vision_configured=bool(vision_api_key()),
        total_rows=len(items_out),
        ready_count=ready_cnt,
        already_count=already_cnt,
        ambiguous_count=ambig_cnt,
        unresolved_count=unres_cnt,
        items=items_out,
        message=(
            f"共解析 {len(items_out)} 行：可导入 {ready_cnt} 家"
            + (f"，已在主题 {already_cnt} 家" if already_cnt else "")
            + (f"，歧义待选 {ambig_cnt} 家" if ambig_cnt else "")
            + (f"，未识别 {unres_cnt} 行" if unres_cnt else "")
        ),
    )


def _extract_json_array_tolerant(text: str) -> list[dict[str, Any]]:
    cleaned = (text or "").strip()
    for prefix in ("```json", "```"):
        if cleaned.startswith(prefix):
            cleaned = cleaned[len(prefix) :].strip()
            break
    if cleaned.endswith("```"):
        cleaned = cleaned[:-3].strip()

    for candidate in (cleaned, re.sub(r",\s*([}\]])", r"\1", cleaned)):
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, list):
                return [x for x in parsed if isinstance(x, dict)]
        except json.JSONDecodeError:
            pass

    start = cleaned.find("[")
    end = cleaned.rfind("]")
    if start != -1 and end > start:
        snippet = re.sub(r",\s*([}\]])", r"\1", cleaned[start : end + 1])
        try:
            parsed = json.loads(snippet)
            if isinstance(parsed, list):
                return [x for x in parsed if isinstance(x, dict)]
        except json.JSONDecodeError:
            pass
    return []


def preview_image_import(
    db: Session,
    theme: Theme,
    image_bytes: bytes,
    mime_type: str,
    *,
    vision_caller: Callable[[bytes, str], str] | None = None,
    quote_fetcher: Callable[[list[str]], dict[str, MarketQuoteRecord]] | None = None,
    remote_name_resolver: Callable[[str], list[tuple[str, str]]] | None = _lookup_eastmoney_suggest_name,
) -> BulkImportPreviewOut:
    """Verify image magic bytes, invoke optional Vision LLM (or degrade gracefully), and return preview."""
    verify_image_magic_bytes(image_bytes, mime_type)

    api_key = vision_api_key()
    if not api_key and vision_caller is None:
        return BulkImportPreviewOut(
            source_kind="image",
            vision_configured=False,
            total_rows=0,
            items=[],
            message="未配置视觉模型 API Key（可在 backend/.env 配置 VISION_API_KEY 启用截图识别）；请直接使用「粘贴文本」或「上传 CSV/Excel」免 Key 批量导入",
        )

    def _default_vision_call(img_bytes: bytes, content_type: str) -> str:
        b64 = base64.b64encode(img_bytes).decode("ascii")
        resp = requests.post(
            f"{vision_api_base_url()}/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": vision_model_name(),
                "temperature": 0.1,
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": _VISION_EXTRACT_PROMPT},
                            {"type": "image_url", "image_url": {"url": f"data:{content_type};base64,{b64}"}},
                        ],
                    }
                ],
            },
            timeout=(8.0, 45.0),
        )
        resp.raise_for_status()
        choices = resp.json().get("choices") or []
        return str(((choices[0].get("message") or {}).get("content") or "")) if choices else "[]"

    caller = vision_caller or _default_vision_call
    try:
        raw_text = caller(image_bytes, mime_type)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"视觉识别接口调用失败：{sanitize_diagnostic_text(exc, max_length=160)}") from exc

    parsed_objs = _extract_json_array_tolerant(raw_text)
    raw_rows = [
        RawParsedRow(
            raw_code=str(obj.get("code") or "").strip() or None,
            raw_name=str(obj.get("name") or "").strip() or None,
            sub_segment=str(obj.get("sub_segment") or "").strip()[:80] or None,
            confidence=str(obj.get("confidence") or "medium").lower(),
        )
        for obj in parsed_objs
        if obj.get("code") or obj.get("name")
    ]
    return build_bulk_import_preview(
        db,
        theme,
        raw_rows,
        source_kind="image",
        quote_fetcher=quote_fetcher,
        remote_name_resolver=remote_name_resolver,
    )


def commit_bulk_import(
    db: Session,
    theme: Theme,
    payload: BulkImportCommitIn,
    *,
    quote_lookup: Callable[[list[str]], dict[str, MarketQuoteRecord]] | None = None,
) -> BulkImportCommitOut:
    """Commit user-approved bulk import rows into a theme with per-row error isolation."""
    started_at = _utcnow()
    layers = {
        layer.code: layer
        for layer in db.scalars(select(ThemeLayer).where(ThemeLayer.theme_id == theme.id)).all()
    }
    existing_theme_codes = {
        te.entity.stock_code
        for te in db.scalars(
            select(ThemeEntity)
            .where(ThemeEntity.theme_id == theme.id)
            .options(selectinload(ThemeEntity.entity))
        ).all()
        if te.entity.stock_code
    }

    committed_count = 0
    skipped_dup = 0
    failed_items: list[str] = []
    created_entity_ids: list[int] = []
    newly_added_codes: list[str] = []

    for row in payload.items:
        code = normalize_a_share_code(row.stock_code)
        if not code:
            failed_items.append(f"{row.stock_code}: 非有效 6 位 A 股代码")
            continue
        if code in existing_theme_codes:
            skipped_dup += 1
            continue

        layer = layers.get(row.layer_code) or next(iter(layers.values()), None)
        if layer is None:
            failed_items.append(f"{code}: 目标层级不存在")
            continue

        try:
            ent = db.scalar(select(Entity).where(Entity.stock_code == code))
            clean_name = normalize_stock_name(row.name) if row.name else ""
            if ent is None:
                ent = Entity(
                    entity_type="A_SHARE",
                    stock_code=code,
                    name=clean_name or f"A股{code}",
                    industry=row.industry.strip() if row.industry and row.industry.strip() else None,
                )
                db.add(ent)
                db.flush()
            else:
                if row.industry and row.industry.strip() and not ent.industry:
                    ent.industry = row.industry.strip()

            sub_seg = row.sub_segment.strip() or "核心环节"
            clean_logic = row.logic.strip()
            barrier_md = (
                clean_logic
                if clean_logic
                else f"批量建档归属「{theme.name} · {sub_seg}」环节，后续可结合券商研报与公告内联精修技术壁垒。"
            )

            te = ThemeEntity(
                theme_id=theme.id,
                entity_id=ent.id,
                layer_id=layer.id,
                sub_segment=sub_seg,
                relation_tier=row.relation_tier,
                status_tier=row.status_tier,
                credibility=row.credibility,
                moat_tags_json=json.dumps([sub_seg], ensure_ascii=False),
                tech_barrier_md=barrier_md,
                revenue_exposure=f"归属「{sub_seg}」环节（批量导入建档，建议结合定期报告核实占比）",
                origin_source="MANUAL",
                health_status="HEALTHY",
                health_reasons_json="[]",
            )
            db.add(te)
            db.flush()

            db.add(
                SuppliedProduct(
                    theme_entity_id=te.id,
                    product_name=f"{sub_seg}核心产品/方案",
                    target_customer=theme.name,
                    market_share="产业链细分环节参与者（建议结合公开研报精修地位）",
                    description=barrier_md[:280],
                )
            )
            db.add(
                ResearchEvidence(
                    theme_entity_id=te.id,
                    source_type="ANNOUNCEMENT",
                    title=f"批量投研建档：{ent.name}（{sub_seg}）",
                    excerpt=barrier_md[:360],
                    published_date=_utcnow().date().isoformat(),
                )
            )

            if payload.auto_connect_anchor and theme.core_entity_id and theme.core_entity_id != ent.id:
                if row.layer_code == "downstream":
                    src_id, dst_id, rel_type = theme.core_entity_id, ent.id, "ECOSYSTEM"
                else:
                    rel_type = (
                        "EQUITY"
                        if row.relation_tier == "EQUITY"
                        else "INDIRECT_SUPPLY"
                        if row.relation_tier == "INDIRECT"
                        else "DIRECT_SUPPLY"
                    )
                    src_id, dst_id = ent.id, theme.core_entity_id

                dup_rel = db.scalar(
                    select(ThemeRelation).where(
                        ThemeRelation.theme_id == theme.id,
                        ThemeRelation.source_entity_id == src_id,
                        ThemeRelation.target_entity_id == dst_id,
                        ThemeRelation.relation_type == rel_type,
                    )
                )
                if dup_rel is None:
                    db.add(
                        ThemeRelation(
                            theme_id=theme.id,
                            source_entity_id=src_id,
                            target_entity_id=dst_id,
                            relation_type=rel_type,
                            edge_label=sub_seg[:24],
                            strength="CORE" if row.status_tier == "CORE_LEADER" else "NORMAL",
                        )
                    )

            db.commit()
            existing_theme_codes.add(code)
            committed_count += 1
            created_entity_ids.append(ent.id)
            newly_added_codes.append(code)
        except Exception as exc:  # noqa: BLE001
            db.rollback()
            failed_items.append(f"{code}: {sanitize_diagnostic_text(exc, max_length=100)}")

    finish_now = _utcnow()
    if committed_count > 0:
        theme.topology_updated_at = finish_now
        theme.updated_at = finish_now

    # Record audit log
    db.add(
        SyncLog(
            sync_type="BULK_IMPORT",
            status="SUCCESS" if not failed_items else ("PARTIAL" if committed_count > 0 else "FAILED"),
            total_count=len(payload.items),
            success_count=committed_count,
            failed_items_json=json.dumps(failed_items, ensure_ascii=False),
            provider_used="bulk_import",
            started_at=started_at,
            finished_at=finish_now,
            message=f"批量导入完成：新增 {committed_count} 家，跳过重复 {skipped_dup} 家，失败 {len(failed_items)} 家",
        )
    )
    db.commit()

    # Best-effort market sync for newly imported stocks (never fails commit)
    if payload.auto_sync_market and newly_added_codes:
        try:
            if quote_lookup is None:
                sync_market_snapshots(db, stock_codes=newly_added_codes)
            else:
                class _InlineProvider:
                    name = "bulk_inline"

                    def fetch_quotes(self, codes: list[str]) -> dict[str, MarketQuoteRecord]:
                        return quote_lookup(codes)

                sync_market_snapshots(db, stock_codes=newly_added_codes, providers=[_InlineProvider()])
        except (SyncInProgressError, Exception) as exc:  # noqa: BLE001
            logger.debug("Post-import market sync skipped gracefully: %s", exc)

    return BulkImportCommitOut(
        committed_count=committed_count,
        skipped_duplicate_count=skipped_dup,
        failed_items=failed_items,
        created_entity_ids=created_entity_ids,
        message=(
            f"已批量导入 {committed_count} 家标的"
            + (f"（跳过重复 {skipped_dup} 家）" if skipped_dup else "")
            + (f"（{len(failed_items)} 项失败）" if failed_items else "")
        ),
    )
