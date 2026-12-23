import { useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  FileUp,
  Loader2,
  Lock,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';
import {
  applyAiResearchDraft,
  auditEntityReportText,
  extractAiResearchDraft,
  extractAiResearchDraftPdf,
  fetchAiCapabilities,
} from '../../api/client';
import type { AiExtractResponse, ReportAuditResult } from '../../types/graph';
import { getAuditStatusStyle, getFindingCategoryLabel } from '../../utils/auditFormat';

interface AiAuditDraftCardProps {
  themeSlug: string;
  entityId: number;
  onNotify?: (tone: 'success' | 'warning' | 'error', text: string) => void;
}

export function AiAuditDraftCard({ themeSlug, entityId, onNotify }: AiAuditDraftCardProps) {
  const queryClient = useQueryClient();
  const [expanded, setExpanded] = useState(false);
  const [text, setText] = useState('');
  const [auditResult, setAuditResult] = useState<ReportAuditResult | null>(null);
  const [extractResult, setExtractResult] = useState<AiExtractResponse | null>(null);
  const [forceOverrideLocked, setForceOverrideLocked] = useState(false);
  const pdfInputRef = useRef<HTMLInputElement>(null);

  const { data: cap } = useQuery({
    queryKey: ['ai-capabilities'],
    queryFn: fetchAiCapabilities,
    staleTime: 60_000,
  });

  const auditMutation = useMutation({
    mutationFn: () => auditEntityReportText(themeSlug, entityId, text),
    onSuccess: (res) => {
      setAuditResult(res);
      setExtractResult(null);
    },
    onError: (err) => {
      onNotify?.('error', `数值审计失败：${err instanceof Error ? err.message : '未知错误'}`);
    },
  });

  const extractMutation = useMutation({
    mutationFn: () => extractAiResearchDraft(themeSlug, entityId, text),
    onSuccess: (res) => {
      setExtractResult(res);
      setAuditResult(res.audit);
      if (!res.configured) {
        onNotify?.('warning', '未配置 LLM_API_KEY，已自动完成免费防幻觉数值审计');
      }
    },
    onError: (err) => {
      onNotify?.('error', `AI 提取失败：${err instanceof Error ? err.message : '未知错误'}`);
    },
  });

  const pdfMutation = useMutation({
    mutationFn: (file: File) => extractAiResearchDraftPdf(themeSlug, entityId, file),
    onSuccess: (res) => {
      setExtractResult(res);
      setAuditResult(res.audit);
    },
    onError: (err) => {
      onNotify?.('error', `PDF 解析失败：${err instanceof Error ? err.message : '未知错误'}`);
    },
  });

  const applyMutation = useMutation({
    mutationFn: () => {
      if (!extractResult?.draft) throw new Error('无可采纳草稿');
      return applyAiResearchDraft(themeSlug, entityId, extractResult.draft, forceOverrideLocked);
    },
    onSuccess: async (res) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['entity-detail', themeSlug, entityId] }),
        queryClient.invalidateQueries({ queryKey: ['theme-graph', themeSlug] }),
      ]);
      setExtractResult(null);
      onNotify?.('success', res.message);
    },
    onError: (err) => {
      onNotify?.('error', `采纳草稿失败：${err instanceof Error ? err.message : '未知错误'}`);
    },
  });

  const isBusy = auditMutation.isPending || extractMutation.isPending || pdfMutation.isPending;

  return (
    <section
      data-testid="ai-audit-card"
      className="rounded-xl border border-slate-200/85 bg-gradient-to-b from-[#FAFCFF] to-white p-3.5 shadow-xs"
    >
      <button
        type="button"
        data-testid="ai-audit-toggle-btn"
        onClick={() => setExpanded((v) => !v)}
        className="flex w-full items-center justify-between gap-2 text-left"
      >
        <div className="flex items-center gap-1.5 text-[12px] font-semibold text-ink-primary">
          <ShieldCheck className="h-3.5 w-3.5 text-blue-600" />
          <span>研报防幻觉审计与 AI 草稿</span>
          <span
            className={`rounded-full border px-1.5 py-[1px] text-[10px] font-medium ${
              cap?.llm_configured
                ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                : 'border-slate-200 bg-slate-100 text-slate-600'
            }`}
          >
            {cap?.llm_configured ? 'AI + 审计就绪' : '免 Key 1% 容差审计'}
          </span>
        </div>
        {expanded ? (
          <ChevronUp className="h-3.5 w-3.5 text-slate-400" />
        ) : (
          <ChevronDown className="h-3.5 w-3.5 text-slate-400" />
        )}
      </button>

      {expanded && (
        <div data-testid="ai-audit-panel" className="mt-3 space-y-2.5 text-[11.5px]">
          {cap && !cap.llm_configured && (
            <div
              data-testid="ai-unconfigured-notice"
              className="rounded-lg border border-slate-200/80 bg-slate-50 px-2.5 py-2 text-[11px] leading-relaxed text-ink-secondary"
            >
              <span className="font-semibold text-ink-primary">免 Key 数值防幻觉审计默认可用：</span>
              粘贴研报段落即可按 1% 容差交叉核验库内真实行情与财报。若需开启 AI 自动提取结构化草稿，请在{' '}
              <code className="rounded bg-slate-200/70 px-1 py-0.5 text-[10.5px]">backend/.env</code>{' '}
              配置 <code className="rounded bg-slate-200/70 px-1 py-0.5 text-[10.5px]">LLM_API_KEY</code>。
            </div>
          )}

          <textarea
            data-testid="ai-audit-textarea"
            rows={3}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="粘贴券商研报、公告段落或待核验文本（例如：公司总市值 398亿，PE(TTM) 80.9倍，毛利率 27.8%...）"
            className="w-full rounded-lg border border-slate-200 bg-white p-2 text-[11.5px] leading-relaxed text-ink-primary placeholder:text-slate-400 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15"
          />

          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                data-testid="run-report-audit-btn"
                disabled={!text.trim() || isBusy}
                onClick={() => auditMutation.mutate()}
                className="inline-flex h-7 items-center gap-1 rounded-lg bg-[#0F172A] px-2.5 text-[11px] font-semibold text-white transition hover:bg-slate-800 disabled:opacity-45"
              >
                {auditMutation.isPending ? (
                  <Loader2 className="h-3 w-3 animate-spin" />
                ) : (
                  <ShieldCheck className="h-3 w-3" />
                )}
                防幻觉数值审计
              </button>

              <button
                type="button"
                data-testid="run-ai-extract-btn"
                disabled={!text.trim() || isBusy}
                onClick={() => extractMutation.mutate()}
                className="inline-flex h-7 items-center gap-1 rounded-lg border border-blue-200 bg-blue-50/70 px-2.5 text-[11px] font-semibold text-blue-700 transition hover:bg-blue-100/70 disabled:opacity-45"
              >
                {extractMutation.isPending ? (
                  <Loader2 className="h-3 w-3 animate-spin" />
                ) : (
                  <Sparkles className="h-3 w-3" />
                )}
                AI 提取草稿
              </button>
            </div>

            {cap?.pdf_supported && (
              <>
                <input
                  ref={pdfInputRef}
                  type="file"
                  accept="application/pdf,.pdf"
                  className="hidden"
                  onChange={(e) => {
                    const f = e.target.files?.[0];
                    if (f) pdfMutation.mutate(f);
                    e.target.value = '';
                  }}
                />
                <button
                  type="button"
                  disabled={isBusy}
                  onClick={() => pdfInputRef.current?.click()}
                  className="inline-flex h-7 items-center gap-1 rounded-lg border border-slate-200 bg-white px-2 text-[11px] font-medium text-ink-secondary hover:border-blue-300 hover:text-blue-700"
                >
                  <FileUp className="h-3 w-3" />
                  PDF
                </button>
              </>
            )}
          </div>

          {/* Audit Result Display */}
          {auditResult && (
            <div
              data-testid="audit-result-box"
              data-audit-status={auditResult.status}
              className="space-y-2 rounded-lg border border-slate-200 bg-white p-2.5"
            >
              <div
                className={`flex items-center justify-between gap-2 rounded-md border px-2.5 py-1.5 text-[11px] font-semibold ${
                  getAuditStatusStyle(auditResult.status).bannerClass
                }`}
              >
                <span className="flex items-center gap-1.5">
                  {auditResult.status === 'PASS' ? (
                    <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
                  ) : (
                    <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                  )}
                  {auditResult.summary}
                </span>
              </div>

              {auditResult.findings.length > 0 && (
                <div className="space-y-1">
                  {auditResult.findings.map((f, idx) => {
                    const st = getAuditStatusStyle(f.level);
                    return (
                      <div
                        key={idx}
                        className="flex items-start gap-2 rounded-md border border-slate-100 bg-slate-50/70 px-2 py-1.5 text-[10.5px]"
                      >
                        <span
                          className={`shrink-0 rounded border px-1.5 py-[0.5px] text-[9.5px] font-semibold ${st.badgeClass}`}
                        >
                          {getFindingCategoryLabel(f.category)}
                        </span>
                        <div className="min-w-0 flex-1 text-ink-secondary">
                          <span className="font-semibold text-ink-primary">{f.metric}：</span>
                          <span>{f.message}</span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {/* Extracted Draft Diff & Controlled Adoption (only when LLM configured & returned draft) */}
          {extractResult?.draft && (
            <div
              data-testid="ai-draft-preview"
              className="space-y-2 rounded-lg border border-blue-200 bg-blue-50/35 p-2.5 text-[11px]"
            >
              <div className="font-semibold text-blue-900">AI 提取草稿预览（尚未入库，请人工复核）</div>
              {extractResult.draft.tech_barrier_md && (
                <div>
                  <span className="font-medium text-ink-secondary">技术壁垒：</span>
                  <span className="text-ink-primary">{extractResult.draft.tech_barrier_md}</span>
                </div>
              )}
              {extractResult.draft.revenue_exposure && (
                <div>
                  <span className="font-medium text-ink-secondary">业务敞口：</span>
                  <span className="text-ink-primary">{extractResult.draft.revenue_exposure}</span>
                </div>
              )}
              {extractResult.blocked_by_lock_fields.length > 0 && (
                <div className="flex items-center gap-1.5 rounded bg-amber-50 px-2 py-1 text-[10.5px] text-amber-900">
                  <Lock className="h-3 w-3 shrink-0" />
                  <span>
                    以下字段已人工锁定，默认跳过保护：{extractResult.blocked_by_lock_fields.join(', ')}
                  </span>
                </div>
              )}
              <div className="flex items-center justify-between gap-2 pt-1">
                {extractResult.blocked_by_lock_fields.length > 0 ? (
                  <label className="inline-flex cursor-pointer items-center gap-1 text-[10.5px] text-amber-900">
                    <input
                      type="checkbox"
                      checked={forceOverrideLocked}
                      onChange={(e) => setForceOverrideLocked(e.target.checked)}
                    />
                    强制覆盖人工锁字段
                  </label>
                ) : (
                  <span className="text-[10.5px] text-slate-400">仅更新草稿内非空字段</span>
                )}
                <button
                  type="button"
                  data-testid="apply-ai-draft-btn"
                  disabled={applyMutation.isPending}
                  onClick={() => applyMutation.mutate()}
                  className="inline-flex h-7 items-center gap-1 rounded-md bg-blue-600 px-3 text-[11px] font-semibold text-white hover:bg-blue-700 disabled:opacity-50"
                >
                  {applyMutation.isPending && <Loader2 className="h-3 w-3 animate-spin" />}
                  确认采纳草稿
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
