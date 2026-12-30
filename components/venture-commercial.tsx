"use client";

import { useState } from "react";
import { commercialRows, commercialSelection, filters, models } from "@/lib/venture-commercial";
import { reviewed } from "@/lib/venture-intel";
import styles from "./venture-channel.module.css";

type Row = typeof commercialRows[number];
const fields = {
  pricing: "收费方式", scale: "客户规模", paid: "付费规模",
  revenue: "收入", profit: "盈利情况", check: "建议验证",
};
const keys = Object.keys(fields) as (keyof typeof fields)[];
function Sources({ row }: { row: Row }) {
  return <div className={styles.names}>{row.sources.map(s =>
    <a href={s.url} key={s.url} target="_blank" rel="noopener noreferrer">{s.label} ↗</a>)}</div>;
}

export function Commercial({ open }: { open: (name: string) => void }) {
  const [region, setRegion] = useState("");
  const [model, setModel] = useState("");
  const [evidence, setEvidence] = useState<string>(filters[0]);
  const [selected, setSelected] = useState<string[]>([]);
  const rows = commercialSelection(region, model, evidence);
  const compare = commercialRows.filter(row => selected.includes(row.name));
  const remove = (name: string) => setSelected(names => names.filter(n => n !== name));
  return <section aria-label="竞品商业化评估">
    <h3>商业化评估</h3>
    <p>核对至 {reviewed}。先看收费对象和结算单位，再看有多少客户实际付费。集团收入、投放预算和单品销售额分别列示。资料不足处保留待核。</p>
    <div className={styles.filters} role="group" aria-label="商业化筛选">
      {["", "国内", "海外"].map(r =>
        <button key={r} type="button" aria-pressed={region === r} onClick={() => setRegion(r)}>{r || "全部地区"}</button>)}
      <select aria-label="商业模式" value={model} onChange={e => setModel(e.target.value)}>
        <option value="">全部模式</option>{models.map(m => <option key={m}>{m}</option>)}
      </select>
      <select aria-label="商业化证据" value={evidence} onChange={e => setEvidence(e.target.value)}>
        {filters.map(f => <option key={f}>{f}</option>)}
      </select>
      <button type="button" onClick={() => { setRegion(""); setModel(""); setEvidence(filters[0]); }}>重置筛选</button>
    </div>
    <p role="status">符合条件 {rows.length} 家 · 已选 {compare.length} / 3 家。勾选两至三家即可跨组对比，筛选时保留选择。</p>
    {compare.length > 0 && <div className={styles.filters} aria-label="已选企业" role="group">
      {compare.map(c => <button key={c.name} type="button" aria-label={"移除 " + c.name} onClick={() => remove(c.name)}>{c.name} ×</button>)}
    </div>}
    {compare.length >= 2 && <div className={styles.peerCompare} tabIndex={0} role="region" aria-label="商业化横向比较">
      <table className={compare.length === 3 ? styles.matrix : undefined}>
        <caption>商业化对比 · 小屏可左右滑动，金额按原币种与披露期展示</caption>
        <thead><tr><th scope="col">指标</th>{compare.map(r => <th key={r.name} scope="col">{r.name}</th>)}</tr></thead>
        <tbody>
          <tr><th scope="row">业务模式</th>{compare.map(r => <td key={r.name}><strong>{r.unit}</strong></td>)}</tr>
          {keys.map(k => <tr key={k}><th scope="row">{fields[k]}</th>{compare.map(r =>
            <td key={r.name}>{r[k] || "待核"}</td>)}</tr>)}
          <tr><th scope="row">原文</th>{compare.map(r => <td key={r.name}><Sources row={r} /></td>)}</tr>
        </tbody>
      </table>
    </div>}
    {!rows.length && <p>没有符合这组条件的企业。可重置筛选，查看其余企业的披露。</p>}
    <div className={styles.grid}>
      {rows.map(r => {
        const checked = selected.includes(r.name);
        return <article key={r.name}>
          <small>{r.region} · {r.model}</small>
          <h3>{r.name}</h3>
          <strong>{r.unit}</strong><p>{r.pricing}</p>
          <div className={styles.event}><strong>客户与付费</strong><p>{r.scale} {r.paid}</p></div>
          <div className={styles.event}><strong>收入与盈利</strong>
            <p>{r.revenue || "收入金额待核。"} {r.profit || "利润数据待核。"}</p></div>
          <div className={styles.judgment}><strong>建议验证</strong><p>{r.check}</p></div>
          <details><summary>查看原文 · {r.sources.length} 条</summary><Sources row={r} /></details>
          <div className={styles.filters}>
            <label><input type="checkbox" checked={checked} disabled={!checked && compare.length >= 3}
              aria-label={"对比 " + r.name} onChange={() => checked ? remove(r.name) : setSelected(names => [...names, r.name])} /> 对比</label>
            <button type="button" aria-label={"查看 " + r.name + " 画像"} onClick={() => open(r.name)}>查看画像 →</button>
          </div>
        </article>;
      })}
    </div>
  </section>;
}
