import type {
  StaleResolutionAction,
  StatusTier,
  ThemeSummary,
  TopologyAddedItem,
  TopologyRefreshCommitPayload,
  TopologyRefreshPreviewResponse,
} from '../types/graph';
import { formatSyncTimestamp } from './financialFormat';

export interface AddedDraftSelection {
  checked: boolean;
  layer_code: 'upstream' | 'midstream' | 'downstream';
  sub_segment: string;
  status_tier: StatusTier;
}

export interface TopologyReviewDraftState {
  addedMap: Record<string, AddedDraftSelection>;
  updatedCheckedIds: Set<number>;
  staleActionMap: Record<number, StaleResolutionAction>;
}

export function initTopologyReviewDraft(
  preview: TopologyRefreshPreviewResponse,
): TopologyReviewDraftState {
  const addedMap: Record<string, AddedDraftSelection> = {};
  for (const item of preview.added_candidates) {
    addedMap[item.stock_code] = {
      checked: item.default_checked,
      layer_code: item.layer_code,
      sub_segment: item.sub_segment,
      status_tier: item.status_tier,
    };
  }

  const updatedCheckedIds = new Set<number>(preview.updated_items.map((u) => u.entity_id));

  const staleActionMap: Record<number, StaleResolutionAction> = {};
  for (const item of preview.stale_items) {
    // Conservative default: protected nodes default to KEEP; non-protected default to DEMOTE (never silent REMOVE)
    staleActionMap[item.entity_id] = item.is_protected
      ? 'KEEP'
      : item.recommended_action === 'REMOVE'
        ? 'DEMOTE'
        : item.recommended_action;
  }

  return {
    addedMap,
    updatedCheckedIds,
    staleActionMap,
  };
}

export function summarizeTopologyCommitDraft(
  preview: TopologyRefreshPreviewResponse,
  draft: TopologyReviewDraftState,
): {
  addedCount: number;
  updatedCount: number;
  demoteCount: number;
  removeCount: number;
  verifyKeepCount: number;
  totalActionable: number;
} {
  let addedCount = 0;
  for (const cand of preview.added_candidates) {
    if (draft.addedMap[cand.stock_code]?.checked) {
      addedCount += 1;
    }
  }

  const updatedCount = draft.updatedCheckedIds.size;

  let demoteCount = 0;
  let removeCount = 0;
  let verifyKeepCount = 0;
  for (const item of preview.stale_items) {
    const act = draft.staleActionMap[item.entity_id] ?? 'KEEP';
    if (act === 'DEMOTE') demoteCount += 1;
    else if (act === 'REMOVE') removeCount += 1;
    else if (act === 'VERIFY_KEEP') verifyKeepCount += 1;
  }

  return {
    addedCount,
    updatedCount,
    demoteCount,
    removeCount,
    verifyKeepCount,
    totalActionable: addedCount + updatedCount + demoteCount + removeCount + verifyKeepCount,
  };
}

export function buildTopologyCommitPayload(
  preview: TopologyRefreshPreviewResponse,
  draft: TopologyReviewDraftState,
): TopologyRefreshCommitPayload {
  const accept_added = preview.added_candidates
    .filter((c) => draft.addedMap[c.stock_code]?.checked)
    .map((c) => {
      const sel = draft.addedMap[c.stock_code];
      return {
        stock_code: c.stock_code,
        layer_code: sel.layer_code,
        sub_segment: sel.sub_segment.trim() || c.sub_segment,
        status_tier: sel.status_tier,
      };
    });

  const accept_updated_entity_ids = preview.updated_items
    .filter((u) => draft.updatedCheckedIds.has(u.entity_id))
    .map((u) => u.entity_id);

  const stale_actions = preview.stale_items.map((s) => ({
    entity_id: s.entity_id,
    action: draft.staleActionMap[s.entity_id] ?? (s.is_protected ? 'KEEP' : 'DEMOTE'),
  }));

  return {
    preview_id: preview.preview_id,
    accept_added,
    accept_updated_entity_ids,
    stale_actions,
  };
}

export interface TopologyFreshnessDisplay {
  mode: 'VERIFIED_LATEST' | 'UPDATED' | 'INIT';
  /** Concise label for canvas bottom-right plaque, e.g. '图谱最新' or '图谱' */
  plaqueLabel: string;
  /** Label for hub card & switcher menu, e.g. '已核验最新' or '图谱更新' */
  cardLabel: string;
  /** Formatted timestamp text (tabular-nums) */
  timeText: string;
  /** Whether last check confirmed up-to-date after (or alongside) latest structural edit */
  isVerifiedLatest: boolean;
  /** Multi-line tooltip lines showing both check time and structural content change time */
  tooltipLines: string[];
}

function parseIsoMs(raw: string | null | undefined): number | null {
  if (!raw) return null;
  const normalized = raw.includes('T') ? raw : raw.replace(' ', 'T');
  const hasTz = /[zZ]|[+-]\d{2}:\d{2}$/.test(normalized);
  const ms = Date.parse(hasTz ? normalized : `${normalized}Z`);
  return Number.isNaN(ms) ? null : ms;
}

export function resolveEffectiveTopologyTime(
  theme: Pick<ThemeSummary, 'topology_updated_at' | 'updated_at'>,
): string | null {
  return theme.topology_updated_at ?? theme.updated_at ?? null;
}

export function resolveTopologyFreshness(
  theme: Pick<ThemeSummary, 'topology_updated_at' | 'last_topology_check_at' | 'updated_at'>,
  fallback = '初始化就绪',
): TopologyFreshnessDisplay {
  const updatedRaw = resolveEffectiveTopologyTime(theme);
  const checkedRaw = theme.last_topology_check_at ?? null;
  const updatedMs = parseIsoMs(updatedRaw);
  const checkedMs = parseIsoMs(checkedRaw);

  const updatedFmt = updatedRaw ? formatSyncTimestamp(updatedRaw) : '';
  const checkedFmt = checkedRaw ? formatSyncTimestamp(checkedRaw) : '';

  // Verified up-to-date when a successful UP_TO_DATE / commit check occurred at or after latest content edit
  if (checkedMs !== null && checkedFmt && (updatedMs === null || checkedMs >= updatedMs - 5_000)) {
    const isCheckLaterThanEdit = updatedMs !== null && checkedMs - updatedMs > 60_000;
    const tooltipLines = [
      `最近核验最新：${checkedFmt}（与上游最新成分一致）`,
      ...(updatedFmt
        ? [
            isCheckLaterThanEdit
              ? `最近内容变更：${updatedFmt}（本次核验无新增/失效变动）`
              : `最近内容变更：${updatedFmt}`,
          ]
        : []),
    ];
    return {
      mode: 'VERIFIED_LATEST',
      plaqueLabel: '图谱最新',
      cardLabel: '已核验最新',
      timeText: checkedFmt,
      isVerifiedLatest: true,
      tooltipLines,
    };
  }

  if (updatedFmt) {
    const tooltipLines = [
      `图谱内容更新：${updatedFmt}`,
      checkedFmt ? `上次外部核验：${checkedFmt}（之后有本地编辑）` : '尚未执行外部拓扑核验',
    ];
    return {
      mode: 'UPDATED',
      plaqueLabel: '图谱',
      cardLabel: '图谱更新',
      timeText: updatedFmt,
      isVerifiedLatest: false,
      tooltipLines,
    };
  }

  return {
    mode: 'INIT',
    plaqueLabel: '图谱',
    cardLabel: '图谱更新',
    timeText: fallback,
    isVerifiedLatest: false,
    tooltipLines: ['图谱初始化就绪'],
  };
}

export function formatTopologyFreshnessLabel(
  theme: Pick<ThemeSummary, 'topology_updated_at' | 'updated_at'>,
  fallback = '初始化就绪',
): string {
  const raw = resolveEffectiveTopologyTime(theme);
  if (!raw) return fallback;
  return formatSyncTimestamp(raw) || fallback;
}

export function getOriginSourceLabel(origin: string | undefined): string {
  switch (origin) {
    case 'SEED':
      return '精校种子';
    case 'AUTO_JYS':
      return '产业库收录';
    case 'AUTO_EM':
      return '概念库收录';
    case 'MANUAL':
      return '人工新增';
    default:
      return '本地建档';
  }
}

export function selectInitialReviewTab(
  added: TopologyAddedItem[],
  updatedCount: number,
  staleCount: number,
): 'added' | 'updated' | 'stale' {
  if (added.length > 0) return 'added';
  if (staleCount > 0) return 'stale';
  if (updatedCount > 0) return 'updated';
  return 'added';
}
