import { useState } from 'react';
import { Loader2, Plus, Save, Trash2 } from 'lucide-react';
import type {
  Credibility,
  EntityDetail,
  EntityUpdatePayload,
  RelationTier,
  ResearchEvidenceInput,
  StatusTier,
  SuppliedProductInput,
} from '../../types/graph';

interface EntityEditFormProps {
  detail: EntityDetail;
  themeName: string;
  layers: Array<{ code: string; name: string }>;
  isSaving: boolean;
  errorMessage?: string | null;
  onCancel: () => void;
  onSave: (payload: EntityUpdatePayload) => void;
}

const INPUT_CLASS =
  'h-8 w-full rounded-lg border border-slate-200 bg-white px-2.5 text-[12px] text-ink-primary placeholder:text-slate-400 focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15';
const LABEL_CLASS = 'mb-1 block text-[11px] font-medium text-slate-500';

export function EntityEditForm({
  detail,
  themeName,
  layers,
  isSaving,
  errorMessage,
  onCancel,
  onSave,
}: EntityEditFormProps) {
  const [name, setName] = useState(detail.name);
  const [industry, setIndustry] = useState(detail.industry ?? '');
  const [layerCode, setLayerCode] = useState<'upstream' | 'midstream' | 'downstream'>(
    (detail.layer_code as 'upstream' | 'midstream' | 'downstream') || 'upstream',
  );
  const [subSegment, setSubSegment] = useState(detail.sub_segment);
  const [relationTier, setRelationTier] = useState<RelationTier>(detail.relation_tier);
  const [statusTier, setStatusTier] = useState<StatusTier>(detail.status_tier);
  const [credibility, setCredibility] = useState<Credibility>(detail.credibility);
  const [moatTagsText, setMoatTagsText] = useState(detail.moat_tags.join(', '));
  const [revenueExposure, setRevenueExposure] = useState(detail.revenue_exposure);
  const [techBarrierMd, setTechBarrierMd] = useState(detail.tech_barrier_md);

  const [products, setProducts] = useState<SuppliedProductInput[]>(
    detail.products.map((p) => ({
      product_name: p.product_name,
      target_customer: p.target_customer,
      market_share: p.market_share,
      description: p.description,
    })),
  );

  const [evidences, setEvidences] = useState<ResearchEvidenceInput[]>(
    detail.evidences.map((ev) => ({
      source_type: ev.source_type,
      title: ev.title,
      url: ev.url ?? '',
      excerpt: ev.excerpt,
      published_date: ev.published_date ?? '',
    })),
  );

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    onSave({
      name: name.trim() || detail.name,
      industry: industry.trim() || null,
      layer_code: layerCode,
      sub_segment: subSegment.trim() || detail.sub_segment,
      relation_tier: relationTier,
      status_tier: statusTier,
      credibility,
      moat_tags: moatTagsText
        .split(/[,，、]/)
        .map((t) => t.trim())
        .filter(Boolean),
      tech_barrier_md: techBarrierMd.trim(),
      revenue_exposure: revenueExposure.trim(),
      products: products
        .filter((p) => p.product_name.trim())
        .map((p) => ({
          product_name: p.product_name.trim(),
          target_customer: p.target_customer.trim(),
          market_share: p.market_share.trim(),
          description: p.description.trim(),
        })),
      evidences: evidences
        .filter((ev) => ev.title.trim())
        .map((ev) => ({
          source_type: ev.source_type || 'ANNOUNCEMENT',
          title: ev.title.trim(),
          url: ev.url?.trim() || null,
          excerpt: ev.excerpt.trim(),
          published_date: ev.published_date?.trim() || null,
        })),
    });
  };

  return (
    <form
      data-testid="entity-edit-form"
      onSubmit={handleSubmit}
      className="flex flex-1 flex-col overflow-hidden"
    >
      <div className="editorial-scroll flex-1 space-y-4 overflow-y-auto px-5 py-4">
        {/* 1. Core Positioning */}
        <section className="space-y-2.5 rounded-xl border border-slate-200/80 bg-slate-50/70 p-3.5">
          <div className="text-[12px] font-semibold text-ink-primary">基础档案与产业链身位</div>
          <div className="grid grid-cols-2 gap-2.5">
            <div>
              <label className={LABEL_CLASS}>标的名称</label>
              <input
                type="text"
                value={name}
                onChange={(e) => setName(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className={LABEL_CLASS}>申万/细分行业</label>
              <input
                type="text"
                value={industry}
                onChange={(e) => setIndustry(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className={LABEL_CLASS}>所属泳道</label>
              <select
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
              <label className={LABEL_CLASS}>细分赛道</label>
              <input
                data-testid="edit-subsegment-input"
                type="text"
                value={subSegment}
                onChange={(e) => setSubSegment(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>
            <div>
              <label className={LABEL_CLASS}>链内地位</label>
              <select
                data-testid="edit-status-tier-select"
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
                onChange={(e) => setRelationTier(e.target.value as RelationTier)}
                disabled={detail.entity_type === 'CORE_ANCHOR'}
                className={INPUT_CLASS}
              >
                {detail.entity_type === 'CORE_ANCHOR' && <option value="CORE">核心锚点</option>}
                <option value="DIRECT">直接供应/伙伴</option>
                <option value="INDIRECT">二级间接供应</option>
                <option value="EQUITY">股权参股/关联</option>
              </select>
            </div>
            <div>
              <label className={LABEL_CLASS}>证据可信度</label>
              <select
                value={credibility}
                onChange={(e) => setCredibility(e.target.value as Credibility)}
                className={INPUT_CLASS}
              >
                <option value="CONFIRMED">实锤</option>
                <option value="HIGH">高可信</option>
                <option value="UNVERIFIED">待验证</option>
              </select>
            </div>
            <div>
              <label className={LABEL_CLASS}>护城河标签（逗号分隔）</label>
              <input
                type="text"
                value={moatTagsText}
                onChange={(e) => setMoatTagsText(e.target.value)}
                className={INPUT_CLASS}
              />
            </div>
          </div>

          <div>
            <label className={LABEL_CLASS}>本链业务敞口说明</label>
            <input
              data-testid="edit-revenue-exposure-input"
              type="text"
              value={revenueExposure}
              onChange={(e) => setRevenueExposure(e.target.value)}
              className={INPUT_CLASS}
            />
          </div>

          <div>
            <label className={LABEL_CLASS}>技术壁垒与护城河详述</label>
            <textarea
              data-testid="edit-tech-barrier-input"
              rows={3}
              value={techBarrierMd}
              onChange={(e) => setTechBarrierMd(e.target.value)}
              className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-2 text-[12px] leading-relaxed text-ink-primary focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-500/15"
            />
          </div>
        </section>

        {/* 2. Supplied Products */}
        <section className="space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-[12px] font-semibold text-ink-primary">
              供应产品与份额（{products.length}）
            </span>
            <button
              type="button"
              onClick={() =>
                setProducts((prev) => [
                  ...prev,
                  { product_name: '', target_customer: themeName, market_share: '', description: '' },
                ])
              }
              className="inline-flex items-center gap-1 rounded-md border border-blue-200 bg-blue-50 px-2 py-1 text-[11px] font-medium text-blue-700 hover:bg-blue-100"
            >
              <Plus className="h-3 w-3" />
              新增产品
            </button>
          </div>

          {products.map((prod, idx) => (
            <div key={idx} className="space-y-2 rounded-xl border border-slate-200/85 bg-white p-3">
              <div className="flex items-center justify-between gap-2">
                <span className="text-[11px] font-semibold text-slate-500">产品 #{idx + 1}</span>
                <button
                  type="button"
                  onClick={() => setProducts((prev) => prev.filter((_, i) => i !== idx))}
                  className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                  title="删除该产品"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
              <input
                type="text"
                value={prod.product_name}
                onChange={(e) =>
                  setProducts((prev) =>
                    prev.map((item, i) => (i === idx ? { ...item, product_name: e.target.value } : item)),
                  )
                }
                placeholder="产品名称 *"
                className={INPUT_CLASS}
              />
              <div className="grid grid-cols-2 gap-2">
                <input
                  type="text"
                  value={prod.target_customer}
                  onChange={(e) =>
                    setProducts((prev) =>
                      prev.map((item, i) => (i === idx ? { ...item, target_customer: e.target.value } : item)),
                    )
                  }
                  placeholder="交付对象"
                  className={INPUT_CLASS}
                />
                <input
                  type="text"
                  value={prod.market_share}
                  onChange={(e) =>
                    setProducts((prev) =>
                      prev.map((item, i) => (i === idx ? { ...item, market_share: e.target.value } : item)),
                    )
                  }
                  placeholder="市场份额/地位"
                  className={INPUT_CLASS}
                />
              </div>
              <textarea
                rows={2}
                value={prod.description}
                onChange={(e) =>
                  setProducts((prev) =>
                    prev.map((item, i) => (i === idx ? { ...item, description: e.target.value } : item)),
                  )
                }
                placeholder="产品作用与单机价值量说明"
                className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-[12px] text-ink-primary focus:border-blue-500 focus:outline-none"
              />
            </div>
          ))}
        </section>

        {/* 3. Research Evidences */}
        <section className="space-y-2.5">
          <div className="flex items-center justify-between">
            <span className="text-[12px] font-semibold text-ink-primary">
              可溯源研究证据（{evidences.length}）
            </span>
            <button
              type="button"
              onClick={() =>
                setEvidences((prev) => [
                  ...prev,
                  {
                    source_type: 'ANNOUNCEMENT',
                    title: '',
                    url: '',
                    excerpt: '',
                    published_date: new Date().toISOString().slice(0, 10),
                  },
                ])
              }
              className="inline-flex items-center gap-1 rounded-md border border-blue-200 bg-blue-50 px-2 py-1 text-[11px] font-medium text-blue-700 hover:bg-blue-100"
            >
              <Plus className="h-3 w-3" />
              新增证据
            </button>
          </div>

          {evidences.map((ev, idx) => (
            <div key={idx} className="space-y-2 rounded-xl border border-slate-200/85 bg-white p-3">
              <div className="flex items-center justify-between gap-2">
                <select
                  value={ev.source_type}
                  onChange={(e) =>
                    setEvidences((prev) =>
                      prev.map((item, i) => (i === idx ? { ...item, source_type: e.target.value } : item)),
                    )
                  }
                  className="h-7 rounded-md border border-slate-200 bg-slate-50 px-2 text-[11px] font-medium text-ink-secondary"
                >
                  <option value="OFFICIAL_PARTNER">官网伙伴名录</option>
                  <option value="ANNOUNCEMENT">公司公告/财报</option>
                  <option value="HUDONGYI">互动易回复</option>
                  <option value="REPORT">券商研报</option>
                  <option value="JYS_CHAIN">韭研产业库</option>
                  <option value="INTERVIEW">调研纪要</option>
                </select>
                <div className="flex items-center gap-1.5">
                  <input
                    type="text"
                    value={ev.published_date ?? ''}
                    onChange={(e) =>
                      setEvidences((prev) =>
                        prev.map((item, i) => (i === idx ? { ...item, published_date: e.target.value } : item)),
                      )
                    }
                    placeholder="YYYY-MM-DD"
                    className="h-7 w-24 rounded-md border border-slate-200 px-2 text-[11px] tabular-nums"
                  />
                  <button
                    type="button"
                    onClick={() => setEvidences((prev) => prev.filter((_, i) => i !== idx))}
                    className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                    title="删除该证据"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
              <input
                type="text"
                value={ev.title}
                onChange={(e) =>
                  setEvidences((prev) =>
                    prev.map((item, i) => (i === idx ? { ...item, title: e.target.value } : item)),
                  )
                }
                placeholder="证据标题 *"
                className={INPUT_CLASS}
              />
              <textarea
                rows={2}
                value={ev.excerpt}
                onChange={(e) =>
                  setEvidences((prev) =>
                    prev.map((item, i) => (i === idx ? { ...item, excerpt: e.target.value } : item)),
                  )
                }
                placeholder="关键摘录"
                className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-[12px] text-ink-primary focus:border-blue-500 focus:outline-none"
              />
              <input
                type="url"
                value={ev.url ?? ''}
                onChange={(e) =>
                  setEvidences((prev) =>
                    prev.map((item, i) => (i === idx ? { ...item, url: e.target.value } : item)),
                  )
                }
                placeholder="原文链接（可选，如 https://...）"
                className={INPUT_CLASS}
              />
            </div>
          ))}
        </section>

        {errorMessage && (
          <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-[12px] text-red-700">
            {errorMessage}
          </div>
        )}
      </div>

      {/* Sticky Footer */}
      <div className="flex shrink-0 items-center justify-end gap-2 border-t border-slate-200/80 bg-white px-5 py-3">
        <button
          type="button"
          onClick={onCancel}
          className="rounded-lg border border-slate-200 bg-white px-3.5 py-1.5 text-[12px] font-medium text-ink-secondary hover:bg-slate-50"
        >
          取消
        </button>
        <button
          type="submit"
          data-testid="save-entity-edit-btn"
          disabled={isSaving}
          className="inline-flex items-center gap-1.5 rounded-lg bg-[#0F172A] px-4 py-1.5 text-[12px] font-semibold text-white hover:bg-slate-800 disabled:opacity-60"
        >
          {isSaving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Save className="h-3.5 w-3.5" />}
          {isSaving ? '保存中...' : '保存修改'}
        </button>
      </div>
    </form>
  );
}
