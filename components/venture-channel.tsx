"use client";

import Link from "next/link";
import type { VentureDirectory } from "@/lib/venture-directory";
import styles from "./venture-channel.module.css";

export { buildVentureSignals, groupVentureEvents } from "@/lib/homepage-venture-channel";

const fold = (text: string) => text.normalize("NFKC").toLowerCase();
const safeUrl = (url: string) => /^https?:\/\//iu.test(url) ? url : undefined;

export function VenturePanel({ data, view, query, shown, count, onView, onMore }: {
  data: VentureDirectory;
  view: string;
  query: string;
  shown: number;
  count: number;
  onView: (next: string) => void;
  onMore: () => void;
}) {
  const match = (...terms: (string | null | undefined)[]) => !query || fold(terms.join(" ")).includes(fold(query));
  const directory = data.directory.filter(row =>
    match(row.name, ...row.aliases, row.region, row.type, row.stages, ...row.sectors));
  const research = data.research.filter(row =>
    match(row.name, ...row.aliases, ...row.sectors, ...row.events.flatMap(event =>
      [event.title, event.project, event.kind, ...event.speakers])));
  const holdings = data.holdings.filter(row => match(row.name, row.trackedName, row.company, row.ticker, row.sector, row.trackedName ? "创投跟踪" : ""));
  const tabs = [
    { id: "news", title: "机构动态", count },
    { id: "directory", title: "机构名录", count: directory.length },
    { id: "research", title: "机构研究", count: research.length },
    { id: "holdings", title: "科创板持股", count: holdings.length },
  ];
  const active = tabs.find(tab => tab.id === view) ?? tabs[0];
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
    {view === "directory" && <p>按机构名称、地区、阶段或赛道搜索。收录依据包括公开榜单与机构档案，顺序不代表近期活跃度。</p>}
    {view === "research" && <p>研究样本覆盖 {data.research.length} 家机构，共 {data.research.reduce((n, row) => n + row.events.length, 0)} 条已审查证据。核验记录截至 {data.reviewedAt.slice(0, 10)}。项目上市或被收购不代表机构已经退出。</p>}
    {view === "holdings" && <p>招股书中已核验 {data.holdings.length} 条发行前持股关系，其中 {new Set(data.holdings.map(row => row.trackedName).filter(Boolean)).size} 家机构列入创投跟踪。比例为历史披露值，当前持仓请查最新公告。</p>}
    {view !== "news" && <div className={styles.grid}>
      {view === "directory" && directory.slice(0, shown).map(row =>
        <article key={row.name}>
          <small>{row.region} · {row.type}</small>
          <h3><Link prefetch={false} href={row.slug ? "/institutions/" + encodeURIComponent(row.slug) + "/" :
            "/institutions/?institution=" + encodeURIComponent(row.name)}>{row.name} →</Link></h3>
          <p>{[row.stages, ...row.sectors].filter(Boolean).join(" · ")}</p>
        </article>)}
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
    {view !== "news" && active.count === 0 && <p role="status">未找到匹配资料，请更换关键词或切换分类。</p>}
    {view !== "news" && active.count > shown &&
      <button type="button" className={styles.more} onClick={onMore}>继续查看 · 还有 {active.count - shown} 条</button>}
  </section>;
}
