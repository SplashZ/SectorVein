import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertTriangle,
  BookmarkPlus,
  CalendarClock,
  Check,
  ExternalLink,
  FileText,
  Newspaper,
  RefreshCw,
  ShieldAlert,
  TrendingUp,
  Users,
} from 'lucide-react';
import { adoptResearchEvidence, fetchEntityIntel } from '../../api/client';
import type {
  AdoptEvidencePayload,
  BrokerReportItem,
  ResearchEvidence,
  StockNewsItem,
} from '../../types/graph';
import { getPreStRiskMeta } from '../../utils/evidenceFreshness';
import { formatPercent, formatSyncTimestamp, formatYuanYi, getAshareDeltaClass } from '../../utils/financialFormat';
import { AiAuditDraftCard } from './AiAuditDraftCard';

interface ConsensusAndPreviewSectionProps {
  entityId: number;
  enabled: boolean;
}

/** Compact consensus EPS + earnings preview + dividends block shown inside Tab 2 ("财务与预期"). */
export function ConsensusAndPreviewSection({ entityId, enabled }: ConsensusAndPreviewSectionProps) {
  const { data, isLoading, isFetching, refetch } = useQuery({
    queryKey: ['entity-intel', entityId, 'reports,disclosures'],
    queryFn: () => fetchEntityIntel(entityId, ['reports', 'disclosures'], false),
    enabled,
    staleTime: 5 * 60_000,
  });

  if (!enabled) return null;

  const consensus = data?.reports?.data?.consensus_eps ?? [];
  const forecasts = data?.disclosures?.data?.earnings_preview?.forecasts ?? [];
  const express = data?.disclosures?.data?.earnings_preview?.express ?? [];
  const dividends = data?.disclosures?.data?.dividends?.plans ?? [];

  return (
    <section
      data-testid="consensus-preview-section"
      className="space-y-2.5 rounded-xl border border-slate-200/80 bg-slate-50/55 p-3.5"
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 text-[12px] font-semibold text-ink-primary">
          <TrendingUp className="h-3.5 w-3.5 text-indigo-600" />
          一致预期 EPS 与业绩前瞻
        </div>
        <button
          type="button"
          onClick={() => void refetch()}
          disabled={isFetching}
          className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[10px] font-medium text-ink-secondary hover:border-blue-300 hover:text-blue-700 disabled:opacity-50"
        >
          <RefreshCw className={`h-2.5 w-2.5 ${isFetching ? 'animate-spin' : ''}`} />
          刷新
        </button>
      </div>

      {isLoading ? (
        <div className="py-3 text-center text-[11px] text-slate-400">正在按需拉取一致预期与业绩预告...</div>
      ) : (
        <div className="space-y-2.5 text-[11px]">
          {/* Consensus EPS row */}
          <div>
            <div className="mb-1 flex items-center justify-between text-[10.5px] text-slate-500">
              <span>市场一致预期 EPS（元/股）</span>
              {data?.reports?.is_stale && (
                <span className="rounded bg-amber-100 px-1 text-[10px] text-amber-800">历史缓存</span>
              )}
            </div>
            {consensus.length > 0 ? (
              <div className="grid grid-cols-3 gap-1.5">
                {consensus.slice(0, 3).map((item) => (
                  <div
                    key={item.fiscal_year}
                    className="rounded-lg border border-slate-200/75 bg-white px-2.5 py-1.5"
                  >
                    <div className="tabular-nums text-[10px] text-slate-400">{item.fiscal_year}E</div>
                    <div className="tabular-nums mt-0.5 text-[12.5px] font-bold text-ink-primary">
                      {item.consensus_eps !== null ? `¥${item.consensus_eps.toFixed(2)}` : '—'}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <div className="rounded-lg border border-dashed border-slate-200 bg-white/70 px-2.5 py-2 text-[11px] text-slate-400">
                {data?.reports?.warning || '暂无一致预期数据（可切至「研报与披露」查看单家券商 EPS 预测）'}
              </div>
            )}
          </div>

          {/* Earnings forecast / express */}
          {(forecasts.length > 0 || express.length > 0) && (
            <div className="space-y-1.5">
              <div className="text-[10.5px] text-slate-500">近期业绩预告 / 快报</div>
              {express.slice(0, 1).map((ex, i) => (
                <div key={`ex-${i}`} className="rounded-lg border border-blue-100 bg-white px-2.5 py-2">
                  <div className="flex items-center justify-between text-[10.5px]">
                    <span className="font-semibold text-blue-700">业绩快报 · {ex.report_date}</span>
                    <span className="tabular-nums text-slate-400">{ex.notice_date}</span>
                  </div>
                  <div className="tabular-nums mt-1 text-[11px] text-ink-secondary">
                    营收 {formatYuanYi(ex.revenue_yi)}（{formatPercent(ex.revenue_yoy_pct, true, 1)}） · 归母净利{' '}
                    {formatYuanYi(ex.net_profit_yi)}（{formatPercent(ex.net_profit_yoy_pct, true, 1)}）
                  </div>
                </div>
              ))}
              {forecasts.slice(0, 2).map((fc, i) => (
                <div key={`fc-${i}`} className="rounded-lg border border-slate-200/80 bg-white px-2.5 py-2">
                  <div className="flex items-center justify-between text-[10.5px]">
                    <span className="font-semibold text-ink-primary">
                      {fc.predict_type || '业绩预告'} · {fc.report_date}
                    </span>
                    <span className="tabular-nums text-slate-400">{fc.notice_date}</span>
                  </div>
                  {fc.summary && <p className="mt-1 line-clamp-2 text-[11px] text-ink-secondary">{fc.summary}</p>}
                </div>
              ))}
            </div>
          )}

          {/* Recent cash dividends */}
          {dividends.length > 0 && (
            <div>
              <div className="mb-1 text-[10.5px] text-slate-500">近期分红方案</div>
              <div className="space-y-1">
                {dividends.slice(0, 2).map((d, idx) => (
                  <div
                    key={idx}
                    className="flex items-center justify-between gap-2 rounded-lg border border-slate-200/70 bg-white px-2.5 py-1.5 text-[11px]"
                  >
                    <span className="truncate font-medium text-ink-primary" title={d.plan_text}>
                      {d.plan_text}
                    </span>
                    <span className="tabular-nums shrink-0 text-[10px] text-slate-400">
                      {d.ex_dividend_date || d.report_date || '—'}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

interface IntelResearchTabProps {
  themeSlug: string;
  entityId: number;
  existingEvidences: ResearchEvidence[];
  onNotify?: (tone: 'success' | 'warning' | 'error', text: string) => void;
}

/** Tab 3 ("研报与披露"): lazy-loaded broker reports (with 1-click adopt), news, disclosures & Pre-ST. */
export function IntelResearchTab({
  themeSlug,
  entityId,
  existingEvidences,
  onNotify,
}: IntelResearchTabProps) {
  const queryClient = useQueryClient();
  const [forceCount, setForceCount] = useState(0);
  const [adoptingKey, setAdoptingKey] = useState<string | null>(null);

  const { data, isLoading, isFetching, error } = useQuery({
    queryKey: ['entity-intel', entityId, 'full', forceCount],
    queryFn: () => fetchEntityIntel(entityId, ['reports', 'news', 'disclosures', 'pre_st'], forceCount > 0),
    staleTime: 5 * 60_000,
  });

  const adoptMutation = useMutation({
    mutationFn: (payload: AdoptEvidencePayload) => adoptResearchEvidence(themeSlug, entityId, payload),
    onSuccess: async (res) => {
      setAdoptingKey(null);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['entity-detail', themeSlug, entityId] }),
        queryClient.invalidateQueries({ queryKey: ['theme-graph', themeSlug] }),
      ]);
      onNotify?.(res.duplicate ? 'warning' : 'success', res.message);
    },
    onError: (err) => {
      setAdoptingKey(null);
      onNotify?.('error', `采纳证据失败：${err instanceof Error ? err.message : '未知错误'}`);
    },
  });

  const isAlreadyAdopted = (title: string, url?: string | null): boolean =>
    existingEvidences.some(
      (ev) => (url && ev.url && ev.url.trim() === url.trim()) || ev.title.trim() === title.trim(),
    );

  const handleAdoptReport = (rep: BrokerReportItem) => {
    const title = `${rep.brokerage}：${rep.title}`.slice(0, 220);
    const parts: string[] = [];
    if (rep.rating) parts.push(`评级：${rep.rating}`);
    if (rep.analyst) parts.push(`分析师：${rep.analyst}`);
    if (rep.eps_this_year !== null) parts.push(`当年预测 EPS ${rep.eps_this_year} 元`);
    if (rep.eps_next_year !== null) parts.push(`次年预测 EPS ${rep.eps_next_year} 元`);
    setAdoptingKey(rep.url || title);
    adoptMutation.mutate({
      source_type: 'REPORT',
      title,
      url: rep.url,
      excerpt: parts.length > 0 ? parts.join('；') : rep.title,
      published_date: rep.publish_date,
    });
  };

  const handleAdoptNews = (item: StockNewsItem) => {
    setAdoptingKey(item.url || item.title);
    adoptMutation.mutate({
      source_type: 'ANNOUNCEMENT',
      title: item.title.slice(0, 220),
      url: item.url,
      excerpt: item.snippet || `${item.source}：${item.title}`,
      published_date: item.published_date,
    });
  };

  if (isLoading) {
    return (
      <div
        data-testid="intel-loading"
        className="flex flex-col items-center justify-center gap-2 py-12 text-[12px] text-slate-400"
      >
        <RefreshCw className="h-4 w-4 animate-spin text-blue-600" />
        正在按需拉取券商研报、资讯与披露面风控数据...
      </div>
    );
  }

  if (error || !data) {
    return (
      <div className="rounded-xl border border-red-200 bg-red-50/70 p-4 text-[12px] text-red-700">
        情报拉取失败：{error instanceof Error ? error.message : '网络异常'}
      </div>
    );
  }

  const reportsMod = data.reports;
  const newsMod = data.news;
  const discMod = data.disclosures;
  const preStMod = data.pre_st;
  const reports = reportsMod?.data?.reports ?? [];
  const newsItems = newsMod?.data?.items ?? [];
  const lockups = discMod?.data?.lockups ?? null;
  const shareholders = discMod?.data?.shareholders ?? null;
  const fundFlow = discMod?.data?.fund_flow ?? null;
  const preSt = preStMod?.data ?? {};
  const preStMeta = getPreStRiskMeta(preSt.risk_level);

  return (
    <div data-testid="intel-research-tab" className="space-y-4">
      {/* Top refresh bar */}
      <div className="flex items-center justify-between gap-2 rounded-lg border border-slate-200/80 bg-slate-50/80 px-3 py-2 text-[11px] text-ink-secondary">
        <span className="truncate">
          {reportsMod?.from_cache || discMod?.from_cache ? '已命中本地 TTL 缓存' : '已实时获取公开披露'}
          {reportsMod?.fetched_at ? ` · ${formatSyncTimestamp(reportsMod.fetched_at)}` : ''}
        </span>
        <button
          type="button"
          data-testid="intel-force-refresh-btn"
          disabled={isFetching}
          onClick={() => setForceCount((c) => c + 1)}
          className="inline-flex shrink-0 items-center gap-1 rounded-md border border-slate-200 bg-white px-2 py-0.5 text-[11px] font-medium text-ink-secondary transition hover:border-blue-300 hover:text-blue-700 disabled:opacity-50"
        >
          <RefreshCw className={`h-3 w-3 ${isFetching ? 'animate-spin' : ''}`} />
          强制刷新
        </button>
      </div>

      {/* M10 Anti-Hallucination Numeric Audit & Optional AI Draft Card */}
      <AiAuditDraftCard themeSlug={themeSlug} entityId={entityId} onNotify={onNotify} />

      {/* 1. Broker Research Reports with One-Click Evidence Adoption */}
      <section data-testid="intel-reports-section" className="space-y-2">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 text-[12px] font-semibold text-ink-primary">
            <FileText className="h-3.5 w-3.5 text-blue-600" />
            近期券商研报（{reports.length}）
          </div>
          {reportsMod?.is_stale && (
            <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-800">
              历史缓存兜底
            </span>
          )}
        </div>

        {reportsMod?.warning && (
          <div className="rounded-lg border border-amber-200/80 bg-amber-50/70 px-2.5 py-1.5 text-[11px] text-amber-800">
            {reportsMod.warning}
          </div>
        )}

        {reports.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-200 px-3 py-4 text-center text-[11px] text-slate-400">
            近两年暂无公开券商研报覆盖记录
          </div>
        ) : (
          <div className="space-y-2">
            {reports.slice(0, 6).map((rep, idx) => {
              const titleWithBroker = `${rep.brokerage}：${rep.title}`;
              const adopted = isAlreadyAdopted(titleWithBroker, rep.url);
              const isBusy = adoptingKey === (rep.url || titleWithBroker) && adoptMutation.isPending;
              return (
                <div
                  key={`${rep.publish_date}-${idx}`}
                  data-testid={`broker-report-card-${idx}`}
                  className="rounded-xl border border-slate-200/85 bg-white p-3 text-[11px] shadow-xs"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="rounded bg-blue-50 px-1.5 py-0.5 text-[10px] font-semibold text-blue-700">
                        {rep.brokerage}
                      </span>
                      {rep.rating && (
                        <span className="rounded bg-emerald-50 px-1.5 py-0.5 text-[10px] font-medium text-emerald-700">
                          {rep.rating}
                        </span>
                      )}
                      {rep.publish_date && (
                        <span className="tabular-nums text-[10px] text-slate-400">{rep.publish_date}</span>
                      )}
                    </div>
                    <button
                      type="button"
                      data-testid={`adopt-report-btn-${idx}`}
                      disabled={adopted || isBusy}
                      onClick={() => handleAdoptReport(rep)}
                      className={[
                        'inline-flex shrink-0 items-center gap-1 rounded-md border px-2 py-0.5 text-[10px] font-semibold transition',
                        adopted
                          ? 'border-emerald-200 bg-emerald-50 text-emerald-700'
                          : 'border-blue-200 bg-blue-50/70 text-blue-700 hover:bg-blue-600 hover:text-white',
                      ].join(' ')}
                    >
                      {adopted ? <Check className="h-3 w-3" /> : <BookmarkPlus className="h-3 w-3" />}
                      {adopted ? '已收录' : isBusy ? '采纳中' : '采纳为证据'}
                    </button>
                  </div>

                  <div className="mt-1.5 font-semibold leading-snug text-ink-primary">{rep.title}</div>

                  <div className="mt-1.5 flex flex-wrap items-center justify-between gap-2 text-[10.5px] text-slate-500">
                    <span className="tabular-nums">
                      {rep.eps_this_year !== null ? `今年EPS ${rep.eps_this_year}` : ''}
                      {rep.eps_next_year !== null ? ` · 明年 ${rep.eps_next_year}` : ''}
                      {rep.pe_this_year !== null ? ` · PE ${rep.pe_this_year}x` : ''}
                    </span>
                    {rep.url && (
                      <a
                        href={rep.url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-0.5 text-blue-600 hover:underline"
                      >
                        详情
                        <ExternalLink className="h-2.5 w-2.5" />
                      </a>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* 2. Stock News */}
      <section data-testid="intel-news-section" className="space-y-2">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 text-[12px] font-semibold text-ink-primary">
            <Newspaper className="h-3.5 w-3.5 text-slate-600" />
            个股财经动态（{newsItems.length}）
          </div>
          {newsMod?.is_stale && (
            <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] text-amber-800">缓存兜底</span>
          )}
        </div>

        {newsMod?.warning && (
          <div className="rounded-lg border border-amber-200/80 bg-amber-50/70 px-2.5 py-1.5 text-[11px] text-amber-800">
            {newsMod.warning}
          </div>
        )}

        {newsItems.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-200 px-3 py-3 text-center text-[11px] text-slate-400">
            {newsMod?.status === 'UNAVAILABLE' ? '新闻源暂受限，请稍后重试' : '近期暂无匹配财经快讯'}
          </div>
        ) : (
          <div className="space-y-2">
            {newsItems.slice(0, 5).map((item, idx) => {
              const adopted = isAlreadyAdopted(item.title, item.url);
              return (
                <div
                  key={`${item.url}-${idx}`}
                  className="rounded-xl border border-slate-200/80 bg-white p-3 text-[11px]"
                >
                  <div className="flex items-center justify-between gap-2 text-[10px] text-slate-400">
                    <span className="truncate font-medium text-slate-500">
                      {item.source} · {item.published_date || '近期'}
                    </span>
                    <div className="flex shrink-0 items-center gap-1.5">
                      <button
                        type="button"
                        disabled={adopted || adoptMutation.isPending}
                        onClick={() => handleAdoptNews(item)}
                        className="text-[10px] font-medium text-blue-600 hover:underline disabled:text-emerald-600"
                      >
                        {adopted ? '已收录' : '+采纳'}
                      </button>
                      {item.url && (
                        <a
                          href={item.url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex items-center gap-0.5 text-slate-500 hover:text-blue-600"
                        >
                          <ExternalLink className="h-2.5 w-2.5" />
                        </a>
                      )}
                    </div>
                  </div>
                  <div className="mt-1 font-semibold leading-snug text-ink-primary">{item.title}</div>
                  {item.snippet && (
                    <p className="mt-1 line-clamp-2 leading-relaxed text-ink-secondary">{item.snippet}</p>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* 3. Disclosures: Lockups, Shareholders, Fund Flow */}
      <section data-testid="intel-disclosures-section" className="space-y-2.5">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 text-[12px] font-semibold text-ink-primary">
            <CalendarClock className="h-3.5 w-3.5 text-amber-600" />
            披露面与主力资金流
          </div>
          {discMod?.warning && (
            <span className="text-[10px] text-amber-700" title={discMod.warning}>
              部分子项降级
            </span>
          )}
        </div>

        {/* Fund Flow Summary */}
        <div className="rounded-xl border border-slate-200/80 bg-white p-3 text-[11px]">
          <div className="mb-1.5 font-semibold text-ink-primary">主力资金净流入（近 10 个交易日）</div>
          {fundFlow && fundFlow.rows.length > 0 ? (
            <div className="grid grid-cols-3 gap-2">
              <div className="rounded-lg bg-slate-50 px-2.5 py-1.5">
                <div className="text-[10px] text-slate-400">最新单日</div>
                <div className={`tabular-nums mt-0.5 text-[12px] font-bold ${getAshareDeltaClass(fundFlow.latest_main_yi)}`}>
                  {formatYuanYi(fundFlow.latest_main_yi)}
                </div>
              </div>
              <div className="rounded-lg bg-slate-50 px-2.5 py-1.5">
                <div className="text-[10px] text-slate-400">近 5 日累计</div>
                <div className={`tabular-nums mt-0.5 text-[12px] font-bold ${getAshareDeltaClass(fundFlow.sum_5d_main_yi)}`}>
                  {formatYuanYi(fundFlow.sum_5d_main_yi)}
                </div>
              </div>
              <div className="rounded-lg bg-slate-50 px-2.5 py-1.5">
                <div className="text-[10px] text-slate-400">近 10 日累计</div>
                <div className={`tabular-nums mt-0.5 text-[12px] font-bold ${getAshareDeltaClass(fundFlow.sum_10d_main_yi)}`}>
                  {formatYuanYi(fundFlow.sum_10d_main_yi)}
                </div>
              </div>
            </div>
          ) : (
            <div className="text-[11px] text-slate-400">暂无主力资金流数据</div>
          )}
        </div>

        {/* Lockup Expiry */}
        <div className="rounded-xl border border-slate-200/80 bg-white p-3 text-[11px]">
          <div className="mb-1.5 flex items-center justify-between">
            <span className="font-semibold text-ink-primary">限售解禁排期（未来 90 天）</span>
            {lockups?.has_large_upcoming_30d && (
              <span className="inline-flex items-center gap-0.5 rounded-full bg-amber-100 px-2 py-0.5 text-[10px] font-semibold text-amber-800">
                <AlertTriangle className="h-2.5 w-2.5" />
                30天内大额解禁
              </span>
            )}
          </div>
          {lockups === null ? (
            <div className="text-[11px] text-slate-400">限售解禁子项暂不可用</div>
          ) : lockups.upcoming_90d.length === 0 ? (
            <div className="text-[11px] text-emerald-700">未来 90 天内无计划限售股解禁</div>
          ) : (
            <div className="space-y-1.5">
              {lockups.upcoming_90d.slice(0, 4).map((lk, i) => (
                <div
                  key={`${lk.free_date}-${i}`}
                  className="flex items-center justify-between gap-2 rounded-lg bg-amber-50/50 px-2.5 py-1.5"
                >
                  <div>
                    <div className="tabular-nums font-semibold text-ink-primary">{lk.free_date}</div>
                    <div className="text-[10px] text-slate-500">{lk.share_type}</div>
                  </div>
                  <div className="tabular-nums text-right">
                    <div className="font-semibold text-amber-800">
                      {lk.total_ratio_pct !== null ? `占总股本 ${lk.total_ratio_pct}%` : '—'}
                    </div>
                    <div className="text-[10px] text-slate-500">
                      {lk.lift_market_cap_yi !== null ? `约 ${lk.lift_market_cap_yi} 亿` : ''}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* Shareholder Count Trend */}
        <div className="rounded-xl border border-slate-200/80 bg-white p-3 text-[11px]">
          <div className="mb-1.5 flex items-center gap-1.5 font-semibold text-ink-primary">
            <Users className="h-3.5 w-3.5 text-slate-500" />
            股东户数筹码趋势
          </div>
          {shareholders === null ? (
            <div className="text-[11px] text-slate-400">股东户数子项暂不可用</div>
          ) : shareholders.periods.length === 0 ? (
            <div className="text-[11px] text-slate-400">暂无股东户数披露</div>
          ) : (
            <div className="space-y-1">
              {shareholders.periods.slice(0, 4).map((p, idx) => (
                <div
                  key={`${p.end_date}-${idx}`}
                  className="tabular-nums flex items-center justify-between rounded bg-slate-50/80 px-2.5 py-1"
                >
                  <span className="text-slate-500">{p.end_date}</span>
                  <span className="font-semibold text-ink-primary">
                    {p.holder_count !== null ? `${p.holder_count.toLocaleString()} 户` : '—'}
                  </span>
                  <span
                    className={
                      p.change_pct === null
                        ? 'text-slate-400'
                        : p.change_pct < 0
                          ? 'font-semibold text-emerald-700'
                          : 'font-semibold text-amber-700'
                    }
                  >
                    {formatPercent(p.change_pct, true, 1)}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      </section>

      {/* 4. Pre-ST Delisting Redline Screener */}
      <section
        data-testid="intel-prest-section"
        className={`space-y-2 rounded-xl border p-3.5 ${preStMeta.summaryTone}`}
      >
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-1.5 text-[12px] font-semibold text-ink-primary">
            <ShieldAlert className="h-3.5 w-3.5 text-rose-600" />
            A 股 Pre-ST 退市红线前瞻
          </div>
          <span className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${preStMeta.badgeClass}`}>
            {preSt.board ? `${preSt.board} · ` : ''}
            {preStMeta.label}
          </span>
        </div>

        {preSt.checks && preSt.checks.length > 0 && (
          <div className="space-y-1.5">
            {preSt.checks.map((chk, i) => (
              <div key={i} className="rounded-lg border border-slate-200/70 bg-white/90 px-2.5 py-1.5 text-[11px]">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-ink-primary">{chk.rule}</span>
                  <span
                    className={[
                      'rounded px-1.5 py-[1px] text-[10px] font-semibold',
                      chk.level === 'HIGH'
                        ? 'bg-red-50 text-red-700'
                        : chk.level === 'MEDIUM'
                          ? 'bg-amber-50 text-amber-800'
                          : chk.level === 'LOW'
                            ? 'bg-emerald-50 text-emerald-700'
                            : 'bg-slate-100 text-slate-600',
                    ].join(' ')}
                  >
                    {chk.level}
                  </span>
                </div>
                <p className="mt-0.5 text-[10.5px] leading-relaxed text-ink-secondary">{chk.detail}</p>
              </div>
            ))}
          </div>
        )}

        {preStMod?.warning && (
          <p className="text-[10.5px] leading-relaxed text-slate-500">{preStMod.warning}</p>
        )}
      </section>
    </div>
  );
}
