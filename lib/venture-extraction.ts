import { homepageMaterialUrl } from "./homepage-event-identity";
import { acquisitionSourceUrls } from "./venture-acquisitions";
import { admitHomepageEvents } from "./homepage-publication-quality";
import type { LiveIntelligenceEvent } from "./use-articles";
import type { VentureDirectory } from "./venture-directory";

export type ExtractedInvestment = {
  project: string; round: string | null; amount?: string; sector?: string;
  date: string; url: string; publisher: string; headline: string;
  parties: [string, string][]; pending: boolean; key: string;
  evidenceId?: string; retained?: true;
};

// The flash report names 上海澜昆微电子科技有限公司 and its short name 澜昆微.
const projectIdentity = (name: string) => name === "澜昆微" ? "澜昆微电子" : name;
const fold = (s: string) => s.normalize("NFKC").toLowerCase().replace(/\s+/gu, "");
const roundPattern = "(?:天使|种子|战略|(?:Pre\\s*-?\\s*)?(?:IPO|[A-H]\\d?))\\+?轮";
const money = "(?:近|超|约|逾|数|上)?(?:\\d+(?:\\.\\d+)?|数)?(?:千万|百万|亿|万)(?:美元|美金|港元|韩元|欧元|人民币|元(?:人民币)?)";
const transaction = new RegExp("^(.{2,35}?)(?:已|宣布|宣布已|近日|成功|宣布成功)?(?:完成|获得|获)(?:了)?("+money+")?((?:"+roundPattern+"|新一轮))?("+money+")?(?:融资|投资)", "iu");
const paired = new RegExp("([\\w\\p{Script=Han}.-]{2,28})\\s*(?:已)?先后完成("+roundPattern+")(?:及|和)("+roundPattern+")融资,分别由([^,。;]{2,24}?)(?:和|与|及)([^,。;]{2,24}?)投资[。,.]", "iu");
const exclude = /(?:否认|未完成|并未|传闻|被曝|传言|据传|据悉拟|或将|计划|拟(?:完成|获|融资)|将(?:完成|获得)|筹备|寻求|有望|预计|洽谈|尚未|未参与|未投资|谣言|辟谣|传出|融资租赁|两融|融券|债券|债务|定增|再融资|募资|公募|基金募集|净买入|净偿还|质押|回购|晨报|早报|晚报|周报|汇总|盘点|[;；]|\b(?:denies|rumou?rs?|plans?|seeks?|targets?|reportedly|debt|credit facility|fund [IVX]+)\b)/iu;
const stageKey = (round: string) => fold(round).replace(/^series/u, "").replace(/轮$/u, "")
  .replace(/^seed$/u, "种子").replace(/^angel$/u, "天使").replace(/-/gu, "");
export const investmentKey = (project: string, round: string) => JSON.stringify([fold(projectIdentity(project)), stageKey(round)]);
const asDate = (raw: string) => {
  const timestamp = Date.parse(raw);
  if (!Number.isFinite(timestamp) || !/^\d{4}-\d\d-\d\d(?:T|$)/u.test(raw)) return "";
  const date = new Date(timestamp + 8 * 3_600_000).toISOString().slice(0, 10);
  return raw.length === 10 && raw !== date ? "" : date;
};

// Exact, unambiguous aliases only. A publisher or a company/sector tag never
// establishes an investment. Unknown names can be displayed without a profile.
function institutionResolver(data: VentureDirectory) {
  const names = new Map<string, string | null>();
  const register = (alias: string, name: string) => {
    const key = fold(alias);
    if (key.length > 1) names.set(key, names.has(key) && names.get(key) !== name ? null : name);
  };
  for (const row of [...data.directory, ...data.research]) {
    const name = "id" in row ? data.directory.find(d => d.researchId === row.id)?.name ?? row.name : row.name;
    for (const alias of [row.name, ...row.aliases]) register(alias, name);
  }
  return (raw: string) => {
    const s = raw.trim().replace(/^(?:本轮融资|本轮|融资)?(?:由|获|老股东|新股东)?/u, "").trim();
    if (s === "鼎晖百孚") return s; // Keep separate from the parent brand.
    return names.has(fold(s)) ? names.get(fold(s)) :
      /^(?:(?!没有|并未|多家|未披露|一家|多位|公司|原有|本次|包括|此前|其他|以及|参与|否认)[\p{Script=Han}A-Za-z0-9]){1,10}(?:创投|资本|基金|国投|聚力)$|^[A-Z][A-Za-z. ]{1,30} (?:Capital|Ventures|Partners|Fund)$/u.test(s) ? s : null;
  };
}

type Resolve = ReturnType<typeof institutionResolver>;
type Part = Pick<ExtractedInvestment, "project" | "round" | "amount" | "parties">;
function chineseRoles(text: string, resolve: Resolve) {
  const parties = new Map<string, string>();
  for (const clause of text.replace(/(领投|跟投|参投|投资)、/gu, "$1,").split(/[,。!;]/u)) {
    const parts = clause.trim().match(/^(?:本轮融资|本次融资|本轮|本次)?(?:由|投资方包括|投资方为)?(.{2,85}?)(?:等机构|等)?(联合领投|共同领投|独家投资|独家领投|领投|跟投|参投|追加投资|参与投资|投资)$/u);
    const list = parts?.[1] ?? clause.match(/^(?:本轮)?投资方(?:包括|为)(.{2,85})$/u)?.[1];
    if (!list || /未(?:曾|有|参|投|领|跟)|不再|否认|曾经|上轮|此前|上一轮|顾问|历史|分别/u.test(list)) continue;
    const names = list.split(/、|以及|和|与|及/u).map(resolve);
    const role = parts?.[2] ?? "参投";
    for (const name of names) if (name) parties.set(name, role === "共同领投" || (role === "领投" && names.length > 1) ?
      "联合领投" : role === "独家领投" ? "领投" : role);
  }
  return [...parties];
}

const cleanProject = (raw: string) => raw.trim().replace(/^(?:近日,?|官宣[!|]|独家[丨|]|快讯[|:]|再获资本认可!)+/u, "")
  .replace(/^.*(?:公司|企业|独角兽”|AI助手)(?=[A-Za-z\u4e00-\u9fff]{2,})/u, "")
  .replace(/^[「“]|[”」]$/gu, "").trim();
// Reject time/quantity prefixes and editorial phrases before a financing
// verb. "成立不足半年" and "今年以来" do not identify a company.
const narrative = /^(?:成立|创立|创办|创业|投产|上线|刚刚|近日|日前|今年|去年|本年|本季度|近一|半年|上半年|下半年|不到|不足|首个|首家|国内首|全球首|又一|一周|一月|短短|累计|连续|仅用|斩获|再获|再度|再次|半年内|年内|过去|历时|时隔|融资|投资|最新消息|[零一二三四五六七八九十百两\d]+(?:天|个月|月内|年内|周内|年融资))/u;
export const projectValid = (name: string) => !narrative.test(name) && /^[\p{L}\d][\p{L}\d .&-]{1,36}$/u.test(name)
  && !/^(?:(?:\d+|[一二三四五六七八九十数多]+)(?:笔|家|起|个|宗|轮)|企业|公司|该公司|项目|机器人|独角兽|初创公司|本轮|全球|其中|一家|我国|他们|我们|国内|某|有望|传|拟|传闻)|(?:拟|将|正|欲|或|尚未|不再|即将)$|(?:完成|领投|累计|连续|宣布|融资|投资方|及其|已于|正在|将于|或将|基金|资本|创投|获批|集团旗下|瞄准|聚焦|下一代产品|估值|加速布局)|\b(?:fund|ventures|capital|raises?)\b/iu.test(name);

function parseChinese(title: string, summary: string, resolve: Resolve): Part[] {
  const full = [title, ...summary.split(/[。!]/u).slice(0, 3)].map(t => t.trim().replace(/\s*([+-])\s*/gu, "$1").replace(/\s+轮/gu, "轮"));
  // Only split a multi-round release when it explicitly maps each investor to
  // a round. A combined amount cannot be attributed to either round.
  const split = (summary + "。").replace(/\s*([+])\s*/gu, "$1").match(paired);
  if (split && /轮/u.test(title) && projectValid(split[1])) {
    const a = resolve(split[4]), b = resolve(split[5]);
    if (a && b && split[2] !== split[3]) return [
      { project: split[1], round: split[2], parties: [[a, "投资"]] },
      { project: split[1], round: split[3], parties: [[b, "投资"]] },
    ];
  }
  const separate = summary.match(/([\p{Script=Han}A-Za-z\d]{2,18})完成(天使轮|种子轮|[A-H]轮)及(天使\+轮|[A-H]\+轮)融资[^。]*。([^。]+)/u);
  if (separate && title.includes(separate[1]) && projectValid(separate[1])) {
    return [separate[2], separate[3]].flatMap(round => {
      const clause = separate[4].split(";").find(part => part.trim().startsWith(round + "由"));
      const parties = clause ? chineseRoles(clause.trim().slice(round.length), resolve) : [];
      return parties.length ? [{ project: separate[1], round, parties }] : [];
    });
  }

  const headline = full[0].replace(/^(?:官宣\||独家[丨|]|快讯[|:]|再获资本认可!)+/u, "")
    .replace(/\s*(?=完成|融资|投资)/gu, "").replace(/(完成|获得|获)\s+/gu, "$1").replace(/轮\s+/gu, "轮");
  if (/多轮|两轮|三轮|数轮|连续|先后|累计|分别|合计|轮及|轮和|轮与|轮、/u.test(headline)) return [];
  const seed = headline.match(/^([\p{L}]{2,14})(种子轮|天使\+?轮|[A-H]\+?轮)投资「([^」]+)」$/u);
  if (seed && projectValid(seed[3])) {
    const name = resolve(seed[1]);
    if (name) return [{ project: seed[3], round: seed[2], parties: [[name, "投资"]] }];
  }
  // Strip only publication formats. A historic backer is not automatically
  // an investor in a later round.
  const compact = headline
    .replace(/^(?:高瓴种子|GLV号外|SEF Portfolio)\s*\|\s*/iu, "")
    .replace(/^.{1,16}(?:天使|早期投资)项目(?=「)/u, "")
    .replace(/「([^」]+)」/gu, "$1")
    .replace(/(?:最新|新)一轮(?=.{1,12}(?:Pre-)?[A-H]\+?轮)/iu, "")
    .replace(/(亿元|万元)的(?=Pre-|[A-H])/iu, "$1")
    .replace(/天使加轮/gu, "天使+轮")
    .replace(/轮融资交割/u, "轮融资")
    .replace(/([A-H+])\s+轮/gu, "$1轮")
    .replace(/([A-H])\s+\+/gu, "$1+")
    .replace(/(?<=[\p{Script=Han}0-9])\s+(?=[\p{Script=Han}A-Za-z0-9])/gu, "");
  const leads = compact.match(new RegExp("^(.{2,26}?)(联合领投|领投|独家投资)(.{2,18}?)("+money+")?("+roundPattern+")融资(?:$|,|:)", "iu"));
  const received = compact.match(new RegExp("^(.{2,20}?)获(?:得)?(.{2,20}?)(联合领投|领投|独家投资)的?("+money+")?("+roundPattern+")融资(?:$|,)", "iu"));
  if (leads || received) {
    const name = resolve(leads?.[1] ?? received![2]);
    const project = leads?.[3] ?? received![1];
    if (!name || !projectValid(project)) return [];
    return [{ project, round: leads?.[5] ?? received![5], amount: leads ? leads[4] : received![4],
      parties: [[name, leads?.[2] ?? received![3]]] }];
  }
  const tx = compact.match(transaction);
  const direct = headline.match(new RegExp("^(.{2,27}?)获(.{2,18}?)("+money+")投资", "u"));
  const amountOnly = headline.match(new RegExp("^(.{2,35}?)融资("+money+")", "u"));
  if (!tx && !amountOnly && !direct) return [];
  const project = cleanProject((tx ?? direct ?? amountOnly)![1]);
  if (!projectValid(project) || (tx && !tx[2] && !tx[3] && !tx[4])) return [];
  const round = tx?.[3] && tx[3] !== "新一轮" ? tx[3] : null;
  // "融资超亿美元" can be the running total for multiple rounds. Never
  // assign it to a single undated stage, even if the title names the firm.
  if (!round && /(?:累计|合计|总计)(?:已|完成)?融资|融资(?:总额|合计|累计)|(?:连续|先后)?完成[二两三四五六七八九十多\d]轮/u.test(summary.slice(0, 240))) return [];
  const amount = tx?.[2] ?? tx?.[4] ?? direct?.[3] ?? amountOnly?.[2];
  const suffix = (tx ? compact : headline).slice((tx ?? direct ?? amountOnly)![0].length);
  if (!/^(?:$|[,!。|:]|由)/u.test(suffix)) return [];
  let parties = chineseRoles(suffix, resolve);
  const investor = direct && resolve(direct[2]);
  if (investor) parties = [[investor, "投资"]];
  if (!parties.length && !exclude.test(summary.slice(0, 240)) && !/多轮|先后|上一轮|此前|累计|分别|轮及|轮和|轮与|轮、/u.test(summary.slice(0, 240))) {
    const sentence = full.slice(1).find(s => s.includes(project) && /完成|获得|已从/u.test(s));
    if (sentence) {
      const exact = sentence.slice(sentence.indexOf(project)).replace(/\s+/gu, "").match(transaction);
      if (exact && exact[1] === project && (exact[3] ?? "") === (tx?.[3] ?? "")) {
        parties = chineseRoles(sentence.replace(/\s+/gu, "").split(exact[0]).at(-1) ?? "", resolve);
      }
      const named = sentence.match(/已从包括(.{2,35})在内的[^,。]{0,12}投资者处获得/u);
      const from = named && resolve(named[1]);
      if (from) parties = [[from, "参投"]];
    }
    const stated = sentence && full[1] === sentence ? full[2] : full[1];
    if (!parties.length && stated && /^本轮(?:融资)?(?:由|投资方)/u.test(stated)) {
      parties = chineseRoles(stated, resolve);
    }
  }
  return [{ project, round, amount, parties }];
}

function parseEnglish(title: string, summary: string, resolve: Resolve): Part[] {
  const match = title.match(/^([A-Za-z\d][A-Za-z\d.& -]{1,32}?)\s+(?:raises|secures|closes|completes)\s+(\$\d+(?:\.\d+)?\s?(?:million|billion|[MK]|B))\b(?:\s+(?:in (?:a )?)?(Series [A-H]\d?\+?|pre-seed|seed)\b)?/iu);
  const release = title.match(/^([A-Za-z\d][A-Za-z\d.& -]{1,32}?)\s*\|\s*(?:Announcing our )?(Series [A-H]|seed round)\b/iu);
  if ((!match && !release) || (release && !summary.trim())) return [];
  const project = (match ?? release)![1].trim();
  if (!projectValid(project) || /(?:fund\b|offering|loan|bond|grant|donation|acquisition|credit|in total)/iu.test(title)) return [];
  const round = match?.[3] ?? release?.[2].replace(/ round$/iu, "") ?? null;
  const text = summary.split(/\.\s/u)[0];
  if (release && !(round && fold(text).includes(fold(round)) && /announc|raised/iu.test(text))) return [];
  const amount = match?.[2] ?? text.match(/\$\d+(?:\.\d+)?\s?(?:million|billion|[MK]|B)\b/iu)?.[0];
  const parties = new Map<string, string>();
  for (const sentence of [title, text]) {
    if (sentence !== title && !release && !fold(sentence).includes(fold(project))) continue;
    if (!round || !fold(sentence).includes(fold(round)) || exclude.test(sentence) ||
        /previous|prior|did not|formerly|other rounds|not led/iu.test(sentence)) continue;
    const led = sentence.match(/\b(co-)?led by (.+?)(?=,| with | and participation |$)/iu);
    const participants = sentence.match(/\bparticipation from (.+)$/iu);
    for (const name of led?.[2].split(/ and /iu) ?? []) {
      const firm = resolve(name.replace(/\.$/u, ""));
      if (firm) parties.set(firm, led?.[1] || led?.[2].includes(" and ") ? "联合领投" : "领投");
    }
    for (const name of participants?.[1].split(/, | and /iu) ?? []) {
      const firm = resolve(name.replace(/\.$/u, ""));
      if (firm && !parties.has(firm)) parties.set(firm, "参投");
    }
  }
  return [{ project, round, amount, parties: [...parties] }];
}

export function extractVentureInvestments(items: LiveIntelligenceEvent[], data: VentureDirectory) {
  const resolve = institutionResolver(data);
  const usedUrls = new Set(acquisitionSourceUrls(data.acquisitions));
  const usedRounds = new Set<string>();
  const reviewedDates = new Set<string>();
  for (const d of data.disclosures) {
    usedUrls.add(homepageMaterialUrl(d.url));
    if (d.kind !== "investment") continue;
    if (d.confirmation) usedUrls.add(homepageMaterialUrl(d.confirmation));
    reviewedDates.add(JSON.stringify([fold(d.title), d.date]));
    if (d.round) for (const name of d.title.split(/[（()）]/u).filter(Boolean)) usedRounds.add(investmentKey(name, d.round));
  }
  const rows = new Map<string, ExtractedInvestment>();
  for (const item of admitHomepageEvents(items)) {
    const url = homepageMaterialUrl(item.source.url);
    const date = asDate(item.publishedAt);
    if (!date || !url || usedUrls.has(url) || !item.source.name || item.type === "论文" || item.qualityStatus === "低可信" ||
        ["qualityStatus", "reviewStatus", "verificationStatus", "publicationTier"].some(k => Reflect.get(item, k) === "rejected")) continue;
    const title = item.title.normalize("NFKC");
    const summary = item.summary.normalize("NFKC");
    if (exclude.test(title) || /(?:否认|并未|尚未|未完成|辟谣|谣言|did not |denies )/iu.test(summary.slice(0, 180))) continue;
    const parts = /融资|投资|轮/u.test(title) ? parseChinese(title, summary, resolve) : parseEnglish(title, summary, resolve);
    if (!parts.length) continue;
    usedUrls.add(url);
    for (const part of parts) {
      // Without a named round, only collapse precise repeats on the same day.
      const key = part.round ? investmentKey(part.project, part.round) : JSON.stringify([fold(part.project), date, part.amount ?? ""]);
      if (usedRounds.has(key) || (!part.round && reviewedDates.has(JSON.stringify([fold(part.project), date])))) continue;
      const pending = item.source.level === "待交叉验证";
      const previous = rows.get(key);
      if (previous && (previous.pending !== pending ? pending : previous.parties.length >= part.parties.length)) continue;
      rows.set(key, {
        ...part, key, pending, date, evidenceId: item.id, url: item.source.url, publisher: item.source.name, headline: item.title,
        sector: /运动康复/u.test(summary) ? "运动康复" : /基础大模型/u.test(title) ? "基础大模型" :
          /^(?:AI \/ AGI|风险投资|科创资本|科技产业|拟上市|其他|综合)/u.test(item.sector) ? undefined : item.sector,
      });
    }
  }
  return [...rows.values()].sort((a, b) => b.date.localeCompare(a.date));
}
