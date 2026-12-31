"use client";

import Link from "next/link";
import { useState } from "react";
import type { VentureDirectory } from "@/lib/venture-directory";
import type { LiveIntelligenceEvent } from "@/lib/use-articles";
import type { VentureSignal } from "@/lib/homepage-venture-channel";
import { followVentureLink } from "@/lib/venture-navigation";
import { ventureActivity, type VentureCard } from "@/lib/venture-activity";
import { isMarketing, marketingFacet, marketingView } from "@/lib/venture-marketing";
import { findContacts, handled, investorContacts, projectRoles } from "@/lib/venture-contacts";
import { ventureWeekly } from "@/lib/venture-weekly";
import { ProjectMatcher } from "./venture-project";
import { AdWatch } from "./venture-adwatch";
import { SecurityWatch } from "./venture-security";
import { PoolContext, usePool } from "./venture-alerts";
import { CandidatePool } from "./venture-pool";
import { RadarNotice } from "./venture-radar";
import { peerDirectory } from "@/lib/venture-peers";
import { peerEvents } from "@/lib/venture-peer-events";
import { PeerPanel } from "./venture-peers";
import { OfficialRoute } from "./venture-outreach";
import { acceptsPitch, checkedAt, outreachFor } from "@/lib/venture-outreach";
import { ContactCard, selectedPeriod, WeeklyPanel } from "./venture-research";
import { ventureFit } from "@/lib/venture-fit";
import { FitCard, FitFilters, fitSelection, Follow, usePersonal, WatchCard, WatchContext, WatchNotice } from "./venture-personal";
import { pipelineUpdates } from "@/lib/venture-followup";
import { PipelineButton, PipelineContext, PipelineNotice, PipelinePanel, usePipeline } from "./venture-pipeline";
import { ventureWindow, ventureNetwork } from "@/lib/venture-network";
import { venturePreferences } from "@/lib/venture-preferences";
import { ventureLinkage } from "@/lib/venture-linkage";
import { deadlineBand, ventureCalendar } from "@/lib/venture-calendar";
import { CalendarHeading, DeadlineNotice, LinkageCard } from "./venture-insights";
import { listVentureOpportunities, type ListedVentureOpportunity } from "@/lib/venture-opportunities";
import styles from "./venture-channel.module.css";

export { buildVentureSignals, groupVentureEvents } from "@/lib/homepage-venture-channel";

const fold = (text: string) => text.normalize("NFKC").toLowerCase();
const safeUrl = (url: string) => /^https?:\/\//iu.test(url) ? url : undefined;

const readerLink = (view: string, name: string) =>
  "/?channel=venture&view=" + view + "&q=" + encodeURIComponent(name);

function MarketingFilters({ data, onFacet }: {
  data: ReturnType<typeof marketingView>; onFacet: (value: string) => void;
}) {
  const { focuses, rounds, focus, round } = data;
  return <div className={styles.filters} role="group" aria-label="筛选广告与营销融资">
    <label>细分方向
      <select value={focus} onChange={e => onFacet(marketingFacet(e.target.value, round))}>
        <option value="">全部方向</option>
        {focus && !focuses.some(x => x.id === focus) && <option value={focus}>所选方向（0）</option>}
        {focuses.map(x => <option key={x.id} value={x.id} disabled={!x.count}>{x.name}（{x.count}）</option>)}
      </select>
    </label>
    <label>融资轮次
      <select value={round} onChange={e => onFacet(marketingFacet(focus, e.target.value))}>
        <option value="">全部轮次</option>
        {round && !rounds.some(x => x.id === round) && <option value={round}>所选轮次（0）</option>}
        {rounds.map(x => <option key={x.id} value={x.id} disabled={!x.count}>{x.name}（{x.count}）</option>)}
      </select>
    </label>
    {(focus || round) && <button type="button" onClick={() => onFacet("marketing")}>清除筛选</button>}
    <span role="status">{data.cards.length} 笔融资 · {data.companies} 家项目公司 · {data.investors} 家投资方</span>
  </div>;
}

function AcquisitionCard({ deal }: { deal: VentureDirectory["acquisitions"][number] }) {
  return <article>
    <small><strong>{deal.kind}</strong> · {deal.date} 披露{deal.closed && " · " + deal.closed + " 交割"}</small>
    <h3><a href={safeUrl(deal.url)} target="_blank" rel="noopener noreferrer">
      {deal.buyer}{deal.kind === "收购" ? " 收购 " : " 增资控股 "}{deal.target} ↗</a></h3>
    <dl className={styles.facts}>
      <dt>交易金额</dt><dd>{deal.amount ?? "未披露"}</dd>
      <dt>取得股权</dt><dd>{deal.stake ?? "未披露"}</dd>
      <dt>项目方向</dt><dd>{deal.sector}</dd>
    </dl>
    <p>{deal.note}</p>
    <small><a href={safeUrl(deal.url)} target="_blank" rel="noopener noreferrer">{deal.publisher}原文 ↗</a>
      {deal.confirmation && <a href={safeUrl(deal.confirmation)} target="_blank" rel="noopener noreferrer"> · {deal.confirmationLabel ?? "补充来源"} ↗</a>}
    </small>
  </article>;
}

type Profile = ReturnType<typeof ventureActivity>["profiles"][number];
type Investment = Extract<VentureCard["disclosure"], { kind: "investment" }>;

function DealInvestors({ names, deal, firms }: {
  names: string[]; deal: Investment; firms: ReadonlyMap<string, Profile>;
}) {
  // Keep the list compact and mount the personal controls only when requested.
  const [open, setOpen] = useState(false);
  return <details className={styles.dealInvestors} onToggle={e => setOpen(e.currentTarget.open)}>
    <summary>投资方与对接 · {names.length} 家</summary>
    {open && names.map((name, index) => {
      const firm = firms.get(name);
      if (!firm) return null;
      const role = index === 0 ? deal.role : deal.coInvestors?.find(([other]) => other === name)?.[1];
      const other = firm.disclosures.find(d => d.kind === "investment" && !d.automatic &&
        (d.title !== deal.title || d.round !== deal.round));
      return <div key={name} className={styles.event}>
        <Link prefetch={false} href={readerLink("directory", name)}>{name} →</Link>
        <small>{[role, firm.region, firm.entry?.type, firm.entry?.stages].filter(Boolean).join(" · ")}</small>
        <OfficialRoute firm={name} />
        {other?.kind === "investment" && <small>另一笔投资 · <a href={safeUrl(other.url)}
          target="_blank" rel="noopener noreferrer">{[other.title, other.round].filter(Boolean).join(" ")} ↗</a></small>}
        <div className={styles.names}>
          <Follow name={name} />
          <PipelineButton name={name} />
        </div>
      </div>;
    })}
  </details>;
}

function ActivityCard({ card, firms, compact }: {
  card: VentureCard; firms: ReadonlyMap<string, Profile>; compact: boolean;
}) {
  const row = card.automatic;
  if (row) return <article>
    <small><strong>{row.retained ? "历史留存" : "自动识别"}</strong> · {row.date} · {row.pending ? "待交叉验证" : "待核对"}</small>
    <h3><a href={safeUrl(row.url)} target="_blank" rel="noopener noreferrer">{row.project} ↗</a></h3>
    {row.parties.length > 0 && <p className={styles.names}>{row.parties.map(([name, role]) =>
      card.names.includes(name) ? <Link key={name} prefetch={false} href={readerLink("directory", name)}>{name} · {role}</Link> :
        <span key={name}>{name} · {role}</span>)}</p>}
    <dl className={styles.facts}>
      {!row.parties.length && <><dt>投资方</dt><dd>未识别</dd></>}
      <dt>投资轮次</dt><dd>{row.round || "未识别"}</dd>
      <dt>本轮融资</dt><dd>{row.amount || "未单列或待核"}</dd>
      {row.sector && <><dt>项目方向</dt><dd>{row.sector}</dd></>}
    </dl>
    <small>{row.publisher} · <a href={safeUrl(row.url)} target="_blank" rel="noopener noreferrer">{row.headline} ↗</a></small>
  </article>;
  const d = card.disclosure;
  const roles = d?.kind === "investment" ? new Map(d.coInvestors ?? []) : null;
  // A search may target a co-investor further down the list.
  const preview = compact && d?.kind === "investment" && !d.automatic ? card.names.slice(0, 2) : card.names;
  return <article>
    {card.kind === "fund" && card.names.length === 1 && <Follow name={card.names[0]} />}
    <small><strong>{roles?.size ? "多方投资" : card.label}</strong> · {card.date || "日期待核"} · {d ? "已核对披露" : card.fundLead ? "自动识别 · 待核对" : "报道线索"}</small>
    <h3><a href={safeUrl(card.url)} target="_blank" rel="noopener noreferrer">{card.title} ↗</a></h3>
    {card.names.length > 0 && <p className={styles.names}>
      {!d && (card.fundLead ? "关联机构 " : "文中提及 ")}{preview.map(name => <Link key={name} prefetch={false}
        href={readerLink("directory", name)}>{name}{roles?.size ? " · " + (roles.get(name) ?? (d?.kind === "investment" ? d.role : card.label)) : ""}</Link>)}
      {preview.length < card.names.length && <span>等 {card.names.length} 家</span>}
    </p>}
    {card.fundLead?.amount && <strong className={styles.amount}>报道金额 · {card.fundLead.amount}</strong>}
    {d?.kind === "fund" && d.amount && <strong className={styles.amount}>{d.amount}</strong>}
    {d?.kind === "investment" && <dl className={styles.facts}>
      <dt>投资轮次</dt><dd>{d.round || "未核实"}</dd>
      <dt>本轮融资</dt><dd>{d.roundAmount || "未单列或待核"}</dd>
      {d.sector && <><dt>项目方向</dt><dd>{d.sector}</dd></>}
      <dt>机构出资</dt><dd>{d.investorAmount ? [card.names[0], d.investorAmount].filter(Boolean).join(" · ") : "未单列或待核"}</dd>
    </dl>}
    {d?.note && <p>{d.note}</p>}
    <small>{card.publisher}{d?.kind === "investment" && d.confirmation &&
      <a href={safeUrl(d.confirmation)} target="_blank" rel="noopener noreferrer"> · 补充来源 ↗</a>}</small>
    {d?.kind === "investment" && !d.automatic && card.names.length > 0 &&
      <DealInvestors names={card.names} deal={d} firms={firms} />}
  </article>;
}

function ProfileCard({ firm, partners, linked, contactCount }: { firm: Profile; contactCount: number; partners: number; linked: boolean }) {
  const { entry, record, name, disclosures, people, reports } = firm;
  const guide = entry?.guide;
  const investments = disclosures.filter(d => d.kind === "investment");
  const funds = disclosures.filter(d => d.kind === "fund");
  const projects = [...new Set(investments.map(d => d.title))];
  const rounds = [...new Set(investments.map(d => d.round).filter(Boolean))];
  const checks = investments.filter(d => d.investorAmount);
  const researchLink = "/innovation-capital/investors/intelligence/#institution-" + encodeURIComponent(record?.id ?? "");
  const profileLink = entry ? (entry.slug ? "/institutions/" + encodeURIComponent(entry.slug) + "/" :
    "/institutions/?institution=" + encodeURIComponent(name)) : researchLink;
  return <article>
    <Follow name={name} />
    <small>{[firm.region, entry?.type, entry?.stages].filter(Boolean).join(" · ")}</small>
    <h3>{entry?.source ? <a href={safeUrl(entry.source)} target="_blank" rel="noopener noreferrer">{name} ↗</a> :
      <Link prefetch={false} href={profileLink}>{name} →</Link>}</h3>
    {firm.sectors.length > 0 && <p>{firm.sectors.join(" · ")}</p>}
    <OfficialRoute firm={name} />
    {entry?.lists?.map(list => <small key={list.url}><a href={safeUrl(list.url)} target="_blank" rel="noopener noreferrer">{list.label} ↗</a></small>)}
    {guide && <>
      <p><strong>{guide.status}</strong> · {guide.detail}</p>
      <small>{guide.date} <a href={safeUrl(guide.url)} target="_blank" rel="noopener noreferrer">{guide.publisher} ↗</a></small>
    </>}
    {funds.length > 0 && <p>最近募资 · <a href={safeUrl(funds[0].url)} target="_blank" rel="noopener noreferrer">
      {funds[0].title}</a> · {funds[0].amount || funds[0].stage}</p>}
    {projects.length > 0 && <p>已披露项目 · {projects.slice(0, 3).join("、")}{projects.length > 3 && " 等"}</p>}
    {rounds.length > 0 && <p>样本轮次 · {rounds.slice(0, 4).join("、")}</p>}
    {checks.length > 0 && <p>单笔出资 · {checks[0].title} {checks[0].investorAmount}</p>}
    {reports.length > 0 && <p>相关报道 · <a href={safeUrl(reports[0].url)} target="_blank" rel="noopener noreferrer">{reports[0].title} ↗</a></p>}
    {people.length > 0 && <details>
      <summary>公开团队与署名人 · {people.length}</summary>
      {people.map(person => <p key={person.name}><a href={safeUrl(person.url)} target="_blank" rel="noopener noreferrer">
        {person.name} ↗</a> · {person.role}</p>)}
    </details>}
    <div className={styles.actions}>
      <PipelineButton name={name} />
      {contactCount > 0 && <Link prefetch={false} href={readerLink("contacts", name)}>投资人画像 {contactCount}</Link>}
      {linked && <Link prefetch={false} href={readerLink("linked", name)}>募投联动</Link>}
      {partners > 0 && <Link prefetch={false} href={readerLink("co-investments", name)}>共同投资方 {partners}</Link>}
      {investments.length > 0 && <Link prefetch={false} href={readerLink("investments", name)}>投资披露 {investments.length}</Link>}
      {funds.length > 0 && <Link prefetch={false} href={readerLink("fundraising", name)}>基金披露 {funds.length}</Link>}
      {reports.some(r => r.automatic) && <Link prefetch={false} href={readerLink("investments", name) + "&facet=automatic"}>自动识别 {reports.filter(r => r.automatic).length}</Link>}
      {reports.some(r => r.fundLead) && <Link prefetch={false} href={readerLink("fundraising", name) + "&facet=automatic"}>募资线索 {reports.filter(r => r.fundLead).length}</Link>}
      {reports.some(r => !r.automatic && !r.fundLead) && <Link prefetch={false} href={readerLink("news", name)}>相关动态</Link>}
      {entry && record && <Link prefetch={false} href={researchLink}>研究档案</Link>}
      {firm.officialUrl && <a href={safeUrl(firm.officialUrl)} target="_blank" rel="noopener noreferrer">官网 ↗</a>}
    </div>
  </article>;
}

type Network = ReturnType<typeof ventureNetwork>;

function ActiveCard({ row, rank }: { row: Network["active"][number]; rank: number }) {
  const { firm, events, investments, funds, leads } = row;
  return <article>
    <Follow name={firm.name} />
    <small>第 {rank} 位 · 最近披露 {events[0].date}</small>
    <h3><Link prefetch={false} href={readerLink("directory", firm.name)}>{firm.name} →</Link></h3>
    <strong className={styles.amount}>投资 {investments.length} 轮 · 领投或独投 {leads} 轮{funds > 0 && " · 募资 " + funds + " 条"}</strong>
    {events.slice(0, 2).map(d => <div key={JSON.stringify([d.url, d.title, d.kind === "investment" && d.round])} className={styles.event}>
      <a href={safeUrl(d.url)} target="_blank" rel="noopener noreferrer">{d.title} ↗</a>
      <small>{d.kind === "investment" && d.automatic && "自动识别 · "}{d.date} · {d.kind === "investment" ? [d.round, d.role, d.roundAmount].filter(Boolean).join(" · ") :
        [d.stage, d.amount].filter(Boolean).join(" · ")}</small>
    </div>)}
    {events.length > 2 && <details>
      <summary>还有 {events.length - 2} 条披露</summary>
      {events.slice(2).map(d => <p key={JSON.stringify([d.url, d.title, d.kind === "investment" && d.round])}>
        <a href={safeUrl(d.url)} target="_blank" rel="noopener noreferrer">{d.title} ↗</a>
        <small>{d.kind === "investment" && d.automatic && "自动识别 · "}{d.date} · {d.kind === "investment" ? [d.round, d.role, d.roundAmount].filter(Boolean).join(" · ") : d.stage}</small>
      </p>)}
    </details>}
  </article>;
}

function PairCard({ pair }: { pair: Network["pairs"][number] }) {
  return <article>
    <small><strong>共同投资 {pair.deals.length} 轮</strong> · {new Set(pair.deals.map(({ deal }) => deal.title)).size} 个项目</small>
    <h3><Link prefetch={false} href={readerLink("directory", pair.left)}>{pair.left}</Link>
      {" × "}<Link prefetch={false} href={readerLink("directory", pair.right)}>{pair.right}</Link></h3>
    {pair.deals.map(({ deal, leftRole, rightRole }) => <div className={styles.event} key={deal.dealId}>
      <a href={safeUrl(deal.url)} target="_blank" rel="noopener noreferrer">{deal.title} · {deal.round} ↗</a>
      <small>{deal.automatic && "自动识别 · "}{deal.date} · {deal.publisher}{deal.confirmation &&
        <a href={safeUrl(deal.confirmation)} target="_blank" rel="noopener noreferrer"> · 机构确认 ↗</a>}</small>
      <p>{pair.left} {leftRole} · {pair.right} {rightRole}</p>
    </div>)}
  </article>;
}

function PreferenceCard({ row }: { row: ReturnType<typeof venturePreferences>["rows"][number] }) {
  const { firm, events, stages, sectors } = row;
  const directions = sectors.filter(s => s.name !== "未分类");
  const missing = sectors.find(s => s.name === "未分类")?.count ?? 0;
  return <article>
    <Follow name={firm.name} />
    <small>近 90 天 · {events.length} 轮 · 最近 {events[0].date}</small>
    <h3><Link prefetch={false} href={readerLink("directory", firm.name)}>{firm.name} →</Link></h3>
    {directions.length > 0 && <p className={styles.names}>{directions.map(s =>
      <strong key={s.name}>{s.name} {s.count}</strong>)}</p>}
    {missing > 0 && <small>{missing} 轮未标注方向</small>}
    <div className={styles.distribution} aria-hidden="true">
      {Object.entries(stages).map(([stage, count]) => <span key={stage} style={{ flex: count }} />)}
    </div>
    <div className={styles.legend}>{Object.entries(stages).map(([stage, count]) =>
      <span key={stage}>{stage} {count}</span>)}</div>
    <details>
      <summary>查看 {events.length} 轮投资依据</summary>
      {events.map(d => <div className={styles.event} key={d.dealId ?? JSON.stringify([d.url, d.round, d.date])}>
        <a href={safeUrl(d.url)} target="_blank" rel="noopener noreferrer">{d.title} · {d.round || "轮次未明"} ↗</a>
        <small>{d.automatic && "自动识别 · "}{d.date} · {d.role} · {d.publisher}</small>
      </div>)}
    </details>
  </article>;
}

const sourceLabels = { official: "机构官网", wechat: "公众号", media: "专业媒体", call: "征集公告" };
function SourceCard({ row }: { row: VentureDirectory["sourceArchive"][number] }) {
  return <article>
    <small><strong>{sourceLabels[row.kind]}</strong> · {row.publisher} · {row.date}</small>
    <h3><a href={safeUrl(row.url)} target="_blank" rel="noopener noreferrer">{row.title} ↗</a></h3>
    <Link prefetch={false} href={readerLink("sources", row.publisher)}>查看该来源的更多动态 →</Link>
  </article>;
}

function OpportunityCard({ row }: { row: ListedVentureOpportunity }) {
  const band = deadlineBand(row);
  const color = band === "urgent" ? styles.urgent : band === "soon" ? styles.soon : undefined;
  if (row.discovered) return <article>
    <small><strong className={color}>{row.statusLabel}</strong> · 自动发现 · {row.publisher}</small>
    <h3><a href={safeUrl(row.url)} target="_blank" rel="noopener noreferrer">{row.name} ↗</a></h3>
    <p>{row.deadline ? "公告截止时间 " + row.deadline : "尚未核实截止时间，请查看公告及后续补充通知。"}</p>
    <small>{row.date} · <a href={safeUrl(row.url)} target="_blank" rel="noopener noreferrer">核对返投和申报条件 ↗</a></small>
  </article>;
  return <article>
    <small><strong className={color}>
      {row.statusLabel}</strong> · {row.region} · {row.kind}</small>
    <h3><a href={safeUrl(row.url)} target="_blank" rel="noopener noreferrer">{row.name} ↗</a></h3>
    <small>{row.institution}</small>
    <p>{row.sectors.join(" · ")}</p>
    <dl className={styles.facts}>
      <dt>规模</dt><dd>{row.amount}</dd>
      <dt>期限</dt><dd>{row.deadline ?? row.rolling}</dd>
      <dt>返投</dt><dd>{row.reinvestment}</dd>
    </dl>
    <details>
      <summary>申报方式与材料</summary>
      <p>{row.application}</p>
      {row.applyUrl && <a href={safeUrl(row.applyUrl)} target="_blank" rel="noopener noreferrer">申报入口 ↗</a>}
    </details>
    <div className={styles.event}><small>{row.date} · <a href={safeUrl(row.url)} target="_blank" rel="noopener noreferrer">
      {row.publisher} · 查看公告 ↗</a></small></div>
  </article>;
}

export function VenturePanel({ data, view, query, shown, news, watchNews, adNews, dismissed, signals, nowMs, facet, onFacet, onView, onMore }: {
  dismissed?: readonly string[];
  nowMs: number;
  data: VentureDirectory;
  view: string;
  query: string;
  shown: number;
  news: readonly LiveIntelligenceEvent[];
  watchNews: readonly LiveIntelligenceEvent[];
  adNews?: readonly LiveIntelligenceEvent[];
  signals: ReadonlyMap<string, VentureSignal>;
  facet: string;
  onFacet: (next: string) => void;
  onView: (next: string) => void;
  onMore: () => void;
}) {
  const match = (...terms: (string | null | undefined)[]) => !query || fold(terms.join(" ")).includes(fold(query));
  const time = Number.isFinite(nowMs) ? nowMs : Date.parse(data.reviewedAt);
  const preferenceView = view === "preferences";
  const opportunityView = view === "opportunities";
  const calendarView = view === "calendar";
  const linkedView = view === "linked";
  const analytical = preferenceView || view === "active" || view === "co-investments";
  const includeAuto = analytical && facet === "inclusive";
  const { directory, fundraising, investments, acquisitions, profiles: allProfiles } = ventureActivity(data, news, signals, query, includeAuto);
  const firmsByName = new Map(allProfiles.map(firm => [firm.name, firm]));
  const pipeline = usePipeline(() => onView("pipeline"));
  const personal = usePersonal(data, watchNews, signals, time);
  const watching = view === "watch";
  const contacts = investorContacts(allProfiles, data.contactSources);
  const pool = usePool(allProfiles, contacts, time, pipeline.entries);
  const updates = pipelineUpdates(pipeline.entries, pool, time);
  const contactView = view === "contacts";
  const week = ventureWeekly(personal.rows, time, view === "weekly" ? selectedPeriod(facet) : "recent");
  const custom = view === "project" || view === "weekly" || view === "pipeline" || view === "adwatch" || view === "security" || view === "pool" || view === "peers";
  const { track, stage } = fitSelection(facet);
  const fit = ventureFit(allProfiles, query, time, view === "fit" ? track : "", view === "fit" ? stage : "");
  const followed = personal.rows.filter(r => (facet !== "unread" || r.unread.length) &&
    match(...r.firm.terms, ...r.events.map(e => e.title)));
  const network = ventureNetwork(allProfiles, view === "pool" ? "" : query, time);
  const preferences = venturePreferences(allProfiles, query, time);
  const linkage = ventureLinkage(allProfiles, query, time);
  const sourceView = view === "sources";
  const sourceArchive = data.sourceArchive ?? [];
  const opportunities = listVentureOpportunities(new Date(time), query, "all", sourceArchive);
  const month = calendarView && /^\d{4}-\d{2}$/u.test(facet) ? facet : "";
  const calendar = ventureCalendar(opportunities, month);
  const sources = sourceArchive.filter(s => s.kind !== "call" && match(s.publisher, s.title, sourceLabels[s.kind], s.date));
  const retained = investments.filter(card => card.automatic?.retained).length;
  const year = ventureWindow(time, 365);
  const annual = investments.filter(c => c.disclosure?.kind === "investment" && year.includes(c.date));
  const marketing = view === "investments" && (facet === "marketing" || facet.startsWith("marketing:"))
    ? marketingView(annual, facet) : null;
  const marketingTotal = marketing?.total ?? annual.filter(c => isMarketing(c.disclosure)).length;
  const automaticCount = investments.filter(card => card.automatic).length;
  const inclusive = ["inclusive", "含自动识别"];
  const pairView = view === "co-investments";
  const recentView = view === "active";
  const activity = view === "investments" ? investments : view === "fundraising" ? fundraising : null;
  const filters = contactView ? [["", "全部人物"], ["decision", "投资决策人穿透"], ["manager", "投资经理与总监"],
    ["partner", "合伙人"], ["director", "投资总监与董事"],
    ["management", "创始、管理合伙人及投资负责人"], ["focus", "有个人投资方向"], ["case", "有关联融资记录"],
    ...Object.entries(projectRoles), ["email", "公开工作邮箱"], ["cn-tech", "国内 AI 应用与企业服务"],
    ["evidence", "有署名或观点"], ["author", "仅署名或引述"]] :
    watching ? [["", "全部关注"], ["unread", "只看未读 · " + personal.unread + " 条"]] :
    linkedView ? [["", "有募有投"], ["busy", "近30天密集投资 " + linkage.busy.length],
    ["after", "募资公告后有投资披露"], ["closed", "全部已完成募资 " + linkage.rows.length]] :
    calendarView ? [["", "全部月份"], ["urgent", "3天内截止 " + calendar.urgent.length],
      ["soon", "4–7天截止 " + calendar.soon.length], ...calendar.months.map(m => [m, m.replace("-", "年") + "月"])] :
    view === "directory" ? [["", "全部"], ["focus", "国内重点机构"], ["vc", "国内创投"], ["corporate", "产业资本"],
    ["local", "地方国资平台"], ["guidance", "政府引导基金"],
    ["active", "有投资或募资披露"], ["team", "有公开人物"],
    ["bp", "有 BP 入口 " + directory.filter(p => acceptsPitch(p.name)).length],
    ["cn-bp", "国内 BP 入口 " + directory.filter(p => p.region === "中国" && acceptsPitch(p.name)).length],
    ["outreach", "有机构对接渠道 " + directory.filter(p => outreachFor(p.name)).length]] :
    sourceView ? [["", "全部"], ["official", "机构官网"], ["wechat", "公众号"], ["media", "专业媒体"]] :
    opportunityView ? [["", "全部"], ["upcoming", "限时征集"], ["rolling", "常年受理"], ["discovered", "自动发现"],
      ["unknown", "期限待核"], ["expired", "已截止"]] :
    preferenceView ? [["", "已核对披露"], inclusive, ["early", "有早期投资"], ["growth", "有成长投资"], ["multiple", "多次出手"]] :
    recentView ? [["", "已核对披露"], inclusive, ["lead", "有领投或独投"], ["multiple", "多次出手"]] :
    pairView ? [["", "已核对披露"], inclusive, ["repeat", "多次共同投资"], ["recent", "近30天有共同投资"]] :
    [["", "全部"], ["verified", "已核对披露"], ["reports", "报道线索"],
      ...(view === "fundraising" ? [["automatic", "自动识别 " + fundraising.filter(c => c.fundLead).length], ["first", "首关"], ["second", "二关"], ["closed", "终关与募集完成"]] : []),
      ...(view === "investments" ? [["year", "近一年已核对 " + annual.length], ["marketing", "近一年广告与营销 " + marketingTotal],
        ["acquisitions", "控股与收购 " + acquisitions.length], ["automatic", "自动识别 " + automaticCount],
        ...(retained ? [["retained", "历史留存 " + retained]] : []), ["lead", "领投与独投"], ["amount", "披露轮次金额"]] : [])];
  const selected = marketing ? "marketing" : filters.some(([id]) => id === facet) ? facet : "";
  const acquisitionView = view === "investments" && selected === "acquisitions";
  const visibleContacts = findContacts(contacts, query, contactView ? selected : "");
  const cards = acquisitionView ? undefined : marketing?.cards ?? activity?.filter(card => {
    const d = card.disclosure;
    if (selected === "year") return annual.includes(card);
    if (selected === "verified") return !!d;
    if (selected === "reports") return !d && !card.automatic && !card.fundLead;
    if (selected === "automatic") return !!card.automatic || !!card.fundLead;
    const stage = d?.kind === "fund" ? d.stage : card.fundLead?.stage;
    if (selected === "first") return stage === "首关";
    if (selected === "second") return stage === "二关";
    if (selected === "closed") return stage === "终关" || stage === "募集完成";
    if (selected === "retained") return !!card.automatic?.retained;
    if (selected === "lead") return d?.kind === "investment" && ["领投", "联合领投", "独家投资"].includes(card.label);
    if (selected === "amount") return d?.kind === "investment" && !!d.roundAmount;
    return true;
  });
  const profiles = directory.filter(p => {
    const type = p.entry?.type ?? "";
    if (selected === "focus") return !!p.entry?.lists?.length || (!!p.entry?.source && !p.entry.guide &&
      ["创投机构", "产业资本/CVC", "地方国资平台"].includes(type));
    if (selected === "vc") return p.region === "中国" && ["风险投资", "创业投资", "早期投资", "创投机构"].includes(type);
    if (selected === "corporate") return type.includes("CVC");
    if (selected === "local") return type === "地方国资平台";
    if (selected === "guidance") return !!p.entry?.guide;
    if (selected === "active") return p.disclosures.length > 0;
    if (selected === "team") return contacts.some(c => c.firm === p.name);
    if (selected === "bp") return acceptsPitch(p.name);
    if (selected === "cn-bp") return p.region === "中国" && acceptsPitch(p.name);
    if (selected === "outreach") return !!outreachFor(p.name);
    return true;
  });
  if (selected === "guidance") profiles.sort((a, b) => b.entry!.guide!.date.localeCompare(a.entry!.guide!.date));
  const recent = network.active.filter(row => selected === "lead" ? row.leads > 0 :
    selected === "multiple" ? row.investments.length > 1 : true);
  const pairs = network.pairs.filter(pair => selected === "repeat" ? pair.deals.length > 1 :
    selected === "recent" ? network.window.includes(pair.deals[0].deal.date) : true);
  const preferred = preferences.rows.filter(row => selected === "early" ? row.stages.早期 > 0 :
    selected === "growth" ? row.stages.成长 > 0 : selected === "multiple" ? row.events.length > 1 : true);
  const calls = opportunities.filter(row => selected === "discovered" ? row.discovered : !selected || row.status === selected);
  const comparisons = selected === "closed" ? linkage.rows : selected === "busy" ? linkage.busy :
    selected === "after" ? linkage.linked.filter(row => row.after > 0) : linkage.linked;
  // An expired month in a bookmarked URL falls back to the full calendar.
  const days = month && !calendar.months.includes(month) ? ventureCalendar(opportunities).days :
    calendar.days.filter(day => !["urgent", "soon"].includes(selected) || deadlineBand(day.rows[0]) === selected);
  const dated = days.reduce((n, day) => n + day.rows.length, 0);
  const links = sources.filter(s => !selected || s.kind === selected);
  const research = data.research.filter(row =>
    match(row.name, ...row.aliases, ...row.sectors, ...row.events.flatMap(event =>
      [event.title, event.project, event.kind, ...event.speakers])));
  const holdings = data.holdings.filter(row => match(row.name, row.trackedName, row.company, row.ticker, row.sector, row.trackedName ? "创投跟踪" : ""));
  const tabs = [
    { id: "news", title: "机构动态", count: news.length },
    { id: "fundraising", title: "募资动态", count: fundraising.length },
    { id: "investments", title: "投资动态", count: investments.length },
    { id: "adwatch", title: "AI4广告追踪", count: 0 },
    { id: "security", title: "AI4安全投融资", count: 0 },
    { id: "peers", title: "广告竞品库", count: 0 },
    { id: "linked", title: "募投联动", count: linkage.linked.length },
    { id: "project", title: "项目找机构", count: allProfiles.length },
    { id: "pool", title: "融资候选池", count: 0 },
    { id: "pipeline", title: "融资对接", count: pipeline.entries.length },
    { id: "fit", title: "赛道匹配", count: fit.rows.length },
    { id: "contacts", title: "投资人画像", count: findContacts(contacts, query).length },
    { id: "watch", title: "我的关注", count: personal.state.firms.length },
    { id: "weekly", title: "关注周报", count: week.events.length },
    { id: "directory", title: "机构画像", count: directory.length },
    { id: "active", title: "近30天活跃机构", count: network.active.length },
    { id: "co-investments", title: "机构共同投资关系", count: network.pairs.length },
    { id: "preferences", title: "近90天投资偏好", count: preferences.rows.length },
    { id: "opportunities", title: "引导基金出资机会", count: opportunities.length },
    { id: "calendar", title: "申报日历", count: calendar.upcoming.length },
    { id: "sources", title: "官网与公众号", count: sources.length },
    { id: "research", title: "机构研究", count: research.length },
    { id: "holdings", title: "科创板持股", count: holdings.length },
  ];
  const active = tabs.find(tab => tab.id === view) ?? tabs[0];
  const unit = contactView ? "人" : watching || view === "fit" || view === "directory" || recentView || preferenceView || linkedView ? "家" : pairView ? "对" : "条";
  const resultCount = acquisitionView ? acquisitions.length : contactView ? visibleContacts.length : watching ? followed.length : calendarView ? dated : linkedView ? comparisons.length :
    sourceView ? links.length : preferenceView ? preferred.length : opportunityView ? calls.length : recentView ? recent.length : pairView ? pairs.length :
    cards?.length ?? (view === "directory" ? profiles.length : active.count);
  return <PipelineContext.Provider value={pipeline}><WatchContext.Provider value={personal}>
    <PoolContext.Provider value={pool}><section className={styles.panel} aria-label="创投资料" onClickCapture={followVentureLink}>
    <nav className={styles.tabs} aria-label="创投分类">
      {tabs.map(tab => <button key={tab.id} type="button" aria-pressed={active.id === tab.id}
        onClick={() => onView(tab.id)}>{tab.title}{!["project", "adwatch", "security", "pool", "peers"].includes(tab.id) && <span>{tab.count}</span>}</button>)}
    </nav>
    <PipelineNotice updates={updates} now={time} open={view === "pipeline"} />
    {pool.error && <p role="alert">{pool.error}</p>}
    <WatchNotice open={watching} onView={onView} />
    <nav className={styles.links} aria-label="创投相关研究">
      <Link prefetch={false} href="/technologies/tracks/track-1ccjq49/#投资机构">风险投资赛道</Link>
      <Link prefetch={false} href="/institutions/">机构库</Link>
      <Link prefetch={false} href="/innovation-capital/investors/intelligence/">机构投资情报</Link>
      <Link prefetch={false} href="/innovation-capital/investors/#directory">全球机构与项目</Link>
      <Link prefetch={false} href="/innovation-capital/people/">投资人关系</Link>
      <Link prefetch={false} href="/innovation-capital/new-managers/">新登记管理人</Link>
      <Link prefetch={false} href="/companies/#star-vc-bridge-heading">公司库</Link>
    </nav>
    {(view === "news" || opportunityView) && <DeadlineNotice calendar={calendar} onOpen={() => onView("calendar")} />}
    {view === "pipeline" && <PipelinePanel updates={updates} now={time} contacts={contacts} firms={firmsByName} onView={onView} />}
    {view === "pool" && <RadarNotice now={time} events={peerEvents(peerDirectory(allProfiles, contacts, data.acquisitions, time),
      { ...data, peerItems: data.peerItems?.filter(s => !s.eventKey || !dismissed?.includes(s.eventKey)) }, adNews ?? watchNews, time)} />}
    {view === "pool" && <CandidatePool contacts={contacts} pairs={network.pairs} facet={facet} onFacet={onFacet} now={time} />}
    {view === "peers" && <PeerPanel profiles={allProfiles} contacts={contacts} data={data} news={adNews ?? watchNews} dismissed={dismissed}
      now={time} facet={facet} onFacet={onFacet} />}
    {view === "project" && <ProjectMatcher key={facet} preset={facet} profiles={allProfiles} contacts={contacts} now={time} />}
    {view === "adwatch" && <AdWatch data={data} news={adNews ?? watchNews} now={time} facet={facet} onFacet={onFacet} />}
    {view === "security" && <SecurityWatch news={adNews ?? watchNews} now={time} facet={facet} onFacet={onFacet} />}
    {view === "weekly" && <WeeklyPanel key={week.period} week={week} onFacet={onFacet} onView={onView} />}
    {contactView && <p>按机构、人名、项目、职务或方向搜索。管理职务只反映公开履历。“明确经办或出手”需有个人参与投资的披露，不能据此认定最终决策权。董事会、官网列名与发言单独标注，职务以原文日期为准。</p>}
    {contactView && ["decision", "manager", "lead"].includes(selected) && <div className={styles.reminder}>
      <strong>明确经办或出手 {visibleContacts.filter(handled).length} 人</strong>
      <span>所在机构有 BP 入口 {visibleContacts.filter(p => acceptsPitch(p.firm)).length} 人 · 个人履历不计作机构新增投资。</span>
      <Link prefetch={false} href="/?channel=venture&view=pool&facet=priority">融资优先名单 →</Link>
    </div>}
    {view === "fit" && <FitFilters fit={fit} facet={facet} onFacet={onFacet} />}
    {linkedView && <>
      <p>按北京时间截至 {linkage.recent.end} 的公开披露统计。近 180 天完成募集、近 90 天披露投资的机构共 {linkage.linked.length} 家，
        其中 {linkage.busy.length} 家近 30 天披露了至少两个不同项目。按近 30 天项目数排序，可搜机构、基金名、项目或赛道。</p>
      <small className={styles.note}>只统计已核对的募集完成或终关公告和投资披露。基金规模不代表可用余额，披露先后也无法证明项目由该基金出资。</small>
    </>}
    {calendarView && <p>按北京时间排列，仅显示有明确截止日期且尚未截止的公告。当天未标明时刻的，请向发布方确认。
      <button type="button" className={styles.inline} onClick={() => onView("opportunities")}>查看全部征集公告 →</button></p>}
    {view === "fundraising" && <p>自动识别来自站内资讯与投资界公开列表，按报道日期排列，点击标题核对原文。阶段筛选仅含已核对披露和自动识别，自动线索不计入募投联动。目标规模、认缴总额均不代表可用余额。</p>}
    {view === "investments" && (acquisitionView ?
      <p>按公开披露日排列。控股与收购单独统计，不计入融资轮次、机构活跃度或共同投资关系。点击交易标题查看原文。</p> :
      marketing ? <p>近一年已核对融资按主要业务分类。同一公司分轮列示，项目公司与投资方分别去重。
        <button type="button" className={styles.inline} onClick={() => onFacet("acquisitions")}>另看控股与收购（{acquisitions.length}）→</button></p> :
      <p>近一年按公开披露日期统计最近 365 天的已核对轮次。自动识别从站内资讯、机构官网和公众号提取，定期存档，日期取自报道。金额为整轮融资，单家出资仅在披露时列明。自动识别结果请查原文核对。
      </p>)}
    {preferenceView && <p>北京时间 {preferences.window.start} 至 {preferences.window.end}，按样本轮次排序。早期含种子至 A 轮，成长含 Pre-B 至 C 轮，后期含 Pre-D 及以后和 Pre-IPO。方向与阶段缺失时单列。单笔样本仅供查阅。</p>}
    {analytical && <p>{includeAuto ? "已纳入写明投资方与轮次的自动识别记录，待交叉验证的来源仍排除。每条自动记录均有标注。" :
      "当前统计仅含已核对披露。选择“含自动识别”可一并查看新线索。"}</p>}
    {sourceView && <p>最近扫描 {data.lastScan || "待更新"}，共读取 {data.scanOK}/{data.scanTotal} 个入口（含征集公告）。按发布日期排列，点击标题查看原文。发布机构不一定参与了当轮投资。</p>}
    {opportunityView && <p>按北京时间计算。自动发现的条目仅作线索，期限待核的公告不计入限时征集。限时征集 {opportunities.filter(r => r.status === "upcoming").length} 条，按公告常年受理 {opportunities.filter(r => r.status === "rolling").length} 条。未注明时刻的仅列日期，申报前请向发布方确认最新受理安排。可搜地区、赛道或机构。</p>}
    {recentView && <p>北京时间 {network.window.start} 至 {network.window.end}，按样本内投资轮次和已募披露条数排序。联合领投计入领投，媒体提及、拟出资与遴选公告不计入。金额为整轮口径。</p>}
    {pairView && <p>仅统计同一项目同一轮明确列出的双方。可搜项目或输入两家机构名，用空格分隔。每对只列一次，点击项目查看原文。</p>}
    {view === "directory" && <p>{selected === "guidance" ? "涵盖政府引导基金及产业母基金。计划规模、子基金总额与母基金出资分别标明，不能相加。" :
      selected === "focus" ? "含清科人工智能和早期投资榜单中的机构，以及按官网和公开资料补充的创投、产业资本和地方国资平台。点击机构名或榜单查看依据。" :
      selected === "local" ? "只列已单独核对地方国资背景的平台。引导基金和管理机构分别建档。" :
      "可搜机构、方向、阶段、项目或人名。项目和人物仅列公开样本。"}</p>}
    {(contactView || (watching && personal.rows.length > 0) || activity || view === "directory" || analytical || linkedView || calendarView || opportunityView || sourceView) && <div className={styles.filters} role="group" aria-label="筛选创投资料">
      {filters.map(([id, title]) => <button type="button" key={id} aria-pressed={selected === id}
        onClick={() => onFacet(id)}>{title}</button>)}
      {!marketing && <span role="status">{resultCount} {unit}</span>}
    </div>}
    {marketing && <MarketingFilters data={marketing} onFacet={onFacet} />}
    {view === "directory" && (selected === "outreach" || selected === "bp") &&
      <small className={styles.note}>渠道核对日期 {checkedAt}。只把官网明确供商业计划书投递的邮箱、表单和指引列为 BP 入口。一般咨询请先确认接收方式。</small>}
    {view === "research" && <p>研究样本覆盖 {data.research.length} 家机构，共 {data.research.reduce((n, row) => n + row.events.length, 0)} 条已审查证据。核验记录截至 {data.reviewedAt.slice(0, 10)}。项目上市或被收购不代表机构已经退出。</p>}
    {view === "holdings" && <p>招股书中已核验 {data.holdings.length} 条发行前持股关系，其中 {new Set(data.holdings.map(row => row.trackedName).filter(Boolean)).size} 家机构列入创投跟踪。比例为历史披露值，当前持仓请查最新公告。</p>}
    {calendarView && days.map(day => <section key={day.date} className={styles.calendarDay}>
      <CalendarHeading date={day.date} />
      <div className={styles.grid}>{day.rows.map(row => <OpportunityCard key={row.id} row={row} />)}</div>
    </section>)}
    {view !== "news" && !calendarView && !custom && <div className={styles.grid}>
      {contactView && visibleContacts.slice(0, shown).map(person =>
        <ContactCard key={JSON.stringify([person.firm, person.name])} person={person} />)}
      {view === "fit" && fit.rows.slice(0, shown).map(row => <FitCard key={row.firm.name} row={row} />)}
      {watching && followed.slice(0, shown).map(row => <WatchCard key={row.firm.name} row={row} />)}
      {linkedView && comparisons.slice(0, shown).map(row => <LinkageCard key={row.firm.name} row={row} />)}
      {acquisitionView && acquisitions.slice(0, shown).map(deal => <AcquisitionCard key={deal.id} deal={deal} />)}
      {cards?.slice(0, shown).map(card => <ActivityCard key={JSON.stringify([card.names, card.title, card.url, card.date,
        card.automatic?.key, card.disclosure?.kind === "investment" && card.disclosure.round])}
        card={card} firms={firmsByName} compact={!query} />)}
      {view === "directory" && profiles.slice(0, shown).map(firm => <ProfileCard key={firm.name} firm={firm}
        contactCount={contacts.filter(c => c.firm === firm.name).length}
        linked={linkage.linked.some(row => row.firm === firm)}
        partners={network.partners.get(firm.name)?.size ?? 0} />)}
      {recentView && recent.slice(0, shown).map((row, index) => <ActiveCard key={row.firm.name} row={row} rank={index + 1} />)}
      {pairView && pairs.slice(0, shown).map(pair => <PairCard key={JSON.stringify([pair.left, pair.right])} pair={pair} />)}
      {preferenceView && preferred.slice(0, shown).map(row => <PreferenceCard key={row.firm.name} row={row} />)}
      {sourceView && links.slice(0, shown).map(row => <SourceCard key={row.url} row={row} />)}
      {opportunityView && calls.slice(0, shown).map(row => <OpportunityCard key={row.id} row={row} />)}
      {view === "research" && research.slice(0, shown).map(row =>
        <article key={row.id}>
          <small>{row.events.length} 条证据 · {row.sectors.join(" / ")}</small>
          <h3><Link prefetch={false} href={"/innovation-capital/investors/intelligence/#institution-" + encodeURIComponent(row.id)}>{row.name} →</Link></h3>
          {row.events.length ? <details open={Boolean(query)}>
            <summary>查看披露与观点</summary>
            {row.events.map(event => <div key={event.id} className={styles.event}>
              <small>{event.kind} · {event.date}</small>
              <a href={safeUrl(event.url)} target="_blank" rel="noopener noreferrer">{event.title} ↗</a>
              <p>{[event.project, ...event.speakers].filter(Boolean).join(" · ")}</p>
            </div>)}
          </details> : <p>尚无已审查样例</p>}
        </article>)}
      {view === "holdings" && holdings.slice(0, shown).map(row =>
        <article key={row.id}>
          <small>{row.sector} · {row.ticker}{row.trackedName && " · 创投跟踪"}</small>
          <h3>{row.name}</h3>
          <p>{row.slug ? <Link prefetch={false} href={"/companies/" + encodeURIComponent(row.slug) + "/"}>{row.company}</Link> : row.company} · 发行前持股 {row.pct}%</p>
          <a target="_blank" rel="noopener noreferrer" href={safeUrl(row.url + "#page=" + row.page)}>招股书第 {row.page} 页 ↗</a>
        </article>)}
    </div>}
    {view !== "news" && !custom && resultCount === 0 && (!watching || personal.rows.length > 0) && <p role="status">{watching && !query ?
      "暂无未读动态，可切换到全部关注查看历史记录。" : calendarView ?
      "当前范围内没有即将截止的公告，可切换月份或查看全部征集公告。" : "未找到匹配资料，请更换关键词或切换分类。"}</p>}
    {view !== "news" && !custom && !calendarView && resultCount > shown &&
      <button type="button" className={styles.more} onClick={onMore}>继续查看 · 还有 {resultCount - shown} {unit}</button>}
  </section></PoolContext.Provider></WatchContext.Provider></PipelineContext.Provider>;
}
