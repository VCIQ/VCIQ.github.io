"use client";

import Link from "next/link";
import type { VentureDirectory } from "@/lib/venture-directory";
import type { LiveIntelligenceEvent } from "@/lib/use-articles";
import type { VentureSignal } from "@/lib/homepage-venture-channel";
import { ventureActivity, type VentureCard } from "@/lib/venture-activity";
import styles from "./venture-channel.module.css";

export { buildVentureSignals, groupVentureEvents } from "@/lib/homepage-venture-channel";

const fold = (text: string) => text.normalize("NFKC").toLowerCase();
const safeUrl = (url: string) => /^https?:\/\//iu.test(url) ? url : undefined;

const readerLink = (view: string, name: string) =>
  "/?channel=venture&view=" + view + "&q=" + encodeURIComponent(name);

function ActivityCard({ card }: { card: VentureCard }) {
  const d = card.disclosure;
  return <article>
    <small><strong>{card.label}</strong> · {card.date || "日期待核"} · {d ? "已核对披露" : "报道线索"}</small>
    <h3><a href={safeUrl(card.url)} target="_blank" rel="noopener noreferrer">{card.title} ↗</a></h3>
    {card.names.length > 0 && <p className={styles.names}>
      {!d && "文中提及 "}{card.names.map(name => <Link key={name} prefetch={false}
        href={readerLink("directory", name)}>{name}</Link>)}
    </p>}
    {d?.kind === "fund" && d.amount && <strong className={styles.amount}>{d.amount}</strong>}
    {d?.kind === "investment" && <dl className={styles.facts}>
      <dt>投资轮次</dt><dd>{d.round || "未核实"}</dd>
      <dt>本轮融资</dt><dd>{d.roundAmount || "未单列或待核"}</dd>
      <dt>机构出资</dt><dd>{d.investorAmount || "未单列或待核"}</dd>
    </dl>}
    {d?.note && <p>{d.note}</p>}
    <small>{card.publisher}</small>
  </article>;
}

type Profile = ReturnType<typeof ventureActivity>["directory"][number];

function ProfileCard({ firm }: { firm: Profile }) {
  const { entry, record, name, disclosures, people, reports } = firm;
  const investments = disclosures.filter(d => d.kind === "investment");
  const funds = disclosures.filter(d => d.kind === "fund");
  const projects = [...new Set(investments.map(d => d.title))];
  const rounds = [...new Set(investments.map(d => d.round).filter(Boolean))];
  const checks = investments.filter(d => d.investorAmount);
  const researchLink = "/innovation-capital/investors/intelligence/#institution-" + encodeURIComponent(record?.id ?? "");
  const profileLink = entry ? (entry.slug ? "/institutions/" + encodeURIComponent(entry.slug) + "/" :
    "/institutions/?institution=" + encodeURIComponent(name)) : researchLink;
  return <article>
    <small>{[firm.region, entry?.type, entry?.stages].filter(Boolean).join(" · ")}</small>
    <h3><Link prefetch={false} href={profileLink}>{name} →</Link></h3>
    <p>{firm.sectors.join(" · ")}</p>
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
      {investments.length > 0 && <Link prefetch={false} href={readerLink("investments", name)}>投资披露 {investments.length}</Link>}
      {funds.length > 0 && <Link prefetch={false} href={readerLink("fundraising", name)}>基金披露 {funds.length}</Link>}
      {reports.length > 0 && <Link prefetch={false} href={readerLink("news", name)}>相关动态</Link>}
      {entry && record && <Link prefetch={false} href={researchLink}>研究档案</Link>}
      {firm.officialUrl && <a href={safeUrl(firm.officialUrl)} target="_blank" rel="noopener noreferrer">官网 ↗</a>}
    </div>
  </article>;
}

export function VenturePanel({ data, view, query, shown, news, signals, facet, onFacet, onView, onMore }: {
  data: VentureDirectory;
  view: string;
  query: string;
  shown: number;
  news: readonly LiveIntelligenceEvent[];
  signals: ReadonlyMap<string, VentureSignal>;
  facet: string;
  onFacet: (next: string) => void;
  onView: (next: string) => void;
  onMore: () => void;
}) {
  const match = (...terms: (string | null | undefined)[]) => !query || fold(terms.join(" ")).includes(fold(query));
  const { directory, fundraising, investments } = ventureActivity(data, news, signals, query);
  const activity = view === "investments" ? investments : view === "fundraising" ? fundraising : null;
  const filters = view === "directory" ? [["", "全部"], ["active", "有投资或募资披露"], ["team", "有公开人物"]] :
    [["", "全部"], ["verified", "已核对披露"], ["reports", "报道线索"],
      ...(view === "investments" ? [["lead", "领投与独投"], ["amount", "披露轮次金额"]] : [])];
  const selected = filters.some(([id]) => id === facet) ? facet : "";
  const cards = activity?.filter(card => {
    const d = card.disclosure;
    if (selected === "verified") return !!d;
    if (selected === "reports") return !d;
    if (selected === "lead") return d?.kind === "investment" && ["领投", "联合领投", "独家投资"].includes(d.role);
    if (selected === "amount") return d?.kind === "investment" && !!d.roundAmount;
    return true;
  });
  const profiles = directory.filter(p =>
    selected === "active" ? p.disclosures.length > 0 : selected === "team" ? p.people.length > 0 : true);
  const research = data.research.filter(row =>
    match(row.name, ...row.aliases, ...row.sectors, ...row.events.flatMap(event =>
      [event.title, event.project, event.kind, ...event.speakers])));
  const holdings = data.holdings.filter(row => match(row.name, row.trackedName, row.company, row.ticker, row.sector, row.trackedName ? "创投跟踪" : ""));
  const tabs = [
    { id: "news", title: "机构动态", count: news.length },
    { id: "fundraising", title: "募资动态", count: fundraising.length },
    { id: "investments", title: "投资动态", count: investments.length },
    { id: "directory", title: "机构画像", count: directory.length },
    { id: "research", title: "机构研究", count: research.length },
    { id: "holdings", title: "科创板持股", count: holdings.length },
  ];
  const active = tabs.find(tab => tab.id === view) ?? tabs[0];
  const resultCount = cards?.length ?? (view === "directory" ? profiles.length : active.count);
  return <section className={styles.panel} aria-label="创投资料">
    <nav className={styles.tabs} aria-label="创投分类">
      {tabs.map(tab => <button key={tab.id} type="button" aria-pressed={active.id === tab.id}
        onClick={() => onView(tab.id)}>{tab.title}<span>{tab.count}</span></button>)}
    </nav>
    <nav className={styles.links} aria-label="创投相关研究">
      <Link prefetch={false} href="/technologies/tracks/track-1ccjq49/#投资机构">风险投资赛道</Link>
      <Link prefetch={false} href="/institutions/">机构库</Link>
      <Link prefetch={false} href="/innovation-capital/investors/intelligence/">机构投资情报</Link>
      <Link prefetch={false} href="/innovation-capital/investors/#directory">全球机构与项目</Link>
      <Link prefetch={false} href="/innovation-capital/people/">投资人关系</Link>
      <Link prefetch={false} href="/innovation-capital/new-managers/">新登记管理人</Link>
      <Link prefetch={false} href="/companies/#star-vc-bridge-heading">公司库</Link>
    </nav>
    {view === "fundraising" && <p>按披露日期排列。计划、备案与募集完成分开标注，认缴总额不代表已实缴或可投资余额。</p>}
    {view === "investments" && <p>按机构和轮次展示。整轮融资与单家出资分列。报道中的机构角色请查原文，条数按记录统计。</p>}
    {view === "directory" && <p>可搜机构、方向、阶段、项目或人名。优先展示有近期记录的机构。项目和人物仅列公开样本。</p>}
    {(activity || view === "directory") && <div className={styles.filters} role="group" aria-label="筛选创投资料">
      {filters.map(([id, title]) => <button type="button" key={id} aria-pressed={selected === id}
        onClick={() => onFacet(id)}>{title}</button>)}
      <span role="status">{resultCount} {view === "directory" ? "家" : "条"}</span>
    </div>}
    {view === "research" && <p>研究样本覆盖 {data.research.length} 家机构，共 {data.research.reduce((n, row) => n + row.events.length, 0)} 条已审查证据。核验记录截至 {data.reviewedAt.slice(0, 10)}。项目上市或被收购不代表机构已经退出。</p>}
    {view === "holdings" && <p>招股书中已核验 {data.holdings.length} 条发行前持股关系，其中 {new Set(data.holdings.map(row => row.trackedName).filter(Boolean)).size} 家机构列入创投跟踪。比例为历史披露值，当前持仓请查最新公告。</p>}
    {view !== "news" && <div className={styles.grid}>
      {cards?.slice(0, shown).map(card => <ActivityCard key={JSON.stringify([card.names, card.title, card.url, card.date,
        card.disclosure?.kind === "investment" && card.disclosure.round])} card={card} />)}
      {view === "directory" && profiles.slice(0, shown).map(firm => <ProfileCard key={firm.name} firm={firm} />)}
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
    {view !== "news" && resultCount === 0 && <p role="status">未找到匹配资料，请更换关键词或切换分类。</p>}
    {view !== "news" && resultCount > shown &&
      <button type="button" className={styles.more} onClick={onMore}>继续查看 · 还有 {resultCount - shown} 条</button>}
  </section>;
}
