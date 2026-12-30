"use client";

import Link from "next/link";
import { useMemo, type ReactNode } from "react";
import type { LiveIntelligenceEvent } from "@/lib/use-articles";
import { adWatch } from "@/lib/venture-adwatch";
import type { VentureDirectory } from "@/lib/venture-directory";
import styles from "./venture-channel.module.css";

type Round = ReturnType<typeof adWatch>["ads"][number];

function Events({ children, empty }: { children: ReactNode[]; empty: string }) {
  if (!children.length) return <p>{empty}</p>;
  return <>
    {children.slice(0, 4)}
    {children.length > 4 && <details>
      <summary>再看 {children.length - 4} 条</summary>
      {children.slice(4)}
    </details>}
  </>;
}

function Financing({ row }: { row: Round }) {
  const { deal, names } = row;
  return <div className={styles.event}>
    <small>{[deal.date, deal.sector, deal.publisher].filter(Boolean).join(" · ")}</small>
    <a href={deal.url} target="_blank" rel="noopener noreferrer">{deal.title} ↗</a>
    <p>{[deal.round, deal.roundAmount].filter(Boolean).join(" · ") || "轮次和金额待核"}</p>
    <div className={styles.names}>{names.map(name => <Link key={name} prefetch={false}
      href={"/?channel=venture&view=directory&q=" + encodeURIComponent(name)}>{name}</Link>)}</div>
  </div>;
}

const periods = [["", "近30天"], ["90d", "近90天"], ["365d", "近一年"]] as const;

export function AdWatch({ data, news, now, facet, onFacet }: {
  data: VentureDirectory; news: readonly LiveIntelligenceEvent[]; now: number;
  facet: string; onFacet: (facet: string) => void;
}) {
  const selected = periods.find(([id]) => id === facet)?.[0] ?? "";
  const days = selected === "365d" ? 365 : selected === "90d" ? 90 : 30;
  const report = useMemo(() => adWatch(data, news, now, days), [data, news, now, days]);
  const { current, previous, ads, leads, updates, related } = report;
  return <section className={styles.matcher} aria-label="AI4广告专项追踪">
    <h2>AI4广告专项追踪</h2>
    <div className={styles.filters} role="group" aria-label="广告追踪周期">
      {periods.map(([id, label]) => <button type="button" key={id} aria-pressed={selected === id}
        onClick={() => onFacet(id)}>{label}</button>)}
      <span>北京时间 {current.start} 至 {current.end}</span>
    </div>
    <p>跟踪近一年广告与营销融资披露涉及的 {report.projects} 家项目公司和 {report.firms} 家投资方。
      <Link prefetch={false} href="/?channel=venture&view=investments&facet=marketing">查看全部融资案例 →</Link>
    </p>
    <div className={styles.examples}>
      <Link prefetch={false} href="/?channel=venture&view=peers">AI4广告竞品库 →</Link>
      <Link prefetch={false} href="/?channel=venture&view=peers&facet=signals">核心竞品动态 →</Link>
      <Link prefetch={false} href="/?channel=venture&view=peers&facet=matrix">差异化分析 →</Link>
      <Link prefetch={false} href="/?channel=venture&view=pool">融资候选池与竞品预警 →</Link>
      <Link prefetch={false} href="/?channel=venture&view=project&facet=auto-angel">自动投放天使轮找机构 →</Link>
      <Link prefetch={false} href="/?channel=venture&view=directory&facet=bp&q=AI4广告">查看 BP 入口 →</Link>
      <Link prefetch={false} href="/?channel=venture&view=contacts&facet=case">查看案例相关投资人 →</Link>
    </div>
    <small className={styles.note}>随站内数据刷新。按公开披露日统计，上期为 {previous.start} 至 {previous.end}。仅反映已收录样本。</small>
    <div className={styles.grid}>
      <article>
        <h3>新增融资 · {ads.length} 笔</h3>
        <small>上期 {report.previousAds} 笔。已核对的同轮融资只计一次，收购单列。</small>
        <Events empty="这段时间暂无已核对的广告与营销融资。">
          {ads.map(row => <Financing row={row} key={row.key} />)}
        </Events>
        <div className={styles.event}>
          <strong>待核融资线索 · {leads.length} 条</strong>
          <small>自动识别的报道不计入融资和机构投资统计。</small>
          {leads.length > 0 && <Events empty="">{leads.map(row => <div key={row.key} className={styles.event}>
            <small>{row.date} · {row.publisher}</small>
            <a href={row.url} target="_blank" rel="noopener noreferrer">{row.headline} ↗</a>
          </div>)}</Events>}
        </div>
      </article>
      <article>
        <h3>竞品与同业动态 · {updates.length} 条</h3>
        <small>追踪新品、升级和合作。标题未明确提及样本公司的报道单独标为同业线索。</small>
        <Events empty="这段时间暂无符合条件的产品或合作报道。">
          {updates.map(row => <div key={row.url} className={styles.event}>
            <small><strong>{row.project ? "标题提及 " + row.project : "同业线索"}</strong> · {row.date}</small>
            <a href={row.url} target="_blank" rel="noopener noreferrer">{row.title} ↗</a>
            <small>{row.publisher}</small>
          </div>)}
        </Events>
      </article>
      <article>
        <h3>相关机构的其他投资 · {related.length} 笔</h3>
        <small>本期涉及 {report.active} 家样本投资方，上期共 {report.previousOther} 笔。仅列样本机构在广告与营销之外的已核对投资，同轮合投只计一次。</small>
        <Events empty="这段时间暂无样本机构的其他已核对投资。">
          {related.map(row => <Financing row={row} key={row.key} />)}
        </Events>
      </article>
    </div>
  </section>;
}
