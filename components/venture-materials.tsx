"use client";

import type { MaterialPlan } from "@/lib/venture-materials";
import styles from "./venture-channel.module.css";

export function MaterialGuide({ plan, approved, onApprove }: {
  plan: MaterialPlan;
  approved: boolean;
  onApprove: (next: boolean) => void;
}) {
  return <section className={styles.event} aria-label="BP 披露范围">
    <strong aria-live="polite">材料建议 · {plan.version}</strong>
    <small>{plan.reason}</small>
    <small>{plan.allow}</small>
    <small>{plan.omit}</small>
    {plan.canApprove && <label>
      <input type="checkbox" checked={approved} onChange={event => onApprove(event.target.checked)} />
      我已核实本机构的收件人、竞品信息隔离、保密约定及可披露范围
    </label>}
    {plan.canApprove && <small>勾选只调整本机构的建议，不会发送文件。离开页面或修改跟进记录后需重新确认。</small>}
  </section>;
}
