"""M5 tests: fused sector catalog, L1/L2/L3 anti-abuse funnel, auto theme generation, deletion & migration."""

from __future__ import annotations

from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker

from app.database import init_db
from app.models import Entity, Theme
from app.seed_loader import load_seed_file
from app.services.catalog_service import (
    delete_theme_by_slug,
    generate_theme_from_candidate,
    list_catalog_sectors,
    normalize_sector_query,
    preflight_sector,
    refresh_sector_catalog,
    reset_rate_limiter_for_tests,
    validate_sector_query,
)


def _make_memory_session():
    eng = create_engine("sqlite:///:memory:", future=True)
    init_db(eng)
    Session = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)
    return eng, Session


def test_l1_query_validation_and_normalization():
    bad_inputs = [
        "",
        "a",
        "一" * 17,
        "123456",
        "aaaa",
        "哈哈哈哈",
        "asdfgh",
        "test",
        "今天中午吃什么",
        "帮我推荐股票",
        "网络安全吗？",
        "概念板块",
        "qwrtyp",
    ]
    for raw in bad_inputs:
        ok, _norm, reason = validate_sector_query(raw)
        assert not ok, f"Expected L1 rejection for {raw!r}"
        assert reason

    good_inputs = [
        ("网络安全", "网络安全"),
        ("网络安全概念", "网络安全"),
        ("固态电池产业链", "固态电池"),
        ("AI PC", "aipc"),
        ("光刻机板块", "光刻机"),
    ]
    for raw, expected_norm in good_inputs:
        ok, norm, reason = validate_sector_query(raw)
        assert ok, f"Expected L1 pass for {raw!r}, got {reason}"
        assert norm == expected_norm
        assert normalize_sector_query(raw) == expected_norm


def test_alias_dedup_negative_cache_and_rate_limit():
    reset_rate_limiter_for_tests()
    _eng, Session = _make_memory_session()
    with Session() as db:
        load_seed_file(db)

        # 1. Alias dedup hits existing Huawei Ascend without calling remote
        called = {"count": 0}

        def _fake_search(q: str):
            called["count"] += 1
            if "不存在" in q:
                return []
            if "人工智能" in q:
                return [{"code": "0999", "name": "人工智能", "stock_count": 120}]
            return [{"code": "0201", "name": q, "stock_count": 32}]

        for alias in ("昇腾", "华为昇腾概念", "华为昇腾超节点"):
            res = preflight_sector(db, query=alias, force_remote=True, remote_searcher=_fake_search)
            assert res.decision == "EXISTING"
            assert res.existing_theme is not None
            assert res.existing_theme.slug == "huawei-ascend"
        assert called["count"] == 0

        # 2. Unknown term without force_remote -> NEED_REMOTE
        need_res = preflight_sector(db, query="量子计算", force_remote=False, remote_searcher=_fake_search)
        assert need_res.decision == "NEED_REMOTE"
        assert called["count"] == 0

        # 3. Negative result gets cached for 10 min -> 2nd lookup hits cache with 0 remote call
        neg1 = preflight_sector(db, query="完全不存在词", force_remote=True, remote_searcher=_fake_search)
        assert neg1.decision == "REJECTED"
        assert neg1.from_cache is False
        assert called["count"] == 1

        neg2 = preflight_sector(db, query="完全不存在词概念", force_remote=True, remote_searcher=_fake_search)
        assert neg2.decision == "REJECTED"
        assert neg2.from_cache is True
        assert called["count"] == 1

        # 4. Large sector (>80 stocks) flags is_large & recommended_limit=60
        big = preflight_sector(db, query="人工智能", force_remote=True, remote_searcher=_fake_search)
        assert big.decision == "CANDIDATES"
        assert big.candidates[0].is_large is True
        assert big.candidates[0].recommended_limit == 60
        assert called["count"] == 2

        # 5. Rate limit after 5 remote calls in 60s
        for idx in range(3):
            ok_res = preflight_sector(db, query=f"新材料方向{idx}", force_remote=True, remote_searcher=_fake_search)
            assert ok_res.decision == "CANDIDATES"
        assert called["count"] == 5

        limited = preflight_sector(db, query="第六个概念词", force_remote=True, remote_searcher=_fake_search)
        assert limited.decision == "RATE_LIMITED"
        assert called["count"] == 5


def test_fused_catalog_refresh_auto_generation_and_safe_delete():
    reset_rate_limiter_for_tests()
    _eng, Session = _make_memory_session()
    with Session() as db:
        load_seed_file(db)

        # Fused catalog refresh merges THS boards + hot/forward sectors
        ref = refresh_sector_catalog(
            db,
            board_fetcher=lambda: [("网络安全", "CONCEPT"), ("半导体", "INDUSTRY"), ("液冷产业链", "CONCEPT")],
            hot_fetcher=lambda fwd: (
                [{"code": "0036", "name": "液冷产业链", "stock_count": 48}]
                if not fwd
                else [{"code": "0153", "name": "量子科技", "stock_count": 30}]
            ),
        )
        assert ref.status == "SUCCESS"
        assert ref.hot_count == 2

        cat = list_catalog_sectors(db)
        names = [item.name for item in cat.items]
        assert "网络安全" in names
        assert "液冷产业链" in names
        assert "量子科技" in names
        # Merged hot sector carries direct code & hot flag
        liquid = next(item for item in cat.items if item.name == "液冷产业链")
        assert liquid.is_hot is True
        assert liquid.has_direct_code is True

        # Generate auto theme "网络安全" with mock payload spanning upstream / midstream / downstream
        mock_payload = {
            "chains": [
                {
                    "name": "网络安全",
                    "tree": [
                        {
                            "name": "上游密码芯片",
                            "stocks": [
                                {"code": "sz002049", "name": "紫光国微", "logic": "安全芯片核心龙头", "turnover_yi": 25.0},
                                {"code": "sh688262", "name": "国芯科技", "logic": "国产密码安全芯片", "turnover_yi": 8.0},
                            ],
                        },
                        {
                            "name": "中游防火墙与态势感知",
                            "stocks": [
                                {"code": "sh688561", "name": "奇安信", "logic": "网安综合平台龙头", "turnover_yi": 18.0},
                                {"code": "sz002439", "name": "启明星辰", "logic": "中国移动入主网安核心", "turnover_yi": 12.0},
                                {"code": "sz300454", "name": "深信服", "logic": "安全网关与云安全", "turnover_yi": 14.0},
                                {"code": "sz300999", "name": "假冒网安", "logic": "社区标假", "fake_count": 2},
                            ],
                        },
                        {
                            "name": "下游安全运营服务",
                            "stocks": [
                                {"code": "sz002268", "name": "电科网安", "logic": "商密与安全运营", "turnover_yi": 9.0},
                                {"code": "sz300369", "name": "绿盟科技", "logic": "托管安全服务", "exaggerated_count": 1, "turnover_yi": 4.0},
                            ],
                        },
                    ],
                }
            ]
        }

        gen = generate_theme_from_candidate(
            db,
            code="0501",
            name="网络安全",
            sync_market=False,
            chain_fetcher=lambda code, **kwargs: mock_payload,
        )
        assert gen.theme.source_type == "AUTO"
        assert gen.theme.external_code == "0501"
        assert gen.imported_count == 7
        assert gen.filtered_fake_count == 1
        assert gen.theme.segment_count == 3
        assert len(gen.theme.core_leaders) >= 1

        # Curated theme protected from normal delete
        try:
            delete_theme_by_slug(db, "huawei-ascend", force=False)
            assert False, "Curated theme deletion should require force=True"
        except PermissionError:
            pass

        # Deleting AUTO theme cleans up orphan CORE_ANCHOR while keeping shared A_SHARE entities
        del_res = delete_theme_by_slug(db, gen.theme.slug, force=False)
        assert del_res.deleted_slug == gen.theme.slug
        assert del_res.removed_orphan_anchors == 1
        assert db.scalar(select(Theme).where(Theme.slug == gen.theme.slug)) is None
        # Shared A-share entity stays intact
        assert db.scalar(select(Entity).where(Entity.stock_code == "688561")) is not None


def test_legacy_sqlite_themes_table_auto_migration(tmp_path):
    db_file = tmp_path / "legacy.db"
    eng = create_engine(f"sqlite:///{db_file.as_posix()}", future=True)
    with eng.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE themes ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "slug VARCHAR(80) NOT NULL UNIQUE, "
                "name VARCHAR(120) NOT NULL, "
                "description TEXT NOT NULL DEFAULT '', "
                "core_entity_id INTEGER, "
                "catalyst_summary TEXT NOT NULL DEFAULT '', "
                "created_at DATETIME, "
                "updated_at DATETIME)"
            )
        )
        conn.execute(
            text("INSERT INTO themes (slug, name) VALUES ('huawei-ascend', '华为昇腾')")
        )

    init_db(eng)
    with eng.connect() as conn:
        cols = {row[1] for row in conn.execute(text("PRAGMA table_info(themes)")).fetchall()}
        assert "source_type" in cols
        assert "external_code" in cols
        row = conn.execute(
            text("SELECT source_type, external_code FROM themes WHERE slug = 'huawei-ascend'")
        ).fetchone()
        assert row == ("CURATED", "0018")
