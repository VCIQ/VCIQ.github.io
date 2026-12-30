"use client";

import Link from "next/link";
import { capitalLink, holding } from "@/lib/venture-capital";
import { createContext, useContext, useMemo, useState, useSyncExternalStore } from "react";
import { emptyPool, parsePool, poolKey, venturePool, type Settings } from "@/lib/venture-pool";
import styles from "./venture-channel.module.css";

const change = "vciq:venture-ad-pool";
function subscribe(fn: () => void) {
  const sync = (event: StorageEvent) => { if (!event.key || event.key === poolKey) fn(); };
  window.addEventListener("storage", sync);
  window.addEventListener(change, fn);
  return () => { window.removeEventListener("storage", sync); window.removeEventListener(change, fn); };
}
function snapshot() {
  try { return localStorage.getItem(poolKey); } catch { return ""; }
}

export function usePool(profiles: Parameters<typeof venturePool>[0], contacts: Parameters<typeof venturePool>[1],
  now: number, entries: { name: string }[]) {
  const raw = useSyncExternalStore(subscribe, snapshot, () => null);
  const settings = useMemo(() => parsePool(raw), [raw]);
  const [error, setError] = useState("");
  function write(next: Settings, expected = raw) {
    const payload = JSON.stringify(next);
    if (!settings || !parsePool(payload)) {
      setError("未保存。竞品限 100 个，单个名称不超过 160 字，项目名限 60 字。");
      return false;
    }
    if (snapshot() !== expected) {
      setError("其他页面已更改候选池。请先复制草稿，再取消编辑并重新打开。");
      return false;
    }
    try { localStorage.setItem(poolKey, payload); }
    catch { setError("候选池保存失败，请检查浏览器存储权限和可用空间。"); return false; }
    setError("");
    window.dispatchEvent(new Event(change));
    return true;
  }
  const state = settings ?? emptyPool();
  return { ...venturePool(profiles, contacts, now, state, new Set(entries.map(e => e.name))),
    state, raw, write, available: !!settings, error: settings ? error :
      "无法读取本地候选池。已暂停个人分级与指定竞品核对，原数据不会被覆盖。" };
}

export const PoolContext = createContext<ReturnType<typeof usePool> | null>(null);
export function InvestmentAlert({ firm, compact = false }: { firm: string; compact?: boolean }) {
  const pool = useContext(PoolContext);
  const row = pool?.byFirm.get(firm);
  if (!row || !(row.direct.length || row.similar.length || row.exposure.length)) return null;
  const direct = row.paused;
  const deals = [...new Set([...row.direct, ...row.similar, ...row.coreDeals])];
  const confirmed = deals.length || row.paths.some(holding);
  return <aside className={styles.conflict} data-priority={direct ? "high" : "review"} aria-label="竞争性投资预警">
    <strong>{direct ? row.direct.length ? "投过指定竞品 · 暂缓披露" : "指定竞品有历史投资或持股 · 暂缓披露" :
      !confirmed ? "间接关系或线索 · 仅核对" : row.exposure.length ? "核心竞品有投资关联 · 待核对" : "自动投放业务相近 · 待核对"}</strong>
    <small>{direct ? "先核实信息隔离和经办团队，暂不发送完整 BP、客户名单和投放数据。" :
      !confirmed ? "仅核对基金及决策团队，不据此认定直接投资或调整等级。" :
      "先发脱敏简介，确认业务重叠和当前持股。历史投资不代表仍持有或存在冲突。"}</small>
    {deals.map(d => <small key={JSON.stringify([d.title, d.date, d.round, d.url, d.dealId])}>
      <a target="_blank" rel="noopener noreferrer" href={d.url}>{d.title} ↗</a>
      {" · "}{[d.round, d.role, d.date, direct && !row.direct.includes(d) && "非指定项目"].filter(Boolean).join(" · ")}
    </small>)}
    {row.paths.map(p => <small key={p.peer + p.kind}>
      <a href={p.refs[0]} target="_blank" rel="noopener noreferrer">{p.peer} · {p.kind} ↗</a> · {p.detail}
    </small>)}
    {row.exposure.map(peer => <small key={peer}>
      <Link href={capitalLink("peers", peer)} prefetch={false}>查 {peer} 的融资与股东 →</Link>
    </small>)}
    {!compact && <Link href="/?channel=venture&view=pool&facet=alerts" prefetch={false}>查看预警与竞品设置 →</Link>}
  </aside>;
}
