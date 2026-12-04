import { pinyin } from 'pinyin-pro';
import type { GraphNodeData, StatusTier } from '../types/graph';

const STATUS_WEIGHT: Record<StatusTier, number> = {
  CORE_LEADER: 0,
  KEY_PLAYER: 1,
  ELASTIC: 2,
};

const initialsCache = new Map<string, { primary: string; variants: string[] }>();

/**
 * Compute primary pinyin initials and polyphone initial variants for a Chinese name.
 * Example: "四川长虹" -> primary "scch", variants includes "scch" and "sczh".
 */
export function getPinyinInitials(text: string): { primary: string; variants: string[] } {
  const cached = initialsCache.get(text);
  if (cached) return cached;

  const primary = pinyin(text, {
    pattern: 'first',
    toneType: 'none',
    nonZh: 'consecutive',
  })
    .replace(/\s+/g, '')
    .toLowerCase();

  const chars = Array.from(text.trim());
  let combos: string[] = [''];
  for (const ch of chars) {
    let options: string[];
    if (/[\u4e00-\u9fff]/.test(ch)) {
      const raw = pinyin(ch, {
        pattern: 'first',
        toneType: 'none',
        multiple: true,
        type: 'array',
      });
      options = Array.from(new Set(raw.map((s) => s.toLowerCase()).filter(Boolean)));
      if (options.length === 0) options = [ch.toLowerCase()];
    } else if (/[a-zA-Z0-9]/.test(ch)) {
      options = [ch.toLowerCase()];
    } else {
      continue;
    }

    const next: string[] = [];
    for (const prefix of combos) {
      for (const opt of options) {
        if (next.length < 24) {
          next.push(prefix + opt);
        }
      }
    }
    combos = next;
  }

  const variants = Array.from(new Set([primary, ...combos].filter(Boolean)));
  const result = { primary, variants };
  initialsCache.set(text, result);
  return result;
}

export interface SearchMatchItem {
  node: GraphNodeData;
  pinyinInitials: string;
  matchedByPinyin: boolean;
  score: number;
}

/**
 * Search nodes by:
 * 1. Pinyin initial progressive prefix ("z" -> starts with z, "zj" -> starts with zj, ...)
 * 2. Stock code prefix / substring
 * 3. Chinese name prefix / substring
 * 4. Sub-segment & industry substring
 */
export function searchEntities(nodes: GraphNodeData[], rawQuery: string, limit = 8): SearchMatchItem[] {
  const q = rawQuery.trim().toLowerCase();
  if (!q) return [];

  const isAlphaQuery = /^[a-z]+$/.test(q);
  const matches: SearchMatchItem[] = [];

  for (const node of nodes) {
    const code = (node.stock_code ?? '').toLowerCase();
    const name = node.name.toLowerCase();
    const segment = node.sub_segment.toLowerCase();
    const industry = (node.industry ?? '').toLowerCase();

    const { primary, variants } = getPinyinInitials(node.name);
    const matchedVariant = isAlphaQuery ? variants.find((v) => v.startsWith(q)) : undefined;
    const matchedByPinyin = Boolean(matchedVariant);

    let score = -1;
    if (code && code === q) {
      score = 0;
    } else if (name.startsWith(q)) {
      score = 1;
    } else if (matchedByPinyin) {
      score = 2;
    } else if (code && code.startsWith(q)) {
      score = 3;
    } else if (name.includes(q) || code.includes(q)) {
      score = 4;
    } else if (segment.includes(q) || industry.includes(q)) {
      score = 5;
    }

    if (score >= 0) {
      matches.push({
        node,
        pinyinInitials: (matchedVariant ?? primary).toUpperCase(),
        matchedByPinyin,
        score,
      });
    }
  }

  matches.sort((a, b) => {
    if (a.score !== b.score) return a.score - b.score;
    const wa = STATUS_WEIGHT[a.node.status_tier] ?? 9;
    const wb = STATUS_WEIGHT[b.node.status_tier] ?? 9;
    if (wa !== wb) return wa - wb;
    return a.node.name.localeCompare(b.node.name, 'zh-CN');
  });

  return matches.slice(0, limit);
}
