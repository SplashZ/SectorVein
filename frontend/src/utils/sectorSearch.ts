import { pinyin } from 'pinyin-pro';
import type { CatalogSector } from '../types/graph';

export interface CatalogMatch {
  sector: CatalogSector;
  score: number;
  matchedByPinyin: boolean;
}

const initialsCache = new Map<string, string>();

function getInitials(text: string): string {
  const cached = initialsCache.get(text);
  if (cached !== undefined) return cached;
  const val = pinyin(text, { pattern: 'first', toneType: 'none', type: 'array' })
    .join('')
    .toLowerCase();
  initialsCache.set(text, val);
  return val;
}

export function normalizeSectorText(raw: string): string {
  return raw
    .trim()
    .toLowerCase()
    .replace(/[\s\-_/·•,，。、!！?？:：;；'\"“”‘’()（）[\]【】{}]+/g, '')
    .replace(/(概念股|产业链|产业|概念|板块|主题|行业|龙头)+$/g, '');
}

const CLIENT_CHITCHAT_RE =
  /(你好|您好|谢谢|再见|哈哈|呵呵|今天|明天|天气|吃什么|午饭|晚饭|帮我|请问|怎么买|买什么|推荐|多少钱|为什么|随便|测试|乱输|无关|周杰伦|奶茶|[吗呢吧呀啊嘛？?]$)/;
const ONLY_DIGITS_SYMBOLS_RE = /^[0-9+\-&·.\s]+$/;
const REPEATED_CHAR_RE = /^(.)\1{2,}$/;
const KEYBOARD_MASH = new Set([
  'asdf',
  'asdfg',
  'asdfgh',
  'qwer',
  'qwert',
  'qwerty',
  'zxcv',
  'zxcvb',
  'test',
  'demo',
  'hello',
  'abc',
  'abcd',
  'xxx',
  'null',
  'none',
]);

/** Instant client-side L1 pre-check mirroring backend rules so obvious noise never hits the API. */
export function clientQuickValidateQuery(raw: string): string | null {
  const text = raw.trim();
  if (!text) return '请输入板块或概念关键词（如：网络安全、固态电池）';
  const compact = text.replace(/[\s\-_/·•,，。、!！?？:：;；'\"“”‘’()（）[\]【】{}]+/g, '');
  if (compact.length < 2) return '输入过短，请至少输入 2 个有效字符';
  if (compact.length > 16) return '输入过长（最多 16 字），请精简为核心板块或概念词';
  if (ONLY_DIGITS_SYMBOLS_RE.test(compact)) return '纯数字或符号不是有效产业链板块，请输入具体行业或概念名';
  const lower = compact.toLowerCase();
  if (REPEATED_CHAR_RE.test(lower) || new Set(lower).size === 1) {
    return '检测到无意义重复字符，请输入真实的行业或概念名称';
  }
  if (KEYBOARD_MASH.has(lower)) {
    return '检测到测试或无意义输入，请从推荐列表点选或输入真实概念词';
  }
  if (CLIENT_CHITCHAT_RE.test(text)) {
    return '请输入规范的行业或概念短语（如「网络安全」），无需输入闲聊或问句';
  }
  if (/^[a-z]{5,}$/.test(lower) && !/[aeiou]/.test(lower)) {
    return '输入似乎为无意义字母组合，请输入真实板块或概念名称';
  }
  return null;
}

export function searchCatalogSectors(
  items: CatalogSector[],
  rawQuery: string,
  limit = 10,
): CatalogMatch[] {
  const q = rawQuery.trim().toLowerCase();
  if (!q) return [];
  const normQ = normalizeSectorText(rawQuery);
  const isLatin = /^[a-z]+$/.test(q);

  const scored: CatalogMatch[] = [];
  for (const sector of items) {
    const nameLower = sector.name.toLowerCase();
    const normName = normalizeSectorText(sector.name);
    let score = 0;
    let matchedByPinyin = false;

    if (nameLower === q || (normQ.length >= 2 && normName === normQ)) {
      score = 120;
    } else if (nameLower.startsWith(q) || (normQ.length >= 2 && normName.startsWith(normQ))) {
      score = 95;
    } else if (nameLower.includes(q) || (normQ.length >= 2 && normName.includes(normQ))) {
      score = 75;
    } else if (isLatin) {
      const initials = getInitials(sector.name);
      if (initials.startsWith(q)) {
        score = 88;
        matchedByPinyin = true;
      } else if (initials.includes(q)) {
        score = 62;
        matchedByPinyin = true;
      }
    }

    if (score > 0) {
      if (sector.existing_theme_slug) score += 12;
      if (sector.is_hot) score += 8;
      if (sector.has_direct_code) score += 4;
      scored.push({ sector, score, matchedByPinyin });
    }
  }

  scored.sort((a, b) => b.score - a.score || (a.sector.hot_rank ?? 999) - (b.sector.hot_rank ?? 999));
  return scored.slice(0, limit);
}

export function getNeutralCategoryLabel(sector: CatalogSector): { label: string; className: string } {
  if (sector.existing_theme_slug) {
    return { label: '已生成', className: 'border-emerald-200 bg-emerald-50 text-emerald-700' };
  }
  if (sector.is_hot || sector.category === 'HOT' || sector.category === 'FORWARD') {
    return { label: '热门', className: 'border-amber-200 bg-amber-50 text-amber-700' };
  }
  if (sector.category === 'INDUSTRY') {
    return { label: '行业', className: 'border-blue-200 bg-blue-50 text-blue-700' };
  }
  return { label: '概念', className: 'border-slate-200 bg-slate-100 text-slate-600' };
}
