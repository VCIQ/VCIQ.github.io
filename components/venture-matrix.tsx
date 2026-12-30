"use client";

import { useState, useSyncExternalStore } from "react";
import { abroad, axes, axisKeys, blankAssessment, comparison, domestic, evidence, levels, parseAssessment,
  reviewKey, type Assessment, type Axis } from "@/lib/venture-intel";
import styles from "./venture-channel.module.css";

function read() {
  try { return localStorage.getItem(reviewKey); } catch { return ""; }
}
const changed = "vciq:venture-peer-review";
function subscribe(notify: () => void) {
  window.addEventListener("storage", notify);
  window.addEventListener(changed, notify);
  return () => { window.removeEventListener("storage", notify); window.removeEventListener(changed, notify); };
}

export function Matrix({ project, initial, open }: { project: string; initial: string; open: (name: string) => void }) {
  const raw = useSyncExternalStore(subscribe, read, () => null);
  const stored = parseAssessment(raw);
  const [draft, setDraft] = useState<{ base: string | null; value: Assessment } | null>(null);
  const [msg, announce] = useState("");
  const [international, setInternational] = useState(abroad.some(d => d.name === initial));
  const group = international ? abroad : domestic;
  const mine = draft?.value ?? stored ?? blankAssessment();
  function change(axis: Axis, updates: Partial<Assessment["rows"][Axis]>) {
    if (!draft) return;
    setDraft({ ...draft, value: { version: 1, rows: { ...mine.rows, [axis]: { ...mine.rows[axis], ...updates } } } });
    announce("");
  }
  function save() {
    if (!stored || !draft || !parseAssessment(JSON.stringify(draft.value))) return;
    if (draft.base !== read()) { announce("另一页面已更改评估，当前草稿未覆盖原记录。请先导出草稿。"); return; }
    try { localStorage.setItem(reviewKey, JSON.stringify(draft.value)); }
    catch { announce("保存失败，请检查浏览器存储权限。"); return; }
    window.dispatchEvent(new Event(changed));
    setDraft(null);
    announce("已保存到当前浏览器。");
  }
  async function preview(file: File) {
    try {
      const value = file.size <= 48000 ? parseAssessment(await file.text()) : null;
      if (!value) throw Error("invalid");
      setDraft({ base: raw, value });
      announce("导入预览，核对后点击保存才会替换本地评估。");
    } catch { announce("文件无法读取或格式不符，原记录保留。"); }
  }
  function download() {
    const url = URL.createObjectURL(new Blob([JSON.stringify(mine, null, 2)], { type: "application/json" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = "VCIQ-peer-review.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  return <section aria-label="差异化分析">
    <h3>{project || "本项目"} · 产品能力矩阵</h3>
    <p>点击企业名称查看画像，点击单元格查看依据。“待核”表示所查资料不足，不能推断对方没有这项能力。各公司的交付模式与指标口径不同。</p>
    <div className={styles.filters}>
      <button type="button" aria-pressed={!international} onClick={() => setInternational(false)}>国内对照组</button>
      <button type="button" aria-pressed={international} onClick={() => setInternational(true)}>海外对照组</button>
    </div>
    <div className={styles.peerCompare}>
      <table className={styles.matrix} aria-label="产品能力矩阵">
        <caption>已有公开证据的能力 · 小屏可左右滑动</caption>
        <thead><tr><th scope="col">对比能力</th><th scope="col">{project || "本项目"}</th>
          {group.map(d => <th key={d.name} scope="col"><button className={styles.inline} type="button"
            onClick={() => open(d.name)}>{d.name} →</button></th>)}</tr></thead>
        <tbody>{axisKeys.map(k => <tr key={k}>
          <th scope="row">{axes[k][0]}</th>
          <td><strong>{mine.rows[k].status}</strong></td>
          {group.map(d => {
            const item = evidence[d.name]?.[k];
            const src = item && d.sources[item[1] - 1];
            return <td key={d.name}>{src && item ? <a title={src.label} href={src.url} target="_blank"
              rel="noopener noreferrer">{item[0]} ↗</a> : "待核"}</td>;
          })}
        </tr>)}</tbody>
      </table>
    </div>
    <p>按企业公开产品与服务汇总。有效线索与付费均属深层转化，和实际履约仍有距离。店铺利润也无法直接说明广告带来的增量利润。</p>
    <small>本项目状态与备注仅保存在当前浏览器，不进入网址或公开资料。清除站点数据前请导出备份。导入只在本机读取文件。</small>
    {!stored && <p role="alert">无法读取原评估，已暂停保存，避免覆盖记录。</p>}
    <div className={styles.actions}>
      {stored && !draft && <>
        <button className={styles.inline} type="button" onClick={() => { setDraft({ base: raw, value: stored }); announce(""); }}>编辑本项目评估</button>
        <label className={styles.importer}>导入评估
          <input aria-label="导入评估" type="file" accept=".json,application/json" onChange={e => {
            const file = e.target.files?.[0]; e.target.value = ""; if (file) void preview(file);
          }} />
        </label>
      </>}
      {draft && <>
        <button type="button" className={styles.primary} onClick={save}>保存评估</button>
        <button type="button" className={styles.inline} onClick={() => { setDraft(null); announce("已取消，原评估保留。"); }}>取消编辑</button>
      </>}
      {stored && <button type="button" className={styles.inline} onClick={download}>{draft ? "导出草稿" : "导出评估"}</button>}
    </div>
    <p role="status">{msg}</p>
    <h3>差异判断与验证建议</h3>
    <small>若至少半数对照企业有公开证据，优先核对交付成本和能力缺口。其余方向优先做实验。以下为验证建议，不代表已经领先。</small>
    <div className={styles.grid}>
      {axisKeys.map(k => {
        const { count, finding, test } = comparison(k, group, mine);
        return <article key={k}>
          <small>{count}/{group.length} 家有依据 · {axes[k][0]}</small>
          <h3>{finding}</h3>
          {draft ? <div className={styles.editor}>
            <select aria-label={axes[k][0] + "状态"} value={mine.rows[k].status}
              onChange={e => change(k, { status: e.target.value as typeof levels[number] })}>
              {levels.map(s => <option key={s}>{s}</option>)}
            </select>
            <textarea rows={3} aria-label={axes[k][0] + "依据"} maxLength={360} autoComplete="off" spellCheck={false}
              value={mine.rows[k].note} placeholder="记录验收条件、证据和下一步" onChange={e => change(k, { note: e.target.value })} />
          </div> : <p className={styles.notes}>{mine.rows[k].status}{mine.rows[k].note && " · " + mine.rows[k].note}</p>}
          <div className={styles.event}>{test}</div>
        </article>;
      })}
    </div>
  </section>;
}
