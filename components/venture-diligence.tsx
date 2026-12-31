"use client";

import { diligenceBrief } from "@/lib/venture-diligence";
import type { VentureContact } from "@/lib/venture-contacts";
import type { PriorityItem } from "@/lib/venture-priority";
import styles from "./venture-channel.module.css";

export function DiligencePanel({ item, person }: { item: PriorityItem; person?: VentureContact }) {
  const brief = diligenceBrief(item, person);
  return <details className={styles.diligence}>
    <summary>投资机构模拟尽调 · {brief.questions.length} 个核心问题</summary>
    <p><strong>{brief.institution} · {brief.audience}</strong></p>
    {brief.focus.length > 0 && <p>公开关注方向：{brief.focus.join("、")}</p>}
    <p>{brief.caseLine}</p>
    <p>{brief.stageLine}</p>
    <div className={styles.diligenceGrid}>
      {brief.questions.map((q, index) => <article key={q.id}>
        <small>{String(index + 1).padStart(2, "0")} · {q.priority} · {q.theme}</small>
        <p><strong>模拟问题</strong>：{q.question}</p>
        <p><strong>投资人为什么问</strong>：{q.why}</p>
        <p><strong>答辩组织方式</strong>：{q.answerFrame}</p>
        <p><strong>需要准备的证据</strong></p>
        <ul>{q.evidence.map(e => <li key={e}>{e}</li>)}</ul>
      </article>)}
    </div>
    <p className={styles.diligenceCaution}>{brief.caution}</p>
  </details>;
}
