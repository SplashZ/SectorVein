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


def test_concept_board_fallback_discovery_and_generation():
    """When primary chain library misses an emerging concept (e.g. DeepSeek概念),
    preflight retries suffix-stripped stem and gracefully falls back to concept board constituents."""
    from app.services import board_fallback

    reset_rate_limiter_for_tests()
    _eng, Session = _make_memory_session()
    with Session() as db:
        primary_calls: list[str] = []

        def _empty_primary(q: str) -> list[dict]:
            primary_calls.append(q)
            return []

        fb_fn = lambda q: board_fallback.search_em_board_candidates(
            q,
            normalize_fn=normalize_sector_query,
            broad_filter_fn=lambda name: "昨日" in name,
            dc_searcher=lambda variants: (
                [{"code": "BK1188", "name": "DeepSeek概念", "stock_count": 268}]
                if "DeepSeek概念" in variants
                else []
            ),
        )

        pf = preflight_sector(
            db,
            query="DeepSeek概念",
            force_remote=True,
            remote_searcher=_empty_primary,
            fallback_searcher=fb_fn,
        )
        # Confirmed suffix-stripped retry happened before fallback
        assert primary_calls == ["DeepSeek概念", "DeepSeek"]
        assert pf.decision == "CANDIDATES"
        assert len(pf.candidates) == 1
        cand = pf.candidates[0]
        assert cand.code == "em:BK1188"
        assert cand.name == "DeepSeek概念"
        assert cand.stock_count == 268
        assert cand.is_large is True
        assert cand.recommended_limit == 60

        # Build chain payload covering all 6 accuracy anti-traps (chip industry, equity vs operating subsidiary,
        # internal-only ELASTIC vs commercial B2B internal-mention, 内部服务器 non-server, multi-date extraction)
        mock_cons = [
            {
                "SECURITY_CODE": "688041",
                "SECURITY_NAME_ABBR": "海光信息",
                "EM2016": "电子设备-半导体-集成电路",
                "SELECTED_BOARD_REASON": "2026年4月21日回复称，与DeepSeek等365款主流大模型完成全面适配与联合精调。",
                "f6": 4.0e9,
                "f20": 420e9,
            },
            {
                "SECURITY_CODE": "301666",
                "SECURITY_NAME_ABBR": "大普微",
                "EM2016": "信息技术-计算机硬件-专用计算机设备",
                "SELECTED_BOARD_REASON": "2026年3月26日招股说明书披露，下游客户包括Deepseek等AI企业。",
                "f6": 0.8e9,
                "f20": 113e9,
            },
            {
                "SECURITY_CODE": "000938",
                "SECURITY_NAME_ABBR": "紫光股份",
                "EM2016": "信息技术-计算机软件-其他软件服务",
                "SELECTED_BOARD_REASON": "2026年4月29日回复称，公司控股子公司新华三与DeepSeek在大模型及一体机部署领域保持深度合作。",
                "f6": 1.4e9,
                "f20": 66e9,
            },
            {
                "SECURITY_CODE": "002432",
                "SECURITY_NAME_ABBR": "九安医疗",
                "EM2016": "医药生物-医疗器械-医疗器械",
                "SELECTED_BOARD_REASON": "2026年7月17日公告显示，通过天津拾象投资合伙企业（有限合伙），间接投资于杭州深度求索。",
                "f6": 4.1e9,
                "f20": 32e9,
            },
            {
                "SECURITY_CODE": "600176",
                "SECURITY_NAME_ABBR": "中国巨石",
                "EM2016": "基础化工-合成纤维及树脂-玻纤",
                "SELECTED_BOARD_REASON": "2025年3月24日回复称，公司已在内部部署了DeepSeek，主要用于程序开发等辅助办公，提升工作效率。",
                "f6": 1.8e9,
                "f20": 105e9,
            },
            {
                "SECURITY_CODE": "600571",
                "SECURITY_NAME_ABBR": "信雅达",
                "EM2016": "信息技术-计算机软件-行业应用软件",
                "SELECTED_BOARD_REASON": "2025年3月17日回复称，公司内部已部署了DeepSeek，可为金融行业客户带来低成本智能体开发方案。",
                "f6": 0.7e9,
                "f20": 5e9,
            },
            {
                "SECURITY_CODE": "002139",
                "SECURITY_NAME_ABBR": "拓邦股份",
                "EM2016": "电子设备-电子设备制造-电子设备制造",
                "SELECTED_BOARD_REASON": "2025年4月10日回复称，公司T-Smart IOT物联网平台已接入DeepSeek并在内部服务器部署，为产品接入做准备。",
                "f6": 1.5e9,
                "f20": 15e9,
            },
            {
                "SECURITY_CODE": "603019",
                "SECURITY_NAME_ABBR": "中科曙光",
                "EM2016": "信息技术-计算机硬件-专用计算机设备",
                "SELECTED_BOARD_REASON": "2023年三季报显示,海光信息为公司联营企业,持股比例为27.96%。根据2025年2月2日官微,海光DCU完成DeepSeek适配。",
                "f6": 1.3e9,
                "f20": 114e9,
            },
            {
                "SECURITY_CODE": "002433",
                "SECURITY_NAME_ABBR": "*ST伪股",
                "EM2016": "医药生物-医疗器械-医疗器械",
                "SELECTED_BOARD_REASON": "测试ST剔除",
                "f6": 1.0e9,
                "f20": 5e9,
            },
        ]
        payload = board_fallback.fetch_em_board_as_chain_payload(
            "em:BK1188",
            "DeepSeek概念",
            top=60,
            exclude_fake=True,
            constituent_fetcher=lambda _bk, _lim: mock_cons,
            quote_fetcher=lambda _codes: {},
            industry_fetcher=lambda _codes: {},
        )

        # Verify multi-date extraction picks latest valid date (2025-02-02 > 2023-10-31)
        src_t, dt, cred = board_fallback.parse_disclosure_metadata(mock_cons[7]["SELECTED_BOARD_REASON"])
        assert src_t == "ANNOUNCEMENT" and dt == "2025-02-02" and cred == "CONFIRMED"

        gen = generate_theme_from_candidate(
            db,
            code="em:BK1188",
            name="DeepSeek概念",
            max_stocks=60,
            sync_market=False,
            chain_fetcher=lambda _code, **kwargs: payload,
        )
        assert gen.theme.name == "DeepSeek概念"
        assert gen.theme.external_code == "em:BK1188"
        assert gen.imported_count == 8  # *ST filtered out
        assert "概念成分" in gen.theme.description
        assert "九安医疗" not in gen.theme.core_leaders  # Equity LP investor must NOT steal core leader slot
        assert "中国巨石" not in gen.theme.core_leaders  # Internal office user must NOT steal core leader slot

        from app.models import ResearchEvidence, ThemeEntity, ThemeLayer

        te_rows = {
            e.stock_code: (tl.code, te.sub_segment, te.status_tier, te.relation_tier, e.industry, ev.source_type, ev.published_date)
            for te, e, tl, ev in db.execute(
                select(ThemeEntity, Entity, ThemeLayer, ResearchEvidence)
                .join(Entity, Entity.id == ThemeEntity.entity_id)
                .join(ThemeLayer, ThemeLayer.id == ThemeEntity.layer_id)
                .join(ResearchEvidence, ResearchEvidence.theme_entity_id == ThemeEntity.id)
                .where(ThemeEntity.theme_id == gen.theme.id, Entity.entity_type == "A_SHARE")
            ).all()
        }
        # 1. Chip & direct SSD leaders cleanly in upstream + real industry
        assert te_rows["688041"][0] == "upstream" and te_rows["688041"][1] == "芯片与算力硬件"
        assert te_rows["688041"][4] == "半导体·集成电路"
        assert te_rows["301666"][0] == "upstream" and te_rows["301666"][3] == "DIRECT"
        assert te_rows["301666"][5] == "ANNOUNCEMENT" and te_rows["301666"][6] == "2026-03-26"
        # 2. Operating subsidiary (控股子公司新华三) NOT falsely tagged EQUITY
        assert te_rows["000938"][3] == "DIRECT"
        # 3. Pure LP investor (九安医疗) accurately tagged EQUITY
        assert te_rows["002432"][3] == "EQUITY" and te_rows["002432"][1] == "股权与资本关联"
        # 4. Internal-only office user (中国巨石) downgraded to ELASTIC; B2B commercial 信雅达 kept in 金融与政务应用
        assert te_rows["600176"][1] == "企业内部部署" and te_rows["600176"][2] == "ELASTIC"
        assert te_rows["600571"][1] == "金融与政务应用" and te_rows["600571"][2] != "ELASTIC"
        # 5. 拓邦股份 ("内部服务器" + IoT平台) NOT misclassified into 服务器与一体机
        assert te_rows["002139"][1] != "服务器与一体机"

