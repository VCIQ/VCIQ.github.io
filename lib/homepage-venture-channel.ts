import type { VentureDirectory } from "./venture-directory";
import type { LiveIntelligenceEvent } from "./use-articles";
import type { HomepageInnovationCapitalIndex } from "./homepage-innovation-capital-channel";
import { homepageInnovationCapitalAnnotation } from "./homepage-innovation-capital-channel";
import { groupInnovationEvents } from "./innovation-event-groups";
import { homepageMaterialUrl } from "./homepage-event-identity";

export type VentureSignal = { names: string[]; kind: string; basis: string; aliases?: string[] };

// A cluster may contain different rounds. Deduplicate material URLs and IDs
// first, then use the existing strict release key to preserve related sources.
export function groupVentureEvents(ranked: readonly LiveIntelligenceEvent[]) {
  const urls = new Set<string>();
  const ids = new Set<string>();
  return groupInnovationEvents(ranked.filter(item => {
    const url = homepageMaterialUrl(item.source.url);
    if (!url || urls.has(url) || ids.has(item.id)) return false;
    urls.add(url);
    ids.add(item.id);
    return true;
  }));
}
const SECONDARY = /融资(?:净买入|余额|融券|净偿还)|融券余额|两融余额|主力资金净流入|ETF份额|基金净值/iu;
const DEAL = /领投|跟投|参投|注资|增资入股|战略入股|参与投资|股权投资|天使[+＋]?轮|种子轮|[A-H][+＋]?轮|完成.{0,22}融资|获.{0,28}(?:融资|投资)|\b(?:funding round|series [a-h]|seed round|led by|participation from|invest(?:s|ed) in|co-led)\b/iu;
export const FUND = /基金(?:[一二三四五六七八九十IVX0-9期]{0,5})(?:已|正式|宣布)?(?:完成|实现)(?:首关|终关|首轮募集|最终关闭|募资|募集)|\b(?:first|final) clos(?:e|ing)\b.{0,65}\bfund\b|(?:创投|股权|产业|投资|引导|母|风险|专项)基金.{0,24}(?:出资|募集|募资|备案|设立|成立|首关|终关)|(?:设立|成立|发起|募集|出资|募资).{0,26}(?:基金|创投机构)|基金(?:募资|募集|备案|首关|终关)|\b(?:launch(?:es|ed)?|clos(?:es|ed)|rais(?:es|ed))\b.{0,50}\bfund\b/iu;
const VIEW = /合伙人|投资人|掌门人|投资家|投资逻辑|投资策略|投资方向|投资观点|投资主题|\b(?:partner|investor|venture capitalist|investment thesis)\b/iu;
const OUTCOME = /被投(?:项目|企业|公司)|投资组合|所投(?:企业|项目)|\b(?:portfolio company|backed by)\b/iu;
const ACTION = /领投|跟投|参投|注资|出资|入股|参与投资|战略投资|投资基金|\b(?:led by|participation from|invest(?:s|ed) in)\b/iu;
const folded = (text: string) => text.normalize("NFKC").toLowerCase();
const escaped = (name: string) => name.replace(/[.*+?^$(){}|[\]\\]/gu, "\\$&");

// Only read the already admitted public feed. A sector, company tag or shared
// event cluster is insufficient to associate a publisher's story with a firm.
export function buildVentureSignals(
  items: readonly LiveIntelligenceEvent[],
  data: VentureDirectory,
  innovation: HomepageInnovationCapitalIndex,
) {
  const signals = new Map<string, VentureSignal>();
  const byId = new Map(data.attributed.map(row => [row.id, row]));
  const identities = new Map<string, string>();
  // A named corporate participant is not necessarily a fund. Its own product
  // or fundraising news needs an explicit investment signal as well.
  const corporate = new Set(["DeepSeek", "逐际动力", "米哈游", "兆易创新",
    ...data.directory.filter(row => row.type.includes("CVC")).map(row => row.name)]);
  for (const row of [...data.directory, ...data.research]) {
    const name = identities.get(folded(row.name)) ??
      row.aliases.map(alias => identities.get(folded(alias))).find(Boolean) ?? row.name;
    for (const alias of [row.name, ...row.aliases]) {
      const key = folded(alias.trim());
      if (key.length >= 2) identities.set(key, name);
    }
  }
  for (const row of data.holdings) {
    if (!row.trackedName) continue;
    const key = folded(row.name);
    if (!identities.has(key)) identities.set(key, row.trackedName);
  }
  const aliasesFor = (names: string[]) => [...identities]
    .filter(([, canonical]) => names.includes(canonical)).map(([alias]) => alias);
  const patterns = [...identities.keys()].sort((a,b) => b.length - a.length)
    .map(alias => (/^[a-z0-9]/u.test(alias) ? "(?<![a-z0-9])" : "") + escaped(alias)
      + (/[a-z0-9]$/u.test(alias) ? "(?![a-z0-9])" : ""));
  const pattern = new RegExp(patterns.join("|"), "gu");

  for (const item of items) {
    const url = homepageMaterialUrl(item.source.url);
    if (!url || SECONDARY.test(item.title) || item.type === "论文") continue;
    const annotation = homepageInnovationCapitalAnnotation(item, innovation);
    const linked = annotation && homepageMaterialUrl(annotation.sourceUrl) === url ? annotation : null;
    const projected = linked?.matchedObjects.filter(row => row.type === "institution").map(row => row.name) ?? [];
    if (projected.length && linked?.reasonCodes.includes("INVESTOR_SOURCE_RESEARCH")) {
      signals.set(item.id, { names: projected, aliases: aliasesFor(projected), kind: FUND.test(item.title) ? "基金动态" : item.type === "人物观点" ? "投资人观点" :
        item.type === "产业投资" ? "项目投资" : "项目进展", basis: "机构官网研究记录" });
      continue;
    }

    const title = folded(item.title);
    const text = (title + "。" + folded(item.summary))
      .replace(/(?:没有|并无|不存在|尚未|并未|否认|未参与|未曾)[^。；;！？!?]{0,28}(?:领投|跟投|投资|融资|募资|募集|终关|首关|注资)[^。；;！？!?]*/gu, "")
      .replace(/\b(?:did not|never|denies|denied)\s+(?:invest|participat|lead|fund)\w*\b/giu, "");
    const fund = FUND.test(text) && !/公募基金|慈善基金|公益基金|救助基金|证券投资基金|货币基金|指数基金|捐赠|charity|donation/iu.test(title);
    const view = VIEW.test(title) || (VIEW.test(text) && /警告|认为|表示|撰文|访谈|看好|预测|观点|\bsays?\b/iu.test(title));
    const portfolio = OUTCOME.test(text);
    if (!fund && !view && !portfolio && !DEAL.test(text)) continue;
    const names = new Set<string>();
    const attribution = byId.get(item.id);
    const attributed = attribution && homepageMaterialUrl(attribution.url) === url ? attribution.names : [];
    const consider = (alias: string, name: string, index: number) => {
      if (index < 0) return;
      const context = text.slice(Math.max(0, index - 70), index + alias.length + 70);
      if (corporate.has(name) && !ACTION.test(context)) return;
      if (/^(?:benchmark|eclipse|earlybird|accel|headline)$/u.test(alias)
        && !/(?:led by|from|backed by|partner at)\s+(?:benchmark|eclipse|earlybird|accel|headline)\b|\b(?:benchmark|eclipse|earlybird|accel|headline)\s+(?:capital|ventures|invests|leads|led|partner)\b/iu.test(context)) return;
      if (DEAL.test(context) || FUND.test(context) || OUTCOME.test(context) || (view && VIEW.test(context))) names.add(name);
    };
    for (const match of text.matchAll(pattern)) {
      if (match[0]) consider(match[0], identities.get(match[0])!, match.index!);
    }
    for (const name of [...projected, ...attributed]) {
      const key = folded(name);
      consider(key, identities.get(key) ?? name, text.indexOf(key));
    }
    // A named fund commitment in the headline can be useful even when
    // the manager is undisclosed. Do not invent a manager or transaction.
    if (!names.size && (!fund || !FUND.test(title) || /公益|慈善|救助|奖学金|捐赠|公益金|charity|donation/iu.test(title))) continue;
    const kind = fund ? "基金动态" : view ? "投资人观点" : portfolio && !DEAL.test(title) ? "投后动态" : "投资报道";
    const basis = names.size ? "报道提及相关机构，投资角色以原文为准" : "标题披露基金动向，管理人待核实";
    signals.set(item.id, { names: [...names], aliases: aliasesFor([...names]), kind, basis });
  }
  return signals;
}
