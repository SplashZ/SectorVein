import { describe, expect, it } from 'vitest';
import type { TopologyRefreshPreviewResponse } from '../types/graph';
import {
  buildTopologyCommitPayload,
  formatTopologyFreshnessLabel,
  getOriginSourceLabel,
  initTopologyReviewDraft,
  resolveEffectiveTopologyTime,
  resolveTopologyFreshness,
  selectInitialReviewTab,
  summarizeTopologyCommitDraft,
} from './topologyRefreshHelper';

function makeMockPreview(): TopologyRefreshPreviewResponse {
  return {
    preview_id: 'topo_prev_test01',
    decision: 'HAS_DIFF',
    theme_slug: 'sector-test',
    upstream_count: 18,
    existing_a_share_count: 15,
    unchanged_count: 12,
    sanity_warning: null,
    checked_at: '2026-12-29T10:20:00Z',
    message: '增量比对完成',
    added_candidates: [
      {
        stock_code: '002463',
        name: '沪电股份',
        industry: '印制电路板',
        layer_code: 'upstream',
        sub_segment: '高频高速PCB',
        relation_tier: 'DIRECT',
        status_tier: 'CORE_LEADER',
        credibility: 'HIGH',
        relation_type: 'DIRECT_SUPPLY',
        logic_summary: 'AI 服务器高速高层 PCB 核心供应商。',
        evidence_source_type: 'JYS_CHAIN',
        evidence_date: '2026-12-20',
        exaggerated_count: 0,
        total_mv: 780.5,
        pct_chg: 2.35,
        turnover_yi: 28.4,
        default_checked: true,
      },
      {
        stock_code: '300999',
        name: '边缘测试股',
        industry: '软件服务',
        layer_code: 'downstream',
        sub_segment: '行业应用',
        relation_tier: 'INDIRECT',
        status_tier: 'ELASTIC',
        credibility: 'UNVERIFIED',
        relation_type: 'ECOSYSTEM',
        logic_summary: '下游应用适配参与者。',
        evidence_source_type: 'JYS_CHAIN',
        evidence_date: '2026-12-20',
        exaggerated_count: 1,
        total_mv: 42.0,
        pct_chg: -1.1,
        turnover_yi: 1.2,
        default_checked: false,
      },
    ],
    updated_items: [
      {
        entity_id: 101,
        stock_code: '000034',
        name: '神州数码',
        sub_segment: '整机合作伙伴',
        origin_source: 'AUTO_JYS',
        new_evidence_title: '最新披露更新',
        new_evidence_excerpt: '神州鲲泰服务器在运营商集采持续中标落地。',
        new_evidence_date: '2026-12-28',
        new_evidence_source_type: 'ANNOUNCEMENT',
        updated_fields: ['evidences'],
        skipped_locked_fields: ['tech_barrier_md'],
        change_summary: '追加最新披露证据',
      },
    ],
    stale_items: [
      {
        entity_id: 201,
        stock_code: '002837',
        name: '英维克',
        layer_code: 'upstream',
        sub_segment: '液冷散热',
        status_tier: 'CORE_LEADER',
        credibility: 'CONFIRMED',
        origin_source: 'SEED',
        staleness_score: 55,
        signals: [{ code: 'ALL_EVIDENCES_STALE', label: '证据链超180天老化', weight: 30, severity: 'MEDIUM' }],
        is_protected: true,
        protection_reasons: ['人工锁定 (2项)'],
        recommended_action: 'KEEP',
      },
      {
        entity_id: 202,
        stock_code: '600999',
        name: '掉队样本股',
        layer_code: 'midstream',
        sub_segment: '通用模组',
        status_tier: 'KEY_PLAYER',
        credibility: 'HIGH',
        origin_source: 'AUTO_EM',
        staleness_score: 70,
        signals: [{ code: 'COMMUNITY_FAKE', label: '社区辟谣/标假', weight: 70, severity: 'HIGH' }],
        is_protected: false,
        protection_reasons: [],
        // Even if an unexpected REMOVE came in, conservative client init clamps to DEMOTE
        recommended_action: 'REMOVE',
      },
    ],
  };
}

describe('topologyRefreshHelper (M11)', () => {
  it('enforces conservative defaults: protected -> KEEP, non-protected -> DEMOTE (never silent REMOVE)', () => {
    const preview = makeMockPreview();
    const draft = initTopologyReviewDraft(preview);

    expect(draft.addedMap['002463'].checked).toBe(true);
    expect(draft.addedMap['300999'].checked).toBe(false);
    expect(draft.updatedCheckedIds.has(101)).toBe(true);

    expect(draft.staleActionMap[201]).toBe('KEEP');
    expect(draft.staleActionMap[202]).toBe('DEMOTE');

    const summary = summarizeTopologyCommitDraft(preview, draft);
    expect(summary).toEqual({
      addedCount: 1,
      updatedCount: 1,
      demoteCount: 1,
      removeCount: 0,
      verifyKeepCount: 0,
      totalActionable: 3,
    });
  });

  it('builds accurate commit payload reflecting user inline overrides', () => {
    const preview = makeMockPreview();
    const draft = initTopologyReviewDraft(preview);

    // Override layer & segment on added stock, and explicitly mark 202 as REMOVE
    draft.addedMap['002463'].sub_segment = 'AI服务器PCB';
    draft.staleActionMap[202] = 'REMOVE';

    const payload = buildTopologyCommitPayload(preview, draft);
    expect(payload.preview_id).toBe('topo_prev_test01');
    expect(payload.accept_added).toEqual([
      {
        stock_code: '002463',
        layer_code: 'upstream',
        sub_segment: 'AI服务器PCB',
        status_tier: 'CORE_LEADER',
      },
    ]);
    expect(payload.accept_updated_entity_ids).toEqual([101]);
    expect(payload.stale_actions).toEqual([
      { entity_id: 201, action: 'KEEP' },
      { entity_id: 202, action: 'REMOVE' },
    ]);
  });

  it('resolves topology freshness timestamps with fallback and selects smart initial review tab', () => {
    expect(
      resolveEffectiveTopologyTime({
        topology_updated_at: '2026-12-29T10:00:00Z',
        updated_at: '2026-12-01T00:00:00Z',
      }),
    ).toBe('2026-12-29T10:00:00Z');

    expect(
      resolveEffectiveTopologyTime({
        topology_updated_at: null,
        updated_at: '2026-12-01T08:00:00Z',
      }),
    ).toBe('2026-12-01T08:00:00Z');

    expect(
      formatTopologyFreshnessLabel({ topology_updated_at: null, updated_at: null }, '未记录'),
    ).toBe('未记录');

    expect(getOriginSourceLabel('SEED')).toBe('精校种子');
    expect(getOriginSourceLabel('AUTO_EM')).toBe('概念库收录');
    expect(getOriginSourceLabel('MANUAL')).toBe('人工新增');

    expect(selectInitialReviewTab([], 0, 2)).toBe('stale');
    expect(selectInitialReviewTab([], 3, 0)).toBe('updated');
  });

  it('distinguishes VERIFIED_LATEST (checked up-to-date after older edit) from unverified UPDATED state', () => {
    const verifiedAfterNoOp = resolveTopologyFreshness({
      topology_updated_at: '2026-12-06T02:56:00Z',
      last_topology_check_at: '2026-12-29T11:38:00Z',
      updated_at: '2026-12-06T02:56:00Z',
    });
    expect(verifiedAfterNoOp.mode).toBe('VERIFIED_LATEST');
    expect(verifiedAfterNoOp.isVerifiedLatest).toBe(true);
    expect(verifiedAfterNoOp.plaqueLabel).toBe('图谱最新');
    expect(verifiedAfterNoOp.cardLabel).toBe('已核验最新');
    expect(verifiedAfterNoOp.timeText).toContain('12-29');
    expect(verifiedAfterNoOp.tooltipLines.join(' ')).toContain('12-06');

    const unverified = resolveTopologyFreshness({
      topology_updated_at: '2026-12-06T02:56:00Z',
      last_topology_check_at: null,
      updated_at: '2026-12-06T02:56:00Z',
    });
    expect(unverified.mode).toBe('UPDATED');
    expect(unverified.isVerifiedLatest).toBe(false);
    expect(unverified.plaqueLabel).toBe('图谱');
    expect(unverified.cardLabel).toBe('图谱更新');

    const editedAfterCheck = resolveTopologyFreshness({
      topology_updated_at: '2026-12-29T12:00:00Z',
      last_topology_check_at: '2026-12-29T11:38:00Z',
      updated_at: '2026-12-29T12:00:00Z',
    });
    expect(editedAfterCheck.mode).toBe('UPDATED');
    expect(editedAfterCheck.isVerifiedLatest).toBe(false);
  });
});
