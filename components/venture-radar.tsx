"use client";

import Link from "next/link";
import { useMemo, useState, useSyncExternalStore } from "react";
import type { Signal } from "@/lib/venture-peer-events";
import { markRadarRead, parseRadarRead, radarKinds, radarReadKey, radarRows } from "@/lib/venture-radar";
import styles from "./venture-channel.module.css";

type Props = { events: Signal[]; now: number };
const change = "vciq:venture-radar-read";
function subscribe(fn: () => void) {
  const sync = (event: StorageEvent) => { if (!event.key || event.key === radarReadKey) fn(); };
  window.addEventListener("storage", sync);
  window.addEventListener(change, fn);
  return () => { window.removeEventListener("storage", sync); window.removeEventListener(change, fn); };
}
function snapshot() {
  try { return localStorage.getItem(radarReadKey); } catch { return ""; }
}
function useRead() {
  const raw = useSyncExternalStore(subscribe, snapshot, () => null);
  return useMemo(() => parseRadarRead(raw), [raw]);
}

export function RadarNotice({ events, now }: Props) {
  const read = useRead();
  const rows = radarRows(events, now).filter(r => !read?.has(r.id));
  const checked = rows.filter(r => r.checked).length;
  return <div className={styles.reminder} aria-label="竞品预警提醒">
    <strong>竞品预警 · 近30天{read ? "未读 " + rows.length + " 条" : "阅读状态不可用"}</strong>
    <span>已核对 {checked} 条 · 待核 {rows.length - checked} 条</span>
    <Link prefetch={false} href="/?channel=venture&view=peers&facet=radar">查看竞品预警 →</Link>
  </div>;
}

export function Radar({ events, now, rivals, open, capital }: Props & {
  rivals: string[]; open: (name: string) => void; capital: (name: string) => void;
}) {
  const [days, setDays] = useState(30);
  const [kind, setKind] = useState("");
  const [mine, setMine] = useState(false);
  const [status, setStatus] = useState("");
  const [reading, setReading] = useState("");
  const [error, setError] = useState("");
  const [limit, setLimit] = useState(12);
  const read = useRead();
  const items = useMemo(() => radarRows(events, now, days, rivals), [events, now, days, rivals]);
  const subset = items.filter(r => (!mine || r.selected) && (!status || (status === "checked") === r.checked) &&
    (!read || !reading || (reading === "read") === read.has(r.id)));
  const rows = subset.filter(r => !kind || r.kind === kind);
  const checked = rows.filter(r => r.checked).length;
  const visible = rows.slice(0, limit);
  const unread = visible.filter(r => !read?.has(r.id));
  function mark(list: typeof rows, seen: boolean) {
    const current = parseRadarRead(snapshot());
    if (!current) { setError("无法读取已读记录，原记录已保留。"); return; }
    try { localStorage.setItem(radarReadKey, markRadarRead(current, list, seen)); }
    catch { setError("未保存，请检查浏览器存储权限和可用空间。"); return; }
    setError("");
    window.dispatchEvent(new Event(change));
  }
  return <section aria-label="竞品动态预警">
    <h3>竞品动态预警</h3>
    <p>先看已核对披露，再看待核线索。各组优先展示指定竞品，按融资、重点产品变化、其他动态排序。
      客户合作不代表新签合同。阅读标记仅存于当前浏览器，不改变候选池分级。</p>
    <div className={styles.filters} role="group" aria-label="预警范围">
      {[30, 90, 365].map(n => <button key={n} type="button" aria-pressed={days === n}
        onClick={() => { setDays(n); setLimit(12); }}>{n === 365 ? "近一年" : "近" + n + "天"}</button>)}
      <button type="button" aria-pressed={mine} onClick={() => { setMine(!mine); setLimit(12); }}>仅指定竞品</button>
      <select aria-label="预警核对状态" value={status} onChange={e => { setStatus(e.target.value); setLimit(12); }}>
        <option value="">全部状态</option><option value="checked">已核对披露</option><option value="pending">待核线索</option>
      </select>
      <select aria-label="阅读状态" disabled={!read} value={read ? reading : ""} onChange={e => { setReading(e.target.value); setLimit(12); }}>
        <option value="">全部阅读状态</option><option value="unread">未读</option><option value="read">已读</option>
      </select>
    </div>
    <div className={styles.filters} role="group" aria-label="预警类型">
      {[["", "全部"], ...Object.entries(radarKinds)].map(([key, label]) => <button key={key} type="button"
        aria-pressed={kind === key} onClick={() => { setKind(key); setLimit(12); }}>
        {label} {subset.filter(r => !key || r.kind === key).length}</button>)}
    </div>
    <div className={styles.examples}>
      <strong role="status">已核对 {checked} 条 · 待核 {rows.length - checked} 条
        {read && " · 未读 " + rows.filter(r => !read.has(r.id)).length + " 条"}</strong>
      {read && unread.length > 0 && <button type="button" className={styles.inline}
        onClick={() => mark(unread, true)}>将已显示的 {unread.length} 条未读标为已读</button>}
    </div>
    {(!read || error) && <p role="alert">{error || "无法读取已读记录，已暂停保存并保留原数据。"}</p>}
    <details className={styles.scan}><summary>查看预警规则</summary>
      <small>按北京时间和公开披露日筛选。融资优先查出资主体。产品标题涉及投放控制、效果衡量、收费、品牌或大版本变化时优先阅读。
        这些提示只说明复核方向，不判断影响大小。官网或媒体线索核对后会再次提醒。</small>
    </details>
    {!rows.length && <p>{mine && !rivals.length ? "尚未指定竞品。可在「企业与产品」中选择「列为直接竞品」。" :
      "当前条件下没有预警，可调整筛选范围查看其他记录。"}</p>}
    {visible.map(r => <article key={r.id} className={styles.signal}>
      <small><time dateTime={r.date}>{r.date}</time> · {radarKinds[r.kind]} · <strong>{r.checked ? r.origin : "待核 · " + r.origin}</strong>
        {r.selected && " · 指定竞品"}{read && !read.has(r.id) && <strong className={styles.hot}> · 未读</strong>}</small>
      <div><button className={styles.inline} type="button" onClick={() => open(r.name)}>{r.name} →</button>
        <a target="_blank" rel="noopener noreferrer" href={r.url}>{r.title} ↗</a></div>
      <small>{r.publisher} · {r.priority > 1 ? <strong className={styles.hot}>优先查看 · {r.reason}</strong> : r.reason}</small>
      <div>{!r.checked && "先核验原文和涉及主体，待确认后再跟进。"}{r.action}</div>
      <button type="button" className={styles.inline} onClick={() => capital(r.name)}>查看融资与股东 →</button>
      {read && <button type="button" className={styles.inline} onClick={() => mark([r], !read.has(r.id))}>
        {read.has(r.id) ? "标为未读" : "标为已读"}</button>}
    </article>)}
    {rows.length > limit && <button type="button" className={styles.more} onClick={() => setLimit(limit + 12)}>继续查看 · 还有 {rows.length - limit} 条</button>}
  </section>;
}
