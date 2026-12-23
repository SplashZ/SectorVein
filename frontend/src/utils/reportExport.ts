import type { EntityDetail, ThemeCompsResponse } from '../types/graph';
import { formatMultiple, formatPercent, formatPrice, formatYuanYi } from './financialFormat';

function safeVal(v: number | null | undefined, formatter: (x: number | null) => string): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—';
  return formatter(v);
}

/**
 * Build a clean institutional Markdown research brief for a single entity.
 * Strict zero-noise policy: omits empty/unavailable sections rather than printing null/N/A clutter.
 */
export function buildEntityMarkdownReport(detail: EntityDetail, themeName: string): string {
  const lines: string[] = [];
  const codeSuffix = detail.stock_code ? ` (${detail.stock_code})` : '';
  lines.push(`# ${detail.name}${codeSuffix} — ${themeName}投研简报`);
  lines.push('');

  const metaParts: string[] = [
    `赛道：${detail.sub_segment}`,
    `层级：${detail.layer_name.split('：')[0]}`,
    `赛道顺位：第 ${detail.segment_rank}/${detail.segment_total} 位`,
    `可信度：${detail.credibility}`,
  ];
  if (detail.industry) metaParts.unshift(`行业：${detail.industry}`);
  lines.push(`> ${metaParts.join(' · ')}`);
  lines.push('');

  // Market & Valuation strip (only emit when snapshot exists)
  if (detail.market) {
    const m = detail.market;
    lines.push('## 一、实时行情与估值');
    lines.push('');
    const cols: Array<[string, string]> = [];
    if (m.close_price !== null) cols.push(['最新价', `¥${formatPrice(m.close_price)}`]);
    if (m.pct_chg !== null) cols.push(['涨跌幅', formatPercent(m.pct_chg, true)]);
    if (m.total_mv !== null) cols.push(['总市值', formatYuanYi(m.total_mv)]);
    cols.push(['PE (TTM)', m.pe_ttm !== null ? formatMultiple(m.pe_ttm) : '—（亏损/暂无）']);
    if (m.pb !== null) cols.push(['市净率 PB', formatMultiple(m.pb)]);
    if (m.turnover_rate != null) cols.push(['换手率', formatPercent(m.turnover_rate, false)]);
    if (m.amount != null) cols.push(['成交额', formatYuanYi(m.amount)]);
    lines.push(`| ${cols.map((c) => c[0]).join(' | ')} |`);
    lines.push(`| ${cols.map(() => '---:').join(' | ')} |`);
    lines.push(`| ${cols.map((c) => c[1]).join(' | ')} |`);
    lines.push('');
    lines.push(`*交易日：${m.trade_date} · 数据源：${m.data_source}*`);
    lines.push('');
  }

  // Products & Market Share (hide when empty)
  if (detail.products.length > 0) {
    lines.push('## 二、供应产品与行业地位');
    lines.push('');
    for (const p of detail.products) {
      lines.push(`- **${p.product_name}**（交付：${p.target_customer || '产业链核心客户'}；份额/地位：${p.market_share || '核心参与者'}）`);
      if (p.description.trim()) {
        lines.push(`  - ${p.description.trim()}`);
      }
    }
    if (detail.revenue_exposure.trim()) {
      lines.push(`- **本链业务敞口**：${detail.revenue_exposure.trim()}`);
    }
    lines.push('');
  }

  // Tech Barrier & Moat (hide when empty)
  if (detail.tech_barrier_md.trim() || detail.moat_tags.length > 0) {
    lines.push('## 三、技术壁垒与护城河');
    lines.push('');
    if (detail.moat_tags.length > 0) {
      lines.push(`**核心标签**：${detail.moat_tags.map((t) => `\`${t}\``).join(' ')}`);
      lines.push('');
    }
    if (detail.tech_barrier_md.trim()) {
      lines.push(detail.tech_barrier_md.trim());
      lines.push('');
    }
  }

  // Latest Financials (only emit if at least 1 quarterly or annual record exists)
  const finRows =
    detail.financials_quarterly.length > 0 ? detail.financials_quarterly : detail.financials_annual;
  if (finRows.length > 0) {
    lines.push('## 四、近期财务表现');
    lines.push('');
    lines.push('| 报告期 | 营业收入 | 营收同比 | 归母净利润 | 净利同比 | 毛利率 | ROE |');
    lines.push('| :--- | ---: | ---: | ---: | ---: | ---: | ---: |');
    for (const r of finRows) {
      lines.push(
        `| ${r.report_period} | ${safeVal(r.revenue, formatYuanYi)} | ${safeVal(r.revenue_yoy, (x) => formatPercent(x, true, 1))} | ${safeVal(r.net_profit, formatYuanYi)} | ${safeVal(r.net_profit_yoy, (x) => formatPercent(x, true, 1))} | ${safeVal(r.gross_margin, (x) => formatPercent(x, false, 1))} | ${safeVal(r.roe, (x) => formatPercent(x, false, 1))} |`,
      );
    }
    lines.push('');
  }

  // Evidences (hide when empty)
  if (detail.evidences.length > 0) {
    lines.push('## 五、可溯源研究证据');
    lines.push('');
    for (const ev of detail.evidences) {
      const dateStr = ev.published_date ? `[${ev.published_date}] ` : '';
      const linkStr = ev.url ? ` ([原文](${ev.url}))` : '';
      lines.push(`- ${dateStr}**${ev.title}**${linkStr}`);
      if (ev.excerpt.trim()) {
        lines.push(`  - ${ev.excerpt.trim()}`);
      }
    }
    lines.push('');
  }

  lines.push('---');
  lines.push('*由 SectorVein 产业链投研工作台生成，仅供研究参考，不构成投资建议。*');
  return lines.join('\n');
}

export function buildCompsMarkdownTable(comps: ThemeCompsResponse): string {
  const lines: string[] = [];
  lines.push(`# ${comps.slice_label} — 同环节横向对比（Comps）`);
  lines.push('');
  lines.push(`> 样本数：${comps.peer_count} 家 A 股`);
  lines.push('');

  lines.push('| 标的 | 代码 | 赛道 | 总市值(亿) | 涨跌幅 | PE(TTM) | 相对中位 | PB | 营收同比 | 净利同比 | 毛利率 | ROE |');
  lines.push('| :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |');

  for (const p of comps.peers) {
    lines.push(
      `| ${p.name} | ${p.stock_code ?? '—'} | ${p.sub_segment} | ${safeVal(p.total_mv, (x) => (x !== null ? x.toFixed(1) : '—'))} | ${safeVal(p.pct_chg, (x) => formatPercent(x, true))} | ${safeVal(p.pe_ttm, formatMultiple)} | ${safeVal(p.pe_vs_median_pct, (x) => formatPercent(x, true, 1))} | ${safeVal(p.pb, formatMultiple)} | ${safeVal(p.revenue_yoy, (x) => formatPercent(x, true, 1))} | ${safeVal(p.net_profit_yoy, (x) => formatPercent(x, true, 1))} | ${safeVal(p.gross_margin, (x) => formatPercent(x, false, 1))} | ${safeVal(p.roe, (x) => formatPercent(x, false, 1))} |`,
    );
  }

  const byKey = new Map(comps.metrics_summary.map((m) => [m.metric, m]));
  const statLine = (label: string, field: 'median' | 'p25' | 'p75') => {
    const pick = (k: string, suffix = '') => {
      const v = byKey.get(k)?.[field];
      return v === null || v === undefined ? '—' : `${v.toFixed(1)}${suffix}`;
    };
    return `| **${label}** | — | 统计基准 | ${pick('total_mv')} | ${pick('pct_chg', '%')} | ${pick('pe_ttm', 'x')} | — | ${pick('pb', 'x')} | ${pick('revenue_yoy', '%')} | ${pick('net_profit_yoy', '%')} | ${pick('gross_margin', '%')} | ${pick('roe', '%')} |`;
  };

  if (comps.peer_count > 0) {
    lines.push(statLine('中位数 Median', 'median'));
    lines.push(statLine('P25 分位', 'p25'));
    lines.push(statLine('P75 分位', 'p75'));
  }

  if (comps.low_sample_warnings.length > 0) {
    lines.push('');
    lines.push('### 样本量提示');
    for (const w of comps.low_sample_warnings) lines.push(`- ${w}`);
  }
  if (comps.excluded_peers.length > 0) {
    lines.push('');
    lines.push('### 剔除明细（负分母 / 缺失）');
    for (const ex of comps.excluded_peers) {
      lines.push(`- ${ex.name} (${ex.stock_code ?? '—'}) · ${ex.metric_label}：${ex.reason}`);
    }
  }
  if (comps.omitted_metrics.length > 0) {
    lines.push('');
    lines.push('### 缺项指标披露');
    for (const om of comps.omitted_metrics) lines.push(`- ${om}`);
  }

  return lines.join('\n');
}

export function buildCompsCsv(comps: ThemeCompsResponse): string {
  const esc = (v: unknown) => {
    const s = v === null || v === undefined ? '' : String(v);
    if (s.includes(',') || s.includes('"') || s.includes('\n')) {
      return `"${s.replace(/"/g, '""')}"`;
    }
    return s;
  };
  const header = [
    '股票代码',
    '股票简称',
    '细分赛道',
    '地位',
    '绑定纯度',
    '最新价',
    '涨跌幅(%)',
    '总市值(亿)',
    'PE(TTM)',
    'PE相对中位(%)',
    'PB',
    '换手率(%)',
    '营收同比(%)',
    '净利同比(%)',
    '毛利率(%)',
    'ROE(%)',
    '研发率(%)',
  ];
  const rows = [header.map(esc).join(',')];
  for (const p of comps.peers) {
    rows.push(
      [
        p.stock_code ? `="${p.stock_code}"` : '',
        p.name,
        p.sub_segment,
        p.status_tier,
        p.purity_score,
        p.close_price ?? '',
        p.pct_chg ?? '',
        p.total_mv ?? '',
        p.pe_ttm ?? '',
        p.pe_vs_median_pct ?? '',
        p.pb ?? '',
        p.turnover_rate ?? '',
        p.revenue_yoy ?? '',
        p.net_profit_yoy ?? '',
        p.gross_margin ?? '',
        p.roe ?? '',
        p.rd_ratio ?? '',
      ]
        .map(esc)
        .join(','),
    );
  }
  return `\uFEFF${rows.join('\n')}`;
}

export function downloadTextFile(filename: string, content: string, mime = 'text/plain;charset=utf-8'): void {
  const blob = new Blob([content], { type: mime });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

function wrapCanvasText(
  ctx: CanvasRenderingContext2D,
  text: string,
  maxWidth: number,
  maxLines: number,
): string[] {
  const chars = Array.from(text.replace(/\s+/g, ' ').trim());
  if (chars.length === 0) return [];
  const lines: string[] = [];
  let cur = '';
  for (const ch of chars) {
    const test = cur + ch;
    if (ctx.measureText(test).width > maxWidth && cur.length > 0) {
      lines.push(cur);
      cur = ch;
      if (lines.length >= maxLines) break;
    } else {
      cur = test;
    }
  }
  if (cur && lines.length < maxLines) {
    lines.push(cur);
  } else if (lines.length === maxLines && chars.length > lines.join('').length) {
    lines[maxLines - 1] = `${lines[maxLines - 1].slice(0, -1)}…`;
  }
  return lines;
}

/**
 * Pure zero-dependency 2x HiDPI Canvas editorial research card PNG exporter.
 * Automatically hides missing sections (no empty boxes or NaN clutter).
 */
export function exportEntityCardPng(detail: EntityDetail, themeName: string): boolean {
  if (typeof document === 'undefined') return false;
  const W = 880;
  const PAD = 36;
  const INNER_W = W - PAD * 2;
  const DPR = 2;

  const measureCanvas = document.createElement('canvas');
  const mctx = measureCanvas.getContext('2d');
  if (!mctx) return false;
  const fontFamily = 'Inter, "Microsoft YaHei", "PingFang SC", sans-serif';
  mctx.font = `14px ${fontFamily}`;

  const barrierLines = detail.tech_barrier_md.trim()
    ? wrapCanvasText(mctx, detail.tech_barrier_md, INNER_W - 28, 5)
    : [];
  const topProducts = detail.products.slice(0, 3);
  const topEvidences = detail.evidences.slice(0, 3);

  // Compute exact dynamic height
  let totalH = 128; // header + badges
  if (detail.market) totalH += 94;
  if (topProducts.length > 0) totalH += 44 + topProducts.length * 46;
  if (barrierLines.length > 0) totalH += 52 + barrierLines.length * 22;
  if (topEvidences.length > 0) totalH += 46 + topEvidences.length * 26;
  totalH += 56; // footer

  const canvas = document.createElement('canvas');
  canvas.width = W * DPR;
  canvas.height = totalH * DPR;
  const ctx = canvas.getContext('2d');
  if (!ctx) return false;

  ctx.scale(DPR, DPR);
  ctx.fillStyle = '#F7F8FA';
  ctx.fillRect(0, 0, W, totalH);

  // Outer editorial card
  ctx.fillStyle = '#FFFFFF';
  ctx.strokeStyle = '#E2E8F0';
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.roundRect(14, 14, W - 28, totalH - 28, 16);
  ctx.fill();
  ctx.stroke();

  // Top accent bar
  const grad = ctx.createLinearGradient(14, 14, W - 14, 14);
  grad.addColorStop(0, '#2563EB');
  grad.addColorStop(1, '#0EA5E9');
  ctx.fillStyle = grad;
  ctx.fillRect(14, 14, W - 28, 5);

  let y = 54;
  // Title row
  ctx.fillStyle = '#0F172A';
  ctx.font = `700 24px ${fontFamily}`;
  ctx.fillText(detail.name, PAD, y);
  const nameW = ctx.measureText(detail.name).width;

  if (detail.stock_code) {
    ctx.fillStyle = '#F1F5F9';
    ctx.beginPath();
    ctx.roundRect(PAD + nameW + 12, y - 20, 74, 24, 6);
    ctx.fill();
    ctx.fillStyle = '#334155';
    ctx.font = `600 13px ${fontFamily}`;
    ctx.fillText(detail.stock_code, PAD + nameW + 22, y - 3);
  }

  ctx.fillStyle = '#64748B';
  ctx.font = `500 13px ${fontFamily}`;
  ctx.textAlign = 'right';
  ctx.fillText(`${themeName} · ${detail.sub_segment}`, W - PAD, y - 2);
  ctx.textAlign = 'left';

  y += 28;
  ctx.fillStyle = '#475569';
  ctx.font = `500 13px ${fontFamily}`;
  const subMeta = [
    detail.industry || '产业链主体',
    `赛道第 ${detail.segment_rank}/${detail.segment_total} 位`,
    `可信度：${detail.credibility}`,
  ].join('  ·  ');
  ctx.fillText(subMeta, PAD, y);

  y += 24;

  // Market strip
  if (detail.market) {
    const m = detail.market;
    ctx.fillStyle = '#F8FAFC';
    ctx.strokeStyle = '#E2E8F0';
    ctx.beginPath();
    ctx.roundRect(PAD, y, INNER_W, 74, 10);
    ctx.fill();
    ctx.stroke();

    const kpis: Array<[string, string, string]> = [
      ['最新价', `¥${formatPrice(m.close_price)}`, '#0F172A'],
      [
        '涨跌幅',
        formatPercent(m.pct_chg, true),
        m.pct_chg !== null && m.pct_chg > 0 ? '#DC2626' : m.pct_chg !== null && m.pct_chg < 0 ? '#059669' : '#475569',
      ],
      ['总市值', formatYuanYi(m.total_mv), '#0F172A'],
      ['PE (TTM)', formatMultiple(m.pe_ttm), '#0F172A'],
      ['市净率 PB', formatMultiple(m.pb), '#0F172A'],
    ];
    const colW = INNER_W / kpis.length;
    kpis.forEach(([label, val, color], idx) => {
      const cx = PAD + 16 + idx * colW;
      ctx.fillStyle = '#94A3B8';
      ctx.font = `500 11px ${fontFamily}`;
      ctx.fillText(label, cx, y + 26);
      ctx.fillStyle = color;
      ctx.font = `700 17px ${fontFamily}`;
      ctx.fillText(val, cx, y + 54);
    });
    y += 94;
  }

  // Products
  if (topProducts.length > 0) {
    ctx.fillStyle = '#0F172A';
    ctx.font = `700 14px ${fontFamily}`;
    ctx.fillText('核心供应产品与行业地位', PAD, y);
    y += 14;
    for (const p of topProducts) {
      ctx.fillStyle = '#FFFFFF';
      ctx.strokeStyle = '#E2E8F0';
      ctx.beginPath();
      ctx.roundRect(PAD, y, INNER_W, 38, 8);
      ctx.fill();
      ctx.stroke();

      ctx.fillStyle = '#0F172A';
      ctx.font = `600 13px ${fontFamily}`;
      ctx.fillText(p.product_name.slice(0, 32), PAD + 14, y + 24);

      ctx.fillStyle = '#2563EB';
      ctx.font = `500 12px ${fontFamily}`;
      ctx.textAlign = 'right';
      ctx.fillText((p.market_share || p.target_customer || '核心供应').slice(0, 34), W - PAD - 14, y + 24);
      ctx.textAlign = 'left';
      y += 46;
    }
    y += 12;
  }

  // Tech Barrier
  if (barrierLines.length > 0) {
    ctx.fillStyle = '#0F172A';
    ctx.font = `700 14px ${fontFamily}`;
    ctx.fillText('技术壁垒与护城河', PAD, y);
    y += 14;
    const boxH = barrierLines.length * 22 + 22;
    ctx.fillStyle = '#F8FAFC';
    ctx.strokeStyle = '#E2E8F0';
    ctx.beginPath();
    ctx.roundRect(PAD, y, INNER_W, boxH, 10);
    ctx.fill();
    ctx.stroke();

    ctx.fillStyle = '#334155';
    ctx.font = `400 13.5px ${fontFamily}`;
    barrierLines.forEach((line, idx) => {
      ctx.fillText(line, PAD + 14, y + 24 + idx * 22);
    });
    y += boxH + 18;
  }

  // Evidences
  if (topEvidences.length > 0) {
    ctx.fillStyle = '#0F172A';
    ctx.font = `700 14px ${fontFamily}`;
    ctx.fillText('研究证据来源', PAD, y);
    y += 22;
    ctx.fillStyle = '#475569';
    ctx.font = `400 12.5px ${fontFamily}`;
    for (const ev of topEvidences) {
      const prefix = ev.published_date ? `[${ev.published_date}] ` : '• ';
      ctx.fillText(`${prefix}${ev.title}`.slice(0, 62), PAD + 4, y);
      y += 24;
    }
  }

  // Footer
  ctx.fillStyle = '#94A3B8';
  ctx.font = `400 11px ${fontFamily}`;
  ctx.fillText('SectorVein 产业链投研可视化工作台 · 仅供研究参考', PAD, totalH - 26);

  const dataUrl = canvas.toDataURL('image/png');
  const a = document.createElement('a');
  a.href = dataUrl;
  a.download = `${detail.name}_${detail.stock_code ?? 'entity'}_研报卡.png`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  return true;
}
