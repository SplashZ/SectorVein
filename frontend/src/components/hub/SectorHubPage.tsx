import { useEffect, useMemo, useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  Crown,
  Database,
  Flame,
  GitBranch,
  Layers,
  Loader2,
  Lock,
  RefreshCw,
  Search,
  ShieldCheck,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import {
  deleteTheme,
  fetchCatalogSectors,
  generateTheme,
  preflightTheme,
  refreshCatalogSectors,
} from '../../api/client';
import type {
  CatalogSector,
  PreflightCandidate,
  PreflightResponse,
  ThemeSummary,
} from '../../types/graph';
import { formatSyncTimestamp } from '../../utils/financialFormat';
import {
  clientQuickValidateQuery,
  getNeutralCategoryLabel,
  searchCatalogSectors,
} from '../../utils/sectorSearch';
import { resolveTopologyFreshness } from '../../utils/topologyRefreshHelper';

interface SectorHubPageProps {
  themes: ThemeSummary[];
  isLoadingThemes: boolean;
  onOpenTheme: (slug: string) => void;
  onNotify: (tone: 'success' | 'warning' | 'error', text: string) => void;
}

const GENERATE_STEPS = [
  '检索并核验产业链上下游结构',
  '过滤异常标的与智能层级归类入库',
  '同步板块最新实时行情与估值',
];

export function SectorHubPage({
  themes,
  isLoadingThemes,
  onOpenTheme,
  onNotify,
}: SectorHubPageProps) {
  const queryClient = useQueryClient();
  const [inputText, setInputText] = useState('');
  const [isDropdownOpen, setIsDropdownOpen] = useState(false);
  const [preflightResult, setPreflightResult] = useState<PreflightResponse | null>(null);
  const [clientError, setClientError] = useState<string | null>(null);
  const [selectedCandidate, setSelectedCandidate] = useState<PreflightCandidate | null>(null);
  const [largeMode, setLargeMode] = useState<'TOP60' | 'ALL'>('TOP60');
  const [confirmDeleteSlug, setConfirmDeleteSlug] = useState<string | null>(null);
  const [genStepIdx, setGenStepIdx] = useState(0);
  const inputRef = useRef<HTMLInputElement>(null);

  const { data: catalog } = useQuery({
    queryKey: ['sector-catalog'],
    queryFn: () => fetchCatalogSectors(undefined, 600),
    refetchInterval: (query) => (query.state.data?.is_refreshing ? 2500 : false),
  });

  const refreshCatalogMutation = useMutation({
    mutationFn: () => refreshCatalogSectors(),
    onSuccess: async (res) => {
      await queryClient.invalidateQueries({ queryKey: ['sector-catalog'] });
      onNotify(res.status === 'SUCCESS' ? 'success' : 'warning', res.message);
    },
    onError: (err) => {
      onNotify('error', err instanceof Error ? err.message : '刷新板块库失败');
    },
  });

  const preflightMutation = useMutation({
    mutationFn: (payload: { query: string; catalog_id?: number | null; force_remote?: boolean }) =>
      preflightTheme(payload),
    onSuccess: async (res) => {
      setClientError(null);
      setPreflightResult(res);
      if (res.decision === 'CANDIDATES' && res.candidates.length > 0) {
        const firstNew = res.candidates.find((c) => !c.existing_theme_slug) ?? res.candidates[0];
        setSelectedCandidate(firstNew);
        setLargeMode(firstNew.is_large ? 'TOP60' : 'ALL');
      } else {
        setSelectedCandidate(null);
      }
      if (!res.from_cache && res.decision === 'CANDIDATES') {
        await queryClient.invalidateQueries({ queryKey: ['sector-catalog'] });
      }
    },
    onError: (err) => {
      setClientError(err instanceof Error ? err.message : '板块校验请求失败');
    },
  });

  const generateMutation = useMutation({
    mutationFn: (cand: PreflightCandidate) =>
      generateTheme({
        code: cand.code,
        name: cand.name,
        max_stocks: cand.is_large && largeMode === 'TOP60' ? (cand.recommended_limit ?? 60) : null,
        sync_market: true,
      }),
    onSuccess: async (res) => {
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['themes'] }),
        queryClient.invalidateQueries({ queryKey: ['sector-catalog'] }),
      ]);
      setPreflightResult(null);
      setSelectedCandidate(null);
      setInputText('');
      onNotify(
        'success',
        `已生成「${res.theme.name}」图谱（收录 ${res.imported_count} 家 A 股；${res.market_sync_message}）`,
      );
      onOpenTheme(res.theme.slug);
    },
    onError: (err) => {
      onNotify('error', err instanceof Error ? err.message : '生成产业链图谱失败');
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (slug: string) => deleteTheme(slug, false),
    onSuccess: async (res) => {
      setConfirmDeleteSlug(null);
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['themes'] }),
        queryClient.invalidateQueries({ queryKey: ['sector-catalog'] }),
      ]);
      onNotify('success', res.message);
    },
    onError: (err) => {
      setConfirmDeleteSlug(null);
      onNotify('error', err instanceof Error ? err.message : '删除板块失败');
    },
  });

  // Gentle step progress indicator during generation
  useEffect(() => {
    if (!generateMutation.isPending) {
      setGenStepIdx(0);
      return;
    }
    const t1 = window.setTimeout(() => setGenStepIdx(1), 3500);
    const t2 = window.setTimeout(() => setGenStepIdx(2), 7500);
    return () => {
      window.clearTimeout(t1);
      window.clearTimeout(t2);
    };
  }, [generateMutation.isPending]);

  const localMatches = useMemo(
    () => searchCatalogSectors(catalog?.items ?? [], inputText, 10),
    [catalog?.items, inputText],
  );

  const hotQuickPicks = useMemo(() => {
    const raw = catalog?.hot_items ?? [];
    if (raw.length > 0) return raw.slice(0, 12);
    return (catalog?.items ?? []).slice(0, 10);
  }, [catalog]);

  const handleSubmitSearch = (forceRemote = false) => {
    if (generateMutation.isPending || preflightMutation.isPending) return;
    const err = clientQuickValidateQuery(inputText);
    if (err) {
      setClientError(err);
      setPreflightResult(null);
      setSelectedCandidate(null);
      setIsDropdownOpen(false);
      return;
    }
    setClientError(null);
    setPreflightResult(null);
    setSelectedCandidate(null);
    setIsDropdownOpen(false);
    preflightMutation.mutate({ query: inputText.trim(), force_remote: forceRemote });
  };

  const handlePickCatalogItem = (sector: CatalogSector) => {
    if (generateMutation.isPending || preflightMutation.isPending) return;
    setIsDropdownOpen(false);
    if (sector.existing_theme_slug) {
      onOpenTheme(sector.existing_theme_slug);
      return;
    }
    setInputText(sector.name);
    setClientError(null);
    setPreflightResult(null);
    setSelectedCandidate(null);
    preflightMutation.mutate({
      query: sector.name,
      catalog_id: sector.id,
      force_remote: !sector.has_direct_code,
    });
  };

  const clearFeedback = () => {
    setClientError(null);
    setPreflightResult(null);
    setSelectedCandidate(null);
  };

  const isBusy = preflightMutation.isPending || generateMutation.isPending;

  return (
    <div
      data-testid="sector-hub-page"
      className="editorial-scroll flex h-screen w-screen flex-col overflow-y-auto bg-[#F7F8FA] text-ink-primary"
      style={{
        backgroundImage: 'radial-gradient(#E2E8F0 1px, transparent 1px)',
        backgroundSize: '20px 20px',
      }}
    >
      {/* Top Editorial Bar */}
      <header className="sticky top-0 z-30 flex h-14 shrink-0 items-center justify-between border-b border-slate-200/85 bg-white/95 px-6 backdrop-blur-md">
        <div className="flex items-center gap-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#0F172A] text-white shadow-sm">
            <Layers className="h-4 w-4" />
          </div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-[16px] font-bold tracking-tight text-ink-primary">
              SectorVein
            </h1>
            <span className="hidden text-[12px] font-medium text-ink-muted sm:inline">
              产业链投研图谱
            </span>
            <span className="tabular-nums rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-[11px] font-medium text-ink-secondary">
              已建图谱 {themes.length} 个
            </span>
          </div>
        </div>

        <div className="flex items-center gap-3">
          {catalog && catalog.total_count > 0 && (
            <span className="hidden text-[12px] text-ink-muted sm:inline">
              本地标准板块库{' '}
              <span className="tabular-nums font-medium text-ink-secondary">
                {catalog.total_count}
              </span>{' '}
              项
              {catalog.last_refreshed_at && (
                <> · 更新于 {formatSyncTimestamp(catalog.last_refreshed_at)}</>
              )}
            </span>
          )}
          <button
            type="button"
            data-testid="refresh-catalog-btn"
            disabled={refreshCatalogMutation.isPending || Boolean(catalog?.is_refreshing)}
            onClick={() => refreshCatalogMutation.mutate()}
            className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 text-[12px] font-medium text-ink-secondary shadow-xs transition hover:border-blue-300 hover:bg-blue-50/40 hover:text-blue-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${
                refreshCatalogMutation.isPending || catalog?.is_refreshing ? 'animate-spin text-blue-600' : ''
              }`}
            />
            {refreshCatalogMutation.isPending || catalog?.is_refreshing ? '刷新目录中...' : '刷新板块库'}
          </button>
        </div>
      </header>

      {/* Main Content Container */}
      <main className="mx-auto w-full max-w-[1280px] flex-1 px-6 py-8">
        {/* Hero Search & New Sector Creation Section */}
        <section className="mx-auto max-w-3xl rounded-2xl border border-slate-200/90 bg-white p-6 shadow-card">
          <div className="flex flex-col gap-1">
            <div className="inline-flex items-center gap-1.5 text-[12px] font-semibold tracking-wide text-blue-600">
              <Sparkles className="h-3.5 w-3.5" />
              多板块产业链发现与建图
            </div>
            <h2 className="text-[20px] font-bold tracking-tight text-ink-primary">
              探索与构建 A 股产业链图谱
            </h2>
            <p className="text-[13px] leading-relaxed text-ink-secondary">
              输入行业或概念关键词（支持拼音首字母即时联想），经真实产业链核验与二次确认后自动生成上中下游图谱并同步实盘行情。
            </p>
          </div>

          {/* Search Bar + Dropdown */}
          <div className="relative mt-4">
            <div className="flex gap-2">
              <div className="relative flex-1">
                <Search className="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                <input
                  ref={inputRef}
                  data-testid="hub-sector-input"
                  type="text"
                  value={inputText}
                  disabled={generateMutation.isPending}
                  onFocus={() => setIsDropdownOpen(true)}
                  onBlur={() => window.setTimeout(() => setIsDropdownOpen(false), 180)}
                  onChange={(e) => {
                    setInputText(e.target.value);
                    setIsDropdownOpen(true);
                    if (clientError) setClientError(null);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      handleSubmitSearch(false);
                    }
                    if (e.key === 'Escape') {
                      setIsDropdownOpen(false);
                    }
                  }}
                  placeholder="输入板块或概念关键词，如：网络安全、固态电池、光刻机（支持拼音 wlaq）"
                  className="h-11 w-full rounded-xl border border-slate-200 bg-slate-50/70 pl-10 pr-9 text-[14px] text-ink-primary placeholder:text-slate-400 transition focus:border-blue-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-blue-500/15 disabled:opacity-60"
                />
                {inputText && !generateMutation.isPending && (
                  <button
                    type="button"
                    aria-label="清空输入"
                    onClick={() => {
                      setInputText('');
                      clearFeedback();
                      inputRef.current?.focus();
                    }}
                    className="absolute right-3 top-1/2 -translate-y-1/2 rounded p-0.5 text-slate-400 hover:bg-slate-100 hover:text-slate-600"
                  >
                    <X className="h-4 w-4" />
                  </button>
                )}
              </div>

              <button
                type="button"
                data-testid="hub-preflight-btn"
                disabled={isBusy}
                onClick={() => handleSubmitSearch(false)}
                className="inline-flex h-11 shrink-0 items-center gap-2 rounded-xl bg-[#0F172A] px-5 text-[13px] font-semibold text-white shadow-xs transition hover:bg-slate-800 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {preflightMutation.isPending ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    核验中...
                  </>
                ) : (
                  <>
                    <ShieldCheck className="h-4 w-4" />
                    校验并建图
                  </>
                )}
              </button>
            </div>

            {/* Instant 0ms Local Catalog Dropdown */}
            {isDropdownOpen && inputText.trim().length > 0 && !generateMutation.isPending && (
              <div
                data-testid="hub-catalog-dropdown"
                className="editorial-scroll absolute left-0 right-0 top-[50px] z-40 max-h-[340px] overflow-y-auto rounded-xl border border-slate-200 bg-white py-1.5 shadow-xl"
              >
                {localMatches.length > 0 ? (
                  <>
                    <div className="px-3.5 py-1 text-[11px] font-medium text-ink-muted">
                      标准板块目录即时匹配（点选进入或校验）
                    </div>
                    {localMatches.map(({ sector, matchedByPinyin }) => {
                      const badge = getNeutralCategoryLabel(sector);
                      return (
                        <button
                          key={sector.id}
                          type="button"
                          onMouseDown={(e) => {
                            e.preventDefault();
                            handlePickCatalogItem(sector);
                          }}
                          className="flex w-full items-center justify-between gap-3 border-b border-slate-100/80 px-3.5 py-2.5 text-left transition last:border-b-0 hover:bg-slate-50"
                        >
                          <div className="flex items-center gap-2">
                            <span className="text-[13px] font-semibold text-ink-primary">
                              {sector.name}
                            </span>
                            <span
                              className={`rounded-full border px-2 py-[1px] text-[11px] font-medium ${badge.className}`}
                            >
                              {badge.label}
                            </span>
                            {matchedByPinyin && (
                              <span className="rounded bg-blue-50 px-1.5 py-0.5 text-[11px] text-blue-600">
                                拼音匹配
                              </span>
                            )}
                          </div>
                          <div className="flex items-center gap-2 text-[12px] text-ink-muted">
                            {sector.stock_count !== null && (
                              <span className="tabular-nums">{sector.stock_count} 家标的</span>
                            )}
                            <span className="font-medium text-blue-600">
                              {sector.existing_theme_slug ? '直接进入 →' : '校验建图'}
                            </span>
                          </div>
                        </button>
                      );
                    })}
                  </>
                ) : (
                  <div className="flex items-center justify-between gap-3 px-4 py-3 text-[12px] text-ink-secondary">
                    <span>本地目录未直接匹配「{inputText.trim()}」</span>
                    <button
                      type="button"
                      onMouseDown={(e) => {
                        e.preventDefault();
                        handleSubmitSearch(true);
                      }}
                      className="rounded-lg bg-blue-50 px-2.5 py-1 font-semibold text-blue-700 transition hover:bg-blue-100"
                    >
                      联网检索产业链 →
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Hot Quick-Pick Sector Pills */}
          {hotQuickPicks.length > 0 && (
            <div className="mt-4 flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1 text-[12px] font-medium text-ink-muted">
                <Flame className="h-3.5 w-3.5 text-amber-500" />
                热门板块：
              </span>
              {hotQuickPicks.map((sector) => {
                const isExisting = Boolean(sector.existing_theme_slug);
                return (
                  <button
                    key={sector.id}
                    type="button"
                    disabled={isBusy}
                    onClick={() => handlePickCatalogItem(sector)}
                    className={[
                      'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[12px] font-medium transition disabled:opacity-50',
                      isExisting
                        ? 'border-emerald-200 bg-emerald-50/70 text-emerald-800 hover:bg-emerald-100/70'
                        : 'border-slate-200 bg-slate-50/90 text-ink-secondary hover:border-blue-300 hover:bg-blue-50/60 hover:text-blue-700',
                    ].join(' ')}
                  >
                    {isExisting && <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />}
                    <span>{sector.name}</span>
                  </button>
                );
              })}
            </div>
          )}

          {/* Client L1 Instant Validation Alert */}
          {clientError && (
            <div
              data-testid="hub-client-error"
              className="mt-4 flex items-start justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50/85 px-4 py-3 text-[13px] text-amber-900"
            >
              <div className="flex items-start gap-2.5">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                <span>{clientError}</span>
              </div>
              <button
                type="button"
                onClick={clearFeedback}
                className="text-amber-600 hover:text-amber-800"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
          )}

          {/* Generating Progress Panel */}
          {generateMutation.isPending && selectedCandidate && (
            <div
              data-testid="hub-generating-panel"
              className="mt-4 rounded-xl border border-blue-200 bg-blue-50/60 p-4"
            >
              <div className="flex items-center gap-2.5 text-[13px] font-semibold text-blue-900">
                <Loader2 className="h-4 w-4 animate-spin text-blue-600" />
                正在构建「{selectedCandidate.name}」产业链图谱，请稍候（约 10–25 秒）...
              </div>
              <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-3">
                {GENERATE_STEPS.map((label, idx) => {
                  const done = idx < genStepIdx;
                  const active = idx === genStepIdx;
                  return (
                    <div
                      key={label}
                      className={[
                        'flex items-center gap-2 rounded-lg border px-3 py-2 text-[12px]',
                        done
                          ? 'border-emerald-200 bg-emerald-50 text-emerald-800'
                          : active
                            ? 'border-blue-300 bg-white font-medium text-blue-800 shadow-xs'
                            : 'border-slate-200/70 bg-white/60 text-slate-400',
                      ].join(' ')}
                    >
                      {done ? (
                        <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-600" />
                      ) : active ? (
                        <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-blue-600" />
                      ) : (
                        <Clock className="h-3.5 w-3.5 shrink-0" />
                      )}
                      <span>{label}</span>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* Backend Preflight Result Panel */}
          {preflightResult && !generateMutation.isPending && (
            <div data-testid="hub-preflight-panel" className="mt-4">
              {preflightResult.decision === 'EXISTING' && preflightResult.existing_theme && (
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-emerald-200 bg-emerald-50/75 px-4 py-3.5">
                  <div className="flex items-start gap-2.5">
                    <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />
                    <div>
                      <div className="text-[13px] font-semibold text-emerald-900">
                        {preflightResult.reason}
                      </div>
                      <div className="mt-0.5 text-[12px] text-emerald-800/80">
                        已收录 {preflightResult.existing_theme.a_share_count} 家 A 股 ·{' '}
                        {preflightResult.existing_theme.segment_count} 个细分赛道（无需重复生成）
                      </div>
                    </div>
                  </div>
                  <button
                    type="button"
                    data-testid="hub-jump-existing-btn"
                    onClick={() => onOpenTheme(preflightResult.existing_theme!.slug)}
                    className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-3.5 py-2 text-[12px] font-semibold text-white shadow-xs transition hover:bg-emerald-700"
                  >
                    直接进入图谱
                    <ArrowRight className="h-3.5 w-3.5" />
                  </button>
                </div>
              )}

              {(preflightResult.decision === 'REJECTED' || preflightResult.decision === 'RATE_LIMITED') && (
                <div className="flex items-start justify-between gap-3 rounded-xl border border-amber-200 bg-amber-50/85 px-4 py-3 text-[13px] text-amber-900">
                  <div className="flex items-start gap-2.5">
                    <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                    <div>
                      <div className="font-medium">{preflightResult.reason}</div>
                      {preflightResult.from_cache && (
                        <div className="mt-0.5 text-[11px] text-amber-700/80">
                          已命中 10 分钟内本地核验缓存，未消耗外部抓取资源。
                        </div>
                      )}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={clearFeedback}
                    className="text-amber-600 hover:text-amber-800"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>
              )}

              {preflightResult.decision === 'NEED_REMOTE' && (
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-blue-200 bg-blue-50/60 px-4 py-3.5">
                  <div className="text-[13px] text-blue-900">{preflightResult.reason}</div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={clearFeedback}
                      className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-[12px] font-medium text-ink-secondary hover:bg-slate-50"
                    >
                      取消
                    </button>
                    <button
                      type="button"
                      data-testid="hub-remote-search-btn"
                      disabled={preflightMutation.isPending}
                      onClick={() => handleSubmitSearch(true)}
                      className="inline-flex items-center gap-1.5 rounded-lg bg-blue-600 px-3.5 py-1.5 text-[12px] font-semibold text-white shadow-xs transition hover:bg-blue-700 disabled:opacity-60"
                    >
                      <Search className="h-3.5 w-3.5" />
                      联网检索产业链
                    </button>
                  </div>
                </div>
              )}

              {preflightResult.decision === 'CANDIDATES' && preflightResult.candidates.length > 0 && (
                <div className="rounded-xl border border-blue-200/90 bg-slate-50/75 p-4">
                  <div className="flex items-center justify-between gap-2">
                    <div className="text-[13px] font-semibold text-ink-primary">
                      {preflightResult.reason}
                    </div>
                    <button
                      type="button"
                      onClick={clearFeedback}
                      className="rounded p-1 text-slate-400 hover:bg-white hover:text-slate-600"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  </div>

                  <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {preflightResult.candidates.map((cand) => {
                      const isPicked = selectedCandidate?.code === cand.code;
                      const alreadySlug = cand.existing_theme_slug;
                      return (
                        <button
                          key={cand.code}
                          type="button"
                          data-testid={`candidate-option-${cand.code}`}
                          onClick={() => {
                            if (alreadySlug) {
                              onOpenTheme(alreadySlug);
                              return;
                            }
                            setSelectedCandidate(cand);
                            setLargeMode(cand.is_large ? 'TOP60' : 'ALL');
                          }}
                          className={[
                            'flex items-center justify-between gap-2 rounded-xl border px-3.5 py-2.5 text-left transition',
                            alreadySlug
                              ? 'border-emerald-200 bg-emerald-50/70 text-emerald-900 hover:bg-emerald-100/60'
                              : isPicked
                                ? 'border-blue-500 bg-white shadow-xs ring-2 ring-blue-500/15'
                                : 'border-slate-200 bg-white hover:border-blue-300',
                          ].join(' ')}
                        >
                          <div>
                            <div className="text-[13px] font-semibold text-ink-primary">
                              {cand.name}
                            </div>
                            <div className="mt-0.5 text-[11px] text-ink-muted">
                              {cand.stock_count !== null && cand.stock_count > 0
                                ? `预计关联 ${cand.stock_count} 家标的`
                                : '标准结构化产业链'}
                              {cand.is_large ? ' · 规模较大' : ''}
                            </div>
                          </div>
                          {alreadySlug ? (
                            <span className="shrink-0 rounded-full bg-emerald-100 px-2 py-0.5 text-[11px] font-semibold text-emerald-700">
                              已生成 · 进入
                            </span>
                          ) : (
                            <span
                              className={`h-4 w-4 shrink-0 rounded-full border ${
                                isPicked
                                  ? 'border-blue-600 bg-blue-600 ring-2 ring-blue-200'
                                  : 'border-slate-300 bg-white'
                              }`}
                            />
                          )}
                        </button>
                      );
                    })}
                  </div>

                  {/* Large sector elastic guardrail (>80 stocks) */}
                  {selectedCandidate && !selectedCandidate.existing_theme_slug && (
                    <div className="mt-3.5 flex flex-wrap items-center justify-between gap-3 border-t border-slate-200/80 pt-3.5">
                      {selectedCandidate.is_large ? (
                        <div className="flex flex-wrap items-center gap-2 text-[12px] text-ink-secondary">
                          <span className="font-medium text-amber-800">
                            该板块标的超过 80 家，导入范围：
                          </span>
                          <label className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1">
                            <input
                              type="radio"
                              name="large-sector-mode"
                              checked={largeMode === 'TOP60'}
                              onChange={() => setLargeMode('TOP60')}
                            />
                            精选前 {selectedCandidate.recommended_limit ?? 60} 家（按热度/成交额，推荐）
                          </label>
                          <label className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1">
                            <input
                              type="radio"
                              name="large-sector-mode"
                              checked={largeMode === 'ALL'}
                              onChange={() => setLargeMode('ALL')}
                            />
                            全量导入
                          </label>
                        </div>
                      ) : (
                        <span className="text-[12px] text-ink-muted">
                          确认后将自动过滤异常标的、智能分层入库并同步该板块实时行情（财报可进入后按需同步）
                        </span>
                      )}

                      <button
                        type="button"
                        data-testid="hub-confirm-generate-btn"
                        disabled={generateMutation.isPending}
                        onClick={() => generateMutation.mutate(selectedCandidate)}
                        className="inline-flex items-center gap-1.5 rounded-xl bg-blue-600 px-4 py-2 text-[13px] font-semibold text-white shadow-xs transition hover:bg-blue-700 disabled:opacity-60"
                      >
                        <Sparkles className="h-4 w-4" />
                        确认生成「{selectedCandidate.name}」图谱
                      </button>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
        </section>

        {/* Generated Sector Cards Grid */}
        <section className="mt-8">
          <div className="mb-4 flex items-center justify-between">
            <div>
              <h3 className="text-[16px] font-bold tracking-tight text-ink-primary">
                已生成的产业链图谱
              </h3>
              <p className="mt-0.5 text-[12px] text-ink-muted">
                点击任意卡片进入对应产业链全景图谱，跨板块共享个股行情与财报缓存
              </p>
            </div>
          </div>

          {isLoadingThemes ? (
            <div className="flex h-44 items-center justify-center rounded-2xl border border-slate-200 bg-white text-[13px] text-ink-secondary">
              <Loader2 className="mr-2 h-4 w-4 animate-spin text-blue-600" />
              正在加载已生成板块列表...
            </div>
          ) : themes.length === 0 ? (
            <div className="flex h-44 flex-col items-center justify-center rounded-2xl border border-dashed border-slate-300 bg-white/80 text-center">
              <div className="text-[14px] font-semibold text-ink-primary">暂无已生成的板块图谱</div>
              <p className="mt-1 text-[12px] text-ink-muted">
                请在上方搜索或点选热门板块，核验确认后即可生成您的第一张产业链图谱
              </p>
            </div>
          ) : (
            <div
              data-testid="hub-themes-grid"
              className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3"
            >
              {themes.map((theme) => {
                const isCurated = theme.source_type === 'CURATED';
                const isConfirmingDel = confirmDeleteSlug === theme.slug;
                const topoFreshness = resolveTopologyFreshness(theme);
                const missingFinCount = theme.missing_financials_count ?? 0;
                const hasFinSync = Boolean(theme.last_financial_sync_at);
                return (
                  <div
                    key={theme.slug}
                    data-testid={`theme-card-${theme.slug}`}
                    onClick={() => onOpenTheme(theme.slug)}
                    className="group relative flex cursor-pointer flex-col justify-between rounded-2xl border border-slate-200/90 bg-white p-5 shadow-card transition hover:-translate-y-0.5 hover:border-blue-300 hover:shadow-cardHover"
                  >
                    <div>
                      {/* Card Top Row */}
                      <div className="flex items-start justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <h4 className="text-[16px] font-bold tracking-tight text-ink-primary group-hover:text-blue-700">
                            {theme.name}
                          </h4>
                          <span
                            className={[
                              'inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-semibold',
                              isCurated
                                ? 'border-blue-200 bg-blue-50 text-blue-700'
                                : 'border-teal-200 bg-teal-50 text-teal-700',
                            ].join(' ')}
                          >
                            {isCurated ? '精校研报' : '自动生成'}
                          </span>
                          {(theme.stale_count ?? 0) > 0 && (
                            <span
                              title={`该图谱有 ${theme.stale_count} 家疑似失活标的待复核`}
                              className="inline-flex items-center gap-1 rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[10.5px] font-semibold text-amber-800"
                            >
                              待复核 {theme.stale_count}
                            </span>
                          )}
                        </div>

                        <div
                          onClick={(e) => e.stopPropagation()}
                          className="flex shrink-0 items-center"
                        >
                          {isCurated ? (
                            <span
                              title="预置精校研报板块受保护"
                              className="inline-flex h-7 w-7 items-center justify-center rounded-lg text-slate-300"
                            >
                              <Lock className="h-3.5 w-3.5" />
                            </span>
                          ) : isConfirmingDel ? (
                            <div className="flex items-center gap-1">
                              <button
                                type="button"
                                data-testid={`confirm-delete-theme-${theme.slug}`}
                                disabled={deleteMutation.isPending}
                                onClick={() => deleteMutation.mutate(theme.slug)}
                                className="rounded-md bg-red-600 px-2 py-1 text-[11px] font-semibold text-white hover:bg-red-700 disabled:opacity-60"
                              >
                                确认删除
                              </button>
                              <button
                                type="button"
                                onClick={() => setConfirmDeleteSlug(null)}
                                className="rounded-md border border-slate-200 bg-white px-1.5 py-1 text-[11px] text-slate-500 hover:bg-slate-50"
                              >
                                取消
                              </button>
                            </div>
                          ) : (
                            <button
                              type="button"
                              data-testid={`delete-theme-${theme.slug}`}
                              title="删除该自定义板块（保留共享个股行情缓存）"
                              onClick={() => setConfirmDeleteSlug(theme.slug)}
                              className="inline-flex h-7 w-7 items-center justify-center rounded-lg text-slate-400 opacity-0 transition hover:bg-red-50 hover:text-red-600 group-hover:opacity-100"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          )}
                        </div>
                      </div>

                      {/* Core Logic Summary */}
                      <p className="mt-2.5 line-clamp-2 text-[12.5px] leading-relaxed text-ink-secondary">
                        {theme.catalyst_summary || theme.description}
                      </p>

                      {/* Compact Inline Scale Metrics */}
                      <div className="mt-3.5 flex items-center gap-4 text-[12px]">
                        <div className="flex items-baseline gap-1.5">
                          <span className="text-[11px] text-ink-muted">收录 A 股</span>
                          <span className="tabular-nums text-[15px] font-bold text-ink-primary">
                            {theme.a_share_count}
                          </span>
                          <span className="text-[11px] text-ink-muted">家</span>
                        </div>
                        <span className="h-3.5 w-px bg-slate-200" />
                        <div className="flex items-baseline gap-1.5">
                          <span className="text-[11px] text-ink-muted">细分赛道</span>
                          <span className="tabular-nums text-[15px] font-bold text-ink-primary">
                            {theme.segment_count}
                          </span>
                          <span className="text-[11px] text-ink-muted">个</span>
                        </div>
                      </div>

                      {/* Core Leaders */}
                      {theme.core_leaders.length > 0 && (
                        <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
                          <span className="inline-flex items-center gap-1 text-[11px] font-medium text-ink-muted">
                            <Crown className="h-3 w-3 text-amber-500" />
                            代表龙头：
                          </span>
                          {theme.core_leaders.map((leader) => (
                            <span
                              key={leader}
                              className="rounded-md border border-slate-200/80 bg-slate-50 px-2 py-0.5 text-[11px] font-medium text-ink-primary"
                            >
                              {leader}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>

                    <div className="mt-4">
                      {/* 3-Column Equal-Width Freshness Matrix: Topology | Market | Financials */}
                      <div
                        data-testid={`hub-card-freshness-grid-${theme.slug}`}
                        className="grid grid-cols-3 divide-x divide-slate-200/75 rounded-xl border border-slate-200/75 bg-slate-50/75 py-2.5"
                      >
                        {/* Col 1: Topology */}
                        <div
                          data-testid={`hub-card-topo-time-${theme.slug}`}
                          data-topo-freshness={topoFreshness.mode}
                          title={topoFreshness.tooltipLines.join('\n')}
                          className="min-w-0 px-2.5"
                        >
                          <div className="flex items-center gap-1 text-[10.5px]">
                            {topoFreshness.isVerifiedLatest ? (
                              <CheckCircle2 className="h-3 w-3 shrink-0 text-emerald-600" />
                            ) : (
                              <GitBranch className="h-3 w-3 shrink-0 text-indigo-600" />
                            )}
                            <span
                              className={`truncate ${
                                topoFreshness.isVerifiedLatest
                                  ? 'font-semibold text-emerald-700'
                                  : 'font-medium text-ink-muted'
                              }`}
                            >
                              {topoFreshness.cardLabel}
                            </span>
                          </div>
                          <div className="tabular-nums mt-1 truncate whitespace-nowrap text-[11.5px] font-semibold text-ink-primary">
                            {topoFreshness.timeText}
                          </div>
                        </div>

                        {/* Col 2: Market Quotes */}
                        <div
                          data-testid={`hub-card-market-time-${theme.slug}`}
                          title={
                            theme.last_market_sync_at
                              ? `本板块实盘行情同步于：${formatSyncTimestamp(theme.last_market_sync_at)}`
                              : '本板块尚未同步实盘行情'
                          }
                          className="min-w-0 px-2.5"
                        >
                          <div className="flex items-center gap-1 text-[10.5px] font-medium text-ink-muted">
                            <span
                              className={`h-1.5 w-1.5 shrink-0 rounded-full ${
                                theme.last_market_sync_at ? 'bg-emerald-500' : 'bg-slate-300'
                              }`}
                            />
                            <span className="truncate">实盘行情</span>
                          </div>
                          <div
                            className={`tabular-nums mt-1 truncate whitespace-nowrap text-[11.5px] font-semibold ${
                              theme.last_market_sync_at ? 'text-ink-primary' : 'text-slate-400'
                            }`}
                          >
                            {theme.last_market_sync_at
                              ? formatSyncTimestamp(theme.last_market_sync_at)
                              : '待同步'}
                          </div>
                        </div>

                        {/* Col 3: Financial Reports */}
                        <div
                          data-testid={`hub-card-financial-time-${theme.slug}`}
                          title={
                            hasFinSync
                              ? `本板块财报同步于：${formatSyncTimestamp(theme.last_financial_sync_at!)}${
                                  missingFinCount > 0
                                    ? `（尚有 ${missingFinCount}/${theme.a_share_count} 家待补齐）`
                                    : '（全链 A 股财报均已齐备）'
                                }`
                              : `本板块尚未同步定期财报（共 ${theme.a_share_count} 家待同步）`
                          }
                          className="min-w-0 px-2.5"
                        >
                          <div className="flex items-center gap-1 text-[10.5px] font-medium text-ink-muted">
                            <Database
                              className={`h-3 w-3 shrink-0 ${
                                hasFinSync
                                  ? missingFinCount > 0
                                    ? 'text-amber-500'
                                    : 'text-emerald-600'
                                  : 'text-slate-300'
                              }`}
                            />
                            <span className="truncate">定期财报</span>
                          </div>
                          <div
                            className={`tabular-nums mt-1 truncate whitespace-nowrap text-[11.5px] font-semibold ${
                              hasFinSync ? 'text-ink-primary' : 'text-slate-400'
                            }`}
                          >
                            {hasFinSync
                              ? formatSyncTimestamp(theme.last_financial_sync_at!)
                              : '尚未同步'}
                          </div>
                        </div>
                      </div>

                      {/* Slim Balanced Footer Bar */}
                      <div className="mt-3 flex items-center justify-between gap-2">
                        <span className="truncate text-[11px]">
                          {hasFinSync && missingFinCount > 0 ? (
                            <span className="font-medium text-amber-700">
                              财报缺 {missingFinCount} 家待补齐
                            </span>
                          ) : !hasFinSync ? (
                            <span className="text-ink-muted">财报待同步 · 可进入全链更新</span>
                          ) : topoFreshness.isVerifiedLatest && theme.last_market_sync_at ? (
                            <span className="font-medium text-emerald-700">拓扑·行情·财报均已齐备</span>
                          ) : (
                            <span className="text-ink-muted">全链投研档案就绪</span>
                          )}
                        </span>

                        <span className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-slate-200/90 bg-slate-50/90 px-3 py-1 text-[12px] font-semibold text-ink-primary transition group-hover:border-blue-600 group-hover:bg-blue-600 group-hover:text-white">
                          进入图谱
                          <ArrowRight className="h-3.5 w-3.5 transition-transform group-hover:translate-x-0.5" />
                        </span>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      </main>
    </div>
  );
}
