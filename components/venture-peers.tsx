"use client";

import Link from "next/link";
import { useContext, useMemo, useRef, useState } from "react";
import type { VentureDirectory } from "@/lib/venture-directory";
import type { LiveIntelligenceEvent } from "@/lib/use-articles";
import { byCompany, dossiers, factLabels } from "@/lib/venture-intel";
import { peerEvents } from "@/lib/venture-peer-events";
import { Portrait, Signals } from "./venture-intel";
import { Capital } from "./venture-capital";
import { Commercial } from "./venture-commercial";
import { Radar } from "./venture-radar";
import { Timeline } from "./venture-timeline";
import { capitalFacet, capitalName, capitalLink, asReported, holding } from "@/lib/venture-capital";
import { ventureWindow } from "@/lib/venture-network";
import { Matrix } from "./venture-matrix";
import { projectRoles, type VentureContact } from "@/lib/venture-contacts";
import type { FitRow } from "@/lib/venture-fit";
import { matchesPeer, peerAreas, peerDirectory, peerSearch, type Peer } from "@/lib/venture-peers";
import { PoolContext } from "./venture-alerts";
import styles from "./venture-channel.module.css";

const reader = (view: string, name: string) => "/?channel=venture&view=" + view + "&q=" + encodeURIComponent(name);
const selected = (p: Peer, names: string[]) => names.some(n => matchesPeer(p.aliases, n));
const preview = (p: Peer) => p.firms.slice(0, 3).join("、") + (p.firms.length > 3 ? "等 " + p.firms.length + " 家" : "");
const buyingExamples = ["LeapMind Growth", "深演智能", "易点天下"];

function Compare({ rows, remove }: { rows: Peer[]; remove: (p: Peer) => void }) {
  return <div className={styles.peerCompare}>
    <table aria-label="产品对比">
      <caption>产品对比 · 小屏可左右滑动查看</caption>
      <thead><tr><th scope="col">对比项</th>{rows.map(p => <th scope="col" key={p.name}>
        <a href={p.url} target="_blank" rel="noopener noreferrer">{p.name} ↗</a>
        <button type="button" className={styles.inline} onClick={() => remove(p)} aria-label={"移除对比 · " + p.name}>移除</button>
      </th>)}</tr></thead>
      <tbody>
        <tr><th scope="row">产品</th>{rows.map(p => <td key={p.name}>{p.product || p.name}</td>)}</tr>
        {Object.entries(peerAreas).filter(([key]) => rows.some(p => p.areas.some(a => a === key))).map(([key, label]) =>
          <tr key={key}><th scope="row">{label}</th>{rows.map(p => <td key={p.name}>
            {p.areas.some(a => a === key) ? <strong>有依据</strong> : "未标注"}</td>)}</tr>)}
        <tr><th scope="row">主要用途</th>{rows.map(p => <td key={p.name}>{p.detail}</td>)}</tr>
        {rows.some(p => byCompany.has(p.name)) && (["customer", "model", "pricing", "technology", "team", "proof"] as const).map(k =>
          <tr key={k}><th scope="row">{factLabels[k]}</th>{rows.map(p => {
            const doc = byCompany.get(p.name);
            return <td key={p.name}>{doc ? <>{doc.facts[k][0]} {doc.facts[k].slice(1).map(i =>
              <a key={i} href={doc.sources[Number(i) - 1].url} target="_blank" rel="noopener noreferrer">[{i}] </a>)}</> : "暂未核对"}</td>;
          })}</tr>)}
        <tr><th scope="row">投资方</th>{rows.map(p => <td key={p.name}>{p.firms.join("、") || "暂未收录"}</td>)}</tr>
        <tr><th scope="row">关联人物</th>{rows.map(p => <td key={p.name}>{p.people.map(c => c.name).join("、") || "暂未收录"}</td>)}</tr>
      </tbody>
    </table>
    <small>未标注表示现有材料未作标记，不能据此判断产品缺少这项能力。买方及控股方不计入投资方。</small>
  </div>;
}

function PeerCard({ row: p, compared, full, toggle, open, historical }: {
  row: Peer; historical: boolean; compared: boolean; full: boolean; toggle: () => void; open: (name: string) => void;
}) {
  const { state, write, available } = useContext(PoolContext)!;
  const marked = selected(p, state.rivals);
  function mark() {
    const rivals = marked ? state.rivals.filter(n => !matchesPeer(p.aliases, n)) : [...state.rivals, p.name];
    write({ ...state, rivals });
  }
  return <article>
    <small>{p.region} · {p.kind}{marked && <strong className={styles.rivalFlag}> · 已指定竞品</strong>}</small>
    <h3><a href={p.url} target="_blank" rel="noopener noreferrer">{p.name} ↗</a></h3>
    {p.product && !p.name.includes(p.product) && <strong>{p.product}</strong>}
    <div className={styles.rankReasons}>{p.areas.map(a => <span key={a}>{peerAreas[a]}</span>)}</div>
    <p>{p.detail}</p>
    <small><a href={p.url} target="_blank" rel="noopener noreferrer">{p.publisher} · 原文 ↗</a></small>
    {p.acquisitions.map(d => <div key={d.id} className={styles.event}>
      <small>{d.date} · {d.kind} · {d.buyer}{d.stake && " · " + d.stake}</small>
      <a href={d.url} target="_blank" rel="noopener noreferrer">交易公告 ↗</a>
      {d.confirmation && <> · <a href={d.confirmation} target="_blank" rel="noopener noreferrer">
        {d.confirmationLabel || "补充披露"} ↗</a></>}
    </div>)}
    {p.rounds.length ? <details className={styles.event}>
      <summary>{p.rounds.length} 轮融资 · {preview(p)}</summary>
      {p.rounds.map(({ deal, firms }) => <div key={deal.dealId ?? JSON.stringify([deal.url, deal.round])} className={styles.event}>
        <a href={deal.url} target="_blank" rel="noopener noreferrer">
          {deal.date} · {deal.round || "未披露轮次"}{deal.roundAmount && " · " + deal.roundAmount} ↗</a>
        <div className={styles.names}>{[...firms].map(([name, role]) =>
          <Link key={name} prefetch={false} href={reader("directory", name)}>{name} · {role}</Link>)}</div>
      </div>)}
    </details> : <small className={styles.event}>暂无日期明确的融资记录。{historical && "另有历史投资或股东记录。"}</small>}
    {p.people.length > 0 && <details>
      <summary>相关投资人 · {p.people.length} 人</summary>
      {p.people.map(c => c.project && <div className={styles.event} key={JSON.stringify([c.firm, c.name])}>
        <Link prefetch={false} href={reader("contacts", c.name)}>{c.name} · {c.firm} →</Link>
        <small>{projectRoles[c.project.evidence]} · <a href={c.project.url} target="_blank" rel="noopener noreferrer">
          {c.project.relation} ↗</a></small>
      </div>)}
    </details>}
    <div className={styles.actions}>
      {byCompany.has(p.name) && <button type="button" className={styles.inline} onClick={() => open(p.name)}>深度画像 →</button>}
      {byCompany.has(p.name) && <Link prefetch={false} href={capitalLink("peers", p.name)}>融资与股东 →</Link>}
      <button className={styles.inline} type="button" disabled={!compared && full} aria-pressed={compared}
        onClick={toggle}>{compared ? "取消对比" : "加入对比"}</button>
      <button className={styles.inline} type="button" disabled={!available} aria-pressed={marked} onClick={mark}>
        {marked ? "取消竞品指定" : "列为直接竞品"}</button>
    </div>
    {marked && <small role="status">{p.firms.length || historical ? "已联动预警，相关机构暂缓披露。" : "已在本地记录，待补投资证据。"}</small>}
  </article>;
}

export function PeerPanel({ profiles, contacts, data, news, dismissed, now, facet, onFacet }: {
  profiles: FitRow["firm"][]; contacts: VentureContact[]; data: VentureDirectory;
  news: readonly LiveIntelligenceEvent[]; dismissed?: readonly string[];
  now: number; facet: string; onFacet: (id: string) => void;
}) {
  const { state } = useContext(PoolContext)!;
  const { acquisitions } = data;
  const all = useMemo(() => peerDirectory(profiles, contacts, acquisitions, now), [profiles, contacts, acquisitions, now]);
  const [name, setName] = useState(dossiers[0].name);
  const panel = useRef<HTMLElement>(null);
  const focus = capitalName(facet);
  const mode = focus ? "capital" : ["profiles", "signals", "matrix", "capital", "timeline", "commercial", "radar"].includes(facet) ? facet : "";
  const events = useMemo(() => mode === "profiles" || mode === "signals" || mode === "radar" || mode === "timeline" ?
    peerEvents(all, { ...data, peerItems: data.peerItems?.filter(s => !s.eventKey || !dismissed?.includes(s.eventKey)) }, news, now)
    : [], [all, data, news, now, mode, dismissed]);
  function change(mode: string) {
    onFacet(mode);
    panel.current?.scrollIntoView({ block: "start" });
  }
  function capital(id: string) { setName(id); change(capitalFacet(id)); }
  function open(id: string) { setName(id); if (mode !== "profiles") change("profiles"); }
  const [query, setQuery] = useState("");
  const [region, setRegion] = useState("");
  const [scope, setScope] = useState("");
  const [limit, setLimit] = useState(12);
  const [picks, setPicks] = useState<string[]>([]);
  const historical = new Set(asReported(ventureWindow(now).end).filter(holding).map(h => h.peer));
  const chosen = picks.flatMap(n => all.filter(p => p.name === n));
  const active = Object.hasOwn(peerAreas, facet) ? facet : "";
  const marked = all.filter(p => selected(p, state.rivals));
  const filtered = all.filter(p => (!region || p.region === region) && peerSearch(p, query) &&
    (!scope || (scope === "mine" ? marked.includes(p) : scope === "funded" ? p.rounds.length :
      scope === "core" ? byCompany.has(p.name) :
      scope === "combo" ? p.areas.includes("buying") && p.areas.includes("agent") : p.kind === scope)));
  const rows = filtered.filter(p => !active || p.areas.some(a => a === active));
  function toggle(p: Peer) {
    setPicks(list => list.includes(p.name) ? list.filter(n => n !== p.name) : list.length < 3 ? [...list, p.name] : list);
  }
  function reset() { setRegion(""); setQuery(""); setScope(""); setLimit(12); onFacet(""); }
  return <section ref={panel} className={styles.matcher} aria-label="AI4广告竞品库">
    <h2>{state.name && state.name + " · "}AI4广告竞品库</h2>
    <div className={styles.subnav} role="group" aria-label="竞品研究">
      {[["", "企业与产品"], ["profiles", "深度画像 " + dossiers.length], ["capital", "融资与股东穿透"], ["timeline", "融资时间轴"], ["commercial", "商业化评估"], ["radar", "竞品预警"], ["signals", "竞品动态"], ["matrix", "差异化分析"]].map(([id, title]) =>
        <button type="button" key={id} onClick={() => change(id)} aria-pressed={mode === id}>{title}</button>)}
    </div>
    {mode === "capital" ? <Capital peers={all} name={focus ?? name} now={now} choose={capital} open={open} /> :
      mode === "timeline" ? <Timeline peers={all} events={events} now={now} capital={capital} /> :
      mode === "commercial" ? <Commercial open={open} /> :
      mode === "radar" ? <Radar events={events} now={now} rivals={state.rivals} open={open} capital={capital} /> :
      mode === "profiles" ? <Portrait name={name} peers={all} open={open} events={events} next={key => key === "capital" ? capital(name) : change(key)} /> :
      mode === "signals" ? <Signals data={data} events={events} open={open} now={now} /> :
      mode === "matrix" ? <Matrix project={state.name} initial={name} open={open} /> : <>
    <p>{all.length} 个企业或品牌条目 · {all.filter(p => p.rounds.length).length} 家有日期明确的融资 ·
      {" "}{new Set(all.flatMap(p => p.firms)).size} 家轮次投资方。地区按产品业务归类，多项能力可重叠。</p>
    <div className={styles.reminder}>
      <strong>已指定 {marked.length} 个竞品</strong>
      <span>只在当前浏览器保存。指定后，投过该项目的机构将转入 C 级。取消后恢复原分级。</span>
      <Link prefetch={false} href="/?channel=venture&view=pool&facet=alerts">查看竞争性投资预警 →</Link>
    </div>
    <div className={styles.filters} role="group" aria-label="按产品能力筛选">
      {[["", "全部"], ...Object.entries(peerAreas)].map(([key, label]) =>
        <button key={key} type="button" aria-pressed={active === key} onClick={() => { onFacet(key); setLimit(12); }}>
          {label} {filtered.filter(p => !key || p.areas.some(a => a === key)).length}</button>)}
    </div>
    <div className={styles.filters}>
      <input className={styles.privateSearch} aria-label="搜索竞品库" placeholder="搜公司、产品、投资机构或投资人" autoComplete="off"
        type="search" spellCheck={false} value={query} onChange={e => { setQuery(e.target.value); setLimit(12); }} />
      <select aria-label="竞品地区" value={region} onChange={e => { setRegion(e.target.value); setLimit(12); }}>
        <option value="">全部地区</option><option>国内</option><option>海外</option>
      </select>
      <select aria-label="竞品范围" value={scope} onChange={e => { setScope(e.target.value); setLimit(12); }}>
        <option value="">全部条目</option><option value="core">有深度画像</option>
        <option value="combo">投放与智能体兼有</option><option value="mine">我指定的竞品</option>
        <option value="funded">有已核对融资</option><option>工具商</option><option>平台</option><option>服务商</option><option>控股与收购</option>
      </select>
      <button type="button" onClick={reset}>清空筛选</button><span role="status">{rows.length} 条</span>
    </div>
    <div className={styles.examples}>
      <strong>产品对比 {chosen.length}/3</strong>
      {!chosen.length && buyingExamples.every(name => all.some(p => p.name === name)) &&
        <button type="button" className={styles.inline} onClick={() => setPicks(buyingExamples)}>
          对比国内投放产品 · Halo（原 GrowthGPT）、深演智能、易点天下
        </button>}
      {chosen.map(p => <button type="button" key={p.name} onClick={() => toggle(p)} className={styles.inline}
        aria-label={"取消选择 · " + p.name}>{p.name} ×</button>)}
      {chosen.length === 1 && <span>再选一个条目即可比较，可跨筛选保留。</span>}
      {chosen.length > 0 && <button type="button" className={styles.inline} onClick={() => setPicks([])}>清空对比</button>}
    </div>
    {chosen.length >= 2 && <Compare rows={chosen} remove={toggle} />}
    {!rows.length && <p>当前条件下没有记录，可清空筛选再查。</p>}
    <div className={styles.grid}>
      {rows.slice(0, limit).map(p => <PeerCard key={p.name} row={p} historical={historical.has(p.name)} compared={picks.includes(p.name)}
        full={chosen.length === 3} toggle={() => toggle(p)} open={open} />)}
    </div>
    {rows.length > limit && <button type="button" className={styles.more} onClick={() => setLimit(n => n + 12)}>
      继续查看 · 还有 {rows.length - limit} 条</button>}
    </>}
  </section>;
}
