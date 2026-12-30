"use client";

import { useState } from "react";
import type { VentureDirectory } from "@/lib/venture-directory";
import { abroad, byCompany, domestic, dossiers, factLabels, reviewed, type Dossier, type FactKey } from "@/lib/venture-intel";
import type { Signal } from "@/lib/venture-peer-events";
import { ventureWindow } from "@/lib/venture-network";
import type { Peer } from "@/lib/venture-peers";
import styles from "./venture-channel.module.css";

const categories = { 产品: "产品更新", 客户: "客户与合作", 融资: "融资", 团队: "团队变动" };
function NewsItem({ row, open }: { row: Signal; open?: (name: string) => void }) {
  return <div className={styles.signal}>
    <small><time>{row.date}</time> · {categories[row.kind]} · <strong>{row.origin}</strong></small>
    <div>{open && <button className={styles.inline} type="button" onClick={() => open(row.name)}>{row.name} →</button>}
      <a target="_blank" rel="noopener noreferrer" href={row.url}>{row.title} ↗</a></div>
    <small>{row.publisher}</small>
  </div>;
}

export function Signals({ data, events, open, now }: {
  data: VentureDirectory; events: Signal[]; open: (name: string) => void; now: number;
}) {
  const [days, period] = useState(90);
  const [who, company] = useState("");
  const [kind, category] = useState("");
  const [scope, filter] = useState("");
  const [limit, show] = useState(12);
  const window = ventureWindow(now, days);
  const sources = data.peerScans ?? [];
  const subset = events.filter(e => window.includes(e.date) && (!who || e.name === who) &&
    (!scope || (scope === "checked") === (e.origin === "已核对披露")));
  const rows = subset.filter(e => !kind || e.kind === kind);
  const checked = rows.filter(e => e.origin === "已核对披露").length;
  return <section aria-label="核心竞品动态">
    <h3>核心竞品动态</h3>
    <p>按公开披露日统计 {dossiers.length} 家企业的产品、客户合作、融资与人事变动。客户案例或合作不代表新签合同。
      官网及报道线索待核实，仅提示复核，不影响投资统计或候选评级。</p>
    <details className={styles.scan}>
      <summary>{sources.length ? "官网列表读取 " + sources.filter(s => s.ok).length + "/" + sources.length + " · " + data.lastScan :
        "官网专线等待首份归档"} · 查看覆盖范围</summary>
      <p>站内资讯和 RSS 随网站刷新。创投每日任务另读官网列表，读取失败时保留历史。下方数量为筛选和去重前读到的标题数。</p>
      {sources.map(s => <small key={s.publisher}>{s.publisher} · {s.ok ? "列表读取 " + s.count + " 条" : "本次未读到有效列表"}</small>)}
      <small>其余企业使用公开资料和站内报道。没有动态代表本期未收录，无法判断企业是否有新进展。</small>
    </details>
    <div className={styles.filters} role="group" aria-label="竞品动态范围">
      {[30, 90, 365].map(n => <button aria-pressed={days === n} type="button" key={n}
        onClick={() => { period(n); show(12); }}>{n === 365 ? "近一年" : "近" + n + "天"}</button>)}
      <select aria-label="选择追踪企业" value={who} onChange={e => { company(e.target.value); show(12); }}>
        <option value="">全部核心企业</option>{dossiers.map(d => <option key={d.name}>{d.name}</option>)}
      </select>
      <select aria-label="核对状态" value={scope} onChange={e => { filter(e.target.value); show(12); }}>
        <option value="">全部状态</option><option value="checked">已核对披露</option><option value="pending">待核线索</option>
      </select>
    </div>
    <div className={styles.filters}>
      {[["", "全部"], ...Object.entries(categories)].map(([id, label]) => <button key={id} type="button" aria-pressed={kind === id}
        onClick={() => { category(id); show(12); }}>{label} {subset.filter(e => !id || e.kind === id).length}</button>)}
    </div>
    <strong role="status">已核对 {checked} 条 · 待核 {rows.length - checked} 条</strong>
    <small>北京时间 {window.start} 至 {window.end} · 点击企业名称查阅画像，点击标题查看原文。</small>
    {rows.slice(0, limit).map(e => <NewsItem key={JSON.stringify([e.name, e.url, e.date, e.title])} row={e} open={open} />)}
    {!rows.length && <p>本期未收录符合条件的动态，可切换到近一年查看历史。</p>}
    {rows.length > limit && <button type="button" className={styles.more} onClick={() => show(limit + 12)}>继续查看 · 还有 {rows.length - limit} 条</button>}
  </section>;
}

export function Portrait({ name, peers, open, events, next }: {
  name: string; peers: Peer[]; open: (name: string) => void; events: Signal[]; next: (facet: string) => void;
}) {
  const doc = byCompany.get(name) ?? domestic[0];
  const p = peers.find(r => r.name === doc.name);
  const news = events.filter(r => r.name === doc.name);
  function choices(label: string, group: Dossier[]) {
    return <div className={styles.filters} role="group" aria-label={label + "核心竞品"}>
      <strong>{label}</strong>
      {group.map(d => <button key={d.name} type="button" onClick={() => open(d.name)}
        aria-pressed={doc.name === d.name}>{d.name}</button>)}
    </div>;
  }
  return <section aria-label="竞品深度画像">
    {choices("国内", domestic)}{choices("海外", abroad)}
    <div key={doc.name} className={styles.portrait}>
      <small>{p?.region} · 资料核对至 {reviewed} · {doc.sources.length} 个来源</small>
      <h3>{doc.name}{p?.product && p.name !== p.product && " · " + p.product}</h3>
      <div className={styles.intelFacts}>
        {(Object.keys(factLabels) as FactKey[]).map(k => {
          const [value, ...refs] = doc.facts[k];
          return <div key={k}><strong>{factLabels[k]}</strong><p>{value} {refs.map(i => {
            const source = doc.sources[i - 1];
            return <a key={i} href={source.url} title={source.label} aria-label={factLabels[k] + "来源 " + i + " " + source.label}
              target="_blank" rel="noopener noreferrer">[{i}] </a>;
          })}</p></div>;
        })}
      </div>
      <div className={styles.judgment}>
        <strong>潜在壁垒 · 分析判断</strong><p>{doc.hypothesis}</p>
        <strong>如何验证</strong><p>{doc.experiment}</p>
        <button type="button" className={styles.inline} onClick={() => next("matrix")}>与本项目对照 →</button>
      </div>
      <details><summary>原文与证据 · {doc.sources.length}</summary>
        {doc.sources.map((s, i) => <small key={s.url}><a href={s.url} target="_blank" rel="noopener noreferrer">[{i + 1}] {s.label} ↗</a></small>)}
      </details>
      <p>有日期的轮次投资方 · {p?.firms.join("、") || "待核"} </p>
      <div className={styles.filters}><button type="button" onClick={() => next("capital")}>查出资路径与关联候选 →</button></div>
      <strong>近一年动态 · {news.length}</strong>
      {news.map(e => <NewsItem key={JSON.stringify([e.date, e.url, e.title])} row={e} />)}
      <button type="button" className={styles.more} onClick={() => next("signals")}>浏览全部核心竞品动态 →</button>
    </div>
  </section>;
}
