import { useQuery } from '@tanstack/react-query';
import {
  ArrowRight,
  Award,
  BookOpen,
  Building2,
  Crown,
  GitBranch,
  Layers,
  Package,
  ShieldCheck,
  Sparkles,
  X,
} from 'lucide-react';
import { fetchEntityDetail } from '../../api/client';
import type { Credibility, GraphNodeData, RelationTier, StatusTier } from '../../types/graph';

interface M1PreviewDrawerProps {
  themeSlug: string;
  entityId: number;
  corePaths: number[][];
  nodeMap: Map<number, GraphNodeData>;
  onClose: () => void;
  onSelectEntity: (entityId: number) => void;
}

const TIER_LABEL: Record<RelationTier, { text: string; className: string }> = {
  CORE: { text: '核心锚点', className: 'bg-slate-900 text-white' },
  DIRECT: { text: '直接供应/伙伴', className: 'bg-blue-50 text-blue-700 border border-blue-200' },
  INDIRECT: { text: '二级间接供应', className: 'bg-sky-50 text-sky-700 border border-sky-200' },
  EQUITY: { text: '股权参股/关联', className: 'bg-amber-50 text-amber-700 border border-amber-200' },
};

const STATUS_LABEL: Record<StatusTier, { text: string; dots: string; desc: string; badgeClass: string }> = {
  CORE_LEADER: {
    text: '核心龙头',
    dots: '●●●',
    desc: '昇腾链主干高绑定标的',
    badgeClass: 'border-amber-200/90 bg-amber-50/90 text-amber-800',
  },
  KEY_PLAYER: {
    text: '骨干主力',
    dots: '●●○',
    desc: '关键环节核心参与者',
    badgeClass: 'border-blue-200/90 bg-blue-50/80 text-blue-800',
  },
  ELASTIC: {
    text: '弹性关联',
    dots: '●○○',
    desc: '间接传导 / 参股弹性标的',
    badgeClass: 'border-slate-200 bg-slate-100/90 text-slate-700',
  },
};

const CRED_LABEL: Record<Credibility, { text: string; className: string }> = {
  CONFIRMED: { text: '实锤', className: 'bg-emerald-50 text-emerald-700 border border-emerald-200' },
  HIGH: { text: '高可信', className: 'bg-blue-50 text-blue-700 border border-blue-200' },
  UNVERIFIED: { text: '待验证', className: 'bg-slate-100 text-slate-600 border border-slate-200' },
};

const SOURCE_LABEL: Record<string, string> = {
  OFFICIAL_PARTNER: '官网伙伴名录',
  ANNOUNCEMENT: '公司公告/财报',
  HUDONGYI: '互动易回复',
  REPORT: '券商研报',
  JYS_CHAIN: '韭研产业库',
  INTERVIEW: '调研纪要',
};

export function M1PreviewDrawer({
  themeSlug,
  entityId,
  corePaths,
  nodeMap,
  onClose,
  onSelectEntity,
}: M1PreviewDrawerProps) {
  const { data, isLoading, error } = useQuery({
    queryKey: ['entity-detail', themeSlug, entityId],
    queryFn: () => fetchEntityDetail(themeSlug, entityId),
  });

  return (
    <aside
      data-testid="detail-drawer"
      className="fixed bottom-0 right-0 top-14 z-40 flex w-[440px] flex-col border-l border-slate-200/90 bg-white/95 shadow-drawer backdrop-blur-md"
    >
      {isLoading && (
        <div className="flex flex-1 items-center justify-center text-[13px] text-slate-400">
          正在加载投研档案...
        </div>
      )}

      {error && (
        <div className="p-6 text-[13px] text-red-600">
          加载详情失败：{error instanceof Error ? error.message : '未知错误'}
        </div>
      )}

      {data && (
        <>
          {/* 1. Drawer Header */}
          <div className="shrink-0 border-b border-slate-100 px-5 py-4">
            <div className="flex items-start justify-between gap-3">
              <div>
                <div className="flex items-center gap-2">
                  <h2 className="text-[20px] font-bold tracking-tight text-ink-primary">
                    {data.name}
                  </h2>
                  {data.stock_code ? (
                    <span className="tabular-nums rounded bg-slate-100 px-1.5 py-0.5 text-[12px] font-semibold text-ink-secondary">
                      {data.stock_code}
                    </span>
                  ) : (
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[11px] font-medium text-slate-500">
                      {data.entity_type === 'CORE_ANCHOR' ? '核心生态锚点' : '非上市中继'}
                    </span>
                  )}
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-ink-secondary">
                  <Building2 className="h-3 w-3 text-slate-400" />
                  <span>{data.industry ?? '产业链核心主体'}</span>
                  <span className="text-slate-300">·</span>
                  <span>{data.sub_segment}</span>
                </div>
              </div>
              <button
                type="button"
                onClick={onClose}
                aria-label="关闭详情抽屉"
                className="rounded-lg p-1.5 text-slate-400 transition hover:bg-slate-100 hover:text-slate-700"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="mt-3 flex flex-wrap items-center gap-2">
              <span
                className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                  (TIER_LABEL[data.relation_tier] ?? TIER_LABEL.DIRECT).className
                }`}
              >
                {(TIER_LABEL[data.relation_tier] ?? TIER_LABEL.DIRECT).text}
              </span>
              <span
                className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                  (CRED_LABEL[data.credibility] ?? CRED_LABEL.HIGH).className
                }`}
              >
                可信度：{(CRED_LABEL[data.credibility] ?? CRED_LABEL.HIGH).text}
              </span>
              <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                {data.layer_name.split('：')[0]}
              </span>
            </div>
          </div>

          {/* Scrollable body */}
          <div className="editorial-scroll flex-1 space-y-4 overflow-y-auto px-5 py-4">
            {/* 1.5 Chain & Segment Status Standing Card */}
            {data.entity_type === 'A_SHARE' && (
              <section
                data-testid="status-standing-card"
                className="rounded-xl border border-blue-100/90 bg-gradient-to-r from-[#F8FAFF] to-white p-3.5 shadow-xs"
              >
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-1.5 text-[12px] font-semibold text-ink-primary">
                    {data.status_tier === 'CORE_LEADER' ? (
                      <Crown className="h-3.5 w-3.5 text-amber-500" />
                    ) : (
                      <Award className="h-3.5 w-3.5 text-blue-600" />
                    )}
                    板块与赛道身位
                  </div>
                  <span
                    className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-semibold ${
                      (STATUS_LABEL[data.status_tier] ?? STATUS_LABEL.KEY_PLAYER).badgeClass
                    }`}
                  >
                    {(STATUS_LABEL[data.status_tier] ?? STATUS_LABEL.KEY_PLAYER).text}
                    <span className="tracking-tighter">
                      {(STATUS_LABEL[data.status_tier] ?? STATUS_LABEL.KEY_PLAYER).dots}
                    </span>
                  </span>
                </div>

                <div className="mt-2.5 grid grid-cols-3 gap-2">
                  <div className="rounded-lg border border-slate-200/75 bg-white px-2.5 py-1.5">
                    <div className="text-[10px] text-slate-400">赛道内顺位</div>
                    <div className="tabular-nums mt-0.5 text-[13px] font-bold text-ink-primary">
                      第 {data.segment_rank}
                      <span className="text-[11px] font-normal text-slate-400"> / {data.segment_total} 位</span>
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-200/75 bg-white px-2.5 py-1.5">
                    <div className="text-[10px] text-slate-400">所属层级体量</div>
                    <div className="tabular-nums mt-0.5 text-[13px] font-bold text-ink-primary">
                      {data.layer_name.split('：')[0]}
                      <span className="text-[11px] font-normal text-slate-400"> · {data.layer_total} 家</span>
                    </div>
                  </div>
                  <div className="rounded-lg border border-slate-200/75 bg-white px-2.5 py-1.5">
                    <div className="text-[10px] text-slate-400">链内定位</div>
                    <div className="mt-0.5 truncate text-[12px] font-semibold text-blue-700">
                      {(STATUS_LABEL[data.status_tier] ?? STATUS_LABEL.KEY_PLAYER).text}
                    </div>
                  </div>
                </div>
              </section>
            )}

            {/* 2. Penetration Path & Neighbors */}
            <section className="rounded-xl border border-slate-200/80 bg-slate-50/70 p-3.5">
              <div className="mb-2 flex items-center gap-1.5 text-[12px] font-semibold text-ink-primary">
                <GitBranch className="h-3.5 w-3.5 text-blue-600" />
                昇腾链穿透路径与上下游关联
              </div>

              {corePaths.length > 0 && (
                <div className="mb-3 space-y-1.5">
                  {corePaths.slice(0, 3).map((pathIds, idx) => (
                    <div
                      key={idx}
                      className="flex flex-wrap items-center gap-1 rounded-lg bg-white px-2.5 py-1.5 text-[11px] text-ink-primary shadow-xs ring-1 ring-slate-200/70"
                    >
                      {pathIds.map((nid, stepIdx) => {
                        const node = nodeMap.get(nid);
                        const isSelf = nid === data.entity_id;
                        return (
                          <span key={`${idx}-${nid}`} className="inline-flex items-center gap-1">
                            {stepIdx > 0 && <ArrowRight className="h-3 w-3 text-slate-400" />}
                            <button
                              type="button"
                              onClick={() => onSelectEntity(nid)}
                              className={
                                isSelf
                                  ? 'font-semibold text-blue-700'
                                  : 'font-medium text-ink-secondary hover:text-blue-600 hover:underline'
                              }
                            >
                              {node?.name ?? `#${nid}`}
                            </button>
                          </span>
                        );
                      })}
                    </div>
                  ))}
                </div>
              )}

              {data.neighbors.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {data.neighbors.map((nb) => (
                    <button
                      key={`${nb.direction}-${nb.entity_id}-${nb.relation_type}`}
                      type="button"
                      onClick={() => onSelectEntity(nb.entity_id)}
                      className="inline-flex items-center gap-1.5 rounded-full border border-slate-200 bg-white px-2.5 py-1 text-[11px] text-ink-secondary transition hover:border-blue-300 hover:text-blue-700"
                    >
                      <span className="text-[10px] text-slate-400">
                        {nb.direction === 'UPSTREAM' ? '上游' : '下游'}
                      </span>
                      <span className="font-medium text-ink-primary">{nb.name}</span>
                      <span className="text-[10px] text-slate-400">· {nb.edge_label}</span>
                    </button>
                  ))}
                </div>
              )}
            </section>

            {/* 3. Supplied Products & Market Share */}
            {data.products.length > 0 && (
              <section>
                <div className="mb-2 flex items-center gap-1.5 text-[12px] font-semibold text-ink-primary">
                  <Package className="h-3.5 w-3.5 text-blue-600" />
                  供应产品与市场份额
                </div>
                <div className="space-y-2.5">
                  {data.products.map((prod) => (
                    <div
                      key={prod.id}
                      className="rounded-xl border border-slate-200/85 bg-white p-3.5 shadow-card"
                    >
                      <div className="text-[13px] font-semibold text-ink-primary">
                        {prod.product_name}
                      </div>
                      <div className="mt-1.5 grid grid-cols-1 gap-1 text-[11px] text-ink-secondary">
                        <div>
                          <span className="text-slate-400">交付对象：</span>
                          <span>{prod.target_customer}</span>
                        </div>
                        <div>
                          <span className="text-slate-400">份额/地位：</span>
                          <span className="font-medium text-blue-700">{prod.market_share}</span>
                        </div>
                      </div>
                      <p className="mt-2 text-[12px] leading-relaxed text-ink-secondary">
                        {prod.description}
                      </p>
                    </div>
                  ))}
                </div>
                {data.revenue_exposure && (
                  <div className="mt-2 rounded-lg bg-blue-50/60 px-3 py-2 text-[11px] leading-relaxed text-slate-700">
                    <span className="font-semibold text-blue-800">昇腾业务敞口：</span>
                    {data.revenue_exposure}
                  </div>
                )}
              </section>
            )}

            {/* 4. Tech Barrier & Moat */}
            <section>
              <div className="mb-2 flex items-center gap-1.5 text-[12px] font-semibold text-ink-primary">
                <ShieldCheck className="h-3.5 w-3.5 text-emerald-600" />
                技术壁垒与护城河
              </div>
              {data.moat_tags.length > 0 && (
                <div className="mb-2 flex flex-wrap gap-1.5">
                  {data.moat_tags.map((tag) => (
                    <span
                      key={tag}
                      className="rounded-md border border-emerald-200/80 bg-emerald-50/70 px-2 py-0.5 text-[11px] font-medium text-emerald-800"
                    >
                      {tag}
                    </span>
                  ))}
                </div>
              )}
              <p className="rounded-xl border border-slate-200/75 bg-white p-3.5 text-[12px] leading-relaxed text-ink-secondary">
                {data.tech_barrier_md}
              </p>
            </section>

            {/* 5. Fundamentals Preview Banner (Full ECharts & AkShare in M2) */}
            <section className="rounded-xl border border-dashed border-slate-300 bg-slate-50/60 p-3.5">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-1.5 text-[12px] font-semibold text-ink-primary">
                  <Layers className="h-3.5 w-3.5 text-slate-500" />
                  基本面估值与近 4 季 / 3 年财务趋势
                </div>
                <span className="rounded-full bg-slate-200/80 px-2 py-0.5 text-[10px] font-medium text-slate-600">
                  M2 接入 AkShare 实盘
                </span>
              </div>
              <p className="mt-1.5 text-[11px] leading-relaxed text-slate-500">
                M1 聚焦宽屏图谱布局、地位分化与路径穿透验收，不填充虚拟财务数字；M2 将接入多源自动降级同步并渲染 ECharts 研报风柱状图。
              </p>
            </section>

            {/* 6. Evidences */}
            {data.evidences.length > 0 && (
              <section>
                <div className="mb-2 flex items-center gap-1.5 text-[12px] font-semibold text-ink-primary">
                  <BookOpen className="h-3.5 w-3.5 text-slate-600" />
                  可溯源研究证据（{data.evidences.length}）
                </div>
                <div className="space-y-2">
                  {data.evidences.map((ev) => (
                    <div
                      key={ev.id}
                      className="rounded-xl border border-slate-200/80 bg-white p-3 text-[11px]"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="inline-flex items-center gap-1 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold text-slate-600">
                          <Sparkles className="h-2.5 w-2.5 text-blue-600" />
                          {SOURCE_LABEL[ev.source_type] ?? ev.source_type}
                        </span>
                        {ev.published_date && (
                          <span className="tabular-nums text-[10px] text-slate-400">
                            {ev.published_date}
                          </span>
                        )}
                      </div>
                      <div className="mt-1.5 font-semibold text-ink-primary">{ev.title}</div>
                      <p className="mt-1 leading-relaxed text-ink-secondary">{ev.excerpt}</p>
                    </div>
                  ))}
                </div>
              </section>
            )}
          </div>
        </>
      )}
    </aside>
  );
}
