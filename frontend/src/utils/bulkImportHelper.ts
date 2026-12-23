import type {
  BulkImportCommitItemPayload,
  BulkImportPreviewItem,
  Credibility,
  StatusTier,
} from '../types/graph';

export interface EditableImportRow {
  rowIndex: number;
  selected: boolean;
  stockCode: string;
  name: string;
  industry: string | null;
  layerCode: 'upstream' | 'midstream' | 'downstream';
  subSegment: string;
  relationTier: 'DIRECT' | 'INDIRECT' | 'EQUITY';
  statusTier: StatusTier;
  credibility: Credibility;
  logic: string;
  status: BulkImportPreviewItem['status'];
  candidates: BulkImportPreviewItem['candidates'];
  note: string;
}

export function previewItemsToEditableRows(
  items: BulkImportPreviewItem[],
  defaults: {
    layerCode: 'upstream' | 'midstream' | 'downstream';
    subSegment: string;
    relationTier: 'DIRECT' | 'INDIRECT' | 'EQUITY';
  },
): EditableImportRow[] {
  return items.map((item) => ({
    rowIndex: item.row_index,
    selected: item.status === 'READY',
    stockCode: item.stock_code ?? '',
    name: item.resolved_name ?? item.raw_name ?? '',
    industry: item.industry,
    layerCode: defaults.layerCode,
    subSegment: item.sub_segment?.trim() || defaults.subSegment,
    relationTier: defaults.relationTier,
    statusTier: 'KEY_PLAYER',
    credibility: 'HIGH',
    logic: item.logic ?? '',
    status: item.status,
    candidates: item.candidates,
    note: item.note,
  }));
}

export function isRowCommitEligible(row: EditableImportRow): boolean {
  if (!row.selected) return false;
  if (row.status === 'ALREADY_IN_THEME') return false;
  return /^\d{6}$/.test(row.stockCode.trim());
}

export function buildCommitItems(rows: EditableImportRow[]): BulkImportCommitItemPayload[] {
  const seen = new Set<string>();
  const out: BulkImportCommitItemPayload[] = [];
  for (const row of rows) {
    if (!isRowCommitEligible(row)) continue;
    const code = row.stockCode.trim();
    if (seen.has(code)) continue;
    seen.add(code);
    out.push({
      stock_code: code,
      name: row.name.trim() || null,
      industry: row.industry,
      layer_code: row.layerCode,
      sub_segment: row.subSegment.trim() || '核心环节',
      relation_tier: row.relationTier,
      status_tier: row.statusTier,
      credibility: row.credibility,
      logic: row.logic.trim(),
    });
  }
  return out;
}

export function getImportStatusBadge(status: BulkImportPreviewItem['status']): {
  label: string;
  className: string;
} {
  switch (status) {
    case 'READY':
      return { label: '可导入', className: 'border-emerald-200 bg-emerald-50 text-emerald-700' };
    case 'ALREADY_IN_THEME':
      return { label: '已在主题', className: 'border-slate-200 bg-slate-100 text-slate-500' };
    case 'AMBIGUOUS':
      return { label: '歧义待选', className: 'border-amber-200 bg-amber-50 text-amber-800' };
    default:
      return { label: '未识别', className: 'border-red-200 bg-red-50 text-red-700' };
  }
}
