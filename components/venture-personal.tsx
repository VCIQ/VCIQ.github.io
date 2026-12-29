"use client";

import Link from "next/link";
import { createContext, useContext, useMemo, useState, useSyncExternalStore } from "react";
import { ventureActivity } from "@/lib/venture-activity";
import { fitTracks, fitStages, type FitRow, ventureFit } from "@/lib/venture-fit";
import { VENTURE_WATCH_KEY, markVentureRead, parseVentureWatch, removeVentureWatch, toggleVentureWatch,
  ventureWatch, type VentureWatchState, type WatchEvent } from "@/lib/venture-watch";
import { PipelineButton } from "./venture-pipeline";
import styles from "./venture-channel.module.css";

const sync = "vciq:venture-watch";
function subscribe(refresh: () => void) {
  window.addEventListener("storage", refresh);
  window.addEventListener(sync, refresh);
  return () => {
    window.removeEventListener("storage", refresh);
    window.removeEventListener(sync, refresh);
  };
}
function snapshot() {
  try { return localStorage.getItem(VENTURE_WATCH_KEY) ?? ""; } catch { return null; }
}

type Inputs = Parameters<typeof ventureActivity>;
export function usePersonal(data: Inputs[0], news: Inputs[1], signals: Inputs[2], now: number) {
  const raw = useSyncExternalStore(subscribe, snapshot, () => "");
  const [failed, setFailed] = useState(false);
  const state = useMemo(() => parseVentureWatch(raw), [raw]);
  const profiles = useMemo(() => ventureActivity(data, news, signals, "").profiles, [data, news, signals]);
  const watch = useMemo(() => ventureWatch(profiles, state, now), [profiles, state, now]);
  function change(update: (s: VentureWatchState) => VentureWatchState) {
    try {
      const next = update(parseVentureWatch(localStorage.getItem(VENTURE_WATCH_KEY)));
      if (next.firms.length) localStorage.setItem(VENTURE_WATCH_KEY, JSON.stringify(next));
      else localStorage.removeItem(VENTURE_WATCH_KEY);
      setFailed(false);
      window.dispatchEvent(new Event(sync));
    } catch { setFailed(true); }
  }
  const toggle = (name: string) => {
    const firm = profiles.find(p => p.name === name);
    change(s => firm ? toggleVentureWatch(s, firm, now) : removeVentureWatch(s, name));
  };
  const read = (name: string, events: WatchEvent[]) =>
    change(s => markVentureRead(s, name, events.map(e => e.key)));
  const readSelection = (groups: Map<string, string[]>) => change(s => {
    let next = s;
    for (const [name, keys] of groups) next = markVentureRead(next, name, keys);
    return next;
  });
  return { ...watch, readSelection, failed: failed || raw === null, state, toggle, read };
}

type Personal = ReturnType<typeof usePersonal>;
export const WatchContext = createContext<Personal | null>(null);
export function Follow({ name }: { name: string }) {
  const personal = useContext(WatchContext);
  if (!personal) return null;
  const active = personal.state.firms.some(f => f.name === name);
  return <button type="button" className={styles.follow} aria-pressed={active}
    aria-label={(active ? "取消关注" : "关注") + name} onClick={() => personal.toggle(name)}>
    {active ? "已关注 · 取消" : "＋ 关注"}
  </button>;
}

const profile = (name: string) => "/?channel=venture&view=directory&q=" + encodeURIComponent(name);
export function WatchNotice({ open, onView }: { open: boolean; onView: (v: string) => void }) {
  const personal = useContext(WatchContext)!;
  const { failed, unread, missing, state, rows } = personal;
  return <>
    {failed && <p role="alert">当前浏览器无法保存关注或已读记录，请检查本地存储权限和可用空间。</p>}
    {!open && unread > 0 && <div role="status" className={styles.reminder}>
      <strong>{rows.filter(r => r.unread.length).length} 家关注机构有新动态</strong>
      <span>{rows.find(r => r.unread.length)?.firm.name} · 共 {unread} 条未读</span>
      <button type="button" onClick={() => onView("watch")}>查看未读 →</button>
    </div>}
    {open && <>
      <p>关注和已读记录只保存在本浏览器。关注前的记录默认已读。打开创投或页面更新时检查新增的募资、投资、投后动态和投资人观点，同一项目按关注机构分别提醒。</p>
      {state.firms.length > 0 && <button className={styles.inline} type="button"
        onClick={() => onView("weekly")}>查看关注周报 →</button>}
      {state.firms.length === 0 && <div className={styles.reminder}>
        <strong>还没有关注机构</strong>
        <span>从机构画像或赛道匹配里选择“＋ 关注”。</span>
        <button type="button" onClick={() => onView("fit")}>按赛道找机构 →</button>
      </div>}
      {missing.map(name => <div key={name} className={styles.reminder}>{name} 暂无档案
        <button type="button" onClick={() => personal.toggle(name)}>取消关注</button></div>)}
    </>}
  </>;
}

export function WatchCard({ row }: { row: Personal["rows"][number] }) {
  const personal = useContext(WatchContext)!;
  const { firm, events, unread } = row;
  const seen = events.filter(e => !unread.includes(e));
  const item = (e: WatchEvent, fresh = false) => <div key={e.key} className={styles.event}>
    <small>{fresh && <strong className={styles.urgent}>未读 · </strong>}{e.date} · {e.kind === "fund" ? "募资" : e.kind === "report" ? "机构动态" : "投资"}
      {" · "}{e.label} · {e.verified ? "已核对" : "线索"}</small>
    <a href={e.url} target="_blank" rel="noopener noreferrer">{e.title} ↗</a>
    <small>{e.publisher}</small>
  </div>;
  const count = unread.length ? 0 : 2;
  return <article>
    <Follow name={firm.name} />
    <small><strong>{unread.length ? unread.length + " 条未读" : "暂无未读"}</strong> · {events.length} 条记录</small>
    <h3><Link prefetch={false} href={profile(firm.name)}>{firm.name} →</Link></h3>
    <PipelineButton name={firm.name} />
    {unread.length > 0 && <button type="button" className={styles.inline}
      onClick={() => personal.read(firm.name, unread)}>将这家机构的 {unread.length} 条标为已读</button>}
    {unread.map(e => item(e, true))}
    {seen.slice(0, count).map(e => item(e))}
    {seen.length > count && <details><summary>再看 {seen.length - count} 条已读记录</summary>
      {seen.slice(count).map(e => item(e))}</details>}
    {!events.length && <p>有新的募资或投资消息时会在这里提醒。</p>}
  </article>;
}

export function fitSelection(facet: string) {
  const [topic, phase] = facet.split(".");
  return {
    track: fitTracks.some(t => t.id === topic) ? topic : "",
    stage: fitStages.some(s => s.id === phase) ? phase : "",
  };
}
export function FitFilters({ fit, facet, onFacet }: {
  fit: ReturnType<typeof ventureFit>; facet: string; onFacet: (f: string) => void;
}) {
  const { track, stage } = fitSelection(facet);
  const select = (t: string, s: string) => onFacet(s ? t + "." + s : t);
  return <>
    <p>{fit.window.start} 至 {fit.window.end}，按已核对的同赛道项目数排序。同一项目多轮只计一次。上方可搜细分方向、项目、机构或轮次。</p>
    <div className={styles.filters} role="group" aria-label="匹配赛道和阶段">
      <label>赛道 <select value={track} onChange={e => select(e.target.value, stage)}>
        <option value="">全部赛道</option>
        {fitTracks.map(t => <option key={t.id} value={t.id}>{t.label}</option>)}
      </select></label>
      <label>阶段 <select value={stage} onChange={e => select(track, e.target.value)}>
        <option value="">全部阶段</option>
        {fitStages.map(s => <option key={s.id} value={s.id}>{s.label}</option>)}
      </select></label>
      {(track || stage) && <button type="button" onClick={() => onFacet("")}>重置赛道和阶段</button>}
      <span role="status">有投资披露 {fit.verified.length} 家 · 仅画像匹配 {fit.profiles.length} 家</span>
    </div>
    <small className={styles.note}>同分时依次看近 30 天项目数、领投或独投项目数、最新披露日期。仅画像匹配指机构公开关注该方向，近 90 天未见相应投资样本。指定阶段时只看已披露项目。</small>
  </>;
}

export function FitCard({ row }: { row: FitRow }) {
  const { firm, profileOnly, events } = row;
  const event = (e: FitRow["events"][number]) =>
    <div key={JSON.stringify([e.url, e.title, e.round, e.date])} className={styles.event}>
      <a href={e.url} target="_blank" rel="noopener noreferrer">{e.title} ↗</a>
      <small>{[e.date, e.sector, e.round, e.role, e.publisher].filter(Boolean).join(" · ")}</small>
    </div>;
  const fund = firm.disclosures.find(d => d.kind === "fund");
  return <article>
    <Follow name={firm.name} />
    <small><strong>{profileOnly ? "仅画像匹配" : "已核对投资"}</strong> · {firm.region}</small>
    <h3><Link prefetch={false} href={profile(firm.name)}>{firm.name} →</Link></h3>
    <PipelineButton name={firm.name} />
    <p>{row.sectors.join(" · ")}</p>
    {profileOnly ? <small>暂未收录近 90 天该方向的已核对投资。</small> : <>
      <dl className={styles.metrics}>
        <div><dt>90 天项目</dt><dd>{row.projects}</dd></div>
        <div><dt>30 天项目</dt><dd>{row.recent}</dd></div>
        <div><dt>领投或独投</dt><dd>{row.leads}</dd></div>
      </dl>
      {events.slice(0, 2).map(event)}
      {events.length > 2 && <details><summary>再看 {events.length - 2} 轮</summary>{events.slice(2).map(event)}</details>}
    </>}
    {fund && <p>最近募资 · <a href={fund.url} target="_blank" rel="noopener noreferrer">{fund.title} ↗</a> · {fund.date}</p>}
  </article>;
}
