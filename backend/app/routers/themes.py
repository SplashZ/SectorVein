"""Read APIs for supply-chain themes, graph topology, entity details, and sync status."""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..models import (
    Entity,
    FinancialReport,
    MarketSnapshot,
    Theme,
    ThemeEntity,
    ThemeLayer,
    ThemeRelation,
)
from ..schemas import (
    EntityDetailOut,
    FinancialReportOut,
    GraphEdgeOut,
    GraphNodeOut,
    MarketSnapshotOut,
    NeighborEntityOut,
    ResearchEvidenceOut,
    SuppliedProductOut,
    ThemeGraphOut,
    ThemeLayerOut,
    ThemeSummaryOut,
)
from ..services.catalog_service import build_theme_summary
from ..services.comps_service import compute_graph_heatmap_metrics
from ..services.intel_service import compute_cached_risk_badges, compute_evidence_freshness

router = APIRouter(prefix="/api", tags=["themes"])

STATUS_SORT_ORDER = {"CORE_LEADER": 0, "KEY_PLAYER": 1, "ELASTIC": 2}
CRED_SORT_ORDER = {"CONFIRMED": 0, "HIGH": 1, "UNVERIFIED": 2}


def _compute_ranking_map(theme_entities: list[ThemeEntity]) -> dict[int, tuple[int, int, int]]:
    """Return {theme_entity.id: (segment_rank, segment_total, layer_total)} sorted by status_tier."""
    seg_groups: dict[tuple[str, str], list[ThemeEntity]] = {}
    layer_counts: dict[str, int] = {}

    for te in theme_entities:
        layer_code = te.layer.code
        if te.entity.entity_type == "A_SHARE":
            layer_counts[layer_code] = layer_counts.get(layer_code, 0) + 1
        key = (layer_code, te.sub_segment)
        seg_groups.setdefault(key, []).append(te)

    rank_map: dict[int, tuple[int, int, int]] = {}
    for (layer_code, _seg), group in seg_groups.items():
        group.sort(
            key=lambda item: (
                STATUS_SORT_ORDER.get(item.status_tier, 9),
                CRED_SORT_ORDER.get(item.credibility, 9),
                item.id,
            )
        )
        seg_total = len(group)
        layer_total = layer_counts.get(layer_code, 0)
        for idx, item in enumerate(group, start=1):
            rank_map[item.id] = (idx, seg_total, layer_total)
    return rank_map


def _safe_json_list(raw: str | None) -> list[str]:
    if not raw:
        return []
    try:
        parsed = json.loads(raw)
        return [str(item) for item in parsed] if isinstance(parsed, list) else []
    except json.JSONDecodeError:
        return []


def _latest_market_map(db: Session, entity_ids: list[int]) -> dict[int, MarketSnapshot]:
    if not entity_ids:
        return {}
    rows = db.scalars(
        select(MarketSnapshot)
        .where(MarketSnapshot.entity_id.in_(entity_ids))
        .order_by(MarketSnapshot.entity_id, MarketSnapshot.trade_date.desc())
    ).all()
    latest: dict[int, MarketSnapshot] = {}
    for row in rows:
        if row.entity_id not in latest:
            latest[row.entity_id] = row
    return latest


def _theme_summary(db: Session, theme: Theme) -> ThemeSummaryOut:
    return build_theme_summary(db, theme)


@router.get("/themes", response_model=list[ThemeSummaryOut])
def list_themes(db: Session = Depends(get_db)) -> list[ThemeSummaryOut]:
    themes = db.scalars(select(Theme).order_by(Theme.id.asc())).all()
    return [_theme_summary(db, t) for t in themes]


@router.get("/themes/{slug}/graph", response_model=ThemeGraphOut)
def get_theme_graph(slug: str, db: Session = Depends(get_db)) -> ThemeGraphOut:
    theme = db.scalar(select(Theme).where(Theme.slug == slug))
    if theme is None:
        raise HTTPException(status_code=404, detail=f"Theme '{slug}' not found")

    layers = db.scalars(
        select(ThemeLayer).where(ThemeLayer.theme_id == theme.id).order_by(ThemeLayer.sort_order.asc())
    ).all()

    theme_entities = db.scalars(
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

    entity_ids = [te.entity_id for te in theme_entities]
    market_map = _latest_market_map(db, entity_ids)
    rank_map = _compute_ranking_map(theme_entities)
    risk_badge_map = compute_cached_risk_badges(db, [te.entity for te in theme_entities], market_map)
    heatmap_map = compute_graph_heatmap_metrics(db, theme_entities, market_map)

    nodes: list[GraphNodeOut] = []
    for te in theme_entities:
        ent = te.entity
        snap = market_map.get(ent.id)
        seg_rank, seg_total, layer_total = rank_map.get(te.id, (1, 1, 1))
        risk_badge, risk_badge_tip = risk_badge_map.get(ent.id, ("NONE", None))
        hm = heatmap_map.get(ent.id, {})
        nodes.append(
            GraphNodeOut(
                entity_id=ent.id,
                theme_entity_id=te.id,
                entity_type=ent.entity_type,
                stock_code=ent.stock_code,
                name=ent.name,
                industry=ent.industry,
                layer_code=te.layer.code,
                sub_segment=te.sub_segment,
                relation_tier=te.relation_tier,
                status_tier=te.status_tier,
                segment_rank=seg_rank,
                segment_total=seg_total,
                layer_total=layer_total,
                credibility=te.credibility,
                moat_tags=_safe_json_list(te.moat_tags_json),
                primary_product=te.products[0].product_name if te.products else None,
                products_count=len(te.products),
                evidences_count=len(te.evidences),
                jys_exaggerated_count=te.jys_exaggerated_count,
                origin_source=te.origin_source or "SEED",
                health_status=te.health_status or "HEALTHY",  # type: ignore[arg-type]
                health_reasons=_safe_json_list(te.health_reasons_json),
                pos_x=te.pos_x,
                pos_y=te.pos_y,
                risk_badge=risk_badge,  # type: ignore[arg-type]
                risk_badge_tip=risk_badge_tip,
                pe_percentile_in_segment=hm.get("pe_percentile_in_segment"),
                purity_score=int(hm.get("purity_score", 50)),
                main_net_inflow_latest=hm.get("main_net_inflow_latest"),
                market=MarketSnapshotOut.model_validate(snap) if snap else None,
            )
        )

    relations = db.scalars(
        select(ThemeRelation).where(ThemeRelation.theme_id == theme.id).order_by(ThemeRelation.id.asc())
    ).all()

    edges = [
        GraphEdgeOut(
            id=rel.id,
            source_entity_id=rel.source_entity_id,
            target_entity_id=rel.target_entity_id,
            relation_type=rel.relation_type,
            edge_label=rel.edge_label,
            strength=rel.strength,
        )
        for rel in relations
    ]

    return ThemeGraphOut(
        theme=_theme_summary(db, theme),
        layers=[ThemeLayerOut.model_validate(l) for l in layers],
        nodes=nodes,
        edges=edges,
    )


@router.get("/themes/{slug}/entities/{entity_id}", response_model=EntityDetailOut)
def get_theme_entity_detail(slug: str, entity_id: int, db: Session = Depends(get_db)) -> EntityDetailOut:
    theme = db.scalar(select(Theme).where(Theme.slug == slug))
    if theme is None:
        raise HTTPException(status_code=404, detail=f"Theme '{slug}' not found")

    te = db.scalar(
        select(ThemeEntity)
        .where(ThemeEntity.theme_id == theme.id, ThemeEntity.entity_id == entity_id)
        .options(
            selectinload(ThemeEntity.entity),
            selectinload(ThemeEntity.layer),
            selectinload(ThemeEntity.products),
            selectinload(ThemeEntity.evidences),
        )
    )
    if te is None:
        raise HTTPException(status_code=404, detail=f"Entity {entity_id} not found in theme '{slug}'")

    all_theme_entities = db.scalars(
        select(ThemeEntity)
        .where(ThemeEntity.theme_id == theme.id)
        .options(selectinload(ThemeEntity.entity), selectinload(ThemeEntity.layer))
    ).all()
    rank_map = _compute_ranking_map(all_theme_entities)
    seg_rank, seg_total, layer_total = rank_map.get(te.id, (1, 1, 1))

    ent = te.entity
    snap = db.scalar(
        select(MarketSnapshot)
        .where(MarketSnapshot.entity_id == ent.id)
        .order_by(MarketSnapshot.trade_date.desc())
        .limit(1)
    )

    rels = db.scalars(
        select(ThemeRelation).where(
            ThemeRelation.theme_id == theme.id,
            (ThemeRelation.source_entity_id == ent.id) | (ThemeRelation.target_entity_id == ent.id),
        )
    ).all()

    neighbor_ids = {
        rel.source_entity_id if rel.target_entity_id == ent.id else rel.target_entity_id for rel in rels
    }
    neighbor_entities: dict[int, Entity] = {}
    if neighbor_ids:
        for ne in db.scalars(select(Entity).where(Entity.id.in_(neighbor_ids))).all():
            neighbor_entities[ne.id] = ne

    neighbors: list[NeighborEntityOut] = []
    for rel in rels:
        if rel.target_entity_id == ent.id:
            other = neighbor_entities.get(rel.source_entity_id)
            direction = "UPSTREAM"
        else:
            other = neighbor_entities.get(rel.target_entity_id)
            direction = "DOWNSTREAM"
        if other:
            neighbors.append(
                NeighborEntityOut(
                    relation_id=rel.id,
                    entity_id=other.id,
                    name=other.name,
                    stock_code=other.stock_code,
                    entity_type=other.entity_type,
                    relation_type=rel.relation_type,
                    edge_label=rel.edge_label,
                    direction=direction,
                )
            )

    fin_q = db.scalars(
        select(FinancialReport)
        .where(FinancialReport.entity_id == ent.id, FinancialReport.period_type == "QUARTER")
        .order_by(FinancialReport.report_period.desc())
        .limit(4)
    ).all()
    fin_a = db.scalars(
        select(FinancialReport)
        .where(FinancialReport.entity_id == ent.id, FinancialReport.period_type == "ANNUAL")
        .order_by(FinancialReport.report_period.desc())
        .limit(3)
    ).all()

    evidences_out: list[ResearchEvidenceOut] = []
    for ev in te.evidences:
        freshness, age_days = compute_evidence_freshness(ev.published_date)
        evidences_out.append(
            ResearchEvidenceOut(
                id=ev.id,
                source_type=ev.source_type,
                title=ev.title,
                url=ev.url,
                excerpt=ev.excerpt,
                published_date=ev.published_date,
                freshness=freshness,  # type: ignore[arg-type]
                age_days=age_days,
            )
        )

    return EntityDetailOut(
        entity_id=ent.id,
        theme_entity_id=te.id,
        entity_type=ent.entity_type,
        stock_code=ent.stock_code,
        name=ent.name,
        industry=ent.industry,
        layer_code=te.layer.code,
        layer_name=te.layer.name,
        sub_segment=te.sub_segment,
        relation_tier=te.relation_tier,
        status_tier=te.status_tier,
        segment_rank=seg_rank,
        segment_total=seg_total,
        layer_total=layer_total,
        credibility=te.credibility,
        moat_tags=_safe_json_list(te.moat_tags_json),
        tech_barrier_md=te.tech_barrier_md,
        revenue_exposure=te.revenue_exposure,
        jys_logic=te.jys_logic,
        jys_exaggerated_count=te.jys_exaggerated_count,
        origin_source=te.origin_source or "SEED",
        health_status=te.health_status or "HEALTHY",  # type: ignore[arg-type]
        health_reasons=_safe_json_list(te.health_reasons_json),
        manual_fields=_safe_json_list(te.manual_fields_json),
        updated_at=te.updated_at,
        market=MarketSnapshotOut.model_validate(snap) if snap else None,
        products=[SuppliedProductOut.model_validate(p) for p in te.products],
        evidences=evidences_out,
        neighbors=neighbors,
        financials_quarterly=[FinancialReportOut.model_validate(r) for r in reversed(fin_q)],
        financials_annual=[FinancialReportOut.model_validate(r) for r in reversed(fin_a)],
    )
