import { useEffect, useMemo, useRef, useState } from 'react';
import { useMutation } from '@tanstack/react-query';
import { CheckCircle2, Loader2, Plus, Search, X } from 'lucide-react';
import { createThemeEntity, lookupStock } from '../../api/client';
import type {
  Credibility,
  EntityCreatePayload,
  EntityDetail,
  GraphNodeData,
  RelationType,
  StatusTier,
  StockLookupResult,
} from '../../types/graph';
import { formatPercent, formatPrice, formatYuanYi, getAshareDeltaClass } from '../../utils/financialFormat';

interface AddEntityModalProps {
  themeSlug: string;
  themeName: string;
  layers: Array<{ code: string; name: string }>;
  coreEntityId: number | null;
  nodes: GraphNodeData[];
  onClose: () => void;
  onCreated: (created: EntityDetail) => void;
}

const INPUT_CLASS =
  'h-9 w-full rounded-lg border border-slate-200 bg-white px-2.5 text-[12px] text-ink-primary placeholder:text-slate-400 transition focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15';
const LABEL_CLASS = 'mb-1 block text-[12px] font-medium text-ink-secondary';

export function AddEntityModal({
  themeSlug,
  themeName,
  layers,
  coreEntityId,
  nodes,
  onClose,
  onCreated,
}: AddEntityModalProps) {
  const defaultSegment = useMemo(() => {
    const first = nodes.find((n) => n.entity_type !== 'CORE_ANCHOR')?.sub_segment;
    return first || '核心环节';
  }, [nodes]);
  const [entityType, setEntityType] = useState<'A_SHARE' | 'UNLISTED'>('A_SHARE');
  const [stockCode, setStockCode] = useState('');
  const [name, setName] = useState('');
  const [industry, setIndustry] = useState('');
  const [layerCode, setLayerCode] = useState<'upstream' | 'midstream' | 'downstream'>('upstream');
  const [subSegment, setSubSegment] = useState(defaultSegment);
  const [relationTier, setRelationTier] = useState<'DIRECT' | 'INDIRECT' | 'EQUITY'>('DIRECT');
  const [statusTier, setStatusTier] = useState<StatusTier>('KEY_PLAYER');
  const [credibility, setCredibility] = useState<Credibility>('HIGH');
  const [moatTagsText, setMoatTagsText] = useState('');
  const [revenueExposure, setRevenueExposure] = useState('');
  const [techBarrier, setTechBarrier] = useState('');

  // Initial edge
  const [connectTargetId, setConnectTargetId] = useState<string>(coreEntityId ? String(coreEntityId) : '');
  const [initialRelationType, setInitialRelationType] = useState<RelationType>('DIRECT_SUPPLY');
  const [initialEdgeLabel, setInitialEdgeLabel] = useState('');

  // First product & evidence (optional for quick add, encouraged)
  const [productName, setProductName] = useState('');
  const [targetCustomer, setTargetCustomer] = useState(themeName);
  const [marketShare, setMarketShare] = useState('');

  const [evidenceSource, setEvidenceSource] = useState('ANNOUNCEMENT');
  const [evidenceTitle, setEvidenceTitle] = useState('');
  const [evidenceExcerpt, setEvidenceExcerpt] = useState('');

  const [lookupResult, setLookupResult] = useState<StockLookupResult | null>(null);
  const [lookupError, setLookupError] = useState<string | null>(null);
  const [isLookingUp, setIsLookingUp] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);
  const lookupSeqRef = useRef(0);

  const existingSegments = useMemo(() => {
    const set = new Set<string>();
    for (const n of nodes) {
      if (n.entity_type !== 'CORE_ANCHOR') set.add(n.sub_segment);
    }
    return Array.from(set);
  }, [nodes]);

  const runLookup = async (code: string) => {
    const cleaned = code.trim();
    if (!/^\d{6}$/.test(cleaned)) {
      setLookupError('请输入 6 位数字 A 股代码');
      return;
    }
    const reqId = ++lookupSeqRef.current;
    setIsLookingUp(true);
    setLookupError(null);
    try {
      const res = await lookupStock(cleaned);
      if (reqId !== lookupSeqRef.current) return;
      setLookupResult(res);
      if (res.name) setName(res.name);
      if (res.industry) setIndustry(res.industry);
      if (!res.name) {
        setLookupError('未查到该代码的公开简称，请检查代码或手动填写名称');
      }
    } catch (err) {
      if (reqId !== lookupSeqRef.current) return;
      setLookupError(err instanceof Error ? err.message : '代码查询失败');
    } finally {
      if (reqId === lookupSeqRef.current) {
        setIsLookingUp(false);
      }
    }
  };

  // Close modal on Escape
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        onClose();
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [onClose]);

  // Automatically look up when user finishes typing 6 digits
  useEffect(() => {
    if (entityType !== 'A_SHARE') return;
    const cleaned = stockCode.trim();
    if (/^\d{6}$/.test(cleaned)) {
      void runLookup(cleaned);
    } else {
      lookupSeqRef.current += 1;
      setIsLookingUp(false);
      setLookupResult(null);
      setLookupError(null);
    }
  }, [stockCode, entityType]);

  const createMutation = useMutation({
    mutationFn: (payload: EntityCreatePayload) => createThemeEntity(themeSlug, payload),
    onSuccess: (created) => {
      onCreated(created);
    },
    onError: (err) => {
      setSubmitError(err instanceof Error ? err.message : '创建标的失败');
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setSubmitError(null);

    if (entityType === 'A_SHARE' && !/^\d{6}$/.test(stockCode.trim())) {
      setSubmitError('A 股标的必须输入 6 位数字股票代码');
      return;
    }
    if (!name.trim()) {
      setSubmitError('请填写标的名称（或输入 6 位代码自动拉取）');
      return;
    }
    if (!subSegment.trim()) {
      setSubmitError('请填写所属细分赛道');
      return;
    }

    const products = productName.trim()
      ? [
          {
            product_name: productName.trim(),
            target_customer: targetCustomer.trim() || themeName,
            market_share: marketShare.trim() || '核心供应商（待草根调研补充精确份额）',
            description: `${name.trim()}面向${themeName}供应的${productName.trim()}。`,
          },
        ]
      : [];

    const evidences = evidenceTitle.trim()
      ? [
          {
            source_type: evidenceSource,
            title: evidenceTitle.trim(),
            excerpt: evidenceExcerpt.trim() || evidenceTitle.trim(),
            published_date: new Date().toISOString().slice(0, 10),
          },
        ]
      : [];

    const payload: EntityCreatePayload = {
      entity_type: entityType,
      stock_code: entityType === 'A_SHARE' ? stockCode.trim() : null,
      name: name.trim(),
      industry: industry.trim() || null,
      layer_code: layerCode,
      sub_segment: subSegment.trim(),
      relation_tier: relationTier,
      status_tier: statusTier,
      credibility,
      moat_tags: moatTagsText
        .split(/[,，、]/)
        .map((s) => s.trim())
        .filter(Boolean),
      tech_barrier_md: techBarrier.trim(),
      revenue_exposure: revenueExposure.trim(),
      products,
      evidences,
      initial_target_entity_id: connectTargetId ? Number(connectTargetId) : null,
      initial_relation_type: connectTargetId ? initialRelationType : null,
      initial_edge_label: connectTargetId ? (initialEdgeLabel.trim() || subSegment.trim()) : null,
      auto_sync_market: entityType === 'A_SHARE',
    };

    createMutation.mutate(payload);
  };

  return (
    <div
      data-testid="add-entity-modal"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/35 p-4 backdrop-blur-[2px]"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="flex max-h-[88vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-100 px-5 py-4">
          <div>
            <h2 className="text-[16px] font-bold text-ink-primary">新增产业链标的</h2>
            <p className="mt-0.5 text-[12px] text-ink-secondary">
              输入 6 位 A 股代码可自动拉取股票简称与最新行情估值，实时入库并挂载至图谱
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="关闭弹窗"
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* Form Body */}
        <form onSubmit={handleSubmit} className="editorial-scroll flex-1 space-y-4 overflow-y-auto px-5 py-4">
          {/* Entity type switch */}
          <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100/80 p-0.5">
            <button
              type="button"
              onClick={() => setEntityType('A_SHARE')}
              className={`rounded-md px-3 py-1 text-[12px] font-medium transition ${
                entityType === 'A_SHARE' ? 'bg-white text-ink-primary shadow-xs' : 'text-ink-secondary'
              }`}
            >
              A 股上市公司
            </button>
            <button
              type="button"
              onClick={() => setEntityType('UNLISTED')}
              className={`rounded-md px-3 py-1 text-[12px] font-medium transition ${
                entityType === 'UNLISTED' ? 'bg-white text-ink-primary shadow-xs' : 'text-ink-secondary'
              }`}
            >
              非上市中继实体
            </button>
          </div>

          {/* Code lookup + Name + Industry */}
          <div className="grid grid-cols-3 gap-3">
            {entityType === 'A_SHARE' && (
              <div>
                <label className={LABEL_CLASS}>6 位股票代码 *</label>
                <div className="flex gap-1.5">
                  <input
                    data-testid="add-stock-code-input"
                    type="text"
                    maxLength={6}
                    value={stockCode}
                    onChange={(e) => setStockCode(e.target.value.replace(/\D/g, ''))}
                    placeholder="如 002463"
                    className={`${INPUT_CLASS} tabular-nums font-medium`}
                  />
                  <button
                    type="button"
                    disabled={isLookingUp || stockCode.trim().length !== 6}
                    onClick={() => void runLookup(stockCode)}
                    title="拉取该股票简称与行情"
                    className="inline-flex h-9 shrink-0 items-center justify-center rounded-lg border border-blue-200 bg-blue-50 px-2.5 text-[12px] font-medium text-blue-700 hover:bg-blue-100 disabled:opacity-50"
                  >
                    {isLookingUp ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Search className="h-3.5 w-3.5" />}
                  </button>
                </div>
              </div>
            )}

            <div className={entityType === 'A_SHARE' ? '' : 'col-span-2'}>
              <label className={LABEL_CLASS}>标的名称 *</label>
              <input
                data-testid="add-stock-name-input"
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder={entityType === 'A_SHARE' ? '输入代码自动回填' : '如 超聚变'}
                className={INPUT_CLASS}
              />
            </div>

            <div>
              <label className={LABEL_CLASS}>所属行业</label>
              <input
                type="text"
                value={industry}
                onChange={(e) => setIndustry(e.target.value)}
                placeholder="如 电子元件·PCB"
                className={INPUT_CLASS}
              />
            </div>
          </div>

          {/* Auto-lookup live quote preview */}
          {lookupResult?.name && (
            <div
              data-testid="stock-lookup-preview"
              className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-emerald-200/80 bg-emerald-50/70 px-3.5 py-2 text-[12px]"
            >
              <div className="flex items-center gap-2 font-semibold text-emerald-800">
                <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                <span>已自动识别：{lookupResult.name}（{lookupResult.stock_code}）</span>
              </div>
              {lookupResult.market && (
                <div className="tabular-nums flex items-center gap-3 text-[12px]">
                  <span className="font-semibold text-ink-primary">
                    ¥{formatPrice(lookupResult.market.close_price)}
                  </span>
                  <span className={`font-semibold ${getAshareDeltaClass(lookupResult.market.pct_chg)}`}>
                    {formatPercent(lookupResult.market.pct_chg, true)}
                  </span>
                  <span className="text-ink-secondary">
                    市值 {formatYuanYi(lookupResult.market.total_mv)}
                  </span>
                </div>
              )}
            </div>
          )}
          {lookupError && <div className="text-[12px] text-amber-700">{lookupError}</div>}

          {/* Positioning Grid */}
          <div className="grid grid-cols-3 gap-3 rounded-xl border border-slate-200/80 bg-slate-50/60 p-3.5">
            <div>
              <label className={LABEL_CLASS}>产业链层级 *</label>
              <select
                data-testid="add-layer-select"
                value={layerCode}
                onChange={(e) => setLayerCode(e.target.value as 'upstream' | 'midstream' | 'downstream')}
                className={INPUT_CLASS}
              >
                {layers.length > 0 ? (
                  layers.map((l) => (
                    <option key={l.code} value={l.code}>
                      {l.name}
                    </option>
                  ))
                ) : (
                  <>
                    <option value="upstream">上游：核心材料与关键部件</option>
                    <option value="midstream">中游：核心环节与产品</option>
                    <option value="downstream">下游：应用场景与服务</option>
                  </>
                )}
              </select>
            </div>

            <div>
              <label className={LABEL_CLASS}>细分赛道 *</label>
              <input
                data-testid="add-subsegment-input"
                type="text"
                list="existing-segments-datalist"
                value={subSegment}
                onChange={(e) => setSubSegment(e.target.value)}
                placeholder="如 高频高速PCB"
                className={INPUT_CLASS}
              />
              <datalist id="existing-segments-datalist">
                {existingSegments.map((seg) => (
                  <option key={seg} value={seg} />
                ))}
              </datalist>
            </div>

            <div>
              <label className={LABEL_CLASS}>链内地位</label>
              <select
                value={statusTier}
                onChange={(e) => setStatusTier(e.target.value as StatusTier)}
                className={INPUT_CLASS}
              >
                <option value="CORE_LEADER">核心龙头 ●●●</option>
                <option value="KEY_PLAYER">骨干主力 ●●○</option>
                <option value="ELASTIC">弹性关联 ●○○</option>
              </select>
            </div>

            <div>
              <label className={LABEL_CLASS}>关联层级</label>
              <select
                value={relationTier}
                onChange={(e) => setRelationTier(e.target.value as 'DIRECT' | 'INDIRECT' | 'EQUITY')}
                className={INPUT_CLASS}
              >
                <option value="DIRECT">直接供应 / 伙伴</option>
                <option value="INDIRECT">二级间接供应</option>
                <option value="EQUITY">股权参股 / 关联</option>
              </select>
            </div>

            <div>
              <label className={LABEL_CLASS}>证据可信度</label>
              <select
                value={credibility}
                onChange={(e) => setCredibility(e.target.value as Credibility)}
                className={INPUT_CLASS}
              >
                <option value="CONFIRMED">实锤（公告/官网）</option>
                <option value="HIGH">高可信（研报/产业库）</option>
                <option value="UNVERIFIED">待验证</option>
              </select>
            </div>

            <div>
              <label className={LABEL_CLASS}>护城河标签（逗号分隔）</label>
              <input
                type="text"
                value={moatTagsText}
                onChange={(e) => setMoatTagsText(e.target.value)}
                placeholder="如 高多层板, 算力主供"
                className={INPUT_CLASS}
              />
            </div>
          </div>

          {/* Initial Relation */}
          <div className="grid grid-cols-3 gap-3 rounded-xl border border-slate-200/80 bg-white p-3.5">
            <div>
              <label className={LABEL_CLASS}>初始关联对象</label>
              <select
                value={connectTargetId}
                onChange={(e) => setConnectTargetId(e.target.value)}
                className={INPUT_CLASS}
              >
                <option value="">暂不建边</option>
                {nodes.map((n) => (
                  <option key={n.entity_id} value={n.entity_id}>
                    {n.name} {n.stock_code ? `(${n.stock_code})` : ''}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className={LABEL_CLASS}>连线关系类型</label>
              <select
                value={initialRelationType}
                onChange={(e) => setInitialRelationType(e.target.value as RelationType)}
                className={INPUT_CLASS}
              >
                <option value="DIRECT_SUPPLY">直接供应</option>
                <option value="INDIRECT_SUPPLY">二级间接供应</option>
                <option value="EQUITY">股权参股</option>
                <option value="ECOSYSTEM">下游生态合作</option>
              </select>
            </div>
            <div>
              <label className={LABEL_CLASS}>连线标签</label>
              <input
                type="text"
                value={initialEdgeLabel}
                onChange={(e) => setInitialEdgeLabel(e.target.value)}
                placeholder="如 高速数通 PCB"
                className={INPUT_CLASS}
              />
            </div>
          </div>

          {/* Product & Barrier & Evidence */}
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className={LABEL_CLASS}>核心供应产品名</label>
              <input
                data-testid="add-product-name-input"
                type="text"
                value={productName}
                onChange={(e) => setProductName(e.target.value)}
                placeholder="如 高速数通算力主板 PCB"
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className={LABEL_CLASS}>市场份额 / 行业地位</label>
              <input
                type="text"
                value={marketShare}
                onChange={(e) => setMarketShare(e.target.value)}
                placeholder="如 头部主力供应商（待草根调研补充）"
                className={INPUT_CLASS}
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className={LABEL_CLASS}>直接交付对象</label>
              <input
                type="text"
                value={targetCustomer}
                onChange={(e) => setTargetCustomer(e.target.value)}
                placeholder={`如 ${themeName}核心客户`}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className={LABEL_CLASS}>本链业务敞口说明</label>
              <input
                type="text"
                value={revenueExposure}
                onChange={(e) => setRevenueExposure(e.target.value)}
                placeholder="如 算力数通板收入占比持续提升"
                className={INPUT_CLASS}
              />
            </div>
          </div>

          <div>
            <label className={LABEL_CLASS}>核心技术壁垒详述</label>
            <textarea
              data-testid="add-tech-barrier-input"
              rows={2}
              value={techBarrier}
              onChange={(e) => setTechBarrier(e.target.value)}
              placeholder="简述核心工艺、资质认证或客户绑定壁垒..."
              className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-[12px] text-ink-primary placeholder:text-slate-400 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15"
            />
          </div>

          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className={LABEL_CLASS}>首条证据来源</label>
              <select
                value={evidenceSource}
                onChange={(e) => setEvidenceSource(e.target.value)}
                className={INPUT_CLASS}
              >
                <option value="ANNOUNCEMENT">公司公告/财报</option>
                <option value="OFFICIAL_PARTNER">官网伙伴名录</option>
                <option value="HUDONGYI">互动易回复</option>
                <option value="REPORT">券商研报</option>
                <option value="JYS_CHAIN">韭研产业库</option>
                <option value="INTERVIEW">调研纪要</option>
              </select>
            </div>
            <div className="col-span-2">
              <label className={LABEL_CLASS}>证据标题</label>
              <input
                data-testid="add-evidence-title-input"
                type="text"
                value={evidenceTitle}
                onChange={(e) => setEvidenceTitle(e.target.value)}
                placeholder="如 2026年三季报及互动易披露"
                className={INPUT_CLASS}
              />
            </div>
          </div>

          <div>
            <label className={LABEL_CLASS}>证据关键摘录</label>
            <input
              type="text"
              value={evidenceExcerpt}
              onChange={(e) => setEvidenceExcerpt(e.target.value)}
              placeholder="摘录公开披露原文要点（可选）"
              className={INPUT_CLASS}
            />
          </div>

          {submitError && (
            <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-[12px] text-red-700">
              {submitError}
            </div>
          )}

          {/* Footer */}
          <div className="flex items-center justify-end gap-2 border-t border-slate-100 pt-3">
            <button
              type="button"
              onClick={onClose}
              className="rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-[12px] font-medium text-ink-secondary hover:bg-slate-50"
            >
              取消
            </button>
            <button
              type="submit"
              data-testid="submit-add-entity-btn"
              disabled={createMutation.isPending}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#0F172A] px-4 py-2 text-[12px] font-semibold text-white shadow-xs transition hover:bg-slate-800 disabled:opacity-60"
            >
              {createMutation.isPending ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
              ) : (
                <Plus className="h-3.5 w-3.5" />
              )}
              {createMutation.isPending ? '正在建档...' : '确认建档入图'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
