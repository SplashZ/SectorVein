"""M11 Incremental topology refresh, SHA-256 fingerprint short-circuit, 5D staleness scoring & atomic commit."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import hashlib
import json
import logging
import re
import threading
from typing import Any, Callable
import uuid

from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from ..models import (
    Entity,
    EntityIntelCache,
    InvestmentThesis,
    MarketSnapshot,
    ResearchEvidence,
    SectorCatalog,
    SuppliedProduct,
    SyncLog,
    Theme,
    ThemeEntity,
    ThemeLayer,
    ThemeRelation,
)
from ..schemas import (
    EntityHealthPatchOut,
    TopologyAddedItemOut,
    TopologyRefreshCommitIn,
    TopologyRefreshCommitOut,
    TopologyRefreshPreviewOut,
    TopologyStaleItemOut,
    TopologyStaleSignalOut,
    TopologyUpdatedItemOut,
)
from .board_fallback import (
    fetch_em_board_as_chain_payload,
    is_em_board_code,
    search_em_board_candidates,
)
from .catalog_service import (
    _assign_smart_status_tiers,
    is_broad_hotspot_board,
    normalize_sector_query,
)
from .data_providers import (
    MarketQuoteRecord,
    TencentQuoteMarketProvider,
    clean_float,
    normalize_stock_name,
)
from .http_client import sanitize_diagnostic_text
from .intel_service import compute_cached_risk_badges, compute_evidence_freshness
from .jys_adapter import (
    ParsedJysCandidate,
    fetch_jys_by_code,
    parse_jys_payload,
    search_jys_candidates,
)

logger = logging.getLogger(__name__)

PREVIEW_TTL_MINUTES = 30
MAX_CACHED_PREVIEWS = 32
STALE_SCORE_THRESHOLD = 45
WATCH_SCORE_THRESHOLD = 25
LARGE_THEME_AUTO_CHECK_CAP = 60

LOCKABLE_QUALITATIVE_FIELDS = frozenset(
    {
        "sub_segment",
        "relation_tier",
        "status_tier",
        "credibility",
        "moat_tags",
        "tech_barrier_md",
        "revenue_exposure",
        "products",
    }
)

# Explicit denial patterns in public disclosures / investor Q&A (guarded by positive commercial check)
_DENIAL_DISCLOSURE_RE = re.compile(
    r"(?:未直接供货|无直接供货|未向.{0,16}?(?:供货|供应|销售)|未产生(?:营业)?收入|尚未形成(?:营业)?收入"
    r"|终止(?:合作|协议|框架)|无业务往来|不存在(?:直接)?业务(?:合作|往来)|未涉及.{0,12}?相关业务)"
)
_POSITIVE_COMMERCIAL_RE = re.compile(
    r"(?:批量供货|批量交付|签署.{0,12}?合同|核心供应商|主力供应商|中标|联合研发并落地)"
)
_ST_OR_DELIST_NAME_RE = re.compile(r"(?:\*ST|S\*ST|SST|(?<![A-Za-z])ST|退市|退$)", re.IGNORECASE)


@dataclass(slots=True)
class CachedTopologyPreview:
    preview_id: str
    theme_id: int
    theme_slug: str
    computed_fingerprint: str
    origin_source_tag: str  # AUTO_JYS | AUTO_EM
    checked_at: datetime
    expires_at: datetime
    upstream_seen_codes: set[str] = field(default_factory=set)
    added_by_code: dict[str, TopologyAddedItemOut] = field(default_factory=dict)
    updated_by_entity_id: dict[int, TopologyUpdatedItemOut] = field(default_factory=dict)
    stale_by_entity_id: dict[int, TopologyStaleItemOut] = field(default_factory=dict)
    prefetched_quotes: dict[str, MarketQuoteRecord] = field(default_factory=dict)


_PREVIEW_LOCK = threading.Lock()
_PREVIEW_CACHE: dict[str, CachedTopologyPreview] = {}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def touch_theme_topology(theme: Theme, when: datetime | None = None) -> datetime:
    """Bump both topology_updated_at and updated_at whenever graph structure or qualitative research changes."""
    ts = when or _utcnow()
    theme.topology_updated_at = ts
    theme.updated_at = ts
    return ts


def clear_topology_preview_cache_for_tests() -> None:
    with _PREVIEW_LOCK:
        _PREVIEW_CACHE.clear()


def _store_preview_session(session: CachedTopologyPreview) -> None:
    now = _utcnow()
    with _PREVIEW_LOCK:
        expired_keys = [k for k, v in _PREVIEW_CACHE.items() if v.expires_at <= now]
        for k in expired_keys:
            _PREVIEW_CACHE.pop(k, None)
        while len(_PREVIEW_CACHE) >= MAX_CACHED_PREVIEWS:
            oldest_key = next(iter(_PREVIEW_CACHE))
            _PREVIEW_CACHE.pop(oldest_key, None)
        _PREVIEW_CACHE[session.preview_id] = session


def _pop_or_get_preview_session(preview_id: str, *, consume: bool = False) -> CachedTopologyPreview | None:
    now = _utcnow()
    with _PREVIEW_LOCK:
        item = _PREVIEW_CACHE.get(preview_id)
        if item is None:
            return None
        if item.expires_at <= now:
            _PREVIEW_CACHE.pop(preview_id, None)
            return None
        if consume:
            _PREVIEW_CACHE.pop(preview_id, None)
        return item


def _parse_json_str_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(x) for x in parsed if str(x).strip()]
    except json.JSONDecodeError:
        pass
    return []


def compute_upstream_fingerprint(candidates: list[ParsedJysCandidate]) -> str:
    """Deterministic SHA-256 over sorted upstream constituent codes, segments, logic digests & flags."""
    canonical_rows: list[tuple[str, str, str, int, int]] = []
    for c in candidates:
        if c.entity_type != "A_SHARE" or not c.stock_code:
            continue
        logic_norm = " ".join((c.jys_logic or "").split()).strip()
        logic_digest = hashlib.md5(logic_norm.encode("utf-8")).hexdigest()[:12]
        canonical_rows.append(
            (
                c.stock_code,
                (c.sub_segment or "").strip(),
                logic_digest,
                int(c.fake_count),
                int(c.exaggerated_count),
            )
        )
    canonical_rows.sort(key=lambda r: (r[0], r[1]))
    blob = json.dumps(canonical_rows, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def _resolve_or_bind_external_code(
    db: Session,
    theme: Theme,
    *,
    jys_searcher: Callable[[str], list[dict[str, Any]]] | None = None,
    em_searcher: Callable[[str], list[dict[str, Any]]] | None = None,
) -> str:
    if theme.external_code and theme.external_code.strip():
        return theme.external_code.strip()

    norm = normalize_sector_query(theme.name)
    cat_row = db.scalar(
        select(SectorCatalog)
        .where(SectorCatalog.normalized_name == norm, SectorCatalog.external_code.is_not(None))
        .limit(1)
    )
    if cat_row and cat_row.external_code:
        theme.external_code = cat_row.external_code.strip()
        db.commit()
        return theme.external_code

    j_fn = jys_searcher or search_jys_candidates
    try:
        j_found = j_fn(theme.name)
    except Exception as exc:  # noqa: BLE001
        logger.warning("JYS source binding lookup failed for %s: %s", theme.name, exc)
        j_found = []

    for cand in j_found:
        if normalize_sector_query(str(cand.get("name", ""))) == norm and cand.get("code"):
            theme.external_code = str(cand["code"]).strip()
            db.commit()
            return theme.external_code
    if j_found and j_found[0].get("code"):
        theme.external_code = str(j_found[0]["code"]).strip()
        db.commit()
        return theme.external_code

    e_fn = em_searcher or (
        lambda q: search_em_board_candidates(
            q,
            normalize_fn=normalize_sector_query,
            broad_filter_fn=is_broad_hotspot_board,
            min_stocks=3,
        )
    )
    try:
        e_found = e_fn(theme.name)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Eastmoney fallback binding lookup failed for %s: %s", theme.name, exc)
        e_found = []

    if e_found and e_found[0].get("code"):
        theme.external_code = str(e_found[0]["code"]).strip()
        db.commit()
        return theme.external_code

    raise ValueError(f"板块「{theme.name}」未匹配到可用的外部产业链或概念成分源，请使用新增标的或批量导入维护")


def _compute_connected_entity_ids(core_entity_id: int | None, relations: list[ThemeRelation]) -> set[int]:
    if core_entity_id is None:
        return set()
    adj: dict[int, set[int]] = {}
    for rel in relations:
        adj.setdefault(rel.source_entity_id, set()).add(rel.target_entity_id)
        adj.setdefault(rel.target_entity_id, set()).add(rel.source_entity_id)

    visited: set[int] = {core_entity_id}
    q: deque[int] = deque([core_entity_id])
    while q:
        curr = q.popleft()
        for nxt in adj.get(curr, ()):
            if nxt not in visited:
                visited.add(nxt)
                q.append(nxt)
    return visited


def _has_denial_disclosure(upstream_logic: str | None, cached_news_json: str | None) -> bool:
    texts: list[str] = []
    if upstream_logic and upstream_logic.strip():
        texts.append(upstream_logic.strip())
    if cached_news_json:
        try:
            parsed = json.loads(cached_news_json)
            items = parsed.get("items") if isinstance(parsed, dict) else None
            if isinstance(items, list):
                for item in items[:5]:
                    if isinstance(item, dict):
                        blob = f"{item.get('title') or ''} {item.get('summary') or ''}".strip()
                        if blob:
                            texts.append(blob)
        except json.JSONDecodeError:
            pass

    for txt in texts:
        if _DENIAL_DISCLOSURE_RE.search(txt) and not _POSITIVE_COMMERCIAL_RE.search(txt):
            return True
    return False


def _latest_market_map(db: Session, entity_ids: list[int]) -> dict[int, MarketSnapshot]:
    if not entity_ids:
        return {}
    rows = db.scalars(
        select(MarketSnapshot)
        .where(MarketSnapshot.entity_id.in_(entity_ids))
        .order_by(MarketSnapshot.entity_id, MarketSnapshot.trade_date.desc())
    ).all()
    out: dict[int, MarketSnapshot] = {}
    for r in rows:
        if r.entity_id not in out:
            out[r.entity_id] = r
    return out


def _upsert_quote_snapshot(db: Session, entity_id: int, rec: MarketQuoteRecord) -> None:
    close_price = clean_float(rec.close_price, allow_negative=False, allow_zero=False, round_digits=2)
    pct_chg = clean_float(rec.pct_chg, allow_negative=True, round_digits=2)
    total_mv = clean_float(rec.total_mv, allow_negative=False, allow_zero=False, round_digits=2)
    pe_ttm = clean_float(rec.pe_ttm, allow_negative=False, allow_zero=False, round_digits=2)
    pb = clean_float(rec.pb, allow_negative=False, allow_zero=False, round_digits=2)
    turnover_rate = clean_float(rec.turnover_rate, allow_negative=False, allow_zero=True, round_digits=2)
    amount = clean_float(rec.amount, allow_negative=False, allow_zero=True, round_digits=2)
    circ_mv = clean_float(rec.circ_mv, allow_negative=False, allow_zero=False, round_digits=2)

    existing = db.scalar(
        select(MarketSnapshot).where(
            MarketSnapshot.entity_id == entity_id,
            MarketSnapshot.trade_date == rec.trade_date,
        )
    )
    if existing is not None:
        existing.close_price = close_price
        existing.pct_chg = pct_chg
        if total_mv is not None:
            existing.total_mv = total_mv
        existing.pe_ttm = pe_ttm
        existing.pb = pb
        if turnover_rate is not None:
            existing.turnover_rate = turnover_rate
        if amount is not None:
            existing.amount = amount
        if circ_mv is not None:
            existing.circ_mv = circ_mv
        existing.provider_timestamp = rec.provider_timestamp
        existing.is_stale = False
        existing.data_source = rec.data_source
        existing.updated_at = _utcnow()
    else:
        db.add(
            MarketSnapshot(
                entity_id=entity_id,
                trade_date=rec.trade_date,
                close_price=close_price,
                pct_chg=pct_chg,
                total_mv=total_mv,
                pe_ttm=pe_ttm,
                pb=pb,
                turnover_rate=turnover_rate,
                amount=amount,
                circ_mv=circ_mv,
                provider_timestamp=rec.provider_timestamp,
                is_stale=False,
                data_source=rec.data_source,
            )
        )


def build_topology_refresh_preview(
    db: Session,
    theme: Theme,
    *,
    force_compare: bool = False,
    chain_fetcher: Callable[..., dict[str, Any]] | None = None,
    quote_fetcher: Callable[[list[str]], dict[str, MarketQuoteRecord]] | None = None,
) -> TopologyRefreshPreviewOut:
    """Fetch latest upstream constituents, guard against partial drops, and compute 3-way incremental diff."""
    now = _utcnow()
    ext_code = _resolve_or_bind_external_code(db, theme)
    is_concept_source = is_em_board_code(ext_code)
    origin_source_tag = "AUTO_EM" if is_concept_source else "AUTO_JYS"

    try:
        if chain_fetcher is not None:
            raw_payload = chain_fetcher(ext_code, sort_by="turnover", top=None, exclude_fake=False)
        elif is_concept_source:
            raw_payload = fetch_em_board_as_chain_payload(
                ext_code,
                theme.name,
                top=None,
                exclude_fake=False,
            )
        else:
            raw_payload = fetch_jys_by_code(ext_code, sort_by="turnover", top=None, exclude_fake=False)
    except TimeoutError:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.warning("Upstream topology fetch failed for %s (%s): %s", theme.slug, ext_code, exc)
        raise RuntimeError(
            f"拉取「{theme.name}」上游产业链数据受阻：{sanitize_diagnostic_text(exc, max_length=120)}"
        ) from exc

    parsed = parse_jys_payload(
        raw_payload,
        exclude_fake=False,
        skip_non_a_share=True,
        balance_layers=True,
    )

    all_upstream_by_code: dict[str, ParsedJysCandidate] = {}
    valid_upstream_by_code: dict[str, ParsedJysCandidate] = {}
    for cand in parsed.candidates:
        if cand.entity_type != "A_SHARE" or not cand.stock_code:
            continue
        if cand.stock_code not in all_upstream_by_code:
            all_upstream_by_code[cand.stock_code] = cand
        if cand.fake_count <= 0 and cand.stock_code not in valid_upstream_by_code:
            valid_upstream_by_code[cand.stock_code] = cand

    theme_entities = list(
        db.scalars(
            select(ThemeEntity)
            .where(ThemeEntity.theme_id == theme.id)
            .options(
                selectinload(ThemeEntity.entity),
                selectinload(ThemeEntity.layer),
                selectinload(ThemeEntity.products),
                selectinload(ThemeEntity.evidences),
            )
            .order_by(ThemeEntity.id.asc())
        ).all()
    )
    relations = list(
        db.scalars(select(ThemeRelation).where(ThemeRelation.theme_id == theme.id)).all()
    )

    existing_a_share_tes = [te for te in theme_entities if te.entity.entity_type == "A_SHARE" and te.entity.stock_code]
    existing_a_share_count = len(existing_a_share_tes)
    auto_origin_count = sum(1 for te in existing_a_share_tes if te.origin_source in {"AUTO_JYS", "AUTO_EM"})
    valid_upstream_count = len(valid_upstream_by_code)

    # Sanity Drop Guard: never mass-flag nodes stale when upstream returns truncated/empty garbage
    drop_guard_triggered = False
    if valid_upstream_count < 3:
        drop_guard_triggered = True
    elif auto_origin_count >= 10 and valid_upstream_count < max(3, int(auto_origin_count * 0.4)):
        drop_guard_triggered = True
    elif (theme.source_type or "CURATED") == "CURATED" and existing_a_share_count >= 15 and valid_upstream_count < 5:
        drop_guard_triggered = True

    if drop_guard_triggered:
        preview_id = f"topo_guard_{uuid.uuid4().hex[:12]}"
        warn_msg = (
            f"上游本次仅返回 {valid_upstream_count} 家有效标的（存量 {existing_a_share_count} 家），"
            "疑似接口临时限流或分页截断；已自动触发防断崖保护，拦截失活判定以保护当前图谱。"
        )
        return TopologyRefreshPreviewOut(
            preview_id=preview_id,
            decision="SANITY_GUARD_ABORTED",
            theme_slug=theme.slug,
            upstream_count=valid_upstream_count,
            existing_a_share_count=existing_a_share_count,
            unchanged_count=existing_a_share_count,
            sanity_warning=warn_msg,
            checked_at=now,
            message=warn_msg,
        )

    computed_fp = compute_upstream_fingerprint(list(all_upstream_by_code.values()))

    # Preload local zero-network signals: latest market quotes, cached Pre-ST badges, cached news, active theses
    all_entities = [te.entity for te in theme_entities]
    entity_ids = [e.id for e in all_entities]
    market_map = _latest_market_map(db, entity_ids)
    risk_badge_map = compute_cached_risk_badges(db, all_entities, market_map)
    active_thesis_entity_ids = set(
        db.scalars(
            select(InvestmentThesis.entity_id).where(
                InvestmentThesis.theme_id == theme.id,
                InvestmentThesis.status == "ACTIVE",
            )
        ).all()
    )

    existing_codes = {te.entity.stock_code for te in existing_a_share_tes if te.entity.stock_code}
    cached_news_by_code: dict[str, str] = {}
    if existing_codes:
        news_rows = db.scalars(
            select(EntityIntelCache).where(
                EntityIntelCache.stock_code.in_(existing_codes),
                EntityIntelCache.intel_type == "news",
            )
        ).all()
        for nr in news_rows:
            cached_news_by_code[nr.stock_code] = nr.payload_json

    connected_ids = _compute_connected_entity_ids(theme.core_entity_id, relations)

    # Compute 10th-percentile liquidity threshold across non-zero amounts in this theme
    amounts = sorted(
        snap.amount
        for snap in market_map.values()
        if snap.amount is not None and snap.amount > 0
    )
    tail_amount_cutoff = amounts[max(0, int(len(amounts) * 0.1) - 1)] if len(amounts) >= 10 else None

    # ── Branch 1: Stale / Value-Loss Evaluation on Existing Nodes ───────────
    stale_items: list[TopologyStaleItemOut] = []
    for te in theme_entities:
        ent = te.entity
        if ent.entity_type == "CORE_ANCHOR":
            continue

        code = ent.stock_code
        up_any = all_upstream_by_code.get(code) if code else None
        up_valid = valid_upstream_by_code.get(code) if code else None

        # Whitelist protection checks
        locked_fields = set(_parse_json_str_list(te.manual_fields_json)) & LOCKABLE_QUALITATIVE_FIELDS
        protection_reasons: list[str] = []
        if locked_fields:
            protection_reasons.append(f"人工锁定 ({len(locked_fields)}项)")
        if ent.id in active_thesis_entity_ids:
            protection_reasons.append("活跃投资论点跟踪中")
        has_fresh_hard_evidence = any(
            ev.source_type in {"OFFICIAL_PARTNER", "ANNOUNCEMENT"}
            and compute_evidence_freshness(ev.published_date)[0] != "STALE"
            for ev in te.evidences
        )
        if has_fresh_hard_evidence:
            protection_reasons.append("持有近期官方/公告实锤")
        if te.health_status == "VERIFIED_KEEP":
            protection_reasons.append("已人工确认常驻")
        is_protected = len(protection_reasons) > 0

        # 5D staleness signals
        signals: list[TopologyStaleSignalOut] = []
        if up_any is not None and up_any.fake_count > 0:
            signals.append(
                TopologyStaleSignalOut(code="COMMUNITY_FAKE", label="社区辟谣/标假", weight=70, severity="HIGH")
            )

        risk_badge, _ = risk_badge_map.get(ent.id, ("NONE", None))
        if _ST_OR_DELIST_NAME_RE.search(ent.name or "") or risk_badge == "PRE_ST_HIGH":
            signals.append(
                TopologyStaleSignalOut(code="DELIST_OR_ST_RISK", label="退市或ST高危警示", weight=65, severity="HIGH")
            )

        if _has_denial_disclosure(
            up_any.jys_logic if up_any else None,
            cached_news_by_code.get(code) if code else None,
        ):
            signals.append(
                TopologyStaleSignalOut(code="DISCLOSURE_DENIED", label="公开披露/互动易证伪", weight=60, severity="HIGH")
            )

        if (
            ent.entity_type == "A_SHARE"
            and te.origin_source in {"AUTO_JYS", "AUTO_EM"}
            and up_valid is None
            and not (up_any is not None and up_any.fake_count > 0)
        ):
            signals.append(
                TopologyStaleSignalOut(code="SOURCE_DROPPED", label="已移出外部成分库", weight=45, severity="MEDIUM")
            )

        if theme.core_entity_id is not None and ent.id not in connected_ids:
            signals.append(
                TopologyStaleSignalOut(code="TOPOLOGY_ORPHAN", label="传导路径断链孤立", weight=35, severity="MEDIUM")
            )

        if te.evidences and all(
            compute_evidence_freshness(ev.published_date)[0] == "STALE" for ev in te.evidences
        ):
            has_fresh_upstream_logic = bool(
                up_valid
                and up_valid.jys_logic
                and up_valid.evidence_date
                and compute_evidence_freshness(up_valid.evidence_date)[0] != "STALE"
            )
            if not has_fresh_upstream_logic:
                signals.append(
                    TopologyStaleSignalOut(
                        code="ALL_EVIDENCES_STALE",
                        label="证据链超180天老化",
                        weight=30,
                        severity="MEDIUM",
                    )
                )

        effective_exag = max(te.jys_exaggerated_count, up_any.exaggerated_count if up_any else 0)
        if effective_exag > 0:
            signals.append(
                TopologyStaleSignalOut(
                    code="EXAGGERATED_SPIKE",
                    label=f"社区质疑夸大({effective_exag})",
                    weight=25,
                    severity="LOW",
                )
            )

        snap = market_map.get(ent.id)
        if (
            te.status_tier == "ELASTIC"
            and tail_amount_cutoff is not None
            and snap is not None
            and snap.amount is not None
            and snap.amount <= tail_amount_cutoff
        ):
            signals.append(
                TopologyStaleSignalOut(code="TAIL_LIQUIDITY", label="边缘低流动性", weight=10, severity="LOW")
            )

        score = sum(s.weight for s in signals)
        has_high_signal = any(s.severity == "HIGH" for s in signals)

        if score >= STALE_SCORE_THRESHOLD or has_high_signal:
            # Respect VERIFIED_KEEP silence unless a new HIGH-severity hard risk emerged
            if te.health_status == "VERIFIED_KEEP" and not has_high_signal:
                continue
            rec_action = "KEEP" if is_protected else "DEMOTE"
            stale_items.append(
                TopologyStaleItemOut(
                    entity_id=ent.id,
                    stock_code=ent.stock_code,
                    name=ent.name,
                    layer_code=te.layer.code,
                    sub_segment=te.sub_segment,
                    status_tier=te.status_tier,
                    credibility=te.credibility,
                    origin_source=te.origin_source,
                    staleness_score=score,
                    signals=signals,
                    is_protected=is_protected,
                    protection_reasons=protection_reasons,
                    recommended_action=rec_action,  # type: ignore[arg-type]
                )
            )

    stale_items.sort(key=lambda x: (1 if x.is_protected else 0, -x.staleness_score, x.stock_code or ""))
    stale_entity_ids = {item.entity_id for item in stale_items}

    # ── Branch 2: Added Candidates (Delta Quote Enrichment + Smart Tiering) ─
    raw_added_cands = [
        cand
        for code, cand in valid_upstream_by_code.items()
        if code not in existing_codes
    ]

    prefetched_quotes: dict[str, MarketQuoteRecord] = {}
    payload_quotes = raw_payload.get("_prefetched_quotes") if isinstance(raw_payload, dict) else None
    if isinstance(payload_quotes, dict):
        for k, v in payload_quotes.items():
            if isinstance(v, MarketQuoteRecord):
                prefetched_quotes[k] = v

    missing_quote_codes = [
        c.stock_code
        for c in raw_added_cands
        if c.stock_code and c.stock_code not in prefetched_quotes
    ]
    if missing_quote_codes:
        q_fn = quote_fetcher or (lambda codes: TencentQuoteMarketProvider().fetch_quotes(codes))
        try:
            fetched = q_fn(missing_quote_codes)
            prefetched_quotes.update(fetched)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Delta quote enrichment skipped gracefully during topology preview: %s", exc)

    for cand in raw_added_cands:
        if not cand.stock_code:
            continue
        q_rec = prefetched_quotes.get(cand.stock_code)
        if q_rec is not None:
            if cand.total_mv_yi is None and q_rec.total_mv is not None:
                cand.total_mv_yi = q_rec.total_mv
            if cand.turnover_yi is None and q_rec.amount is not None:
                cand.turnover_yi = q_rec.amount

    tier_map = _assign_smart_status_tiers(list(valid_upstream_by_code.values()))
    STATUS_ORDER = {"CORE_LEADER": 0, "KEY_PLAYER": 1, "ELASTIC": 2}
    raw_added_cands.sort(
        key=lambda c: (
            STATUS_ORDER.get(tier_map.get(c.stock_code or "", "KEY_PLAYER"), 9),
            -(c.relevance_weight or 50),
            -(c.turnover_yi or 0.0),
            c.stock_code or "",
        )
    )

    auto_check_budget = (
        max(10, LARGE_THEME_AUTO_CHECK_CAP - existing_a_share_count)
        if (existing_a_share_count + len(raw_added_cands)) > 80
        else len(raw_added_cands)
    )

    added_candidates: list[TopologyAddedItemOut] = []
    for idx, cand in enumerate(raw_added_cands):
        assert cand.stock_code is not None
        q_rec = prefetched_quotes.get(cand.stock_code)
        assigned_tier = tier_map.get(cand.stock_code, "KEY_PLAYER")
        rel_tier = cand.relation_tier or ("DIRECT" if cand.layer_code in {"upstream", "midstream"} else "INDIRECT")
        if cand.relation_type in {"DIRECT_SUPPLY", "INDIRECT_SUPPLY", "EQUITY", "ECOSYSTEM"}:
            rel_type = cand.relation_type
        else:
            rel_type = "ECOSYSTEM" if cand.layer_code == "downstream" else "DIRECT_SUPPLY"
        clean_logic = (cand.jys_logic or "").strip()
        logic_summary = (
            clean_logic
            if clean_logic
            else f"归属{theme.name}产业链「{cand.sub_segment}」环节核心参与者。"
        )
        ev_date = (
            cand.evidence_date
            if is_concept_source
            else (cand.evidence_date or now.strftime("%Y-%m-%d"))
        )
        added_candidates.append(
            TopologyAddedItemOut(
                stock_code=cand.stock_code,
                name=normalize_stock_name(cand.name) or cand.name,
                industry=cand.industry or cand.sub_segment,
                layer_code=cand.layer_code,  # type: ignore[arg-type]
                sub_segment=cand.sub_segment,
                relation_tier=rel_tier,  # type: ignore[arg-type]
                status_tier=assigned_tier,  # type: ignore[arg-type]
                credibility=cand.credibility,  # type: ignore[arg-type]
                relation_type=rel_type,  # type: ignore[arg-type]
                logic_summary=logic_summary,
                evidence_source_type=cand.evidence_source_type or "JYS_CHAIN",
                evidence_date=ev_date,
                exaggerated_count=cand.exaggerated_count,
                total_mv=clean_float(q_rec.total_mv if q_rec else cand.total_mv_yi, allow_negative=False, round_digits=2),
                pct_chg=clean_float(q_rec.pct_chg if q_rec else None, allow_negative=True, round_digits=2),
                turnover_yi=clean_float(
                    q_rec.amount if (q_rec and q_rec.amount is not None) else cand.turnover_yi,
                    allow_negative=False,
                    round_digits=2,
                ),
                default_checked=idx < auto_check_budget,
            )
        )

    # ── Branch 3: Incremental Updates on Matched Existing Nodes ─────────────
    updated_items: list[TopologyUpdatedItemOut] = []
    for te in existing_a_share_tes:
        ent = te.entity
        if not ent.stock_code or ent.id in stale_entity_ids:
            continue
        cand = valid_upstream_by_code.get(ent.stock_code)
        if cand is None:
            continue

        locked = set(_parse_json_str_list(te.manual_fields_json)) & LOCKABLE_QUALITATIVE_FIELDS
        updated_fields: list[str] = []
        skipped_locked: list[str] = []
        summary_parts: list[str] = []

        new_ev_title: str | None = None
        new_ev_excerpt: str | None = None
        new_ev_date: str | None = None
        new_ev_source: str | None = None

        clean_logic = " ".join((cand.jys_logic or "").split()).strip()
        existing_logic = " ".join((te.jys_logic or "").split()).strip()
        existing_excerpt_prefixes = {
            " ".join((ev.excerpt or "").split()).strip()[:72]
            for ev in te.evidences
            if ev.excerpt
        }

        if len(clean_logic) >= 12 and clean_logic != existing_logic and clean_logic[:72] not in existing_excerpt_prefixes:
            cand_date = cand.evidence_date or now.strftime("%Y-%m-%d")
            new_ev_source = cand.evidence_source_type or ("ANNOUNCEMENT" if is_concept_source else "JYS_CHAIN")
            new_ev_title = f"{theme.name}增量线索更新（{cand.sub_segment} · {cand_date}）"
            new_ev_excerpt = clean_logic[:360]
            new_ev_date = cand_date
            updated_fields.append("evidences")
            summary_parts.append("追加最新披露证据")

            # Auto-origin nodes also refresh tech_barrier_md unless locked; curated SEED/MANUAL keep prose intact
            if te.origin_source in {"AUTO_JYS", "AUTO_EM"}:
                if "tech_barrier_md" in locked:
                    skipped_locked.append("tech_barrier_md")
                elif clean_logic != (te.tech_barrier_md or "").strip():
                    updated_fields.append("tech_barrier_md")
                    summary_parts.append("同步最新产业链逻辑描述")

        if cand.exaggerated_count != te.jys_exaggerated_count:
            updated_fields.append("jys_exaggerated_count")
            if cand.exaggerated_count > 0 and te.credibility != "UNVERIFIED":
                if "credibility" in locked:
                    skipped_locked.append("credibility")
                else:
                    updated_fields.append("credibility")
                    summary_parts.append("可信度随夸大质疑调整为待验证")
            else:
                summary_parts.append(f"更新社区夸大标记({te.jys_exaggerated_count}→{cand.exaggerated_count})")

        if updated_fields:
            updated_items.append(
                TopologyUpdatedItemOut(
                    entity_id=ent.id,
                    stock_code=ent.stock_code,
                    name=ent.name,
                    sub_segment=te.sub_segment,
                    origin_source=te.origin_source,
                    new_evidence_title=new_ev_title,
                    new_evidence_excerpt=new_ev_excerpt,
                    new_evidence_date=new_ev_date,
                    new_evidence_source_type=new_ev_source,
                    updated_fields=updated_fields,
                    skipped_locked_fields=skipped_locked,
                    change_summary="；".join(summary_parts) or "同步增量线索",
                )
            )

    # ── Fast Short-Circuit when Fingerprint Matches & Zero Actionable Diffs ─
    no_diffs = not added_candidates and not updated_items and not stale_items
    if (not force_compare and theme.topology_fingerprint == computed_fp and no_diffs) or no_diffs:
        theme.topology_fingerprint = computed_fp
        theme.last_topology_check_at = now
        for te in existing_a_share_tes:
            if te.entity.stock_code in valid_upstream_by_code:
                te.last_seen_in_source_at = now
        db.commit()
        return TopologyRefreshPreviewOut(
            preview_id=f"topo_noop_{uuid.uuid4().hex[:12]}",
            decision="UP_TO_DATE",
            theme_slug=theme.slug,
            upstream_count=valid_upstream_count,
            existing_a_share_count=existing_a_share_count,
            unchanged_count=existing_a_share_count,
            checked_at=now,
            message=f"「{theme.name}」当前图谱结构与上游最新成分完全一致，且存量节点健康无失活项",
        )

    preview_id = f"topo_prev_{uuid.uuid4().hex[:12]}"
    _store_preview_session(
        CachedTopologyPreview(
            preview_id=preview_id,
            theme_id=theme.id,
            theme_slug=theme.slug,
            computed_fingerprint=computed_fp,
            origin_source_tag=origin_source_tag,
            checked_at=now,
            expires_at=now + timedelta(minutes=PREVIEW_TTL_MINUTES),
            upstream_seen_codes=set(valid_upstream_by_code.keys()),
            added_by_code={item.stock_code: item for item in added_candidates},
            updated_by_entity_id={item.entity_id: item for item in updated_items},
            stale_by_entity_id={item.entity_id: item for item in stale_items},
            prefetched_quotes=prefetched_quotes,
        )
    )

    # Do NOT advance theme.last_topology_check_at while unapplied diffs remain pending;
    # last_topology_check_at only updates on verified UP_TO_DATE or atomic commit.

    unchanged_count = max(0, existing_a_share_count - len(updated_items) - len(stale_items))
    return TopologyRefreshPreviewOut(
        preview_id=preview_id,
        decision="HAS_DIFF",
        theme_slug=theme.slug,
        upstream_count=valid_upstream_count,
        existing_a_share_count=existing_a_share_count,
        unchanged_count=unchanged_count,
        added_candidates=added_candidates,
        updated_items=updated_items,
        stale_items=stale_items,
        checked_at=now,
        message=(
            f"增量比对完成：发现新增候选 {len(added_candidates)} 家，"
            f"线索更新 {len(updated_items)} 家，疑似失活复核 {len(stale_items)} 家"
        ),
    )


def _heal_orphan_nodes_in_theme(db: Session, theme: Theme) -> int:
    """Clean dangling edges and wire fallback anchor edges for any disconnected surviving nodes."""
    if theme.core_entity_id is None:
        return 0

    remaining_tes = list(
        db.scalars(
            select(ThemeEntity)
            .where(ThemeEntity.theme_id == theme.id)
            .options(selectinload(ThemeEntity.layer))
        ).all()
    )
    member_ids = {te.entity_id for te in remaining_tes}
    if theme.core_entity_id not in member_ids:
        return 0

    relations = list(
        db.scalars(select(ThemeRelation).where(ThemeRelation.theme_id == theme.id)).all()
    )
    valid_relations: list[ThemeRelation] = []
    for rel in relations:
        if rel.source_entity_id not in member_ids or rel.target_entity_id not in member_ids:
            db.delete(rel)
        else:
            valid_relations.append(rel)
    db.flush()

    connected = _compute_connected_entity_ids(theme.core_entity_id, valid_relations)
    healed = 0
    for te in remaining_tes:
        if te.entity_id == theme.core_entity_id or te.entity_id in connected:
            continue
        layer_code = te.layer.code if te.layer else "midstream"
        if layer_code == "downstream":
            src_id, dst_id, rel_type = theme.core_entity_id, te.entity_id, "ECOSYSTEM"
        else:
            rel_type = (
                "EQUITY"
                if te.relation_tier == "EQUITY"
                else "INDIRECT_SUPPLY"
                if te.relation_tier == "INDIRECT"
                else "DIRECT_SUPPLY"
            )
            src_id, dst_id = te.entity_id, theme.core_entity_id

        dup = db.scalar(
            select(ThemeRelation).where(
                ThemeRelation.theme_id == theme.id,
                ThemeRelation.source_entity_id == src_id,
                ThemeRelation.target_entity_id == dst_id,
                ThemeRelation.relation_type == rel_type,
            )
        )
        if dup is None:
            db.add(
                ThemeRelation(
                    theme_id=theme.id,
                    source_entity_id=src_id,
                    target_entity_id=dst_id,
                    relation_type=rel_type,
                    edge_label=te.sub_segment[:24],
                    strength="CORE" if te.status_tier == "CORE_LEADER" else "NORMAL",
                )
            )
            healed += 1
    db.flush()
    return healed


def commit_topology_refresh(
    db: Session,
    theme: Theme,
    payload: TopologyRefreshCommitIn,
) -> TopologyRefreshCommitOut:
    """Atomically apply user-reviewed incremental additions, non-locked updates, and staleness actions."""
    preview = _pop_or_get_preview_session(payload.preview_id, consume=False)
    if preview is None or preview.theme_slug != theme.slug:
        raise ValueError("该次拓扑比对预览已过期或已提交，请重新发起增量比对")

    now = _utcnow()
    layer_by_code = {
        layer.code: layer
        for layer in db.scalars(select(ThemeLayer).where(ThemeLayer.theme_id == theme.id)).all()
    }
    if not layer_by_code:
        raise ValueError("当前主题缺少标准分层结构，无法执行增量提交")

    existing_tes = list(
        db.scalars(
            select(ThemeEntity)
            .where(ThemeEntity.theme_id == theme.id)
            .options(
                selectinload(ThemeEntity.entity),
                selectinload(ThemeEntity.evidences),
            )
        ).all()
    )
    te_by_entity_id = {te.entity_id: te for te in existing_tes}
    existing_codes = {te.entity.stock_code for te in existing_tes if te.entity.stock_code}

    added_count = 0
    updated_count = 0
    demoted_count = 0
    removed_count = 0
    verified_keep_count = 0
    persisted_quotes_count = 0

    stale_action_map = {item.entity_id: item.action for item in payload.stale_actions}

    # 1. Refresh last_seen_in_source_at & auto-recover previously STALE nodes that returned healthy
    for te in existing_tes:
        code = te.entity.stock_code
        if code and code in preview.upstream_seen_codes:
            te.last_seen_in_source_at = now
            if te.health_status in {"STALE", "WATCH"} and te.entity_id not in preview.stale_by_entity_id:
                te.health_status = "HEALTHY"
                te.health_reasons_json = "[]"

    # 2. Insert user-approved Added Candidates + reuse prefetched quotes
    for add_req in payload.accept_added:
        code = add_req.stock_code.strip()
        cand = preview.added_by_code.get(code)
        if cand is None or code in existing_codes:
            continue

        target_layer_code = add_req.layer_code or cand.layer_code
        layer = layer_by_code.get(target_layer_code) or next(iter(layer_by_code.values()))
        target_seg = (add_req.sub_segment or cand.sub_segment).strip() or cand.sub_segment
        target_tier = add_req.status_tier or cand.status_tier

        ent = db.scalar(select(Entity).where(Entity.stock_code == code))
        if ent is None:
            ent = Entity(
                entity_type="A_SHARE",
                stock_code=code,
                name=cand.name,
                industry=cand.industry,
            )
            db.add(ent)
            db.flush()
        elif cand.industry and not ent.industry:
            ent.industry = cand.industry

        if ent.id in te_by_entity_id:
            continue

        moat_tags = [target_seg]
        if target_tier == "CORE_LEADER":
            moat_tags.append("赛道代表标的")
        elif cand.relation_tier == "EQUITY":
            moat_tags.append("股权关联")

        te = ThemeEntity(
            theme_id=theme.id,
            entity_id=ent.id,
            layer_id=layer.id,
            sub_segment=target_seg,
            relation_tier=cand.relation_tier,
            status_tier=target_tier,
            credibility=cand.credibility,
            moat_tags_json=json.dumps(moat_tags, ensure_ascii=False),
            tech_barrier_md=cand.logic_summary,
            revenue_exposure=f"归属「{target_seg}」环节，具体占比可结合定期报告内联精修。",
            jys_logic=cand.logic_summary,
            jys_exaggerated_count=cand.exaggerated_count,
            origin_source=preview.origin_source_tag,
            last_seen_in_source_at=now,
            health_status="HEALTHY",
            health_reasons_json="[]",
        )
        db.add(te)
        db.flush()

        db.add(
            SuppliedProduct(
                theme_entity_id=te.id,
                product_name=f"{target_seg}相关产品/服务",
                target_customer=theme.name,
                market_share="细分环节参与者（可结合研报内联完善）",
                description=cand.logic_summary[:280],
            )
        )
        db.add(
            ResearchEvidence(
                theme_entity_id=te.id,
                source_type=cand.evidence_source_type,
                title=f"{theme.name}增量收录：{target_seg}",
                url=None,
                excerpt=cand.logic_summary[:360],
                published_date=cand.evidence_date,
            )
        )

        if theme.core_entity_id and theme.core_entity_id != ent.id:
            rel_type = cand.relation_type
            if target_layer_code == "downstream" and rel_type == "ECOSYSTEM":
                src_id, dst_id = theme.core_entity_id, ent.id
            else:
                if target_layer_code == "downstream" and rel_type == "DIRECT_SUPPLY":
                    rel_type = "ECOSYSTEM"
                    src_id, dst_id = theme.core_entity_id, ent.id
                else:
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
                        edge_label=target_seg[:24],
                        strength="CORE" if target_tier == "CORE_LEADER" else "NORMAL",
                    )
                )

        q_rec = preview.prefetched_quotes.get(code)
        if q_rec is not None:
            _upsert_quote_snapshot(db, ent.id, q_rec)
            persisted_quotes_count += 1

        existing_codes.add(code)
        te_by_entity_id[ent.id] = te
        added_count += 1

    # 3. Apply non-locked Incremental Updates on Existing Nodes
    for entity_id in set(payload.accept_updated_entity_ids):
        upd = preview.updated_by_entity_id.get(entity_id)
        te = te_by_entity_id.get(entity_id)
        if upd is None or te is None:
            continue

        locked = set(_parse_json_str_list(te.manual_fields_json)) & LOCKABLE_QUALITATIVE_FIELDS
        changed = False

        if upd.new_evidence_title and upd.new_evidence_excerpt:
            existing_titles = {ev.title.strip() for ev in te.evidences}
            if upd.new_evidence_title not in existing_titles:
                te.evidences.append(
                    ResearchEvidence(
                        source_type=upd.new_evidence_source_type or "JYS_CHAIN",
                        title=upd.new_evidence_title,
                        url=None,
                        excerpt=upd.new_evidence_excerpt,
                        published_date=upd.new_evidence_date,
                    )
                )
                te.jys_logic = upd.new_evidence_excerpt
                changed = True

        if (
            "tech_barrier_md" in upd.updated_fields
            and "tech_barrier_md" not in locked
            and upd.new_evidence_excerpt
        ):
            te.tech_barrier_md = upd.new_evidence_excerpt
            changed = True

        if "jys_exaggerated_count" in upd.updated_fields:
            if "credibility" in upd.updated_fields and "credibility" not in locked:
                te.credibility = "UNVERIFIED"
            changed = True

        if changed:
            te.updated_at = now
            updated_count += 1

    # 4. Apply user-reviewed Staleness Actions (Conservative protection)
    for entity_id, action in stale_action_map.items():
        stale_meta = preview.stale_by_entity_id.get(entity_id)
        te = te_by_entity_id.get(entity_id)
        if stale_meta is None or te is None or te.entity_id == theme.core_entity_id:
            continue

        reason_labels = [s.label for s in stale_meta.signals]
        locked = set(_parse_json_str_list(te.manual_fields_json)) & LOCKABLE_QUALITATIVE_FIELDS

        if action == "VERIFY_KEEP":
            te.health_status = "VERIFIED_KEEP"
            te.health_reasons_json = "[]"
            te.updated_at = now
            verified_keep_count += 1
        elif action == "KEEP":
            if te.health_status != "VERIFIED_KEEP":
                te.health_status = "WATCH"
                te.health_reasons_json = json.dumps(reason_labels, ensure_ascii=False)
        elif action == "DEMOTE":
            if "status_tier" not in locked:
                te.status_tier = "ELASTIC"
            if "credibility" not in locked:
                te.credibility = "UNVERIFIED"
            te.health_status = "STALE"
            te.health_reasons_json = json.dumps(reason_labels, ensure_ascii=False)
            te.updated_at = now
            demoted_count += 1
        elif action == "REMOVE":
            db.execute(
                delete(ThemeRelation).where(
                    ThemeRelation.theme_id == theme.id,
                    (ThemeRelation.source_entity_id == entity_id)
                    | (ThemeRelation.target_entity_id == entity_id),
                )
            )
            db.delete(te)
            te_by_entity_id.pop(entity_id, None)
            removed_count += 1

    db.flush()

    # 5. Self-heal any disconnected surviving nodes so 0-orphan invariant holds
    healed_edges_count = _heal_orphan_nodes_in_theme(db, theme)

    # 6. Update theme timestamps, fingerprint & SyncLog within the same transaction
    theme.topology_fingerprint = preview.computed_fingerprint
    theme.last_topology_check_at = now
    any_change = (added_count + updated_count + demoted_count + removed_count + verified_keep_count) > 0
    if any_change:
        touch_theme_topology(theme, now)
    elif theme.topology_updated_at is None:
        theme.topology_updated_at = theme.updated_at or now

    summary_msg = (
        f"拓扑增量更新完成：新增 {added_count} 家，更新线索 {updated_count} 家，"
        f"降级沉底 {demoted_count} 家，移出 {removed_count} 家"
        + (f"，确认常驻 {verified_keep_count} 家" if verified_keep_count else "")
        + (f"，自愈补边 {healed_edges_count} 条" if healed_edges_count else "")
    )
    db.add(
        SyncLog(
            sync_type="TOPOLOGY_REFRESH",
            status="SUCCESS",
            total_count=added_count + updated_count + demoted_count + removed_count + verified_keep_count,
            success_count=added_count + updated_count + demoted_count + removed_count + verified_keep_count,
            failed_items_json="[]",
            provider_used=preview.origin_source_tag.lower(),
            started_at=preview.checked_at,
            finished_at=now,
            message=summary_msg,
        )
    )
    db.commit()
    db.refresh(theme)

    # Consume preview token so accidental double-click cannot re-run stale mutations
    _pop_or_get_preview_session(payload.preview_id, consume=True)

    return TopologyRefreshCommitOut(
        theme_slug=theme.slug,
        added_count=added_count,
        updated_count=updated_count,
        demoted_count=demoted_count,
        removed_count=removed_count,
        verified_keep_count=verified_keep_count,
        healed_edges_count=healed_edges_count,
        persisted_quotes_count=persisted_quotes_count,
        topology_updated_at=theme.topology_updated_at or now,
        message=summary_msg,
    )


def patch_theme_entity_health(
    db: Session,
    theme: Theme,
    entity_id: int,
    target_status: str,
) -> EntityHealthPatchOut:
    """Allow user to acknowledge a STALE/WATCH warning in the drawer and mark node VERIFIED_KEEP or HEALTHY."""
    te = db.scalar(
        select(ThemeEntity).where(ThemeEntity.theme_id == theme.id, ThemeEntity.entity_id == entity_id)
    )
    if te is None:
        raise KeyError(f"Entity {entity_id} not found in theme '{theme.slug}'")

    now = _utcnow()
    te.health_status = target_status
    te.health_reasons_json = "[]"
    te.updated_at = now
    touch_theme_topology(theme, now)
    db.commit()

    label = "已确认该标的常驻有效，后续拓扑刷新免除失活打扰" if target_status == "VERIFIED_KEEP" else "已恢复该标的为健康状态"
    return EntityHealthPatchOut(
        entity_id=entity_id,
        health_status=target_status,  # type: ignore[arg-type]
        health_reasons=[],
        topology_updated_at=theme.topology_updated_at,
        message=label,
    )
