"use client";

import Link from "next/link";
import { useContext, useState } from "react";
import type { VentureContact } from "@/lib/venture-contacts";
import { ventureWeekly, weeklyKeys, type WeeklyPeriod, type WeeklyEvent } from "@/lib/venture-weekly";
import { Follow, WatchContext } from "./venture-personal";
import { PipelineButton } from "./venture-pipeline";
import { OfficialRoute, PersonEvidence } from "./venture-outreach";
import styles from "./venture-channel.module.css";

const reader = (view: string, name: string) =>
  "/?channel=venture&view=" + view + "&q=" + encodeURIComponent(name);

export function ContactCard({ person }: { person: VentureContact }) {
  const { name, firm, role, sectors, topics, mentions, url, asOf } = person;
  return <article>
    <small><Link prefetch={false} href={reader("directory", firm)}>{firm} →</Link></small>
    <h3><a href={url} target="_blank" rel="noopener noreferrer">{name} ↗</a></h3>
    <p>{role}</p>
    <OfficialRoute firm={firm} />
    <PersonEvidence person={person} />
    <div className={styles.close}>
      {sectors.length ? <><small>个人公开方向</small><strong>{sectors.join(" · ")}</strong></> :
        <small>资料未列明个人投资方向</small>}
      {topics.length > 0 && <small>关联主题或项目 · {topics.join(" · ")}</small>}
    </div>
    {mentions.map(m => <div key={m.id} className={styles.event}>
      <small>{m.kind} · {m.date}</small>
      <a href={m.url} target="_blank" rel="noopener noreferrer">{m.title} ↗</a>
    </div>)}
    <div className={styles.actions}>
      {person.kind !== "author" && <PipelineButton name={firm} contact={name} />}
      <a href={url} target="_blank" rel="noopener noreferrer">职务来源 ↗</a>
      {asOf && <small>资料日期 {asOf}</small>}
      <Link prefetch={false} href={reader("contacts", firm)}>同机构人物</Link>
      {person.profile.officialUrl && <a href={person.profile.officialUrl} target="_blank"
        rel="noopener noreferrer">机构官网 ↗</a>}
    </div>
    <div className={styles.event}><Follow name={firm} /><small>关注机构 · {firm}</small></div>
  </article>;
}

const periods: [WeeklyPeriod, string][] = [
  ["recent", "近7天"], ["previous", "前7天"], ["thisWeek", "本周"], ["lastWeek", "上周"],
];
export function selectedPeriod(facet: string) {
  return periods.find(([key]) => key === facet)?.[0] ?? "recent";
}

function label(e: WeeklyEvent) {
  if (e.kind === "report") return "机构动态";
  return (e.kind === "investment" ? "投资" : "募资") + (e.verified ? "披露" : "线索");
}

export function WeeklyPanel({ week, onFacet, onView }: {
  week: ReturnType<typeof ventureWeekly>; onFacet: (v: string) => void; onView: (v: string) => void;
}) {
  const personal = useContext(WatchContext)!;
  const [category, setCategory] = useState("all");
  const categories: [string, string, number][] = [
    ["all", "全部", week.events.length], ["unread", "未读", week.unread],
    ["investment", "已核对投资", week.investments], ["fund", "已核对募资", week.funds],
    ["lead", "待核线索", week.leads], ["report", "机构动态", week.reports],
  ];
  const selected = week.events.filter(e => category === "all" || (category === "unread" && e.unread) ||
    (category === "report" && e.kind === "report") || (category === "lead" && !e.verified && e.kind !== "report") ||
    (e.verified && category === e.kind));
  const unseen = selected.filter(e => e.unread);
  const names = new Map<string, number>();
  for (const e of week.events) for (const p of e.parties) names.set(p.name, (names.get(p.name) ?? 0) + 1);
  const active = Array.from(names).sort((a, b) => b[1] - a[1]).slice(0, 5);
  if (!personal.rows.length) return <div className={styles.reminder}>
    <strong>关注机构后即可生成周报</strong><span>汇总所选周期的公开动态，包含关注前已收录的记录。</span>
    <button type="button" onClick={() => onView("project")}>按项目找机构 →</button>
    <button type="button" onClick={() => onView("directory")}>从机构画像添加 →</button>
  </div>;
  return <section className={styles.matcher} aria-label="关注机构周报">
    <div className={styles.filters} role="group" aria-label="选择周报周期">
      {periods.map(([key, title]) => <button key={key} type="button" aria-pressed={week.period === key}
        onClick={() => onFacet(key)}>{title}</button>)}
      <span>北京时间 {week.start} 至 {week.end}</span>
    </div>
    <h2>{week.firms} 家关注机构 · {week.events.length} 条动态</h2>
    {active.length > 0 && <p>本期动态较多的机构　{active.map(([name, count]) =>
      <Link prefetch={false} key={name} href={reader("directory", name)}>{name} {count} 条　</Link>)}</p>}
    <small>按最早披露日归入周报。多家关注机构参与同一轮只计一次，保留各自角色。关注前的记录默认已读。</small>
    <div className={styles.filters} role="group" aria-label="筛选本期动态">
      {categories.map(([key, title, n]) => <button key={key} type="button" aria-pressed={category === key}
        onClick={() => setCategory(key)}>{title} {n}</button>)}
      {unseen.length > 0 && <button type="button" onClick={() => personal.readSelection(weeklyKeys(unseen))}>
        将当前 {unseen.length} 条标为已读</button>}
    </div>
    {!selected.length && <p role="status">{week.events.length ? "当前分类没有动态，可查看全部。" :
      "该周期暂无已收录的动态，可切换周期或查看更多机构。"}</p>}
    <div className={styles.grid}>
      {selected.map(e => <article key={e.key}>
        <small><strong>{label(e)}</strong> · {e.date}{e.unread && <strong className={styles.urgent}> · 未读</strong>}</small>
        <h3><a href={e.url} target="_blank" rel="noopener noreferrer">{e.title} ↗</a></h3>
        <small>{[e.sector, e.publisher].filter(Boolean).join(" · ")}</small>
        {e.parties.map(p => <div key={p.name} className={styles.event}>
          <Link prefetch={false} href={reader("directory", p.name)}>{p.name}</Link>
          {" · "}<a href={p.url} target="_blank" rel="noopener noreferrer">{p.label || "原文"} ↗</a>
        </div>)}
        {e.unread && <button type="button" className={styles.inline}
          onClick={() => personal.readSelection(weeklyKeys([e]))}>标为已读</button>}
      </article>)}
    </div>
  </section>;
}
