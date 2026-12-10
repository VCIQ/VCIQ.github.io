import Link from "next/link";
import { collectionCountLabel, type CollectionCount, type PrelistingCollectionView, type QualityReasonCounts } from "@/lib/prelisting-collection-summary";
import { loadPrelistingCollectionSummary } from "@/lib/prelisting-collection-summary-loader";
import styles from "./prelisting-collection-summary.module.css";

function SnapshotTime({ value }: { value: string | null }) {
  if (!value) return <>待核验</>;
  const formatted = new Intl.DateTimeFormat("zh-CN", {
    timeZone: "America/Los_Angeles", year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  }).format(new Date(value));
  return <time dateTime={value}>{formatted}</time>;
}

function Count({ count }: { count: CollectionCount }) {
  return <td className={`${styles.number} ${count.kind === "unknown" ? styles.unknown : ""}`} title={count.explanation}>
    <span>{collectionCountLabel(count)}</span>
  </td>;
}

function QualityReasons({ reasons }: { reasons: QualityReasonCounts | null }) {
  if (reasons === null) return <td className={styles.unknown} title="缺少同一快照的完整质量原因对账">待核验</td>;
  return <td className={styles.quality}>
    <strong>{reasons.total.toLocaleString("zh-CN")}</strong>
    <small>仅低分 {reasons.belowMinimumOnlyCount} · 仅不相关 {reasons.irrelevantOnlyCount}</small>
    <small>两者兼有 {reasons.bothCount} · 原因未知 {reasons.unknownCount}</small>
  </td>;
}

export function PrelistingCollectionSummary({ summary = loadPrelistingCollectionSummary() }: { summary?: PrelistingCollectionView } = {}) {
  return <section className={styles.section} id="prelisting-collection-summary" aria-labelledby="prelisting-collection-heading">
    <div className={styles.heading}>
      <div><span>COLLECTION &amp; PUBLICATION</span><h2 id="prelisting-collection-heading">42家逐企业采集进度</h2></div>
      <p>沿发现、正文抓取、解析、最终保留与网页展示逐项核对，分别呈现本轮结果和当前快照的历史留存。</p>
    </div>
    <dl className={styles.metrics}>
      <div><dt>跟踪企业</dt><dd>{summary.rows.length}<small> 家</small></dd></div>
      <div><dt>官网路线已接入</dt><dd>{summary.officialConnectedCount ?? "待核验"}<small> / 42</small></dd></div>
      <div><dt>当前快照有文章</dt><dd>{summary.retainedCompanyCount ?? "待核验"}<small> / 42</small></dd></div>
      <div><dt>网页已逐企业核验</dt><dd>{summary.verifiedCompanyPages || "待核验"}{summary.verifiedCompanyPages > 0 && <small> / 42</small>}</dd></div>
    </dl>
    <div className={styles.timestamps}>
      <span>当前快照：<SnapshotTime value={summary.snapshotGeneratedAt} /></span>
      <span>本轮开始：<SnapshotTime value={summary.batchObservedAt} /></span>
      <span>网页核验：<SnapshotTime value={summary.displayObservedAt} /></span>
      <span>太平洋时间</span>
    </div>
    <p className={styles.notice}>
      {summary.snapshotState !== "matched"
        ? "本轮汇总与当前快照尚未完成一致性核验，采集与网页展示数暂记待核验。快照保留数按当前文章数据独立统计。"
        : summary.evidenceKind === "runtime-final-snapshot"
          ? "本轮计数来自最终快照对账；网页展示数采用独立的生产页面核验记录。"
          : "本轮结果与当前快照一致；网页展示数仅采用同一快照对应的逐企业页面核验。"}
    </p>
    <div className={styles.tableScroll} role="region" aria-label="42家企业采集进度，窄屏可横向滚动" tabIndex={0}>
      <table className={styles.table}>
        <caption>42家完整名单 · 窄屏可横向滚动 · ≥ 表示已确认下界</caption>
        <thead><tr>
          <th scope="col">企业</th><th scope="col">本轮发现</th><th scope="col">正文抓取成功</th>
          <th scope="col">解析候选</th><th scope="col">质量筛选移除</th><th scope="col">本轮最终保留</th><th scope="col">当前快照全部保留</th>
          <th scope="col">已验证网页显示</th><th scope="col">状态 / 官网接入</th>
        </tr></thead>
        <tbody>{summary.rows.map((row) => <tr key={row.company} data-collection-company={row.company}>
          <th scope="row" className={styles.company}><Link href={row.href}>{row.company}</Link><small>{row.trackName}</small></th>
          <Count count={row.discovered} /><Count count={row.fetched} /><Count count={row.parsed} />
          <QualityReasons reasons={row.qualityReasons} />
          <Count count={row.retained} /><Count count={row.snapshotRetained} /><Count count={row.displayed} />
          <td className={styles.status}>
            <span className={`${styles.badge} ${row.status === "observed" ? styles.observed : ""}`}>{row.officialStatus}</span>
            {row.officialDetail && <small>{row.officialDetail}</small>}
          </td>
        </tr>)}</tbody>
      </table>
    </div>
    <div className={styles.notes}>
      <p>质量筛选移除仅统计本轮首次在质量筛选阶段移除的候选身份；原因四类互斥，对账失败或缺少同一批次证据时显示待核验，而不是零。原因未知表示已确认移除但具体原因未核实。这些计数不代表误杀、最终发布结论或融资确证；同一候选可能归属于多家企业。</p>
      <p>本轮发现、抓取和解析按已接入来源的本轮尝试计数，同一事件可能被多个来源计入；发现范围限于本次扫描。证据不完整时显示下界，空白或失败索引显示待核验。</p>
      <p>本轮最终保留按候选与最终快照对账；当前快照全部保留包含历史文章，仅按明确企业身份归属。网页显示须有对应企业页面的独立核验。官网更新日志的带日期条目单列说明。</p>
    </div>
  </section>;
}
