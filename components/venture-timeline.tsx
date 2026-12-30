"use client";

import { useMemo, useState } from "react";
import { domestic, abroad } from "@/lib/venture-intel";
import type { Signal } from "@/lib/venture-peer-events";
import type { Peer } from "@/lib/venture-peers";
import { timelineRows, timelineView, tracks, type Track } from "@/lib/venture-timeline";
import styles from "./venture-channel.module.css";

const initial = ["LeapMind Growth", "物自体科技（Noumena）"];
const periods = [[0, "全部时间"], [365, "近一年"], [90, "近90天"]] as const;

export function Timeline({ peers, events, now, capital }: {
  peers: Peer[]; events: Signal[]; now: number; capital: (name: string) => void;
}) {
  const [selected, setSelected] = useState(initial);
  const [days, setDays] = useState(0);
  const [kind, setKind] = useState<Track | "">("");
  const [checked, setChecked] = useState(false);
  const [oldest, setOldest] = useState(false);
  const rows = useMemo(() => timelineRows(peers, events, now), [peers, events, now]);
  const { summary, quarters, count, pending } = timelineView(rows, selected, now, days, kind, checked);
  function toggle(name: string) {
    setSelected(list => list.includes(name) ? list.filter(s => s !== name) : list.length < 3 ? [...list, name] : list);
  }
  return <section aria-label="竞品融资时间轴">
    <h3>融资时间轴</h3>
    <p>选择一家查看历程，勾选两至三家按季度对比。日期按公开披露或标注的记录日排列。客户案例按披露日展示，签约时间和收入需另行核对。</p>
    {[domestic, abroad].map((list, i) => <div key={i} className={styles.filters}>
      <strong>{i ? "海外" : "国内"}</strong>
      {list.map(({ name }) => <label key={name}>
        <input type="checkbox" aria-label={"时间轴对比 " + name} checked={selected.includes(name)}
          disabled={selected.length >= 3 && !selected.includes(name)} onChange={() => toggle(name)} />
        {name}
      </label>)}
    </div>)}
    <div className={styles.filters} role="group" aria-label="时间与排序">
      {periods.map(([n, label]) => <button type="button" key={n}
        aria-pressed={days === n} onClick={() => setDays(n)}>{label}</button>)}
      <button type="button" aria-pressed={oldest} onClick={() => setOldest(!oldest)}>最早在前</button>
      <button type="button" onClick={() => setSelected(selected.length ? [] : initial)}>
        {selected.length ? "清空选择" : "恢复示例"}</button>
    </div>
    <div className={styles.filters} role="group" aria-label="事件类型与核对状态">
      {(["", ...tracks] as const).map(k => <button type="button" key={k}
        aria-pressed={kind === k} onClick={() => setKind(k)}>{k || "全部类型"}</button>)}
      <button type="button" aria-pressed={checked} onClick={() => setChecked(!checked)}>仅看已核对</button>
      <span role="status">{selected.length} / 3 家 · 当前显示 {count} 条，其中待核 {pending} 条</span>
    </div>
    {!selected.length ? <p>请勾选要查看的企业，或点击“恢复示例”。</p> : <>
      <div className={styles.peerCompare} role="region" aria-label="分季度对比" tabIndex={0}>
        <table style={{ minWidth: selected.length === 1 ? "100%" : 110 + 235 * selected.length }}>
          <caption>小屏可左右滑动。首行汇总所选时段的全部已核对事项，事件筛选仅作用于下方明细。</caption>
          <thead><tr><th scope="col">时间</th>{summary.map(s => <th scope="col" key={s.name}>{s.name}
            <div><button type="button" className={styles.inline} aria-label={"查看 " + s.name + " 融资与股东"}
              onClick={() => capital(s.name)}>查融资与股东 →</button></div>
          </th>)}</tr></thead>
          <tbody>
            <tr><th scope="row">融资节奏<small>按记录日</small></th>{summary.map(s => <td key={s.name}>
              <strong>{s.rounds ? s.rounds + " 笔融资 · " + s.dates.length + " 个记录日" : "本期暂无日期明确的融资"}</strong>
              {s.dates.length > 0 && <small>最近记录 {s.dates[0]}</small>}
              {s.gap !== null && <small>最近两个记录日相隔 {s.gap} 天</small>}
              <small>产品 {s.products} 条 · 商业化 {s.business} 条</small>
            </td>)}</tr>
            {(!count) && <tr><td colSpan={selected.length + 1}>当前条件下暂无记录，可切换时间或事件类型。</td></tr>}
            {(oldest ? quarters.slice().reverse() : quarters).map(([period, group]) =>
              <tr key={period}><th scope="row">{period}</th>{selected.map(name => {
                const points = group.get(name) ?? [];
                return <td key={name}>{!points.length ? "—" : (oldest ? points.slice().reverse() : points).map((p, i) =>
                  <div className={i ? styles.signal : undefined} key={p.date + p.title + p.kind}>
                    <strong>{p.kind} · <time dateTime={p.date}>{p.date}</time></strong>
                    <small>{p.origin === "已核对披露" ? "已核对" : "待核 · " + p.origin} · {p.basis}</small>
                    <p>{p.title}</p>
                    {p.note && <small>{p.note}</small>}
                    <a href={p.url} rel="noopener noreferrer" target="_blank">{p.publisher} ↗</a>
                  </div>)}</td>;
              })}</tr>)}
          </tbody>
        </table>
      </div>
      <small>同日披露多轮融资只算一个记录日。记录间隔无法推算实际到账间隔。仅披露年份的历史投资可在“查融资与股东”中查看。报价为文中所列价格，实际生效日待核。</small>
    </>}
  </section>;
}
