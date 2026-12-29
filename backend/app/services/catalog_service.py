"""Multi-channel fused sector catalog, L1/L2/L3 anti-abuse preflight, and auto theme generation."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta, timezone
import hashlib
import json
import logging
import re
import threading
import time
from typing import Any, Callable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import cn_data_network_context, is_pytest_running
from ..database import SessionLocal
from ..models import (
    CatalogMeta,
    Entity,
    FinancialReport,
    MarketSnapshot,
    ResearchEvidence,
    SectorCatalog,
    SectorSearchCache,
    SuppliedProduct,
    SyncLog,
    Theme,
    ThemeEntity,
    ThemeLayer,
    ThemeRelation,
)
from ..schemas import (
    CatalogListOut,
    CatalogRefreshOut,
    CatalogSectorOut,
    PreflightCandidateOut,
    PreflightResponseOut,
    ThemeDeleteOut,
    ThemeGenerateOut,
    ThemeSummaryOut,
)
from .board_fallback import (
    fetch_em_board_as_chain_payload,
    is_em_board_code,
    search_em_board_candidates,
)
from .data_providers import MarketQuoteRecord, clean_float
from .jys_adapter import (
    ParsedJysCandidate,
    fetch_jys_by_code,
    fetch_jys_hot_sectors,
    parse_jys_payload,
    search_jys_candidates,
)
from .sync_service import SyncInProgressError, sync_market_snapshots

logger = logging.getLogger(__name__)

# Anti-abuse guardrails (docs/SPEC.md Section 7)
MIN_QUERY_LEN = 2
MAX_QUERY_LEN = 16
SEARCH_CACHE_TTL_MINUTES = 10
RATE_LIMIT_MAX_CALLS = 5
RATE_LIMIT_WINDOW_SECONDS = 60
CATALOG_TTL_DAYS = 7
LARGE_SECTOR_THRESHOLD = 80
LARGE_SECTOR_RECOMMENDED_LIMIT = 60
MIN_VALID_A_SHARES = 3

_CATALOG_REFRESH_LOCK = threading.Lock()
_CATALOG_REFRESHING = False
_GENERATE_LOCK = threading.Lock()
_RATE_LIMIT_LOCK = threading.Lock()
_REMOTE_SEARCH_TIMESTAMPS: deque[float] = deque()

_SUFFIX_RE = re.compile(r"(概念股|产业链|产业|概念|板块|主题|行业|龙头)+$")
_PUNCT_SPACE_RE = re.compile(r"[\s\-_/·•,，。、!！?？:：;；'\"“”‘’()（）\[\]【】{}]+")
_VALID_CHARS_RE = re.compile(r"^[\u4e00-\u9fffA-Za-z0-9+\-&·.\s]+$")
_ONLY_DIGITS_OR_SYMBOLS_RE = re.compile(r"^[0-9+\-&·.\s]+$")
_REPEATED_CHAR_RE = re.compile(r"^(.)\1{2,}$")
_KEYBOARD_MASH_SET = {
    "asdf",
    "asdfg",
    "asdfgh",
    "qwer",
    "qwert",
    "qwerty",
    "zxcv",
    "zxcvb",
    "test",
    "testing",
    "demo",
    "hello",
    "hi",
    "abc",
    "abcd",
    "abcde",
    "xxx",
    "xxxx",
    "null",
    "none",
    "undefined",
    "admin",
    "123",
    "1234",
    "12345",
    "123456",
}
_CHITCHAT_PATTERNS = (
    "你好",
    "您好",
    "谢谢",
    "再见",
    "哈哈",
    "呵呵",
    "嘿嘿",
    "今天",
    "明天",
    "昨天",
    "天气",
    "吃什么",
    "午饭",
    "晚饭",
    "早餐",
    "帮我",
    "请问",
    "怎么买",
    "买什么",
    "推荐",
    "多少钱",
    "为什么",
    "能不能",
    "可以吗",
    "是不是",
    "随便",
    "测试",
    "乱输",
    "无关",
    "打酱油",
    "不知道",
    "周杰伦",
    "奶茶",
    "电影",
)
_QUESTION_ENDING_RE = re.compile(r"[吗呢吧呀啊嘛？?]$")

# Broad / style / regional / technical pseudo-boards excluded from sector_catalog
# (borrowed & tuned from daily_stock_analysis/data_provider/board_rankings.py)
_BROAD_BOARD_KEYWORDS: tuple[str, ...] = (
    "融资融券",
    "深股通",
    "沪股通",
    "陆股通",
    "转融券",
    "昨日",
    "连板",
    "涨停",
    "跌停",
    "机构重仓",
    "社保重仓",
    "基金重仓",
    "富时罗素",
    "富时概念",
    "MSCI",
    "标普",
    "标准普尔",
    "深成500",
    "沪深300",
    "HS300_",
    "中证500",
    "中证1000",
    "上证50",
    "上证180",
    "深证100",
    "创业板综",
    "证金",
    "QFII",
    "预增",
    "预盈",
    "预亏",
    "亏损",
    "ST板块",
    "低价股",
    "高价股",
    "百元股",
    "破净",
    "破发",
    "破增发",
    "小盘股",
    "中盘股",
    "微盘股",
    "次新股",
    "超跌",
    "趋势股",
    "高股息",
    "广东板块",
    "江苏板块",
    "浙江板块",
    "上海板块",
    "北京板块",
    "深圳特区",
    "雄安",
    "央国企",
    "国企改革",
    "专精特新",
    "北交所概念",
    "其他",
    "Ⅱ",
    "Ⅲ",
)


def is_broad_hotspot_board(name: str) -> bool:
    """Return True for non-supply-chain broad/style/regional boards that pollute catalog search."""
    cleaned = (name or "").strip()
    if not cleaned:
        return True
    return any(kw in cleaned for kw in _BROAD_BOARD_KEYWORDS)


class GenerationInProgressError(RuntimeError):
    """Raised when another theme generation job is already active."""


class CatalogRefreshInProgressError(RuntimeError):
    """Raised when a catalog refresh is already running."""


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def reset_rate_limiter_for_tests() -> None:
    with _RATE_LIMIT_LOCK:
        _REMOTE_SEARCH_TIMESTAMPS.clear()


def is_catalog_refreshing() -> bool:
    return _CATALOG_REFRESHING


def normalize_sector_query(raw: str) -> str:
    """Normalize query for dedup/cache: trim, remove punctuation/spaces, strip generic sector suffixes."""
    cleaned = _PUNCT_SPACE_RE.sub("", (raw or "").strip()).lower()
    stripped = _SUFFIX_RE.sub("", cleaned)
    return stripped if len(stripped) >= 2 else cleaned


def validate_sector_query(raw: str) -> tuple[bool, str, str]:
    """L1 instant zero-network input guard. Returns (ok, normalized_query, reject_reason)."""
    text = (raw or "").strip()
    if not text:
        return False, "", "请输入想要研究的板块或概念名称（如：网络安全、固态电池）"

    compact = _PUNCT_SPACE_RE.sub("", text)
    if len(compact) < MIN_QUERY_LEN:
        return False, compact.lower(), f"输入过短，请至少输入 {MIN_QUERY_LEN} 个有效字符（如：液冷、光刻机）"
    if len(compact) > MAX_QUERY_LEN:
        return False, compact.lower(), f"输入过长（最多 {MAX_QUERY_LEN} 字），请精简为核心板块或概念词"

    if not _VALID_CHARS_RE.match(text):
        return False, compact.lower(), "包含无效特殊字符，请仅输入中文、英文或数字组合的板块名称"

    if _ONLY_DIGITS_OR_SYMBOLS_RE.match(compact):
        return False, compact.lower(), "纯数字或符号不是有效产业链板块，请输入具体行业或概念名称"

    lower_compact = compact.lower()
    if _REPEATED_CHAR_RE.match(lower_compact) or len(set(lower_compact)) == 1:
        return False, lower_compact, "检测到无意义重复字符，请输入真实的行业或概念名称"

    if lower_compact in _KEYBOARD_MASH_SET:
        return False, lower_compact, "检测到测试或无意义输入，请直接选择下方热门板块或输入真实概念词"

    if "?" in text or "？" in text or _QUESTION_ENDING_RE.search(text):
        return False, lower_compact, "请直接输入行业或概念短语（如「网络安全」），无需输入口语问句"

    if any(pat in text for pat in _CHITCHAT_PATTERNS):
        return False, lower_compact, "输入内容与投研产业链板块无关，请从推荐列表点选或输入标准行业/概念词"

    # Reject pure lowercase consonant mash of length >= 5 (e.g. "qwrty", "zxcvb")
    if re.fullmatch(r"[a-z]{5,}", lower_compact) and not any(v in lower_compact for v in "aeiou"):
        return False, lower_compact, "输入似乎为无意义字母组合，请输入真实板块或概念名称"

    stripped_stem = _SUFFIX_RE.sub("", lower_compact)
    if len(stripped_stem) < MIN_QUERY_LEN:
        return False, stripped_stem, "请补充具体行业前缀，不要仅输入「概念 / 板块 / 产业链」等泛词"

    normalized = normalize_sector_query(text)
    return True, normalized, ""


def _check_and_record_rate_limit() -> tuple[bool, int]:
    """Sliding window rate limit for remote lookups: max 5 calls per 60 seconds."""
    now = time.monotonic()
    with _RATE_LIMIT_LOCK:
        while _REMOTE_SEARCH_TIMESTAMPS and (now - _REMOTE_SEARCH_TIMESTAMPS[0]) >= RATE_LIMIT_WINDOW_SECONDS:
            _REMOTE_SEARCH_TIMESTAMPS.popleft()
        if len(_REMOTE_SEARCH_TIMESTAMPS) >= RATE_LIMIT_MAX_CALLS:
            retry_after = max(1, int(RATE_LIMIT_WINDOW_SECONDS - (now - _REMOTE_SEARCH_TIMESTAMPS[0])))
            return False, retry_after
        _REMOTE_SEARCH_TIMESTAMPS.append(now)
        return True, 0


def build_theme_summary(db: Session, theme: Theme) -> ThemeSummaryOut:
    """Build enriched ThemeSummaryOut with segment count, top core leaders, and per-theme sync time."""
    members = db.execute(
        select(Entity.entity_type, func.count(ThemeEntity.id))
        .join(ThemeEntity, ThemeEntity.entity_id == Entity.id)
        .where(ThemeEntity.theme_id == theme.id)
        .group_by(Entity.entity_type)
    ).all()
    total = sum(count for _, count in members)
    a_share = sum(count for etype, count in members if etype == "A_SHARE")

    seg_count = (
        db.scalar(
            select(func.count(func.distinct(ThemeEntity.sub_segment)))
            .join(Entity, Entity.id == ThemeEntity.entity_id)
            .where(ThemeEntity.theme_id == theme.id, Entity.entity_type != "CORE_ANCHOR")
        )
        or 0
    )

    leader_rows = db.execute(
        select(Entity.name)
        .join(ThemeEntity, ThemeEntity.entity_id == Entity.id)
        .where(
            ThemeEntity.theme_id == theme.id,
            Entity.entity_type == "A_SHARE",
            ThemeEntity.status_tier == "CORE_LEADER",
        )
        .order_by(ThemeEntity.id.asc())
        .limit(3)
    ).all()
    core_leaders = [row[0] for row in leader_rows]
    if not core_leaders:
        fallback_rows = db.execute(
            select(Entity.name)
            .join(ThemeEntity, ThemeEntity.entity_id == Entity.id)
            .where(ThemeEntity.theme_id == theme.id, Entity.entity_type == "A_SHARE")
            .order_by(ThemeEntity.id.asc())
            .limit(3)
        ).all()
        core_leaders = [row[0] for row in fallback_rows]

    last_market_sync_at = db.scalar(
        select(func.max(MarketSnapshot.updated_at))
        .join(ThemeEntity, ThemeEntity.entity_id == MarketSnapshot.entity_id)
        .where(ThemeEntity.theme_id == theme.id)
    )

    last_financial_sync_at = db.scalar(
        select(func.max(FinancialReport.updated_at))
        .join(ThemeEntity, ThemeEntity.entity_id == FinancialReport.entity_id)
        .where(ThemeEntity.theme_id == theme.id)
    )

    has_fin_a_share_count = (
        db.scalar(
            select(func.count(func.distinct(ThemeEntity.entity_id)))
            .join(Entity, Entity.id == ThemeEntity.entity_id)
            .join(FinancialReport, FinancialReport.entity_id == Entity.id)
            .where(ThemeEntity.theme_id == theme.id, Entity.entity_type == "A_SHARE")
        )
        or 0
    )
    missing_financials_count = max(0, a_share - int(has_fin_a_share_count))

    stale_count = (
        db.scalar(
            select(func.count(ThemeEntity.id)).where(
                ThemeEntity.theme_id == theme.id,
                ThemeEntity.health_status == "STALE",
            )
        )
        or 0
    )

    effective_topo_updated = theme.topology_updated_at or theme.updated_at or theme.created_at

    return ThemeSummaryOut(
        id=theme.id,
        slug=theme.slug,
        name=theme.name,
        description=theme.description,
        core_entity_id=theme.core_entity_id,
        catalyst_summary=theme.catalyst_summary,
        source_type=theme.source_type or "CURATED",
        external_code=theme.external_code,
        entity_count=total,
        a_share_count=a_share,
        segment_count=seg_count,
        stale_count=stale_count,
        missing_financials_count=missing_financials_count,
        core_leaders=core_leaders,
        last_market_sync_at=_ensure_utc(last_market_sync_at),
        last_financial_sync_at=_ensure_utc(last_financial_sync_at),
        topology_updated_at=_ensure_utc(effective_topo_updated),
        last_topology_check_at=_ensure_utc(theme.last_topology_check_at),
        updated_at=_ensure_utc(theme.updated_at),
    )


def _find_existing_theme(
    db: Session,
    *,
    normalized_query: str = "",
    external_code: str | None = None,
) -> Theme | None:
    themes = list(db.scalars(select(Theme).order_by(Theme.id.asc())).all())
    if external_code:
        for t in themes:
            if t.external_code and t.external_code == external_code:
                return t
    if not normalized_query:
        return None
    for t in themes:
        norm_name = normalize_sector_query(t.name)
        if normalized_query == norm_name or normalized_query == t.slug.lower():
            return t
    # Alias / containment check for meaningful terms (>= 2 chars, e.g. "昇腾" -> "华为昇腾", "华为昇腾超节点" -> "华为昇腾")
    if len(normalized_query) >= 2:
        for t in themes:
            norm_name = normalize_sector_query(t.name)
            if len(norm_name) >= 2 and (normalized_query in norm_name or norm_name in normalized_query):
                return t
    return None


def _fetch_ths_boards() -> list[tuple[str, str]]:
    """Fetch THS standard industries + concepts via AkShare. Returns [(name, category)]."""
    import akshare as ak

    rows: list[tuple[str, str]] = []
    with cn_data_network_context():
        try:
            ind_df = ak.stock_board_industry_summary_ths()
            col = "板块" if "板块" in ind_df.columns else ind_df.columns[1]
            for val in ind_df[col].dropna().tolist():
                name = str(val).strip()
                if name:
                    rows.append((name, "INDUSTRY"))
        except Exception as exc:
            logger.warning("Industry directory channel failed: %s", exc)

        try:
            con_df = ak.stock_board_concept_name_ths()
            col = "name" if "name" in con_df.columns else con_df.columns[0]
            for val in con_df[col].dropna().tolist():
                name = str(val).strip()
                if name:
                    rows.append((name, "CONCEPT"))
        except Exception as exc:
            logger.warning("Concept directory channel failed: %s", exc)
    return rows


def _upsert_catalog_entry(
    db: Session,
    *,
    name: str,
    category: str,
    is_hot: bool = False,
    hot_rank: int | None = None,
    external_code: str | None = None,
    stock_count: int | None = None,
    status: str = "AVAILABLE",
) -> SectorCatalog:
    clean_name = name.strip()
    norm = normalize_sector_query(clean_name)
    existing = db.scalar(select(SectorCatalog).where(SectorCatalog.name == clean_name))
    if existing is None and norm:
        existing = db.scalar(select(SectorCatalog).where(SectorCatalog.normalized_name == norm))

    if existing is None:
        row = SectorCatalog(
            name=clean_name,
            normalized_name=norm or clean_name.lower(),
            category=category,
            is_hot=is_hot,
            hot_rank=hot_rank,
            external_code=external_code,
            stock_count=stock_count,
            status=status,
        )
        db.add(row)
        db.flush()
        return row

    if is_hot:
        existing.is_hot = True
        if hot_rank is not None and (existing.hot_rank is None or hot_rank < existing.hot_rank):
            existing.hot_rank = hot_rank
    if external_code:
        existing.external_code = external_code
    if stock_count is not None:
        existing.stock_count = stock_count
    if status == "AVAILABLE":
        existing.status = "AVAILABLE"
    elif status == "UNSUPPORTED" and not existing.external_code:
        existing.status = "UNSUPPORTED"
    # Keep INDUSTRY/CONCEPT classification if already set; otherwise upgrade from DISCOVERED
    if existing.category == "DISCOVERED" and category in {"INDUSTRY", "CONCEPT", "HOT", "FORWARD"}:
        existing.category = category
    existing.updated_at = _utcnow()
    db.flush()
    return existing


def refresh_sector_catalog(
    db: Session,
    *,
    board_fetcher: Callable[[], list[tuple[str, str]]] | None = None,
    hot_fetcher: Callable[[bool], list[dict[str, Any]]] | None = None,
) -> CatalogRefreshOut:
    """Fuse multi-channel industry/concept directories and hot/forward rankings into sector_catalog."""
    global _CATALOG_REFRESHING
    if not _CATALOG_REFRESH_LOCK.acquire(blocking=False):
        raise CatalogRefreshInProgressError("板块目录正在刷新中，请稍候")

    _CATALOG_REFRESHING = True
    try:
        fetch_boards = board_fetcher or _fetch_ths_boards
        fetch_hot = hot_fetcher or (lambda fwd: fetch_jys_hot_sectors(forward_looking=fwd))

        boards: list[tuple[str, str]] = []
        try:
            boards = fetch_boards()
        except Exception as exc:
            logger.warning("Fused catalog board channel failed: %s", exc)

        hot_list: list[dict[str, Any]] = []
        forward_list: list[dict[str, Any]] = []
        try:
            hot_list = fetch_hot(False)
        except Exception as exc:
            logger.warning("Fused catalog hot channel failed: %s", exc)
        try:
            forward_list = fetch_hot(True)
        except Exception as exc:
            logger.warning("Fused catalog forward channel failed: %s", exc)

        # Reset previous hot flags only when we obtained fresh hot items
        if hot_list or forward_list:
            for item in db.scalars(select(SectorCatalog).where(SectorCatalog.is_hot.is_(True))).all():
                item.is_hot = False
                item.hot_rank = None

        existing_theme_norms = {normalize_sector_query(t.name) for t in db.scalars(select(Theme)).all()}

        # Prune previously stored broad/style pseudo-boards unless already linked to a generated Theme
        for existing_row in db.scalars(select(SectorCatalog)).all():
            if is_broad_hotspot_board(existing_row.name) and existing_row.normalized_name not in existing_theme_norms:
                db.delete(existing_row)
        db.flush()

        for b_name, b_cat in boards:
            if is_broad_hotspot_board(b_name) and normalize_sector_query(b_name) not in existing_theme_norms:
                continue
            _upsert_catalog_entry(db, name=b_name, category=b_cat)

        rank_cursor = 1
        for h in hot_list:
            if is_broad_hotspot_board(h["name"]) and normalize_sector_query(h["name"]) not in existing_theme_norms:
                continue
            _upsert_catalog_entry(
                db,
                name=h["name"],
                category="HOT",
                is_hot=True,
                hot_rank=rank_cursor,
                external_code=h.get("code"),
                stock_count=h.get("stock_count"),
                status="AVAILABLE",
            )
            rank_cursor += 1
        for f in forward_list:
            if is_broad_hotspot_board(f["name"]) and normalize_sector_query(f["name"]) not in existing_theme_norms:
                continue
            _upsert_catalog_entry(
                db,
                name=f["name"],
                category="FORWARD",
                is_hot=True,
                hot_rank=rank_cursor,
                external_code=f.get("code"),
                stock_count=f.get("stock_count"),
                status="AVAILABLE",
            )
            rank_cursor += 1

        # Always ensure existing curated/auto themes are represented in catalog
        for th in db.scalars(select(Theme)).all():
            _upsert_catalog_entry(
                db,
                name=th.name,
                category="CONCEPT",
                external_code=th.external_code,
                status="AVAILABLE",
            )

        now = _utcnow()
        meta = db.get(CatalogMeta, "last_refreshed_at")
        if meta is None:
            meta = CatalogMeta(key="last_refreshed_at", value=now.isoformat())
            db.add(meta)
        else:
            meta.value = now.isoformat()
            meta.updated_at = now
        db.commit()

        total_count = db.scalar(select(func.count(SectorCatalog.id))) or 0
        hot_count = db.scalar(select(func.count(SectorCatalog.id)).where(SectorCatalog.is_hot.is_(True))) or 0
        status = "SUCCESS" if (boards or hot_list or forward_list) else "PARTIAL"
        msg = f"板块库已更新：共收录 {total_count} 个标准板块与热门概念（含 {hot_count} 个热点推荐）"
        return CatalogRefreshOut(
            status=status,
            total_count=total_count,
            hot_count=hot_count,
            message=msg,
            last_refreshed_at=now,
        )
    finally:
        _CATALOG_REFRESHING = False
        _CATALOG_REFRESH_LOCK.release()


def _get_catalog_last_refreshed(db: Session) -> datetime | None:
    meta = db.get(CatalogMeta, "last_refreshed_at")
    if meta is None or not meta.value:
        return None
    try:
        return _ensure_utc(datetime.fromisoformat(meta.value))
    except ValueError:
        return None


def ensure_catalog_fresh_async() -> None:
    """Kick off non-blocking background refresh on app startup if catalog is empty or > 7 days old."""
    if is_pytest_running():
        return

    def _worker() -> None:
        try:
            with SessionLocal() as db:
                count = db.scalar(select(func.count(SectorCatalog.id))) or 0
                last_dt = _get_catalog_last_refreshed(db)
                needs_refresh = count == 0 or last_dt is None or (_utcnow() - last_dt) > timedelta(days=CATALOG_TTL_DAYS)
                if not needs_refresh:
                    return
                logger.info("Starting background fused sector catalog refresh (current_count=%d)...", count)
                res = refresh_sector_catalog(db)
                logger.info("Background sector catalog refresh finished: %s", res.message)
        except CatalogRefreshInProgressError:
            pass
        except Exception as exc:
            logger.warning("Background sector catalog refresh failed gracefully: %s", exc)

    threading.Thread(target=_worker, name="catalog-init-refresh", daemon=True).start()


def list_catalog_sectors(db: Session, query: str | None = None, limit: int = 80) -> CatalogListOut:
    """Return local fused catalog items (optionally filtered) and hot quick-pick items."""
    themes = list(db.scalars(select(Theme)).all())
    slug_by_code = {t.external_code: t.slug for t in themes if t.external_code}
    slug_by_norm = {normalize_sector_query(t.name): t.slug for t in themes}

    def _match_slug(row: SectorCatalog) -> str | None:
        if row.external_code and row.external_code in slug_by_code:
            return slug_by_code[row.external_code]
        if row.normalized_name in slug_by_norm:
            return slug_by_norm[row.normalized_name]
        for norm_t, slug in slug_by_norm.items():
            if len(norm_t) >= 2 and (norm_t in row.normalized_name or row.normalized_name in norm_t):
                return slug
        return None

    def _to_out(row: SectorCatalog) -> CatalogSectorOut:
        return CatalogSectorOut(
            id=row.id,
            name=row.name,
            category=row.category,
            is_hot=row.is_hot,
            hot_rank=row.hot_rank,
            has_direct_code=bool(row.external_code),
            stock_count=row.stock_count,
            status=row.status,
            existing_theme_slug=_match_slug(row),
        )

    total_count = db.scalar(select(func.count(SectorCatalog.id))) or 0
    hot_rows = list(
        db.scalars(
            select(SectorCatalog)
            .where(SectorCatalog.is_hot.is_(True))
            .order_by(SectorCatalog.hot_rank.asc().nulls_last(), SectorCatalog.id.asc())
            .limit(24)
        ).all()
    )

    stmt = select(SectorCatalog)
    if query and query.strip():
        q = query.strip()
        norm_q = normalize_sector_query(q)
        stmt = stmt.where(
            (SectorCatalog.name.ilike(f"%{q}%"))
            | (SectorCatalog.normalized_name.ilike(f"%{norm_q}%"))
        )
    stmt = stmt.order_by(
        SectorCatalog.is_hot.desc(),
        SectorCatalog.hot_rank.asc().nulls_last(),
        SectorCatalog.external_code.is_not(None).desc(),
        SectorCatalog.id.asc(),
    ).limit(max(1, min(limit, 600)))

    rows = list(db.scalars(stmt).all())
    return CatalogListOut(
        items=[_to_out(r) for r in rows],
        hot_items=[_to_out(r) for r in hot_rows],
        total_count=total_count,
        last_refreshed_at=_get_catalog_last_refreshed(db),
        is_refreshing=_CATALOG_REFRESHING,
    )


def _decorate_candidates(db: Session, raw_candidates: list[dict[str, Any]]) -> list[PreflightCandidateOut]:
    out: list[PreflightCandidateOut] = []
    for item in raw_candidates:
        code = str(item.get("code") or "").strip()
        name = str(item.get("name") or "").strip()
        if not code or not name:
            continue
        cnt = item.get("stock_count")
        stock_count = int(cnt) if isinstance(cnt, int) else None
        existing = _find_existing_theme(
            db,
            normalized_query=normalize_sector_query(name),
            external_code=code,
        )
        is_large = stock_count is not None and stock_count > LARGE_SECTOR_THRESHOLD
        out.append(
            PreflightCandidateOut(
                code=code,
                name=name,
                stock_count=stock_count,
                existing_theme_slug=existing.slug if existing else None,
                is_large=is_large,
                recommended_limit=LARGE_SECTOR_RECOMMENDED_LIMIT if is_large else None,
            )
        )
    return out


def preflight_sector(
    db: Session,
    *,
    query: str,
    catalog_id: int | None = None,
    force_remote: bool = False,
    remote_searcher: Callable[[str], list[dict[str, Any]]] | None = None,
    fallback_searcher: Callable[[str], list[dict[str, Any]]] | None = None,
) -> PreflightResponseOut:
    """3-layer anti-abuse preflight before any heavy theme creation."""
    catalog_row: SectorCatalog | None = db.get(SectorCatalog, catalog_id) if catalog_id else None
    effective_query = catalog_row.name if catalog_row is not None else query

    # L1: Instant local validation
    ok, normalized, reject_reason = validate_sector_query(effective_query)
    if not ok:
        return PreflightResponseOut(
            decision="REJECTED",
            normalized_query=normalized,
            reason=reject_reason,
        )

    # L1: Dedup against already-generated themes (by external_code or normalized alias)
    existing = _find_existing_theme(
        db,
        normalized_query=normalized,
        external_code=catalog_row.external_code if catalog_row else None,
    )
    if existing is not None:
        return PreflightResponseOut(
            decision="EXISTING",
            normalized_query=normalized,
            reason=f"「{existing.name}」板块已生成，可直接点击进入查看",
            existing_theme=build_theme_summary(db, existing),
            from_cache=True,
        )

    # L1.5: Direct hit from catalog entry with known code or unsupported marker
    if catalog_row is None:
        catalog_row = db.scalar(
            select(SectorCatalog).where(
                (SectorCatalog.name == effective_query.strip()) | (SectorCatalog.normalized_name == normalized)
            )
        )
    if catalog_row is not None:
        if catalog_row.status == "UNSUPPORTED" and not force_remote:
            return PreflightResponseOut(
                decision="REJECTED",
                normalized_query=normalized,
                reason=f"「{catalog_row.name}」暂未匹配到完整产业链结构，建议改选其他热门板块",
                from_cache=True,
            )
        if catalog_row.external_code:
            cand = _decorate_candidates(
                db,
                [
                    {
                        "code": catalog_row.external_code,
                        "name": catalog_row.name,
                        "stock_count": catalog_row.stock_count,
                    }
                ],
            )
            return PreflightResponseOut(
                decision="CANDIDATES",
                normalized_query=normalized,
                reason="已匹配标准产业链，确认后即可生成图谱",
                candidates=cand,
                from_cache=True,
            )

    # L1.5: Persistent 10-minute positive/negative search cache
    now = _utcnow()
    cache_row = db.scalar(select(SectorSearchCache).where(SectorSearchCache.normalized_query == normalized))
    if cache_row is not None and _ensure_utc(cache_row.expires_at) is not None and _ensure_utc(cache_row.expires_at) > now:  # type: ignore[operator]
        if not cache_row.has_results:
            return PreflightResponseOut(
                decision="REJECTED",
                normalized_query=normalized,
                reason=f"近期已核验「{effective_query.strip()}」无匹配产业链，请换一个规范行业或概念词",
                from_cache=True,
            )
        try:
            cached_raw = json.loads(cache_row.candidates_json)
        except json.JSONDecodeError:
            cached_raw = []
        decorated = _decorate_candidates(db, cached_raw)
        if decorated:
            return PreflightResponseOut(
                decision="CANDIDATES",
                normalized_query=normalized,
                reason=f"命中 {len(decorated)} 个相关产业链候选，请选择一项确认生成",
                candidates=decorated,
                from_cache=True,
            )

    # If user hasn't explicitly chosen a catalog entry or requested remote lookup, ask for explicit confirmation
    if not force_remote and catalog_id is None:
        return PreflightResponseOut(
            decision="NEED_REMOTE",
            normalized_query=normalized,
            reason=f"本地目录未直接匹配「{effective_query.strip()}」，可点击「联网检索产业链」进行核验",
        )

    # L2: Sliding-window rate limit before invoking remote lookup
    allowed, retry_after = _check_and_record_rate_limit()
    if not allowed:
        return PreflightResponseOut(
            decision="RATE_LIMITED",
            normalized_query=normalized,
            reason=f"检索过于频繁，请 {retry_after} 秒后再试（每分钟最多 {RATE_LIMIT_MAX_CALLS} 次联网检索）",
        )

    searcher = remote_searcher or search_jys_candidates
    stripped_query = _SUFFIX_RE.sub("", effective_query.strip()).strip()
    found: list[dict[str, Any]] = []
    primary_exc: Exception | None = None
    try:
        found = searcher(effective_query.strip())
        if not found and stripped_query and stripped_query != effective_query.strip() and len(stripped_query) >= MIN_QUERY_LEN:
            found = searcher(stripped_query)
    except Exception as exc:  # noqa: BLE001
        primary_exc = exc
        logger.warning("Primary chain preflight search failed for %r: %s", effective_query, exc)

    # Dual-source fallback: when primary chain library doesn't index an emerging concept (e.g. DeepSeek概念),
    # fall back to standard concept/industry board discovery so users can still build a real constituent graph.
    fallback_exc: Exception | None = None
    if not found:
        fb = fallback_searcher
        if fb is None and remote_searcher is None:
            fb = lambda q: search_em_board_candidates(
                q,
                normalize_fn=normalize_sector_query,
                broad_filter_fn=is_broad_hotspot_board,
                min_stocks=MIN_VALID_A_SHARES,
            )
        if fb is not None:
            try:
                found = fb(effective_query.strip())
            except Exception as fb_exc:  # noqa: BLE001
                fallback_exc = fb_exc
                logger.warning("Fallback board search failed for %r: %s", effective_query, fb_exc)

    # Do NOT poison the 10-minute negative cache or mark UNSUPPORTED on transient network/proxy failures
    if not found and (primary_exc is not None or fallback_exc is not None):
        err_obj = primary_exc or fallback_exc
        if isinstance(err_obj, TimeoutError):
            return PreflightResponseOut(
                decision="REJECTED",
                normalized_query=normalized,
                reason=str(err_obj),
            )
        return PreflightResponseOut(
            decision="REJECTED",
            normalized_query=normalized,
            reason="联网检索暂时受网络波动影响，请稍后重试",
        )

    expires_at = now + timedelta(minutes=SEARCH_CACHE_TTL_MINUTES)
    if cache_row is None:
        cache_row = SectorSearchCache(
            normalized_query=normalized,
            raw_query=effective_query.strip()[:120],
            has_results=bool(found),
            candidates_json=json.dumps(found, ensure_ascii=False),
            expires_at=expires_at,
        )
        db.add(cache_row)
    else:
        cache_row.raw_query = effective_query.strip()[:120]
        cache_row.has_results = bool(found)
        cache_row.candidates_json = json.dumps(found, ensure_ascii=False)
        cache_row.expires_at = expires_at
        cache_row.updated_at = now

    if not found:
        if catalog_row is not None and not catalog_row.external_code:
            catalog_row.status = "UNSUPPORTED"
            catalog_row.updated_at = now
        db.commit()
        return PreflightResponseOut(
            decision="REJECTED",
            normalized_query=normalized,
            reason=f"未检索到与「{effective_query.strip()}」对应的有效 A 股产业链，请调整关键词或选择热门板块",
            from_cache=False,
        )

    # Persist discovered candidates back into sector_catalog so future lookups are 0ms
    for cand_item in found[:10]:
        _upsert_catalog_entry(
            db,
            name=cand_item["name"],
            category="DISCOVERED",
            external_code=cand_item["code"],
            stock_count=cand_item.get("stock_count"),
            status="AVAILABLE",
        )
    if catalog_row is not None and not catalog_row.external_code:
        # Link the exact top match back to the clicked standard board if names closely match
        top_match = found[0]
        if normalize_sector_query(top_match["name"]) == normalized:
            catalog_row.external_code = top_match["code"]
            if top_match.get("stock_count") is not None:
                catalog_row.stock_count = top_match["stock_count"]
            catalog_row.status = "AVAILABLE"

    db.commit()
    decorated = _decorate_candidates(db, found)
    return PreflightResponseOut(
        decision="CANDIDATES",
        normalized_query=normalized,
        reason=f"已匹配 {len(decorated)} 个真实产业链候选，请选择一项确认生成图谱",
        candidates=decorated,
        from_cache=False,
    )


def _make_theme_slug(code: str, name: str, db: Session) -> str:
    safe_code = re.sub(r"[^a-z0-9]+", "-", code.lower()).strip("-")
    if safe_code:
        base = f"sector-{safe_code}"
    else:
        digest = hashlib.md5(name.encode("utf-8")).hexdigest()[:8]
        base = f"sector-{digest}"
    candidate = base
    suffix = 2
    while db.scalar(select(Theme.id).where(Theme.slug == candidate)) is not None:
        candidate = f"{base}-{suffix}"
        suffix += 1
    return candidate


def _assign_smart_status_tiers(candidates: list[ParsedJysCandidate]) -> dict[str, str]:
    """Assign CORE_LEADER / KEY_PLAYER / ELASTIC using relevance weight, market cap & liquidity."""
    a_shares = [c for c in candidates if c.entity_type == "A_SHARE" and c.stock_code]
    by_seg: dict[str, list[ParsedJysCandidate]] = {}
    for c in a_shares:
        by_seg.setdefault(c.sub_segment, []).append(c)

    def _leader_score(item: ParsedJysCandidate) -> float:
        mv_pts = min((item.total_mv_yi or 0.0) / 80.0, 32.0)
        to_pts = min(item.turnover_yi or 0.0, 40.0) * 0.55
        return item.relevance_weight * 1.15 + mv_pts + to_pts

    # Prioritize high-relevance core supply-chain segments before equity/internal segments
    seg_items = sorted(
        by_seg.items(),
        key=lambda kv: (
            1 if all(x.force_elastic or x.relation_tier == "EQUITY" for x in kv[1]) else 0,
            -max((x.relevance_weight for x in kv[1]), default=50),
            -len(kv[1]),
            kv[0],
        ),
    )
    max_leaders = max(3, min(10, max(1, round(len(a_shares) * 0.16))))
    tiers: dict[str, str] = {}
    leaders_assigned = 0

    for _seg, group in seg_items:
        ranked = sorted(
            group,
            key=lambda item: (
                1 if (item.force_elastic or item.credibility == "UNVERIFIED" or item.exaggerated_count > 0) else 0,
                -_leader_score(item),
                -len(item.jys_logic or ""),
                item.stock_code or "",
            ),
        )
        for idx, item in enumerate(ranked):
            assert item.stock_code is not None
            if item.force_elastic or item.credibility == "UNVERIFIED" or item.exaggerated_count > 0:
                tiers[item.stock_code] = "ELASTIC"
            elif (
                idx == 0
                and leaders_assigned < max_leaders
                and item.relation_tier != "EQUITY"
                and (len(group) >= 2 or len(seg_items) <= 4)
            ):
                tiers[item.stock_code] = "CORE_LEADER"
                leaders_assigned += 1
            else:
                tiers[item.stock_code] = "KEY_PLAYER"

    # Guarantee at least 1 CORE_LEADER if there are non-elastic verified/high stocks
    if leaders_assigned == 0 and a_shares:
        best = sorted(
            a_shares,
            key=lambda item: (
                1 if (item.force_elastic or item.credibility == "UNVERIFIED") else 0,
                -_leader_score(item),
            ),
        )[0]
        if best.stock_code and not best.force_elastic:
            tiers[best.stock_code] = "CORE_LEADER"
    return tiers


def _persist_prefetched_market_quotes(
    db: Session,
    prefetched: dict[str, MarketQuoteRecord],
    code_to_entity: dict[str, Entity],
) -> tuple[str, str]:
    """Persist freshly fetched Tencent quotes from concept fallback directly into MarketSnapshot + SyncLog."""
    started_at = _utcnow()
    total = len(code_to_entity)
    success = 0
    failed: list[str] = []

    for code, ent in code_to_entity.items():
        rec = prefetched.get(code)
        if rec is None:
            failed.append(code)
            continue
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
                MarketSnapshot.entity_id == ent.id,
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
                    entity_id=ent.id,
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
        success += 1

    status = "SUCCESS" if success == total else ("PARTIAL" if success > 0 else "FAILED")
    msg = (
        f"成功同步 {success}/{total} 家 A 股行情与估值（复用实时腾讯行情）"
        if status == "SUCCESS"
        else f"部分同步完成：{success}/{total} 成功，{len(failed)} 家待重试"
    )
    db.add(
        SyncLog(
            sync_type="MARKET",
            status=status,
            total_count=total,
            success_count=success,
            failed_items_json=json.dumps(failed, ensure_ascii=False),
            provider_used="tencent_qt",
            started_at=started_at,
            finished_at=_utcnow(),
            message=msg,
        )
    )
    db.commit()
    return status, msg


def generate_theme_from_candidate(
    db: Session,
    *,
    code: str,
    name: str,
    max_stocks: int | None = None,
    sync_market: bool = True,
    chain_fetcher: Callable[..., dict[str, Any]] | None = None,
) -> ThemeGenerateOut:
    """Create a full multi-layer theme graph from a verified candidate, then auto-sync its market quotes."""
    if not _GENERATE_LOCK.acquire(blocking=False):
        raise GenerationInProgressError("当前已有板块正在生成中，请等待本次完成后再试")

    try:
        clean_code = code.strip()
        clean_name = name.strip()
        existing = _find_existing_theme(
            db,
            normalized_query=normalize_sector_query(clean_name),
            external_code=clean_code,
        )
        if existing is not None:
            raise ValueError(f"板块「{existing.name}」已存在，请直接进入查看")

        if chain_fetcher is not None:
            payload = chain_fetcher(clean_code, sort_by="turnover", top=max_stocks, exclude_fake=True)
        elif is_em_board_code(clean_code):
            payload = fetch_em_board_as_chain_payload(
                clean_code,
                clean_name,
                top=max_stocks,
                exclude_fake=True,
            )
        else:
            payload = fetch_jys_by_code(clean_code, sort_by="turnover", top=max_stocks, exclude_fake=True)
        parsed = parse_jys_payload(
            payload,
            exclude_fake=True,
            skip_non_a_share=True,
            balance_layers=True,
        )

        a_shares = [c for c in parsed.candidates if c.entity_type == "A_SHARE" and c.stock_code]
        if len(a_shares) < MIN_VALID_A_SHARES:
            raise ValueError(
                f"「{clean_name}」过滤后仅剩 {len(a_shares)} 家有效 A 股（低于最低要求 {MIN_VALID_A_SHARES} 家），已取消建图"
            )

        if max_stocks is not None and len(a_shares) > max_stocks:
            a_shares = a_shares[:max_stocks]

        # Extract concise theme display title & segment summary
        seg_names: list[str] = []
        for c in a_shares:
            if c.sub_segment not in seg_names:
                seg_names.append(c.sub_segment)

        slug = _make_theme_slug(clean_code, clean_name, db)
        top_segs_str = "、".join(seg_names[:4])
        is_concept_fallback = is_em_board_code(clean_code)
        gen_now = _utcnow()
        auto_origin_tag = "AUTO_EM" if is_concept_fallback else "AUTO_JYS"
        theme = Theme(
            slug=slug,
            name=clean_name,
            description=(
                f"{clean_name}概念成分与行业分层图谱，覆盖 {len(seg_names)} 个核心行业环节与 {len(a_shares)} 家相关 A 股标的。"
                if is_concept_fallback
                else f"{clean_name}产业链投研图谱，覆盖 {len(seg_names)} 个核心细分赛道与 {len(a_shares)} 家相关 A 股标的。"
            ),
            catalyst_summary=(
                f"基于概念成分按申万行业智能归类至{top_segs_str}等环节，建议结合公告与研报内联补充深度供应链壁垒。"
                if is_concept_fallback
                else f"聚焦{top_segs_str}等核心环节，支持按需补充个股深度壁垒与财报数据。"
            ),
            source_type="AUTO",
            external_code=clean_code,
            topology_updated_at=gen_now,
            last_topology_check_at=gen_now,
        )
        db.add(theme)
        db.flush()

        # Create 3 standard universal layers
        layer_defs = [
            ("upstream", "上游：核心材料与关键部件", 1),
            ("midstream", f"中游：{clean_name}核心环节与产品", 2),
            ("downstream", "下游：应用场景与运营服务", 3),
        ]
        layer_by_code: dict[str, ThemeLayer] = {}
        for l_code, l_name, sort_order in layer_defs:
            layer = ThemeLayer(theme_id=theme.id, code=l_code, name=l_name, sort_order=sort_order)
            db.add(layer)
            db.flush()
            layer_by_code[l_code] = layer

        # Create Core Anchor for this theme
        anchor = Entity(
            entity_type="CORE_ANCHOR",
            stock_code=None,
            name=clean_name,
            industry=f"{clean_name}核心产业链",
        )
        db.add(anchor)
        db.flush()
        theme.core_entity_id = anchor.id

        db.add(
            ThemeEntity(
                theme_id=theme.id,
                entity_id=anchor.id,
                layer_id=layer_by_code["midstream"].id,
                sub_segment="核心锚点",
                relation_tier="CORE",
                status_tier="CORE_LEADER",
                credibility="CONFIRMED",
                moat_tags_json=json.dumps(["产业链核心", f"{len(seg_names)} 大环节"], ensure_ascii=False),
                tech_barrier_md=f"{clean_name}产业链核心枢纽节点，贯通上游关键供给、中游核心产品与下游应用场景。",
                revenue_exposure="产业链中枢锚点",
            )
        )
        db.flush()

        status_tiers = _assign_smart_status_tiers(a_shares)
        created_edges: set[tuple[int, int, str]] = set()
        code_to_entity: dict[str, Entity] = {}

        for cand in a_shares:
            assert cand.stock_code is not None
            ent = db.scalar(select(Entity).where(Entity.stock_code == cand.stock_code))
            if ent is None:
                ent = Entity(
                    entity_type="A_SHARE",
                    stock_code=cand.stock_code,
                    name=cand.name,
                    industry=cand.industry or cand.sub_segment,
                )
                db.add(ent)
                db.flush()
            elif cand.industry and not ent.industry:
                ent.industry = cand.industry
            code_to_entity[cand.stock_code] = ent

            tier = status_tiers.get(cand.stock_code, "KEY_PLAYER")
            rel_tier = cand.relation_tier or ("DIRECT" if cand.layer_code in {"upstream", "midstream"} else "INDIRECT")
            moat_tags = [cand.sub_segment]
            if tier == "CORE_LEADER":
                moat_tags.append("赛道代表标的")
            elif rel_tier == "EQUITY":
                moat_tags.append("股权关联")
            elif cand.force_elastic:
                moat_tags.append("内部应用探索")

            clean_logic = (cand.jys_logic or "").strip()
            barrier_text = (
                clean_logic
                if clean_logic
                else f"归属{clean_name}产业链「{cand.sub_segment}」环节，建议结合定期报告持续补充细分份额与技术壁垒。"
            )
            te = ThemeEntity(
                theme_id=theme.id,
                entity_id=ent.id,
                layer_id=layer_by_code[cand.layer_code].id,
                sub_segment=cand.sub_segment,
                relation_tier=rel_tier,
                status_tier=tier,
                credibility=cand.credibility,
                moat_tags_json=json.dumps(moat_tags, ensure_ascii=False),
                tech_barrier_md=barrier_text,
                revenue_exposure=f"归属「{cand.sub_segment}」环节，具体占比可结合年报或内联编辑补充。",
                jys_logic=clean_logic or None,
                jys_exaggerated_count=cand.exaggerated_count,
                origin_source=auto_origin_tag,
                last_seen_in_source_at=gen_now,
                health_status="HEALTHY",
                health_reasons_json="[]",
            )
            db.add(te)
            db.flush()

            db.add(
                SuppliedProduct(
                    theme_entity_id=te.id,
                    product_name=f"{cand.sub_segment}相关产品/服务",
                    target_customer=clean_name,
                    market_share="细分环节参与者（可结合研报内联完善）",
                    description=barrier_text[:280],
                )
            )
            ev_source = cand.evidence_source_type or "JYS_CHAIN"
            ev_date = (
                cand.evidence_date
                if is_concept_fallback
                else (cand.evidence_date or _utcnow().strftime("%Y-%m-%d"))
            )
            db.add(
                ResearchEvidence(
                    theme_entity_id=te.id,
                    source_type=ev_source,
                    title=f"{clean_name}产业链归属：{cand.sub_segment}",
                    url=None,
                    excerpt=barrier_text[:360],
                    published_date=ev_date,
                )
            )

            # Wire relation to core anchor cleanly by semantic relation_type & layer flow
            if cand.relation_type in {"DIRECT_SUPPLY", "INDIRECT_SUPPLY", "EQUITY", "ECOSYSTEM"}:
                rel_type = cand.relation_type
            else:
                rel_type = "ECOSYSTEM" if cand.layer_code == "downstream" else "DIRECT_SUPPLY"
            if cand.layer_code == "downstream" and rel_type == "ECOSYSTEM":
                src_id, dst_id = anchor.id, ent.id
            else:
                src_id, dst_id = ent.id, anchor.id
            edge_key = (src_id, dst_id, rel_type)
            if edge_key not in created_edges:
                created_edges.add(edge_key)
                db.add(
                    ThemeRelation(
                        theme_id=theme.id,
                        source_entity_id=src_id,
                        target_entity_id=dst_id,
                        relation_type=rel_type,
                        edge_label=cand.sub_segment[:24],
                        strength="CORE" if tier == "CORE_LEADER" else "NORMAL",
                    )
                )

        _upsert_catalog_entry(
            db,
            name=clean_name,
            category="DISCOVERED",
            external_code=clean_code,
            stock_count=len(a_shares),
            status="AVAILABLE",
        )
        db.commit()

        # Post-create: reuse prefetched live Tencent quotes when available (>=90% coverage),
        # otherwise auto-sync market quotes ONLY for this new theme
        market_status = "SKIPPED"
        market_msg = "已按配置跳过自动行情同步"
        if sync_market:
            prefetched_raw = payload.get("_prefetched_quotes") if isinstance(payload, dict) else None
            prefetched_valid = (
                {
                    k: v
                    for k, v in prefetched_raw.items()
                    if k in code_to_entity and isinstance(v, MarketQuoteRecord)
                }
                if isinstance(prefetched_raw, dict)
                else {}
            )
            if code_to_entity and len(prefetched_valid) >= max(1, int(len(code_to_entity) * 0.9)):
                market_status, market_msg = _persist_prefetched_market_quotes(db, prefetched_valid, code_to_entity)
            else:
                try:
                    sync_res = sync_market_snapshots(db, theme_slug=theme.slug)
                    market_status = sync_res.status
                    market_msg = sync_res.message
                except SyncInProgressError as exc:
                    market_status = "DEFERRED"
                    market_msg = f"{exc}；图谱已入库，稍后可手动点击同步行情"
                except Exception as exc:
                    logger.warning("Auto market sync after theme generation failed: %s", exc)
                    market_status = "FAILED"
                    market_msg = f"图谱已入库，但实时行情同步暂失败：{exc}"

        return ThemeGenerateOut(
            theme=build_theme_summary(db, theme),
            imported_count=len(a_shares),
            filtered_fake_count=parsed.filtered_fake_count,
            skipped_non_a_share_count=parsed.skipped_non_a_share_count,
            market_sync_status=market_status,
            market_sync_message=market_msg,
        )
    finally:
        _GENERATE_LOCK.release()


def delete_theme_by_slug(db: Session, slug: str, *, force: bool = False) -> ThemeDeleteOut:
    """Delete a theme and clean up orphan CORE_ANCHOR entities while preserving shared A-share caches."""
    theme = db.scalar(select(Theme).where(Theme.slug == slug))
    if theme is None:
        raise KeyError(f"未找到板块：{slug}")
    if (theme.source_type or "CURATED") == "CURATED" and not force:
        raise PermissionError(f"「{theme.name}」为预置精校研报板块，默认受保护不可删除")

    anchor_id = theme.core_entity_id
    theme_name = theme.name
    db.delete(theme)
    db.flush()

    removed_orphans = 0
    if anchor_id is not None:
        still_used = (
            db.scalar(select(func.count(ThemeEntity.id)).where(ThemeEntity.entity_id == anchor_id)) or 0
        ) + (db.scalar(select(func.count(Theme.id)).where(Theme.core_entity_id == anchor_id)) or 0)
        if still_used == 0:
            anchor = db.get(Entity, anchor_id)
            if anchor is not None and anchor.entity_type == "CORE_ANCHOR":
                db.delete(anchor)
                removed_orphans = 1

    db.commit()
    return ThemeDeleteOut(
        deleted_slug=slug,
        removed_orphan_anchors=removed_orphans,
        message=f"已删除板块「{theme_name}」（跨板块共享个股行情与财报缓存已保留）",
    )
