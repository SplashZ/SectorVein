import { useEffect, useMemo, useRef, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardList,
  FileSpreadsheet,
  Image as ImageIcon,
  Loader2,
  RefreshCw,
  Upload,
  X,
} from 'lucide-react';
import {
  commitBulkImport,
  fetchImportCapabilities,
  previewBulkImportFile,
  previewBulkImportImage,
  previewBulkImportText,
} from '../../api/client';
import type {
  BulkImportCommitResponse,
  BulkImportPreviewResponse,
  GraphNodeData,
} from '../../types/graph';
import {
  buildCommitItems,
  getImportStatusBadge,
  previewItemsToEditableRows,
  type EditableImportRow,
} from '../../utils/bulkImportHelper';

type ImportSourceTab = 'text' | 'file' | 'image';

interface BulkImportModalProps {
  themeSlug: string;
  themeName: string;
  layers: Array<{ code: string; name: string }>;
  nodes: GraphNodeData[];
  onClose: () => void;
  onImported: (result: BulkImportCommitResponse) => void;
}

const INPUT_CLASS =
  'h-8 rounded-lg border border-slate-200 bg-white px-2 text-[12px] text-ink-primary placeholder:text-slate-400 transition focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15';

export function BulkImportModal({
  themeSlug,
  themeName,
  layers,
  nodes,
  onClose,
  onImported,
}: BulkImportModalProps) {
  const existingSegments = useMemo(() => {
    const set = new Set<string>();
    for (const n of nodes) {
      if (n.entity_type !== 'CORE_ANCHOR' && n.sub_segment.trim()) {
        set.add(n.sub_segment.trim());
      }
    }
    return Array.from(set);
  }, [nodes]);

  const [sourceTab, setSourceTab] = useState<ImportSourceTab>('text');
  const [rawText, setRawText] = useState('');
  const [selectedFileName, setSelectedFileName] = useState<string | null>(null);
  const [selectedImageName, setSelectedImageName] = useState<string | null>(null);

  const [defaultLayer, setDefaultLayer] = useState<'upstream' | 'midstream' | 'downstream'>('upstream');
  const [defaultSegment, setDefaultSegment] = useState<string>(existingSegments[0] || '核心环节');
  const [defaultRelationTier, setDefaultRelationTier] = useState<'DIRECT' | 'INDIRECT' | 'EQUITY'>('DIRECT');
  const [autoConnectAnchor, setAutoConnectAnchor] = useState(true);
  const [autoSyncMarket, setAutoSyncMarket] = useState(true);

  const [preview, setPreview] = useState<BulkImportPreviewResponse | null>(null);
  const [rows, setRows] = useState<EditableImportRow[]>([]);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);
  const imageInputRef = useRef<HTMLInputElement>(null);

  const { data: capabilities } = useQuery({
    queryKey: ['import-capabilities'],
    queryFn: fetchImportCapabilities,
    staleTime: 60_000,
  });

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [onClose]);

  const applyPreviewResult = (res: BulkImportPreviewResponse) => {
    setPreview(res);
    setRows(
      previewItemsToEditableRows(res.items, {
        layerCode: defaultLayer,
        subSegment: defaultSegment,
        relationTier: defaultRelationTier,
      }),
    );
    setErrorMsg(null);
  };

  const textPreviewMutation = useMutation({
    mutationFn: (text: string) => previewBulkImportText(themeSlug, text),
    onSuccess: applyPreviewResult,
    onError: (err) => {
      setErrorMsg(err instanceof Error ? err.message : '文本解析失败');
    },
  });

  const filePreviewMutation = useMutation({
    mutationFn: (file: File) => previewBulkImportFile(themeSlug, file),
    onSuccess: applyPreviewResult,
    onError: (err) => {
      setErrorMsg(err instanceof Error ? err.message : '文件解析失败');
    },
  });

  const imagePreviewMutation = useMutation({
    mutationFn: (file: File) => previewBulkImportImage(themeSlug, file),
    onSuccess: applyPreviewResult,
    onError: (err) => {
      setErrorMsg(err instanceof Error ? err.message : '图片识别失败');
    },
  });

  const commitMutation = useMutation({
    mutationFn: () =>
      commitBulkImport(themeSlug, {
        items: buildCommitItems(rows),
        auto_connect_anchor: autoConnectAnchor,
        auto_sync_market: autoSyncMarket,
      }),
    onSuccess: (res) => {
      onImported(res);
    },
    onError: (err) => {
      setErrorMsg(err instanceof Error ? err.message : '批量入图失败');
    },
  });

  const isPreviewLoading =
    textPreviewMutation.isPending || filePreviewMutation.isPending || imagePreviewMutation.isPending;

  const eligibleCommitItems = useMemo(() => buildCommitItems(rows), [rows]);

  const layerLabels = useMemo(() => {
    const map: Record<string, string> = {
      upstream: '上游',
      midstream: '中游',
      downstream: '下游',
    };
    for (const l of layers) {
      map[l.code] = l.name.split('：')[0] || l.name;
    }
    return map;
  }, [layers]);

  const handleApplyDefaultsToAll = () => {
    setRows((prev) =>
      prev.map((r) =>
        r.status === 'ALREADY_IN_THEME'
          ? r
          : {
              ...r,
              layerCode: defaultLayer,
              subSegment: defaultSegment.trim() || r.subSegment,
              relationTier: defaultRelationTier,
            },
      ),
    );
  };

  const updateRow = (rowIndex: number, patch: Partial<EditableImportRow>) => {
    setRows((prev) => prev.map((r) => (r.rowIndex === rowIndex ? { ...r, ...patch } : r)));
  };

  const handleResolveCandidate = (rowIndex: number, stockCode: string) => {
    setRows((prev) =>
      prev.map((r) => {
        if (r.rowIndex !== rowIndex) return r;
        const cand = r.candidates.find((c) => c.stock_code === stockCode);
        if (!cand) return r;
        return {
          ...r,
          stockCode: cand.stock_code,
          name: cand.name,
          status: 'READY',
          selected: true,
          note: `已人工确认候选：${cand.name} (${cand.stock_code})`,
        };
      }),
    );
  };

  return (
    <div
      data-testid="bulk-import-modal"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/35 p-4 backdrop-blur-[2px]"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="flex max-h-[88vh] w-full max-w-4xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
        {/* Header */}
        <div className="flex shrink-0 items-center justify-between border-b border-slate-100 px-5 py-3.5">
          <div>
            <h2 className="text-[15px] font-semibold text-ink-primary">
              批量智能导入标的 · {themeName}
            </h2>
            <p className="mt-0.5 text-[11.5px] text-ink-secondary">
              两段式“先解析预览审核 → 再确认入图”，自动保留前导零、去重与歧义人工确认（单次上限{' '}
              <span className="tabular-nums font-medium">{capabilities?.max_rows ?? 120}</span> 家）
            </p>
          </div>
          <button
            type="button"
            data-testid="bulk-import-close-btn"
            onClick={onClose}
            aria-label="关闭批量导入窗口"
            className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Body */}
        <div className="editorial-scroll flex-1 space-y-4 overflow-y-auto px-5 py-4">
          {/* Source Selector Tabs */}
          <div className="grid grid-cols-3 gap-1.5 rounded-xl border border-slate-200/85 bg-slate-100/75 p-1">
            {(
              [
                { id: 'text', label: '粘贴文本 / 名单', icon: ClipboardList },
                { id: 'file', label: '上传 CSV / Excel', icon: FileSpreadsheet },
                { id: 'image', label: '截图识别（可选）', icon: ImageIcon },
              ] as const
            ).map((tab) => {
              const Icon = tab.icon;
              const active = sourceTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  data-testid={`import-tab-${tab.id}`}
                  onClick={() => {
                    setSourceTab(tab.id);
                    setErrorMsg(null);
                  }}
                  className={[
                    'inline-flex items-center justify-center gap-1.5 rounded-lg px-3 py-1.5 text-[12px] font-semibold transition',
                    active
                      ? 'bg-white text-ink-primary shadow-xs'
                      : 'text-ink-secondary hover:text-ink-primary',
                  ].join(' ')}
                >
                  <Icon className="h-3.5 w-3.5 text-blue-600" />
                  {tab.label}
                </button>
              );
            })}
          </div>

          {/* Source Input Area */}
          {sourceTab === 'text' && (
            <div className="space-y-2 rounded-xl border border-slate-200/80 bg-slate-50/60 p-3.5">
              <div className="flex items-center justify-between text-[11.5px] text-ink-secondary">
                <span>支持每行「代码 简称 细分赛道」、逗号/顿号/制表符分隔，或直接从券商研报粘贴代码表</span>
                <span className="text-[11px] text-slate-400">自动识别 6 位代码与全角简称</span>
              </div>
              <textarea
                data-testid="bulk-import-textarea"
                rows={4}
                value={rawText}
                onChange={(e) => setRawText(e.target.value)}
                placeholder={'示例：\n002463 沪电股份 PCB·CCL·ABF载板\n000034 神州数码 昇腾整机OEM\n或直接粘贴：002463、300308、601138'}
                className="w-full rounded-lg border border-slate-200 bg-white p-2.5 text-[12px] leading-relaxed text-ink-primary placeholder:text-slate-400 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15"
              />
              <div className="flex items-center justify-end gap-2">
                {rawText.trim() && (
                  <button
                    type="button"
                    onClick={() => {
                      setRawText('');
                      setPreview(null);
                      setRows([]);
                    }}
                    className="rounded-lg border border-slate-200 bg-white px-2.5 py-1 text-[11.5px] font-medium text-ink-secondary hover:bg-slate-50"
                  >
                    清空
                  </button>
                )}
                <button
                  type="button"
                  data-testid="bulk-import-preview-btn"
                  disabled={!rawText.trim() || isPreviewLoading}
                  onClick={() => textPreviewMutation.mutate(rawText)}
                  className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-[#0F172A] px-3.5 text-[12px] font-semibold text-white transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {textPreviewMutation.isPending ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Upload className="h-3.5 w-3.5" />
                  )}
                  解析预览
                </button>
              </div>
            </div>
          )}

          {sourceTab === 'file' && (
            <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50/70 p-5 text-center">
              <input
                ref={fileInputRef}
                data-testid="bulk-import-file-input"
                type="file"
                accept=".csv,.txt,.xlsx"
                className="hidden"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (!file) return;
                  setSelectedFileName(file.name);
                  filePreviewMutation.mutate(file);
                  e.target.value = '';
                }}
              />
              <FileSpreadsheet className="mx-auto h-7 w-7 text-blue-600/80" />
              <div className="mt-2 text-[13px] font-semibold text-ink-primary">
                选择 `.xlsx` 或 `.csv` 表格文件上传解析
              </div>
              <p className="mt-1 text-[11.5px] text-ink-secondary">
                自动兼容 UTF-8 / UTF-16 / GBK 编码并严格保留前导零（如 000034）；不支持旧版 .xls；上限{' '}
                {capabilities?.max_file_mb ?? 5}MB
              </p>
              <div className="mt-3 flex items-center justify-center gap-2">
                <button
                  type="button"
                  disabled={isPreviewLoading}
                  onClick={() => fileInputRef.current?.click()}
                  className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-[#0F172A] px-4 text-[12px] font-semibold text-white transition hover:bg-slate-800 disabled:opacity-50"
                >
                  {filePreviewMutation.isPending ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Upload className="h-3.5 w-3.5" />
                  )}
                  选择表格文件
                </button>
                {selectedFileName && (
                  <span className="text-[11.5px] text-ink-secondary">最近文件：{selectedFileName}</span>
                )}
              </div>
            </div>
          )}

          {sourceTab === 'image' && (
            <div className="space-y-2.5 rounded-xl border border-slate-200/80 bg-slate-50/70 p-4">
              {capabilities && !capabilities.vision_configured && (
                <div
                  data-testid="vision-unconfigured-notice"
                  className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50/90 px-3 py-2 text-[11.5px] leading-relaxed text-amber-900"
                >
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" />
                  <div>
                    <span className="font-semibold">当前未配置 VISION_API_KEY（零 Key 安全降级）：</span>
                    您可直接使用「粘贴文本」或「上传 CSV / Excel」零配置批量导入；如需解析券商研报/行情截图，请在{' '}
                    <code className="rounded bg-amber-100 px-1 py-0.5 text-[11px]">backend/.env</code>{' '}
                    配置 <code className="rounded bg-amber-100 px-1 py-0.5 text-[11px]">VISION_API_KEY</code> 后重启后端自动生效。
                  </div>
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-dashed border-slate-300 bg-white px-4 py-3.5">
                <input
                  ref={imageInputRef}
                  data-testid="bulk-import-image-input"
                  type="file"
                  accept="image/png,image/jpeg,image/webp"
                  className="hidden"
                  onChange={(e) => {
                    const file = e.target.files?.[0];
                    if (!file) return;
                    setSelectedImageName(file.name);
                    imagePreviewMutation.mutate(file);
                    e.target.value = '';
                  }}
                />
                <div className="flex items-center gap-2.5">
                  <ImageIcon className="h-6 w-6 text-slate-500" />
                  <div>
                    <div className="text-[12.5px] font-semibold text-ink-primary">
                      上传产业链表格 / 研报截图（PNG / JPEG / WebP）
                    </div>
                    <div className="text-[11px] text-ink-secondary">
                      上限 {capabilities?.max_image_mb ?? 8}MB；提取结果强制进入下方人工审核表，不自动入库
                    </div>
                  </div>
                </div>
                <button
                  type="button"
                  disabled={isPreviewLoading}
                  onClick={() => imageInputRef.current?.click()}
                  className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 text-[12px] font-semibold text-ink-primary transition hover:border-blue-300 hover:bg-blue-50/40 disabled:opacity-50"
                >
                  {imagePreviewMutation.isPending ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Upload className="h-3.5 w-3.5" />
                  )}
                  {selectedImageName ? '重新选择截图' : '选择截图文件'}
                </button>
              </div>
            </div>
          )}

          {errorMsg && (
            <div
              data-testid="bulk-import-error"
              className="flex items-center gap-2 rounded-xl border border-red-200 bg-red-50/90 px-3.5 py-2 text-[12px] text-red-700"
            >
              <AlertTriangle className="h-4 w-4 shrink-0" />
              <span>{errorMsg}</span>
            </div>
          )}

          {/* Stage 2: Preview & Audit Table */}
          {preview && (
            <div data-testid="bulk-import-preview-table" className="space-y-3">
              {/* Summary Strip */}
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-200/90 bg-slate-50/80 px-3.5 py-2.5">
                <div className="flex flex-wrap items-center gap-2 text-[11.5px]">
                  <span className="font-semibold text-ink-primary">{preview.message}</span>
                  <span className="tabular-nums rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700">
                    可导入 {preview.ready_count}
                  </span>
                  <span className="tabular-nums rounded-full border border-slate-200 bg-white px-2 py-0.5 text-[11px] font-medium text-slate-600">
                    已在主题 {preview.already_count}
                  </span>
                  {preview.ambiguous_count > 0 && (
                    <span className="tabular-nums rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-800">
                      歧义待选 {preview.ambiguous_count}
                    </span>
                  )}
                  {preview.unresolved_count > 0 && (
                    <span className="tabular-nums rounded-full border border-red-200 bg-red-50 px-2 py-0.5 text-[11px] font-semibold text-red-700">
                      未识别 {preview.unresolved_count}
                    </span>
                  )}
                </div>
              </div>

              {/* Default Settings & Bulk Apply */}
              {rows.length > 0 && (
                <div className="flex flex-wrap items-center gap-2 rounded-xl border border-slate-200/80 bg-white px-3 py-2 text-[11.5px]">
                  <span className="font-medium text-ink-secondary">默认归属：</span>
                  <select
                    value={defaultLayer}
                    onChange={(e) =>
                      setDefaultLayer(e.target.value as 'upstream' | 'midstream' | 'downstream')
                    }
                    className={INPUT_CLASS}
                  >
                    <option value="upstream">{layerLabels.upstream}</option>
                    <option value="midstream">{layerLabels.midstream}</option>
                    <option value="downstream">{layerLabels.downstream}</option>
                  </select>
                  <input
                    type="text"
                    list="bulk-import-segments"
                    value={defaultSegment}
                    onChange={(e) => setDefaultSegment(e.target.value)}
                    placeholder="默认细分赛道"
                    className={`${INPUT_CLASS} w-40`}
                  />
                  <datalist id="bulk-import-segments">
                    {existingSegments.map((seg) => (
                      <option key={seg} value={seg} />
                    ))}
                  </datalist>
                  <select
                    value={defaultRelationTier}
                    onChange={(e) =>
                      setDefaultRelationTier(e.target.value as 'DIRECT' | 'INDIRECT' | 'EQUITY')
                    }
                    className={INPUT_CLASS}
                  >
                    <option value="DIRECT">直接供应</option>
                    <option value="INDIRECT">二级间接</option>
                    <option value="EQUITY">股权参股</option>
                  </select>
                  <button
                    type="button"
                    onClick={handleApplyDefaultsToAll}
                    className="inline-flex h-8 items-center gap-1 rounded-lg border border-slate-200 bg-slate-50 px-2.5 text-[11.5px] font-medium text-ink-secondary transition hover:border-blue-300 hover:text-blue-700"
                  >
                    <RefreshCw className="h-3 w-3" />
                    应用到全部待导行
                  </button>
                </div>
              )}

              {/* Audit Table */}
              {rows.length > 0 && (
                <div className="overflow-x-auto rounded-xl border border-slate-200">
                  <table className="w-full border-collapse text-left text-[11.5px]">
                    <thead>
                      <tr className="border-b border-slate-200 bg-slate-50/90 text-[11px] font-semibold text-ink-secondary">
                        <th className="w-9 px-2.5 py-2 text-center">选</th>
                        <th className="w-24 px-2 py-2">状态</th>
                        <th className="w-28 px-2 py-2">股票代码</th>
                        <th className="min-w-[140px] px-2 py-2">公司简称 / 候选确认</th>
                        <th className="w-24 px-2 py-2">所属层级</th>
                        <th className="min-w-[145px] px-2 py-2">细分赛道</th>
                        <th className="w-24 px-2 py-2">关联方式</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 bg-white">
                      {rows.map((row) => {
                        const badge = getImportStatusBadge(row.status);
                        const disabled = row.status === 'ALREADY_IN_THEME';
                        return (
                          <tr
                            key={row.rowIndex}
                            data-testid={`import-preview-row-${row.rowIndex}`}
                            className={disabled ? 'bg-slate-50/55 text-slate-400' : 'hover:bg-blue-50/20'}
                          >
                            <td className="px-2.5 py-2 text-center">
                              <input
                                type="checkbox"
                                checked={row.selected}
                                disabled={disabled}
                                onChange={(e) =>
                                  updateRow(row.rowIndex, { selected: e.target.checked })
                                }
                                className="h-3.5 w-3.5 rounded border-slate-300 text-blue-600 focus:ring-blue-500 disabled:opacity-40"
                              />
                            </td>
                            <td className="px-2 py-2">
                              <span
                                title={row.note}
                                className={`inline-block whitespace-nowrap rounded-full border px-2 py-0.5 text-[10.5px] font-semibold ${badge.className}`}
                              >
                                {badge.label}
                              </span>
                            </td>
                            <td className="px-2 py-2">
                              <input
                                type="text"
                                value={row.stockCode}
                                disabled={disabled}
                                maxLength={6}
                                placeholder="6位代码"
                                onChange={(e) => {
                                  const val = e.target.value.replace(/\D/g, '').slice(0, 6);
                                  updateRow(row.rowIndex, {
                                    stockCode: val,
                                    status:
                                      val.length === 6 && row.status === 'UNRESOLVED'
                                        ? 'READY'
                                        : row.status,
                                    selected: val.length === 6 ? true : row.selected,
                                  });
                                }}
                                className="tabular-nums h-7 w-24 rounded-md border border-slate-200 bg-white px-2 text-[11.5px] font-medium text-ink-primary disabled:bg-slate-100 disabled:text-slate-400"
                              />
                            </td>
                            <td className="px-2 py-2">
                              {row.status === 'AMBIGUOUS' && row.candidates.length > 0 ? (
                                <select
                                  data-testid={`import-candidate-select-${row.rowIndex}`}
                                  defaultValue=""
                                  onChange={(e) =>
                                    handleResolveCandidate(row.rowIndex, e.target.value)
                                  }
                                  className="h-7 w-full rounded-md border border-amber-300 bg-amber-50/70 px-1.5 text-[11.5px] font-medium text-amber-900"
                                >
                                  <option value="" disabled>
                                    请选择精确匹配 ({row.candidates.length})...
                                  </option>
                                  {row.candidates.map((c) => (
                                    <option key={c.stock_code} value={c.stock_code}>
                                      {c.name} ({c.stock_code})
                                    </option>
                                  ))}
                                </select>
                              ) : (
                                <div>
                                  <input
                                    type="text"
                                    value={row.name}
                                    disabled={disabled}
                                    placeholder="股票简称"
                                    onChange={(e) =>
                                      updateRow(row.rowIndex, { name: e.target.value })
                                    }
                                    className="h-7 w-full rounded-md border border-slate-200 bg-white px-2 text-[11.5px] text-ink-primary disabled:bg-slate-100 disabled:text-slate-400"
                                  />
                                  {row.note && (
                                    <div className="mt-0.5 truncate text-[10px] text-slate-400" title={row.note}>
                                      {row.note}
                                    </div>
                                  )}
                                </div>
                              )}
                            </td>
                            <td className="px-2 py-2">
                              <select
                                value={row.layerCode}
                                disabled={disabled}
                                onChange={(e) =>
                                  updateRow(row.rowIndex, {
                                    layerCode: e.target.value as
                                      | 'upstream'
                                      | 'midstream'
                                      | 'downstream',
                                  })
                                }
                                className="h-7 w-full rounded-md border border-slate-200 bg-white px-1.5 text-[11.5px] disabled:bg-slate-100"
                              >
                                <option value="upstream">{layerLabels.upstream}</option>
                                <option value="midstream">{layerLabels.midstream}</option>
                                <option value="downstream">{layerLabels.downstream}</option>
                              </select>
                            </td>
                            <td className="px-2 py-2">
                              <input
                                type="text"
                                list="bulk-import-segments"
                                value={row.subSegment}
                                disabled={disabled}
                                onChange={(e) =>
                                  updateRow(row.rowIndex, { subSegment: e.target.value })
                                }
                                className="h-7 w-full rounded-md border border-slate-200 bg-white px-2 text-[11.5px] disabled:bg-slate-100"
                              />
                            </td>
                            <td className="px-2 py-2">
                              <select
                                value={row.relationTier}
                                disabled={disabled}
                                onChange={(e) =>
                                  updateRow(row.rowIndex, {
                                    relationTier: e.target.value as
                                      | 'DIRECT'
                                      | 'INDIRECT'
                                      | 'EQUITY',
                                  })
                                }
                                className="h-7 w-full rounded-md border border-slate-200 bg-white px-1.5 text-[11.5px] disabled:bg-slate-100"
                              >
                                <option value="DIRECT">直接供应</option>
                                <option value="INDIRECT">二级间接</option>
                                <option value="EQUITY">股权参股</option>
                              </select>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-t border-slate-100 bg-slate-50/75 px-5 py-3">
          <div className="flex flex-wrap items-center gap-4 text-[11.5px] text-ink-secondary">
            <label className="inline-flex cursor-pointer items-center gap-1.5">
              <input
                type="checkbox"
                checked={autoConnectAnchor}
                onChange={(e) => setAutoConnectAnchor(e.target.checked)}
                className="h-3.5 w-3.5 rounded border-slate-300 text-blue-600"
              />
              <span>自动连线至核心锚点</span>
            </label>
            <label className="inline-flex cursor-pointer items-center gap-1.5">
              <input
                type="checkbox"
                checked={autoSyncMarket}
                onChange={(e) => setAutoSyncMarket(e.target.checked)}
                className="h-3.5 w-3.5 rounded border-slate-300 text-blue-600"
              />
              <span>入图时同步最新行情</span>
            </label>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClose}
              className="h-8 rounded-lg border border-slate-200 bg-white px-3 text-[12px] font-medium text-ink-secondary transition hover:bg-slate-50"
            >
              取消
            </button>
            <button
              type="button"
              data-testid="bulk-import-commit-btn"
              disabled={eligibleCommitItems.length === 0 || commitMutation.isPending}
              onClick={() => commitMutation.mutate()}
              className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-blue-600 px-4 text-[12px] font-semibold text-white shadow-xs transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {commitMutation.isPending ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <CheckCircle2 className="h-3.5 w-3.5" />
              )}
              <span className="tabular-nums">
                确认批量入图 ({eligibleCommitItems.length})
              </span>
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
