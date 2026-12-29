"""M10 Optional AI Research Report Draft Extractor (Zero-Key Graceful Degradation).

Hard invariants:
- Works cleanly with ZERO API keys: when LLM_API_KEY is unset, returns configured=False
  while still executing the deterministic 1%-tolerance report_audit on pasted text.
- NEVER writes directly to SQLite during extraction; always returns a draft + mandatory
  report_audit verdict for explicit human review.
- When applying a confirmed draft, respects ThemeEntity.manual_fields_json locks unless
  the user explicitly sets force_override_locked=True, and blocks placeholder violations.
"""

from __future__ import annotations

from datetime import datetime, timezone
import importlib.util
import io
import json
import logging
import re
from typing import Any, Callable

import requests
from sqlalchemy.orm import Session

from ..config import llm_api_base_url, llm_api_key, llm_model_name
from ..models import Entity, ResearchEvidence, SuppliedProduct, Theme, ThemeEntity
from ..routers.mutations import LOCKABLE_QUALITATIVE_FIELDS, parse_manual_fields
from ..schemas import (
    AiApplyDraftIn,
    AiApplyDraftOut,
    AiCapabilitiesOut,
    AiExtractedDraftOut,
    AiExtractOut,
    ResearchEvidenceIn,
    SuppliedProductIn,
)
from .http_client import record_provider_run, sanitize_diagnostic_text
from .report_audit import audit_research_payload

logger = logging.getLogger(__name__)

MAX_PDF_BYTES = 10 * 1024 * 1024
_PDF_MAGIC = b"%PDF-"
_VALID_SOURCE_TYPES = {
    "OFFICIAL_PARTNER",
    "ANNOUNCEMENT",
    "HUDONGYI",
    "REPORT",
    "JYS_CHAIN",
    "INTERVIEW",
}

LlmCaller = Callable[[str, str], str]


def get_ai_capabilities() -> AiCapabilitiesOut:
    return AiCapabilitiesOut(
        llm_configured=bool(llm_api_key()),
        model_name=llm_model_name(),
        pdf_supported=bool(importlib.util.find_spec("pypdf")),
        mcp_sdk_installed=bool(importlib.util.find_spec("mcp")),
        audit_tolerance_pct=1.0,
    )


def extract_text_from_pdf_bytes(pdf_bytes: bytes) -> str:
    """Validate PDF magic bytes and extract text using optional pypdf dependency."""
    if not pdf_bytes or len(pdf_bytes) > MAX_PDF_BYTES:
        raise ValueError("PDF 文件为空或超过 10MB 大小限制")
    if not pdf_bytes.startswith(_PDF_MAGIC):
        raise ValueError("PDF 文件头魔数校验失败（仅接受真实 PDF 文件）")
    if not importlib.util.find_spec("pypdf"):
        raise ValueError("当前环境未安装可选依赖 pypdf（可运行 pip install pypdf 启用，或直接粘贴文本）")
    import pypdf  # type: ignore[import-not-found]

    reader = pypdf.PdfReader(io.BytesIO(pdf_bytes))
    chunks: list[str] = []
    for page in reader.pages[:25]:
        txt = page.extract_text() or ""
        if txt.strip():
            chunks.append(txt.strip())
    merged = "\n\n".join(chunks).strip()
    if not merged:
        raise ValueError("PDF 未提取到可复制文本（可能为纯扫描图片 PDF）")
    return merged[:50000]


def _parse_tolerant_json_object(raw_text: str) -> dict[str, Any]:
    """Extract & repair a JSON object from LLM output (handles markdown fences & trailing commas)."""
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("AI 返回内容不包含合法 JSON 对象")
    snippet = text[start : end + 1]
    snippet = re.sub(r",\s*([}\]])", r"\1", snippet)
    parsed = json.loads(snippet)
    if not isinstance(parsed, dict):
        raise ValueError("AI 返回 JSON 根节点必须为对象")
    return parsed


def _default_llm_call(system_prompt: str, user_prompt: str) -> str:
    api_key = llm_api_key()
    if not api_key:
        raise RuntimeError("未配置 LLM_API_KEY")
    url = f"{llm_api_base_url()}/chat/completions"
    model = llm_model_name()
    body = {
        "model": model,
        "temperature": 0.1,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt[:24000]},
        ],
    }
    started = datetime.now(timezone.utc)
    try:
        resp = requests.post(
            url,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=body,
            timeout=(10.0, 45.0),
        )
        resp.raise_for_status()
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
        elapsed_ms = int((datetime.now(timezone.utc) - started).total_seconds() * 1000.0)
        record_provider_run(
            host_key="llm_extract",
            operation="ai_report_extract",
            success=True,
            latency_ms=elapsed_ms,
        )
        return str(content)
    except Exception as exc:  # noqa: BLE001
        elapsed_ms = int((datetime.now(timezone.utc) - started).total_seconds() * 1000.0)
        record_provider_run(
            host_key="llm_extract",
            operation="ai_report_extract",
            success=False,
            latency_ms=elapsed_ms,
            error=exc,
        )
        raise RuntimeError(f"AI 抽取调用失败：{sanitize_diagnostic_text(str(exc))}") from exc


def _coerce_draft(raw: dict[str, Any], default_title: str | None) -> AiExtractedDraftOut:
    barrier = raw.get("tech_barrier_md")
    barrier_str = str(barrier).strip() if isinstance(barrier, str) and barrier.strip() else None

    exposure = raw.get("revenue_exposure")
    exposure_str = str(exposure).strip() if isinstance(exposure, str) and exposure.strip() else None

    moat_tags: list[str] = []
    if isinstance(raw.get("moat_tags"), list):
        for t in raw["moat_tags"]:
            s = str(t).strip()
            if s and s not in moat_tags:
                moat_tags.append(s[:30])

    products: list[SuppliedProductIn] = []
    if isinstance(raw.get("products"), list):
        for p in raw["products"][:6]:
            if not isinstance(p, dict):
                continue
            pname = str(p.get("product_name") or "").strip()
            if not pname:
                continue
            products.append(
                SuppliedProductIn(
                    product_name=pname[:160],
                    target_customer=str(p.get("target_customer") or "").strip()[:160],
                    market_share=str(p.get("market_share") or "").strip()[:160],
                    description=str(p.get("description") or "").strip(),
                )
            )

    evidences: list[ResearchEvidenceIn] = []
    if isinstance(raw.get("evidences"), list):
        for ev in raw["evidences"][:6]:
            if not isinstance(ev, dict):
                continue
            title = str(ev.get("title") or default_title or "").strip()
            if not title:
                continue
            stype = str(ev.get("source_type") or "REPORT").strip().upper()
            if stype not in _VALID_SOURCE_TYPES:
                stype = "REPORT"
            evidences.append(
                ResearchEvidenceIn(
                    source_type=stype,  # type: ignore[arg-type]
                    title=title[:240],
                    url=str(ev.get("url")).strip()[:500] if ev.get("url") else None,
                    excerpt=str(ev.get("excerpt") or "").strip(),
                    published_date=str(ev.get("published_date")).strip()[:20]
                    if ev.get("published_date")
                    else None,
                )
            )

    return AiExtractedDraftOut(
        tech_barrier_md=barrier_str,
        revenue_exposure=exposure_str,
        moat_tags=moat_tags[:6],
        products=products,
        evidences=evidences,
    )


def _draft_populated_fields(draft: AiExtractedDraftOut) -> list[str]:
    fields: list[str] = []
    if draft.tech_barrier_md:
        fields.append("tech_barrier_md")
    if draft.revenue_exposure:
        fields.append("revenue_exposure")
    if draft.moat_tags:
        fields.append("moat_tags")
    if draft.products:
        fields.append("products")
    return fields


def extract_ai_research_draft(
    db: Session,
    theme: Theme,
    te: ThemeEntity,
    entity: Entity,
    text: str,
    *,
    source_title: str | None = None,
    llm_caller: LlmCaller | None = None,
) -> AiExtractOut:
    """Extract a structured research draft (never persisted!) and run mandatory report_audit."""
    locked_fields = parse_manual_fields(te.manual_fields_json)
    configured = bool(llm_caller is not None or llm_api_key())

    if not configured:
        audit = audit_research_payload(db, entity, raw_text=text, draft=None)
        return AiExtractOut(
            configured=False,
            draft=None,
            audit=audit,
            locked_fields=locked_fields,
            blocked_by_lock_fields=[],
            message="未配置 LLM_API_KEY（零 Key 优雅降级）：已对粘贴文本执行免费 1% 容差数值防幻觉审计；在 backend/.env 配置 LLM_API_KEY 后可自动提取结构化草稿。",
        )

    system_prompt = (
        "你是严谨的 A 股产业链投研助理。仅从用户提供的研报/公告原文提取结构化信息，返回严格 JSON 对象：\n"
        '{"tech_barrier_md":"...","revenue_exposure":"...","moat_tags":["..."],'
        '"products":[{"product_name":"...","target_customer":"...","market_share":"...","description":"..."}],'
        '"evidences":[{"source_type":"REPORT","title":"...","published_date":"YYYY-MM-DD","excerpt":"..."}]}\n'
        "红线：1) 严禁编造原文未提及的精确百分比市场份额，无依据则写行业地位定性描述；"
        "2) 严禁写入 TODO/TBD/待补充/暂无/示例；3) 数值必须忠实原文，绝不篡改。"
    )
    user_prompt = f"产业链主题：{theme.name}\n目标标的：{entity.name} ({entity.stock_code or '非上市'})\n原文：\n{text}"

    caller = llm_caller or _default_llm_call
    raw_reply = caller(system_prompt, user_prompt)
    parsed = _parse_tolerant_json_object(raw_reply)
    draft = _coerce_draft(parsed, default_title=source_title)

    # Mandatory anti-hallucination audit gate on BOTH source text and extracted draft
    audit = audit_research_payload(db, entity, raw_text=text, draft=draft)

    populated = _draft_populated_fields(draft)
    blocked = [f for f in populated if f in locked_fields]
    msg = f"已生成结构化研究草稿（未自动入库），审计结果：{audit.summary}"
    if blocked:
        msg += f"；其中 {len(blocked)} 项命中人工防覆盖锁（{', '.join(blocked)}）"

    return AiExtractOut(
        configured=True,
        draft=draft,
        audit=audit,
        locked_fields=locked_fields,
        blocked_by_lock_fields=blocked,
        message=msg,
    )


def apply_ai_research_draft(
    db: Session,
    te: ThemeEntity,
    entity: Entity,
    payload: AiApplyDraftIn,
) -> AiApplyDraftOut:
    """Apply human-confirmed draft fields while respecting manual_fields_json locks & placeholder blocks."""
    draft = payload.draft
    audit = audit_research_payload(db, entity, draft=draft)

    # Hard block on placeholder violations
    placeholder_fails = [f for f in audit.findings if f.level == "FAIL" and f.category == "PLACEHOLDER"]
    if placeholder_fails:
        raise ValueError(f"草稿包含禁用占位文本，已拒绝写入：{placeholder_fails[0].message}")

    locked = set(parse_manual_fields(te.manual_fields_json))
    applied: list[str] = []
    skipped: list[str] = []

    def _can_write(field_name: str) -> bool:
        if field_name in locked and not payload.force_override_locked:
            skipped.append(field_name)
            return False
        return True

    if draft.tech_barrier_md and _can_write("tech_barrier_md"):
        te.tech_barrier_md = draft.tech_barrier_md.strip()
        applied.append("tech_barrier_md")

    if draft.revenue_exposure and _can_write("revenue_exposure"):
        te.revenue_exposure = draft.revenue_exposure.strip()
        applied.append("revenue_exposure")

    if draft.moat_tags and _can_write("moat_tags"):
        te.moat_tags_json = json.dumps(draft.moat_tags, ensure_ascii=False)
        applied.append("moat_tags")

    if draft.products and _can_write("products"):
        te.products.clear()
        db.flush()
        for p in draft.products:
            te.products.append(
                SuppliedProduct(
                    product_name=p.product_name.strip(),
                    target_customer=p.target_customer.strip(),
                    market_share=p.market_share.strip(),
                    description=p.description.strip(),
                )
            )
        applied.append("products")

    # Evidences are append-only (deduplicated by title) so adoption never destroys curated evidence
    if draft.evidences:
        existing_titles = {ev.title.strip() for ev in te.evidences}
        added_ev = 0
        for ev in draft.evidences:
            t = ev.title.strip()
            if t and t not in existing_titles:
                existing_titles.add(t)
                te.evidences.append(
                    ResearchEvidence(
                        source_type=ev.source_type,
                        title=t,
                        url=ev.url.strip() if ev.url else None,
                        excerpt=ev.excerpt.strip(),
                        published_date=ev.published_date.strip() if ev.published_date else None,
                    )
                )
                added_ev += 1
        if added_ev > 0:
            applied.append(f"evidences(+{added_ev})")

    if applied:
        # Ensure locked fields remain intact
        te.manual_fields_json = json.dumps(
            sorted(locked & LOCKABLE_QUALITATIVE_FIELDS), ensure_ascii=False
        )
        now = datetime.now(timezone.utc)
        te.updated_at = now
        parent_theme = db.get(Theme, te.theme_id)
        if parent_theme is not None:
            parent_theme.topology_updated_at = now
            parent_theme.updated_at = now
        db.commit()

    msg = f"已采纳 {len(applied)} 项草稿字段"
    if skipped:
        msg += f"，已自动保护跳过 {len(skipped)} 项人工锁定字段（{', '.join(skipped)}）"

    return AiApplyDraftOut(
        applied_fields=applied,
        skipped_locked_fields=skipped,
        audit=audit,
        message=msg,
    )
