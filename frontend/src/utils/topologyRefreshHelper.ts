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

export function resolveEffectiveTopologyTime(theme: Pick<ThemeSummary, 'topology_updated_at' | 'updated_at'>): string | null {
  return theme.topology_updated_at ?? theme.updated_at ?? null;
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
