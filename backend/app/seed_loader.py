"""Idempotent JSON seed loader into SQLite."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import (
    Entity,
    ResearchEvidence,
    SuppliedProduct,
    Theme,
    ThemeEntity,
    ThemeLayer,
    ThemeRelation,
)

DEFAULT_SEED_PATH = Path(__file__).resolve().parent.parent / "data" / "seed_ascend.json"
DEFAULT_EXTERNAL_CODES = {
    "huawei-ascend": "0018",
}


def load_seed_file(db: Session, seed_path: Path = DEFAULT_SEED_PATH, skip_if_exists: bool = True) -> Theme:
    payload: dict[str, Any] = json.loads(seed_path.read_text(encoding="utf-8"))
    return load_seed_data(db, payload, skip_if_exists=skip_if_exists)


def load_all_seed_files(
    db: Session,
    data_dir: Path | None = None,
    skip_if_exists: bool = True,
) -> list[Theme]:
    target_dir = data_dir or DEFAULT_SEED_PATH.parent
    if not target_dir.exists():
        return []
    loaded: list[Theme] = []
    for seed_file in sorted(target_dir.glob("seed_*.json")):
        loaded.append(load_seed_file(db, seed_file, skip_if_exists=skip_if_exists))
    return loaded


def load_seed_data(db: Session, payload: dict[str, Any], skip_if_exists: bool = True) -> Theme:
    theme_data = payload["theme"]
    slug = theme_data["slug"]

    existing = db.scalar(select(Theme).where(Theme.slug == slug))
    if existing is not None:
        if skip_if_exists:
            return existing
        db.delete(existing)
        db.flush()

    now = datetime.now(timezone.utc)
    theme = Theme(
        slug=slug,
        name=theme_data["name"],
        description=theme_data.get("description", ""),
        catalyst_summary=theme_data.get("catalyst_summary", ""),
        source_type=theme_data.get("source_type", "CURATED"),
        external_code=theme_data.get("external_code") or DEFAULT_EXTERNAL_CODES.get(slug),
        topology_updated_at=now,
    )
    db.add(theme)
    db.flush()

    layer_by_code: dict[str, ThemeLayer] = {}
    for layer_item in payload.get("layers", []):
        layer = ThemeLayer(
            theme_id=theme.id,
            code=layer_item["code"],
            name=layer_item["name"],
            sort_order=layer_item.get("sort_order", 0),
        )
        db.add(layer)
        db.flush()
        layer_by_code[layer.code] = layer

    entity_by_key: dict[str, Entity] = {}
    for ent_item in payload.get("entities", []):
        key = ent_item["key"]
        stock_code = ent_item.get("stock_code")
        entity: Entity | None = None

        if stock_code:
            entity = db.scalar(select(Entity).where(Entity.stock_code == stock_code))
        else:
            entity = db.scalar(
                select(Entity).where(
                    Entity.entity_type == ent_item["entity_type"],
                    Entity.name == ent_item["name"],
                )
            )

        if entity is None:
            entity = Entity(
                entity_type=ent_item["entity_type"],
                stock_code=stock_code,
                name=ent_item["name"],
                industry=ent_item.get("industry"),
            )
            db.add(entity)
            db.flush()

        entity_by_key[key] = entity

        te = ThemeEntity(
            theme_id=theme.id,
            entity_id=entity.id,
            layer_id=layer_by_code[ent_item["layer_code"]].id,
            sub_segment=ent_item["sub_segment"],
            relation_tier=ent_item["relation_tier"],
            status_tier=ent_item.get("status_tier", "KEY_PLAYER"),
            credibility=ent_item.get("credibility", "HIGH"),
            moat_tags_json=json.dumps(ent_item.get("moat_tags", []), ensure_ascii=False),
            tech_barrier_md=ent_item.get("tech_barrier_md", ""),
            revenue_exposure=ent_item.get("revenue_exposure", ""),
            jys_logic=ent_item.get("jys_logic"),
            jys_exaggerated_count=int(ent_item.get("jys_exaggerated_count", 0)),
            origin_source="SEED",
            health_status="HEALTHY",
            health_reasons_json="[]",
            pos_x=ent_item.get("pos_x"),
            pos_y=ent_item.get("pos_y"),
        )
        db.add(te)
        db.flush()

        for prod in ent_item.get("products", []):
            db.add(
                SuppliedProduct(
                    theme_entity_id=te.id,
                    product_name=prod["product_name"],
                    target_customer=prod.get("target_customer", ""),
                    market_share=prod.get("market_share", ""),
                    description=prod.get("description", ""),
                )
            )

        for ev in ent_item.get("evidences", []):
            db.add(
                ResearchEvidence(
                    theme_entity_id=te.id,
                    source_type=ev["source_type"],
                    title=ev["title"],
                    url=ev.get("url") or None,
                    excerpt=ev.get("excerpt", ""),
                    published_date=ev.get("published_date") or None,
                )
            )

    core_key = theme_data.get("core_entity_key")
    if core_key and core_key in entity_by_key:
        theme.core_entity_id = entity_by_key[core_key].id

    for rel in payload.get("relations", []):
        db.add(
            ThemeRelation(
                theme_id=theme.id,
                source_entity_id=entity_by_key[rel["source_key"]].id,
                target_entity_id=entity_by_key[rel["target_key"]].id,
                relation_type=rel["relation_type"],
                edge_label=rel.get("edge_label", ""),
                strength=rel.get("strength", "NORMAL"),
            )
        )

    db.commit()
    db.refresh(theme)
    return theme
