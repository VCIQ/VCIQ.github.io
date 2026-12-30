import type { VentureCard } from "./venture-activity";
import type { VentureDisclosure } from "./venture-disclosures";
import { projectKey } from "./venture-fit";
import { roundKey } from "./venture-preferences";

type Deal = Extract<VentureDisclosure, { kind: "investment" }>;
const fold = (text: string) => text.normalize("NFKC").trim().toLowerCase();

// Use the reviewed sector for classification. References to other businesses,
// other rounds or secondary features in a disclosure are not evidence of focus.
const segments: [string, string, RegExp][] = [
  ["dialogue", "对话广告", /对话(?:式|内|中的)?(?:ai\s*)?广告|对话变现|聊天(?:机器人)?广告|\bconversational ads?\b/u],
  ["geo", "AI 搜索与 GEO", /\bgeo\b|生成式(?:引擎|搜索)优化|ai\s*搜索(?:可见度|优化|曝光|品牌|营销)|品牌可见度/u],
  ["measurement", "广告效果测量", /(?:广告|营销|投放|效果)(?:效果)?(?:归因|度量|测量|衡量|评估)|营销组合模型|\bmarketing mix model/u],
  ["offline", "线下广告", /(?:线下|户外|楼宇|电梯|地铁)广告|\bdooh\b/u],
  ["ctv", "联网电视广告", /联网电视广告|智能电视广告|\bctv\b/u],
  ["b2b", "B2B 广告", /\bb2b\s*广告|企业级广告投放/u],
  ["exchange", "程序化广告交易", /程序化(?:广告|媒体)?交易|广告交易平台/u],
  ["creative", "广告创意与素材", /广告(?:创意|素材|制作|生成)|(?:生成|制作|试玩|可玩)广告|营销素材|创意生成/u],
  ["buying", "程序化媒体采购", /程序化(?:广告)?(?:投放|采购|媒体采购)|媒体采买|\bmedia buying\b/u],
  ["optimize", "自动投放优化", /自动(?:化)?(?:广告)?投放|智能(?:广告)?投放|投放优化|自动(?:出价|调价)|广告预算优化/u],
  ["influencer", "达人营销", /达人营销|红人营销|网红营销|influencer marketing/u],
  ["commerce", "电商营销", /电商营销|电商带货/u],
  ["video", "视频营销", /视频营销/u],
  ["global", "出海营销", /出海营销|海外营销/u],
  ["personal", "个性化营销", /个性化营销/u],
  ["brand", "品牌营销", /品牌营销/u],
];

export function marketingFocus(text: string) {
  const value = fold(text);
  return segments.find(([, , pattern]) => pattern.test(value));
}

export const isMarketing = (d: VentureDisclosure | undefined): d is Deal =>
  d?.kind === "investment" && !d.automatic && /广告|营销/u.test(d.sector ?? "");

// A topic alias is opt-in. Keep ordinary multiword names as a single literal.
// Qualifiers must all belong to this round, including an exact round token.
export function marketingSearch(query: string) {
  const alias = /^(?:ai\s*(?:4|for)?\s*广告|ai\s*(?:4|for)\s*ads?\b|广告与营销)/u.exec(fold(query));
  if (!alias) return;
  const words = alias.input.slice(alias[0].length).replace(/\s+轮/gu, "轮").split(/[\s,、;]+/u).filter(Boolean);
  return (d: VentureDisclosure, names: string[]) => {
    if (!isMarketing(d)) return false;
    const text = fold([d.title, d.sector, d.note, d.publisher, d.round, d.roundAmount, d.role,
      marketingFocus(d.sector!)?.[1], ...names, ...(d.coInvestors ?? []).flat()].join(" "));
    return words.every(w => /^(?:pre[-‐‑–—]?)?(?:seed|种子|天使|[a-h]\d*)\+*(?:轮)?$/u.test(w)
      ? roundKey(w) === roundKey(d.round) : text.includes(w));
  };
}

const roundId = (round: string | null) => roundKey(round).replace(/\+/gu, "plus") || "unknown";
export const marketingFacet = (focus: string, round: string) =>
  focus || round ? ["marketing", focus || "all", round || "all"].join(":") : "marketing";

export function marketingView(annual: VentureCard[], facet: string) {
  const tagged = annual.flatMap(card => {
    const deal = card.disclosure;
    if (!isMarketing(deal)) return [];
    const [focus, label] = marketingFocus(deal.sector!) ?? ["other", "其他营销"];
    const round = roundId(deal.round);
    return [{ card, focus, label, round, roundLabel: deal.round || "未注明轮次", project: projectKey(deal) }];
  });
  const [, a, b] = facet.split(":");
  const focus = a && a !== "all" ? a : "";
  const round = b && b !== "all" ? b : "";
  const rows = tagged.filter(x => (!focus || focus === x.focus) && (!round || round === x.round));
  function options(key: "focus" | "round") {
    const counts = new Map<string, { id: string; name: string; count: number }>();
    for (const x of tagged) {
      const id = x[key];
      const name = key === "focus" ? x.label : x.roundLabel;
      const entry = counts.get(id) ?? { id, name, count: 0 };
      if (key === "focus" ? !round || x.round === round : !focus || x.focus === focus) entry.count++;
      counts.set(id, entry);
    }
    return [...counts.values()].sort((x, y) => y.count - x.count || x.name.localeCompare(y.name, "zh-CN"));
  }
  const focuses = options("focus"), rounds = options("round");
  return { total: tagged.length, focus, round, focuses, rounds, cards: rows.map(x => x.card),
    companies: new Set(rows.map(x => x.project)).size, investors: new Set(rows.flatMap(x => x.card.names)).size };
}
