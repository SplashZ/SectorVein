"""Positive and negative self-tests for scripts/validate_seed.py (M0 Exit Gate)."""

from __future__ import annotations

import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_seed import validate_seed_data


def _build_valid_seed() -> dict:
    return {
        "theme": {
            "slug": "huawei-ascend",
            "name": "华为昇腾产业链",
            "description": "聚焦华为昇腾 AI 算力全链条核心 A 股标的与关键中继节点。",
            "core_entity_key": "huawei-ascend-core",
        },
        "layers": [
            {"code": "upstream", "name": "上游：核心芯片与零部件", "sort_order": 1},
            {"code": "midstream", "name": "中游：昇腾核心与整机硬件", "sort_order": 2},
            {"code": "downstream", "name": "下游：算力基建与软件生态", "sort_order": 3},
        ],
        "entities": [
            {
                "key": "huawei-ascend-core",
                "entity_type": "CORE_ANCHOR",
                "stock_code": None,
                "name": "华为昇腾",
                "industry": "AI算力芯片与生态",
                "layer_code": "midstream",
                "sub_segment": "核心锚点",
                "relation_tier": "CORE",
                "credibility": "CONFIRMED",
            },
            {
                "key": "xfusion-relay",
                "entity_type": "UNLISTED",
                "stock_code": None,
                "name": "超聚变",
                "industry": "AI服务器整机",
                "layer_code": "midstream",
                "sub_segment": "昇腾整机伙伴",
                "relation_tier": "DIRECT",
                "credibility": "CONFIRMED",
            },
            {
                "key": "000034",
                "entity_type": "A_SHARE",
                "stock_code": "000034",
                "name": "神州数码",
                "industry": "计算机设备",
                "layer_code": "midstream",
                "sub_segment": "昇腾整机OEM",
                "relation_tier": "DIRECT",
                "status_tier": "CORE_LEADER",
                "credibility": "CONFIRMED",
                "moat_tags": ["领先级整机伙伴", "运营商集采份额靠前"],
                "tech_barrier_md": "深度绑定鲲鹏与昇腾整机生态，具备从主板适配、整机量产到政企/运营商交付的规模化能力。",
                "revenue_exposure": "自有品牌神州鲲泰服务器业务持续放量（具体昇腾单口径占比以年报披露为准）",
                "products": [
                    {
                        "product_name": "神州鲲泰昇腾AI服务器",
                        "target_customer": "运营商及政企智算客户（基于华为昇腾模组）",
                        "market_share": "头部整机伙伴（待草根调研补充精确份额）",
                        "description": "面向训练与推理场景的国产化 AI 服务器整机。",
                    }
                ],
                "evidences": [
                    {
                        "source_type": "OFFICIAL_PARTNER",
                        "title": "华为昇腾 APN 领先级整机硬件伙伴",
                        "url": "https://www.hiascend.com",
                        "excerpt": "公司旗下神州鲲泰为昇腾领先级整机硬件伙伴，多次中标运营商智算集采项目。",
                        "published_date": "2026-06-01",
                    }
                ],
            },
            {
                "key": "002916",
                "entity_type": "A_SHARE",
                "stock_code": "002916",
                "name": "深南电路",
                "industry": "印制电路板",
                "layer_code": "upstream",
                "sub_segment": "高频高速PCB",
                "relation_tier": "INDIRECT",
                "status_tier": "KEY_PLAYER",
                "credibility": "HIGH",
                "moat_tags": ["高多层高速PCB良率领先", "载板国产稀缺产能"],
                "tech_barrier_md": "在高多层高频高速通信与服务器 PCB、FC-BGA 封装基板领域具备长期工艺积累与头部客户认证壁垒。",
                "revenue_exposure": "通信与数据中心 PCB 为核心收入来源，AI 服务器高速板占比持续提升",
                "products": [
                    {
                        "product_name": "AI服务器高多层高速PCB",
                        "target_customer": "华为及超聚变等服务器整机厂商",
                        "market_share": "国产服务器高速PCB核心主力供应商（待调研补充精确份额）",
                        "description": "用于 AI 服务器主板及加速卡的高速互联印制电路板。",
                    }
                ],
                "evidences": [
                    {
                        "source_type": "REPORT",
                        "title": "深南电路数据中心高速PCB与载板业务跟踪",
                        "url": "",
                        "excerpt": "公司深度配套国内头部算力与服务器整机客户，高速数通板产能利用率维持高位。",
                        "published_date": "2026-08-15",
                    }
                ],
            },
        ],
        "relations": [
            {
                "source_key": "huawei-ascend-core",
                "target_key": "000034",
                "relation_type": "DIRECT_SUPPLY",
                "edge_label": "昇腾算力模组与授权",
                "strength": "CORE",
            },
            {
                "source_key": "huawei-ascend-core",
                "target_key": "xfusion-relay",
                "relation_type": "DIRECT_SUPPLY",
                "edge_label": "昇腾整机生态合作",
                "strength": "CORE",
            },
            {
                "source_key": "002916",
                "target_key": "xfusion-relay",
                "relation_type": "INDIRECT_SUPPLY",
                "edge_label": "AI服务器高速PCB",
                "strength": "NORMAL",
            },
        ],
    }


class TestValidateSeed(unittest.TestCase):
    def test_valid_seed_passes(self) -> None:
        res = validate_seed_data(_build_valid_seed())
        self.assertTrue(res.ok, f"Expected pass, got errors: {res.errors}")
        self.assertEqual(res.stats["a_share_count"], 2)
        self.assertEqual(res.stats["unlisted_count"], 1)
        self.assertEqual(res.stats["relations_count"], 3)

    def test_rejects_forbidden_placeholder_tbd(self) -> None:
        bad = _build_valid_seed()
        bad["entities"][2]["products"][0]["market_share"] = "TBD"
        res = validate_seed_data(bad)
        self.assertFalse(res.ok)
        self.assertTrue(any("PLACEHOLDER" in e for e in res.errors))

    def test_rejects_bare_chinese_stub(self) -> None:
        bad = _build_valid_seed()
        bad["entities"][2]["revenue_exposure"] = "待补充"
        res = validate_seed_data(bad)
        self.assertFalse(res.ok)
        self.assertTrue(any("PLACEHOLDER" in e for e in res.errors))

    def test_rejects_missing_evidence(self) -> None:
        bad = _build_valid_seed()
        bad["entities"][2]["evidences"] = []
        res = validate_seed_data(bad)
        self.assertFalse(res.ok)
        self.assertTrue(any("evidences" in e for e in res.errors))

    def test_rejects_invalid_stock_code(self) -> None:
        bad = _build_valid_seed()
        bad["entities"][2]["stock_code"] = "SZ000034"
        res = validate_seed_data(bad)
        self.assertFalse(res.ok)
        self.assertTrue(any("stock_code" in e for e in res.errors))

    def test_rejects_isolated_orphan_node(self) -> None:
        bad = _build_valid_seed()
        orphan = copy.deepcopy(bad["entities"][3])
        orphan["key"] = "300442"
        orphan["stock_code"] = "300442"
        orphan["name"] = "润泽科技"
        bad["entities"].append(orphan)
        res = validate_seed_data(bad)
        self.assertFalse(res.ok)
        self.assertTrue(any("无法连通到核心锚点" in e for e in res.errors))

    def test_rejects_dead_end_unlisted_relay(self) -> None:
        bad = _build_valid_seed()
        # Remove the edge from 002916 to xfusion-relay and connect 002916 directly to core
        bad["relations"][2]["target_key"] = "huawei-ascend-core"
        res = validate_seed_data(bad)
        self.assertFalse(res.ok)
        self.assertTrue(any("未起到中继传导作用" in e for e in res.errors))

    def test_rejects_dangling_relation_and_duplicate_edge(self) -> None:
        bad = _build_valid_seed()
        bad["relations"].append(copy.deepcopy(bad["relations"][0]))
        bad["relations"].append(
            {
                "source_key": "non-existent",
                "target_key": "huawei-ascend-core",
                "relation_type": "DIRECT_SUPPLY",
                "edge_label": "无效边",
                "strength": "NORMAL",
            }
        )
        res = validate_seed_data(bad)
        self.assertFalse(res.ok)
        self.assertTrue(any("重复边" in e for e in res.errors))
        self.assertTrue(any("不存在的节点" in e for e in res.errors))


if __name__ == "__main__":
    unittest.main(verbosity=2)
