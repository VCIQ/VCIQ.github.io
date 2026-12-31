"use client";

import { useMemo, useState, useSyncExternalStore } from "react";
import { diligenceBrief } from "@/lib/venture-diligence";
import type { VentureContact } from "@/lib/venture-contacts";
import type { PriorityItem } from "@/lib/venture-priority";
import styles from "./venture-channel.module.css";

const changed = "vciq:venture-diligence";
function subscribe(key: string, callback: () => void) {
  const sync = (event: StorageEvent) => { if (event.key === key || event.key === null) callback(); };
  window.addEventListener("storage", sync);
  window.addEventListener(changed, callback);
  return () => { window.removeEventListener("storage", sync); window.removeEventListener(changed, callback); };
}
function read(key: string) {
  try { return localStorage.getItem(key) ?? "{}"; } catch { return "{}"; }
}
function parse(raw: string): Record<string, string> {
  try {
    const value = JSON.parse(raw);
    return value && typeof value === "object" && !Array.isArray(value) &&
      Object.values(value).every(v => typeof v === "string") ? value : {};
  } catch { return {}; }
}

export function DiligencePanel({ item, person }: { item: PriorityItem; person?: VentureContact }) {
  const brief = diligenceBrief(item, person);
  const storageKey = "vciq.venture.diligence.v1:" + item.name + ":" + (person?.name ?? "institution");
  const raw = useSyncExternalStore(
    callback => subscribe(storageKey, callback),
    () => read(storageKey),
    () => "{}"
  );
  const drafts = useMemo(() => parse(raw), [raw]);
  const [status, setStatus] = useState("答辩草稿仅保存在当前浏览器。");
  const update = (id: string, value: string) => {
    try {
      localStorage.setItem(storageKey, JSON.stringify({ ...drafts, [id]: value }));
      window.dispatchEvent(new Event(changed));
      setStatus("已保存到当前浏览器，未上传、未发送。");
    } catch { setStatus("本机保存失败，请先复制草稿备份。"); }
  };
  const copy = async () => {
    const text = [
      brief.institution + " · 投资机构模拟尽调",
      brief.caseLine,
      ...brief.questions.map((q, i) => [
        (i + 1) + ". " + q.theme,
        "模拟问题：" + q.question,
        "答辩草稿：" + (drafts[q.id]?.trim() || "待补充"),
        "证据清单：" + q.evidence.join("；")
      ].join("\n")),
      brief.caution
    ].join("\n\n");
    try { await navigator.clipboard.writeText(text); setStatus("答辩准备稿已复制，未发送。"); }
    catch { setStatus("复制失败，请手动选择问题与草稿。"); }
  };
  return <details className={styles.diligence}>
    <summary>投资机构模拟尽调 · {brief.questions.length} 个核心问题</summary>
    <p><strong>{brief.institution} · {brief.audience}</strong></p>
    {brief.focus.length > 0 && <p>公开关注方向：{brief.focus.join("、")}</p>}
    <p>{brief.caseUrl ? <a href={brief.caseUrl} target="_blank" rel="noopener noreferrer">{brief.caseLine} ↗</a> : brief.caseLine}</p>
    <p>{brief.stageLine}</p>
    <div className={styles.diligenceGrid}>
      {brief.questions.map((q, index) => <article key={q.id}>
        <small>{String(index + 1).padStart(2, "0")} · {q.priority} · {q.theme}</small>
        <p><strong>模拟问题</strong>：{q.question}</p>
        <p><strong>投资人为什么问</strong>：{q.why}</p>
        <p><strong>答辩组织方式</strong>：{q.answerFrame}</p>
        <p><strong>需要准备的证据</strong></p>
        <ul>{q.evidence.map(e => <li key={e}>{e}</li>)}</ul>
        <label className={styles.diligenceAnswer}>智赢答辩草稿
          <textarea rows={4} maxLength={3000} value={drafts[q.id] ?? ""}
            placeholder="填写真实数据、口径、证据来源；尚无证据时标注“待验证”。"
            onChange={e => update(q.id, e.target.value)} />
        </label>
      </article>)}
    </div>
    <div className={styles.actions}>
      <button type="button" className={styles.inline} onClick={copy}>复制模拟尽调与答辩稿</button>
      <small role="status">{status}</small>
    </div>
    <p className={styles.diligenceCaution}>{brief.caution}</p>
  </details>;
}
