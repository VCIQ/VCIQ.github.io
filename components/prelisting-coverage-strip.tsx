import Link from "next/link";
import type { PrelistingCoverageProjection } from "@/lib/prelisting-coverage-projection";
import styles from "./prelisting-coverage-strip.module.css";

export function PrelistingCoverageStrip({ coverage }: { coverage: PrelistingCoverageProjection }) {
  return <section className={styles.strip} aria-label="42家企业采集口径">
    <dl>
      <div><dt>本轮最终保留覆盖</dt><dd>{coverage.currentRunLabel}</dd></div>
      <div><dt>主快照有文章</dt><dd>{coverage.snapshotLabel}</dd></div>
      <div><dt>45 天索引覆盖</dt><dd>{coverage.indexLabel}</dd></div>
    </dl>
    <p>以上为已核验的站点快照统计，不是当前筛选结果或本轮研究变化。≥ 表示已确认下界。</p>
    <p>北京时间 · 当前快照 <time dateTime={coverage.snapshotGeneratedAt ?? undefined}>{coverage.snapshotTimeLabel}</time>
      {" · 本轮开始 "}<time dateTime={coverage.batchObservedAt ?? undefined}>{coverage.batchTimeLabel}</time>
      {" · "}<Link href="/innovation-capital/#prelisting-collection-summary" prefetch={false}>逐家核验及原文 →</Link>
    </p>
  </section>;
}
