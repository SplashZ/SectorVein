"""M3 Write APIs: entity CRUD, relation CRUD, financial manual override/unlock, stock lookup, and jys-chain import."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import re

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import delete, select
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..models import (
    Entity,
    FinancialReport,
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
    EntityCreateIn,
    EntityDetailOut,
    EntityUpdateIn,
    FinancialOverrideIn,
    FinancialReportOut,
    GraphEdgeOut,
    JysCandidateOut,
    JysImportOut,
    JysImportRequest,
    MarketSnapshotOut,
    RelationCreateIn,
    StockLookupOut,
)
from ..services.data_providers import (
    clean_float,
    lookup_stock_profile,
    normalize_stock_name,
    resolve_stock_industry,
)
from ..services.jys_adapter import fetch_jys_by_keyword, load_jys_json_file, parse_jys_payload
from .themes import get_theme_entity_detail

router = APIRouter(prefix="/api", tags=["mutations"])

A_SHARE_CODE_RE = re.compile(r"^\d{6}$")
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


def parse_manual_fields(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return sorted({str(x) for x in parsed if str(x) in LOCKABLE_QUALITATIVE_FIELDS})
    except json.JSONDecodeError:
        pass
    return []


def is_qualitative_field_locked(te: ThemeEntity, field_name: str) -> bool:
    return field_name in parse_manual_fields(te.manual_fields_json)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _get_theme_or_404(db: Session, slug: str) -> Theme:
    theme = db.scalar(select(Theme).where(Theme.slug == slug))
    if theme is None:
        raise HTTPException(status_code=404, detail=f"Theme '{slug}' not found")
    return theme


def _get_layer_or_400(db: Session, theme_id: int, layer_code: str) -> ThemeLayer:
    layer = db.scalar(
        select(ThemeLayer).where(ThemeLayer.theme_id == theme_id, ThemeLayer.code == layer_code)
    )
    if layer is None:
        raise HTTPException(status_code=400, detail=f"Layer '{layer_code}' not found in theme")
    return layer


def _upsert_market_quote(db: Session, entity_id: int, quote) -> None:
    if quote is None:
        return
    existing = db.scalar(
        select(MarketSnapshot).where(
            MarketSnapshot.entity_id == entity_id,
            MarketSnapshot.trade_date == quote.trade_date,
        )
    )
    if existing is not None:
        existing.close_price = quote.close_price
        existing.pct_chg = quote.pct_chg
        existing.total_mv = quote.total_mv
        existing.pe_ttm = quote.pe_ttm
        existing.pb = quote.pb
        existing.turnover_rate = quote.turnover_rate
        existing.amount = quote.amount
        existing.circ_mv = quote.circ_mv
        existing.provider_timestamp = quote.provider_timestamp
        existing.is_stale = bool(quote.is_stale)
        existing.fallback_from = quote.fallback_from
        existing.data_source = quote.data_source
        existing.updated_at = _utcnow()
    else:
        db.add(
            MarketSnapshot(
                entity_id=entity_id,
                trade_date=quote.trade_date,
                close_price=quote.close_price,
                pct_chg=quote.pct_chg,
                total_mv=quote.total_mv,
                pe_ttm=quote.pe_ttm,
                pb=quote.pb,
                turnover_rate=quote.turnover_rate,
                amount=quote.amount,
                circ_mv=quote.circ_mv,
                provider_timestamp=quote.provider_timestamp,
                is_stale=bool(quote.is_stale),
                fallback_from=quote.fallback_from,
                data_source=quote.data_source,
            )
        )


@router.get("/stocks/lookup/{stock_code}", response_model=StockLookupOut)
def lookup_stock(stock_code: str, db: Session = Depends(get_db)) -> StockLookupOut:
    code = stock_code.strip()
    if not A_SHARE_CODE_RE.match(code):
        raise HTTPException(status_code=400, detail="A 股代码必须为 6 位数字")

    existing = db.scalar(select(Entity).where(Entity.stock_code == code))
    live_name, quote = lookup_stock_profile(code)
    resolved_industry = (existing.industry if existing and existing.industry else None) or resolve_stock_industry(code)

    market_out: MarketSnapshotOut | None = None
    if quote is not None:
        market_out = MarketSnapshotOut(
            trade_date=quote.trade_date,
            close_price=quote.close_price,
            pct_chg=quote.pct_chg,
            total_mv=quote.total_mv,
            pe_ttm=quote.pe_ttm,
            pb=quote.pb,
            turnover_rate=quote.turnover_rate,
            amount=quote.amount,
            circ_mv=quote.circ_mv,
            provider_timestamp=quote.provider_timestamp,
            is_stale=quote.is_stale,
            fallback_from=quote.fallback_from,
            data_source=quote.data_source,
            updated_at=_utcnow(),
        )
    elif existing is not None:
        snap = db.scalar(
            select(MarketSnapshot)
            .where(MarketSnapshot.entity_id == existing.id)
            .order_by(MarketSnapshot.trade_date.desc())
            .limit(1)
        )
        if snap is not None:
            market_out = MarketSnapshotOut.model_validate(snap)

    return StockLookupOut(
        stock_code=code,
        name=live_name or (existing.name if existing else None),
        industry=resolved_industry,
        already_in_db=existing is not None,
        existing_entity_id=existing.id if existing else None,
        market=market_out,
    )


@router.post("/themes/{slug}/entities", response_model=EntityDetailOut, status_code=status.HTTP_201_CREATED)
def create_theme_entity(
    slug: str,
    payload: EntityCreateIn,
    db: Session = Depends(get_db),
) -> EntityDetailOut:
    theme = _get_theme_or_404(db, slug)
    layer = _get_layer_or_400(db, theme.id, payload.layer_code)

    stock_code = payload.stock_code.strip() if payload.stock_code else None
    resolved_name = normalize_stock_name(payload.name) if payload.name else None
    resolved_industry = payload.industry.strip() if payload.industry and payload.industry.strip() else None
    fetched_quote = None

    if payload.entity_type == "A_SHARE":
        if not stock_code or not A_SHARE_CODE_RE.match(stock_code):
            raise HTTPException(status_code=400, detail="A 股标的必须填写 6 位数字股票代码")
        if payload.auto_sync_market or not resolved_name:
            live_name, fetched_quote = lookup_stock_profile(stock_code)
            if not resolved_name and live_name:
                resolved_name = live_name
        if not resolved_industry and payload.auto_sync_market:
            resolved_industry = resolve_stock_industry(stock_code)
    else:
        stock_code = None

    if not resolved_name:
        raise HTTPException(status_code=400, detail="未能自动获取标的名称，请手动填写名称")

    # Find or create shared global Entity
    entity: Entity | None = None
    if stock_code:
        entity = db.scalar(select(Entity).where(Entity.stock_code == stock_code))
    if entity is None and payload.entity_type == "UNLISTED":
        entity = db.scalar(
            select(Entity).where(Entity.entity_type == "UNLISTED", Entity.name == resolved_name)
        )

    if entity is None:
        entity = Entity(
            entity_type=payload.entity_type,
            stock_code=stock_code,
            name=resolved_name,
            industry=resolved_industry,
        )
        db.add(entity)
        db.flush()
    else:
        if resolved_industry and not entity.industry:
            entity.industry = resolved_industry

    if fetched_quote is not None:
        _upsert_market_quote(db, entity.id, fetched_quote)

    # Check theme membership duplicate
    dup = db.scalar(
        select(ThemeEntity).where(ThemeEntity.theme_id == theme.id, ThemeEntity.entity_id == entity.id)
    )
    if dup is not None:
        raise HTTPException(
            status_code=409,
            detail=f"标的 '{entity.name}' 已存在于主题 '{slug}' 中，请直接编辑该标的",
        )

    te = ThemeEntity(
        theme_id=theme.id,
        entity_id=entity.id,
        layer_id=layer.id,
        sub_segment=payload.sub_segment.strip(),
        relation_tier=payload.relation_tier,
        status_tier=payload.status_tier,
        credibility=payload.credibility,
        moat_tags_json=json.dumps([t.strip() for t in payload.moat_tags if t.strip()], ensure_ascii=False),
        tech_barrier_md=payload.tech_barrier_md.strip(),
        revenue_exposure=payload.revenue_exposure.strip(),
        origin_source="MANUAL",
        health_status="HEALTHY",
        health_reasons_json="[]",
    )
    db.add(te)
    db.flush()

    for p in payload.products:
        db.add(
            SuppliedProduct(
                theme_entity_id=te.id,
                product_name=p.product_name.strip(),
                target_customer=p.target_customer.strip(),
                market_share=p.market_share.strip(),
                description=p.description.strip(),
            )
        )

    for ev in payload.evidences:
        db.add(
            ResearchEvidence(
                theme_entity_id=te.id,
                source_type=ev.source_type,
                title=ev.title.strip(),
                url=ev.url.strip() if ev.url else None,
                excerpt=ev.excerpt.strip(),
                published_date=ev.published_date.strip() if ev.published_date else None,
            )
        )

    # Optional initial relation edge (e.g., connect directly to core anchor or specified relay)
    if payload.initial_relation_type:
        target_id = payload.initial_target_entity_id or theme.core_entity_id
        if target_id and target_id != entity.id:
            if payload.layer_code == "downstream" and target_id == theme.core_entity_id:
                src_id, dst_id = target_id, entity.id
            else:
                src_id, dst_id = entity.id, target_id

            existing_rel = db.scalar(
                select(ThemeRelation).where(
                    ThemeRelation.theme_id == theme.id,
                    ThemeRelation.source_entity_id == src_id,
                    ThemeRelation.target_entity_id == dst_id,
                    ThemeRelation.relation_type == payload.initial_relation_type,
                )
            )
            if existing_rel is None:
                db.add(
                    ThemeRelation(
                        theme_id=theme.id,
                        source_entity_id=src_id,
                        target_entity_id=dst_id,
                        relation_type=payload.initial_relation_type,
                        edge_label=(payload.initial_edge_label or payload.sub_segment).strip(),
                        strength="CORE" if payload.status_tier == "CORE_LEADER" else "NORMAL",
                    )
                )

    now = _utcnow()
    theme.topology_updated_at = now
    theme.updated_at = now
    db.commit()
    return get_theme_entity_detail(slug, entity.id, db)


@router.put("/themes/{slug}/entities/{entity_id}", response_model=EntityDetailOut)
def update_theme_entity(
    slug: str,
    entity_id: int,
    payload: EntityUpdateIn,
    db: Session = Depends(get_db),
) -> EntityDetailOut:
    theme = _get_theme_or_404(db, slug)
    te = db.scalar(
        select(ThemeEntity)
        .where(ThemeEntity.theme_id == theme.id, ThemeEntity.entity_id == entity_id)
        .options(
            selectinload(ThemeEntity.entity),
            selectinload(ThemeEntity.products),
            selectinload(ThemeEntity.evidences),
        )
    )
    if te is None:
        raise HTTPException(status_code=404, detail=f"Entity {entity_id} not found in theme '{slug}'")

    locked_fields = set(parse_manual_fields(te.manual_fields_json))

    if payload.name is not None:
        te.entity.name = payload.name.strip()
    if payload.industry is not None:
        te.entity.industry = payload.industry.strip() or None
    if payload.layer_code is not None:
        layer = _get_layer_or_400(db, theme.id, payload.layer_code)
        te.layer_id = layer.id
    if payload.sub_segment is not None:
        cleaned_seg = payload.sub_segment.strip()
        if cleaned_seg != te.sub_segment:
            locked_fields.add("sub_segment")
        te.sub_segment = cleaned_seg
    if payload.relation_tier is not None:
        if payload.relation_tier != te.relation_tier:
            locked_fields.add("relation_tier")
        te.relation_tier = payload.relation_tier
    if payload.status_tier is not None:
        if payload.status_tier != te.status_tier:
            locked_fields.add("status_tier")
        te.status_tier = payload.status_tier
    if payload.credibility is not None:
        if payload.credibility != te.credibility:
            locked_fields.add("credibility")
        te.credibility = payload.credibility
    if payload.moat_tags is not None:
        new_tags_json = json.dumps(
            [t.strip() for t in payload.moat_tags if t.strip()], ensure_ascii=False
        )
        if new_tags_json != te.moat_tags_json:
            locked_fields.add("moat_tags")
        te.moat_tags_json = new_tags_json
    if payload.tech_barrier_md is not None:
        cleaned_barrier = payload.tech_barrier_md.strip()
        if cleaned_barrier != te.tech_barrier_md:
            locked_fields.add("tech_barrier_md")
        te.tech_barrier_md = cleaned_barrier
    if payload.revenue_exposure is not None:
        cleaned_rev = payload.revenue_exposure.strip()
        if cleaned_rev != te.revenue_exposure:
            locked_fields.add("revenue_exposure")
        te.revenue_exposure = cleaned_rev

    # Atomic sub-list replacement within the same transaction
    if payload.products is not None:
        old_sig = [
            (p.product_name, p.target_customer, p.market_share, p.description)
            for p in te.products
        ]
        new_sig = [
            (
                p.product_name.strip(),
                p.target_customer.strip(),
                p.market_share.strip(),
                p.description.strip(),
            )
            for p in payload.products
        ]
        if new_sig != old_sig:
            locked_fields.add("products")
        te.products.clear()
        db.flush()
        for p in payload.products:
            te.products.append(
                SuppliedProduct(
                    product_name=p.product_name.strip(),
                    target_customer=p.target_customer.strip(),
                    market_share=p.market_share.strip(),
                    description=p.description.strip(),
                )
            )

    if payload.evidences is not None:
        te.evidences.clear()
        db.flush()
        for ev in payload.evidences:
            te.evidences.append(
                ResearchEvidence(
                    source_type=ev.source_type,
                    title=ev.title.strip(),
                    url=ev.url.strip() if ev.url else None,
                    excerpt=ev.excerpt.strip(),
                    published_date=ev.published_date.strip() if ev.published_date else None,
                )
            )

    if payload.manual_fields is not None:
        locked_fields = {f for f in payload.manual_fields if f in LOCKABLE_QUALITATIVE_FIELDS}
    te.manual_fields_json = json.dumps(sorted(locked_fields), ensure_ascii=False)

    now = _utcnow()
    te.updated_at = now
    theme.topology_updated_at = now
    theme.updated_at = now
    db.commit()
    return get_theme_entity_detail(slug, entity_id, db)


@router.delete("/themes/{slug}/entities/{entity_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_theme_entity(
    slug: str,
    entity_id: int,
    db: Session = Depends(get_db),
) -> Response:
    theme = _get_theme_or_404(db, slug)
    if theme.core_entity_id == entity_id:
        raise HTTPException(status_code=400, detail="核心锚点节点不可从主题删除")

    te = db.scalar(
        select(ThemeEntity).where(ThemeEntity.theme_id == theme.id, ThemeEntity.entity_id == entity_id)
    )
    if te is None:
        raise HTTPException(status_code=404, detail=f"Entity {entity_id} not found in theme '{slug}'")

    # Clean theme-scoped relations touching this entity; NEVER delete the shared global Entity row
    db.execute(
        delete(ThemeRelation).where(
            ThemeRelation.theme_id == theme.id,
            (ThemeRelation.source_entity_id == entity_id) | (ThemeRelation.target_entity_id == entity_id),
        )
    )
    db.delete(te)
    now = _utcnow()
    theme.topology_updated_at = now
    theme.updated_at = now
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/themes/{slug}/relations", response_model=GraphEdgeOut, status_code=status.HTTP_201_CREATED)
def create_theme_relation(
    slug: str,
    payload: RelationCreateIn,
    db: Session = Depends(get_db),
) -> GraphEdgeOut:
    theme = _get_theme_or_404(db, slug)
    if payload.source_entity_id == payload.target_entity_id:
        raise HTTPException(status_code=400, detail="连线的起点与终点不能为同一标的")

    member_ids = set(
        db.scalars(
            select(ThemeEntity.entity_id).where(
                ThemeEntity.theme_id == theme.id,
                ThemeEntity.entity_id.in_([payload.source_entity_id, payload.target_entity_id]),
            )
        ).all()
    )
    if payload.source_entity_id not in member_ids or payload.target_entity_id not in member_ids:
        raise HTTPException(status_code=404, detail="连线起点或终点不在当前产业链主题中")

    dup = db.scalar(
        select(ThemeRelation).where(
            ThemeRelation.theme_id == theme.id,
            ThemeRelation.source_entity_id == payload.source_entity_id,
            ThemeRelation.target_entity_id == payload.target_entity_id,
            ThemeRelation.relation_type == payload.relation_type,
        )
    )
    if dup is not None:
        raise HTTPException(status_code=409, detail="相同起点、终点与关系类型的连线已存在")

    rel = ThemeRelation(
        theme_id=theme.id,
        source_entity_id=payload.source_entity_id,
        target_entity_id=payload.target_entity_id,
        relation_type=payload.relation_type,
        edge_label=payload.edge_label.strip(),
        strength=payload.strength,
    )
    db.add(rel)
    now = _utcnow()
    theme.topology_updated_at = now
    theme.updated_at = now
    db.commit()
    db.refresh(rel)
    return GraphEdgeOut.model_validate(rel)


@router.delete("/themes/{slug}/relations/{relation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_theme_relation(
    slug: str,
    relation_id: int,
    db: Session = Depends(get_db),
) -> Response:
    theme = _get_theme_or_404(db, slug)
    rel = db.scalar(
        select(ThemeRelation).where(ThemeRelation.theme_id == theme.id, ThemeRelation.id == relation_id)
    )
    if rel is None:
        raise HTTPException(status_code=404, detail=f"Relation {relation_id} not found in theme '{slug}'")
    db.delete(rel)
    now = _utcnow()
    theme.topology_updated_at = now
    theme.updated_at = now
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.put("/entities/{entity_id}/financials", response_model=FinancialReportOut)
def upsert_manual_financial_report(
    entity_id: int,
    payload: FinancialOverrideIn,
    db: Session = Depends(get_db),
) -> FinancialReportOut:
    entity = db.get(Entity, entity_id)
    if entity is None:
        raise HTTPException(status_code=404, detail=f"Entity {entity_id} not found")

    period = payload.report_period.strip().upper()
    existing = db.scalar(
        select(FinancialReport).where(
            FinancialReport.entity_id == entity_id,
            FinancialReport.report_period == period,
            FinancialReport.period_type == payload.period_type,
        )
    )

    # Unlock-only flow: when manual_override=False and numeric fields are all omitted, keep existing numbers
    numeric_fields = (
        "revenue",
        "revenue_yoy",
        "net_profit",
        "net_profit_yoy",
        "gross_margin",
        "net_margin",
        "rd_ratio",
        "roe",
    )
    provided_fields = payload.model_fields_set

    if existing is not None:
        for field in numeric_fields:
            if field in provided_fields:
                allow_neg = field not in {"revenue", "rd_ratio"}
                setattr(existing, field, clean_float(getattr(payload, field), allow_negative=allow_neg, round_digits=2))
        existing.manual_override = payload.manual_override
        if payload.manual_override:
            existing.data_source = "manual"
        existing.updated_at = _utcnow()
        target = existing
    else:
        target = FinancialReport(
            entity_id=entity_id,
            report_period=period,
            period_type=payload.period_type,
            revenue=clean_float(payload.revenue, allow_negative=False, round_digits=2),
            revenue_yoy=clean_float(payload.revenue_yoy, allow_negative=True, round_digits=2),
            net_profit=clean_float(payload.net_profit, allow_negative=True, round_digits=2),
            net_profit_yoy=clean_float(payload.net_profit_yoy, allow_negative=True, round_digits=2),
            gross_margin=clean_float(payload.gross_margin, allow_negative=True, round_digits=2),
            net_margin=clean_float(payload.net_margin, allow_negative=True, round_digits=2),
            rd_ratio=clean_float(payload.rd_ratio, allow_negative=False, round_digits=2),
            roe=clean_float(payload.roe, allow_negative=True, round_digits=2),
            manual_override=payload.manual_override,
            data_source="manual" if payload.manual_override else "manual_unlocked",
        )
        db.add(target)

    db.commit()
    db.refresh(target)
    return FinancialReportOut.model_validate(target)


@router.post("/themes/{slug}/import-jys", response_model=JysImportOut)
def import_from_jys_chain(
    slug: str,
    payload: JysImportRequest,
    db: Session = Depends(get_db),
) -> JysImportOut:
    theme = _get_theme_or_404(db, slug)
    started_at = _utcnow()

    if payload.raw_payload is not None:
        raw_data = payload.raw_payload
        provider_used = "jys_inline_json"
    elif payload.json_path:
        try:
            raw_data = load_jys_json_file(payload.json_path)
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=400, detail=f"无效 JSON 文件: {exc}") from exc
        provider_used = "jys_json_file"
    elif payload.keyword:
        try:
            raw_data = fetch_jys_by_keyword(payload.keyword)
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        provider_used = "jys_crawler_live"
    else:
        raise HTTPException(status_code=400, detail="请提供 raw_payload、json_path 或 keyword 之一")

    summary = parse_jys_payload(
        raw_data,
        exclude_fake=payload.exclude_fake,
        skip_non_a_share=payload.skip_non_a_share,
    )

    existing_theme_members = db.scalars(
        select(ThemeEntity)
        .where(ThemeEntity.theme_id == theme.id)
        .options(selectinload(ThemeEntity.entity))
    ).all()
    existing_codes = {te.entity.stock_code for te in existing_theme_members if te.entity.stock_code}
    existing_names = {te.entity.name for te in existing_theme_members}

    layer_by_code = {
        layer.code: layer
        for layer in db.scalars(select(ThemeLayer).where(ThemeLayer.theme_id == theme.id)).all()
    }

    committed_count = 0
    candidate_outs: list[JysCandidateOut] = []

    for cand in summary.candidates:
        already = bool(
            (cand.stock_code and cand.stock_code in existing_codes) or (cand.name in existing_names)
        )
        candidate_outs.append(
            JysCandidateOut(
                entity_type=cand.entity_type,
                stock_code=cand.stock_code,
                name=cand.name,
                layer_code=cand.layer_code,
                sub_segment=cand.sub_segment,
                credibility=cand.credibility,
                jys_logic=cand.jys_logic,
                exaggerated_count=cand.exaggerated_count,
                fake_count=cand.fake_count,
                already_in_theme=already,
            )
        )

        if payload.mode == "commit" and not already:
            layer = layer_by_code.get(cand.layer_code) or next(iter(layer_by_code.values()))
            ent = None
            if cand.stock_code:
                ent = db.scalar(select(Entity).where(Entity.stock_code == cand.stock_code))
            if ent is None and cand.entity_type == "UNLISTED":
                ent = db.scalar(
                    select(Entity).where(Entity.entity_type == "UNLISTED", Entity.name == cand.name)
                )
            if ent is None:
                ent = Entity(
                    entity_type=cand.entity_type,
                    stock_code=cand.stock_code,
                    name=cand.name,
                )
                db.add(ent)
                db.flush()

            te = ThemeEntity(
                theme_id=theme.id,
                entity_id=ent.id,
                layer_id=layer.id,
                sub_segment=cand.sub_segment,
                relation_tier="DIRECT",
                status_tier="KEY_PLAYER",
                credibility=cand.credibility,
                moat_tags_json="[]",
                tech_barrier_md=cand.jys_logic or f"来源韭研公社产业库（{cand.sub_segment}）",
                revenue_exposure="源自韭研公社线索初筛，需结合公告精修",
                jys_logic=cand.jys_logic or None,
                jys_exaggerated_count=cand.exaggerated_count,
                origin_source="AUTO_JYS",
                last_seen_in_source_at=started_at,
                health_status="HEALTHY",
                health_reasons_json="[]",
            )
            db.add(te)
            db.flush()

            db.add(
                ResearchEvidence(
                    theme_entity_id=te.id,
                    source_type="JYS_CHAIN",
                    title=f"韭研公社产业链初筛线索（{cand.sub_segment}）",
                    excerpt=cand.jys_logic or f"列入 {cand.sub_segment} 细分赛道候选。",
                    published_date=_utcnow().date().isoformat(),
                )
            )
            if theme.core_entity_id and theme.core_entity_id != ent.id:
                src_id = theme.core_entity_id if cand.layer_code == "downstream" else ent.id
                dst_id = ent.id if cand.layer_code == "downstream" else theme.core_entity_id
                rel_type = "ECOSYSTEM" if cand.layer_code == "downstream" else "DIRECT_SUPPLY"
                existing_rel = db.scalar(
                    select(ThemeRelation).where(
                        ThemeRelation.theme_id == theme.id,
                        ThemeRelation.source_entity_id == src_id,
                        ThemeRelation.target_entity_id == dst_id,
                        ThemeRelation.relation_type == rel_type,
                    )
                )
                if existing_rel is None:
                    db.add(
                        ThemeRelation(
                            theme_id=theme.id,
                            source_entity_id=src_id,
                            target_entity_id=dst_id,
                            relation_type=rel_type,
                            edge_label=cand.sub_segment[:24],
                            strength="NORMAL",
                        )
                    )

            if cand.stock_code:
                existing_codes.add(cand.stock_code)
            existing_names.add(cand.name)
            committed_count += 1

    if payload.mode == "commit":
        finish_now = _utcnow()
        if committed_count > 0:
            theme.topology_updated_at = finish_now
            theme.updated_at = finish_now
        db.add(
            SyncLog(
                sync_type="JYS_IMPORT",
                status="SUCCESS",
                total_count=len(candidate_outs),
                success_count=committed_count,
                failed_items_json="[]",
                provider_used=provider_used,
                started_at=started_at,
                finished_at=finish_now,
                message=f"从 {provider_used} 导入 {committed_count} 家候选标的（过滤假股 {summary.filtered_fake_count} 家，降级待验证 {summary.downgraded_unverified_count} 家）",
            )
        )
        db.commit()

    return JysImportOut(
        mode=payload.mode,
        total_parsed=len(candidate_outs),
        filtered_fake_count=summary.filtered_fake_count,
        skipped_non_a_share_count=summary.skipped_non_a_share_count,
        downgraded_unverified_count=summary.downgraded_unverified_count,
        committed_count=committed_count,
        candidates=candidate_outs,
        message=(
            f"预览解析 {len(candidate_outs)} 家候选标的（已过滤标假 {summary.filtered_fake_count} 家，夸大降级待验证 {summary.downgraded_unverified_count} 家）"
            if payload.mode == "preview"
            else f"已提交导入 {committed_count} 家新候选标的到主题 '{slug}'"
        ),
    )
