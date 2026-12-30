"use client";

import { dashboardData } from "@/lib/venture-dashboard";
import type { Entry } from "@/lib/venture-pipeline";
import styles from "./venture-dashboard.module.css";

const metrics = [
  ["active", "可推进"], ["overdue", "逾期待办"], ["unscheduled", "缺少排期"],
  ["stalled", "搁置满 7 天"], ["fresh", "有新动态"], ["blocked", "需先复核"],
];

export function ProgressDashboard({ entries, now, fresh, blocked, selected, onSelect }: {
  entries: Entry[]; now: number; fresh: ReadonlySet<string>; blocked: ReadonlySet<string>;
  selected: string; onSelect: (id: string) => void;
}) {
  const { dates, groups } = dashboardData(entries, now, fresh, blocked);
  const size = (id: string) => groups.get(id)?.size ?? 0;
  const peak = Math.max(1, ...dates.map(d => size(d.id)));
  const pick = (id: string) => ({
    "aria-pressed": selected === id,
    disabled: !size(id) && selected !== id,
    onClick: () => onSelect(selected === id ? "" : id),
  });
  return <section className={styles.dashboard} aria-label="融资跟进日程">
    <div className={styles.heading}>
      <strong>未来 7 天 · 北京时间</strong>
      {selected && <button type="button" onClick={() => onSelect("")}>清除日程筛选</button>}
    </div>
    {size("active") + size("blocked") === 0 ? <p>{entries.length === 0
      ? "在作战表保存首批提醒后，这里将按日期汇总跟进任务。"
      : "当前记录均已暂停或结束，暂无待跟进机构。"}</p> : <>
      <div className={styles.metrics} role="group" aria-label="按跟进任务筛选">
        {metrics.map(([id, label]) => <button type="button" key={id} {...pick(id)} data-group={id}>
          {label}<strong>{size(id)}</strong>
        </button>)}
      </div>
      <div className={styles.week} role="group" aria-label="按北京时间查看剩余排期">
        <button type="button" {...pick("week")}>七天排期<strong>{size("week")} 家</strong></button>
        {dates.map(({ id, weekday }, index) => <button key={id} type="button" {...pick(id)}
          aria-label={id + " " + (index ? "周" + weekday : "今天") + " 待跟进 " + size(id) + " 家"}>
          <span>{index ? "周" + weekday : "今天"}</span>
          <time dateTime={id}>{id.slice(5).replace("-", "/")}</time>
          <strong>{size(id)}</strong>
          <span className={styles.track} aria-hidden="true"><i style={{ width: (size(id) / peak * 100) + "%" }} /></span>
        </button>)}
      </div>
      <small>日程只列可推进机构。已过跟进时间的归入逾期，需复核的单列，暂缓和已结束的机构不计。搁置指未排期且至少 7 天未更新。新动态可与待办重叠。</small>
    </>}
  </section>;
}
