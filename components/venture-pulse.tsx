"use client";

import { useState } from "react";
import type { Entry } from "@/lib/venture-pipeline";
import type { Pulse } from "@/lib/venture-pulse";
import { withEvidence } from "@/lib/venture-followup";
import styles from "./venture-channel.module.css";

export function PulseCard({ pulse, base, draft, onDraft }: {
  pulse?: Pulse; base: Entry; draft: Entry | null; onDraft: (next: Entry) => void;
}) {
  const [error, setError] = useState("");
  if (!pulse?.latest) return null;
  const current = draft ?? base;
  const canPlan = !pulse.blocked && !pulse.risk && (!base.updated || pulse.fresh) &&
    !["暂缓", "已完成", "不再跟进"].includes(current.step);
  return <section className={styles.pulse} aria-label={base.name + "机构动态"}>
    <strong>{pulse.fresh ? "上次保存后有新披露" : "近 90 天机构动态"}</strong>
    {pulse.events.map(event => <div key={event.key}>
      <time>{event.date}</time> · <a href={event.url} target="_blank" rel="noopener noreferrer">{event.title} ↗</a>
      <small>{[event.label, event.sector, event.publisher].filter(Boolean).join(" · ")}</small>
    </div>)}
    <p><strong>{pulse.action}</strong>　{pulse.reason}</p>
    {canPlan && <>
      {pulse.next && !current.next && <small>建议时间 · {pulse.next.replace("T", " ")}（北京）</small>}
      <button type="button" className={styles.inline} onClick={() => {
        const next = withEvidence(current, pulse);
        if (next === current) { setError("备注空间不足，原有内容已保留。"); return; }
        setError("");
        onDraft(next);
      }}>将最新动态带入跟进草稿</button>
      <small role="status">{error || (draft?.notes.includes(pulse.latest.url)
        ? "已带入草稿，请确认后保存。" : "附最新一条原文，保留已有排期。")}</small>
    </>}
  </section>;
}
