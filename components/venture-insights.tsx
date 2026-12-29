import { Follow } from "./venture-personal";
import Link from "next/link";
import type { LinkageRow } from "@/lib/venture-linkage";
import type { ventureCalendar } from "@/lib/venture-calendar";
import styles from "./venture-channel.module.css";

type Calendar = ReturnType<typeof ventureCalendar>;
const source = (url: string) => /^https?:\/\//iu.test(url) ? url : undefined;
const profile = (view: string, name: string) =>
  "/?channel=venture&view=" + view + "&q=" + encodeURIComponent(name);

export function LinkageCard({ row }: { row: LinkageRow }) {
  const { firm, deals, funds, count30, rounds30, count90, after, leads } = row;
  const event = (d: LinkageRow["deals"][number]) => <div className={styles.event}
    key={JSON.stringify([d.title, d.round, d.url, d.date])}>
    <a href={source(d.url)} target="_blank" rel="noopener noreferrer">{d.title} ↗</a>
    <small>{[d.date, d.sector, d.round, d.role].filter(Boolean).join(" · ")}</small>
  </div>;
  return <article>
    <Follow name={firm.name} />
    <small><strong>{row.busy ? "近 30 天密集投资" : deals.length ? "近 90 天有投资" : "近 90 天暂无已核对投资"}</strong></small>
    <h3><Link prefetch={false} href={profile("directory", firm.name)}>{firm.name} →</Link></h3>
    <div className={styles.close}>
      <small>{funds[0].date} · {funds[0].stage} · {funds[0].publisher}</small>
      <a href={source(funds[0].url)} target="_blank" rel="noopener noreferrer">{funds[0].title} ↗</a>
      {funds[0].amount && <strong>{funds[0].amount}</strong>}
      {funds[0].note && <small>{funds[0].note}</small>}
      {funds.length > 1 && <details>
        <summary>另有 {funds.length - 1} 只基金完成募集</summary>
        {funds.slice(1).map(d => <p key={d.title}><a href={source(d.url)} target="_blank" rel="noopener noreferrer">
          {d.title} ↗</a> · {d.date} · {d.stage} {d.amount}</p>)}
      </details>}
    </div>
    <dl className={styles.metrics}>
      <div><dt>30 天项目</dt><dd>{count30}</dd></div>
      <div><dt>30 天轮次</dt><dd>{rounds30}</dd></div>
      <div><dt>30 天领投或独投</dt><dd>{leads} 轮</dd></div>
    </dl>
    {deals.length > 0 && <>
      <small>90 天共 {count90} 个项目、{deals.length} 轮，其中 {after} 轮披露晚于最新募资公告。</small>
      {deals.slice(0, 3).map(event)}
      {deals.length > 3 && <details><summary>再看 {deals.length - 3} 轮投资</summary>{deals.slice(3).map(event)}</details>}
    </>}
    <div className={styles.actions}>
      <Link prefetch={false} href={profile("fundraising", firm.name)}>募资原文</Link>
      {deals.length > 0 && <Link prefetch={false} href={profile("investments", firm.name) + "&facet=verified"}>投资明细</Link>}
      <Link prefetch={false} href={profile("directory", firm.name)}>机构画像</Link>
    </div>
  </article>;
}

export function DeadlineNotice({ calendar, onOpen }: { calendar: Calendar; onOpen: () => void }) {
  const first = calendar.urgent[0] ?? calendar.soon[0];
  if (!first) return null;
  return <aside className={styles.reminder} aria-label="引导基金申报提醒">
    <div><strong>申报提醒</strong>
      <span className={styles.hot}>3 天内截止 {calendar.urgent.length} 条</span>
      <span>4–7 天截止 {calendar.soon.length} 条</span>
    </div>
    <a href={source(first.url)} rel="noopener noreferrer" target="_blank">{first.name} ↗</a>
    <span>{first.deadline} · {first.statusLabel}{first.discovered ? " · 自动发现，请核对公告" : ""}</span>
    <button type="button" onClick={onOpen}>查看申报日历 →</button>
  </aside>;
}

const weekdays = ["日", "一", "二", "三", "四", "五", "六"];
export function CalendarHeading({ date }: { date: string }) {
  const weekday = weekdays[new Date(date + "T00:00:00Z").getUTCDay()];
  return <h3 className={styles.calendarDate}>
    <time dateTime={date}>{date.slice(5).replace("-", " 月 ")} 日</time>
    <span>周{weekday} · {date.slice(0, 4)}</span>
  </h3>;
}
