import Link from "next/link";
import { SourceArticleLink } from "@/components/source-article-link";
import { collectionCountLabel, type CollectionCount, type PrelistingCollectionRow, type QualityReasonCounts } from "@/lib/prelisting-collection-summary";
import { loadPrelistingCollectionSummary, type CollectionReport } from "@/lib/prelisting-collection-summary-loader";
import { projectPrelistingCoverage } from "@/lib/prelisting-coverage-projection";
import styles from "./prelisting-collection-summary.module.css";

function SnapshotTime({ value }: { value: string | null }) {
  if (!value) return <>待核验</>;
  const format = (timeZone: string) => new Intl.DateTimeFormat("zh-CN", {
    timeZone, year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", hourCycle: "h23",
  }).format(new Date(value));
  return <time dateTime={value}>
    北京时间 {format("Asia/Shanghai")}
    <small>太平洋时间 {format("America/Los_Angeles")}</small>
  </time>;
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

function CompanyHistory({ row }: { row: PrelistingCollectionRow }) {
  if (row.snapshotRetained.value === null) return <small>收录情况待核验</small>;
  if (row.snapshotRetained.value === 0) return <small>主快照暂无文章</small>;
  if (!row.history.length) return <small>已收录，标题待核验</small>;
  return <details className={styles.history}>
    <summary aria-label={`查看${row.company}的近期原文`}>
      近期原文 · {row.history.length} 篇
    </summary>
    <ol>
      {row.history.map((item, index) => <li key={index}>
        <small>
          {item.date ? <time dateTime={item.date}>{item.date}</time> : "日期待核验"}
          {item.source && ` · ${item.source}`}
        </small>
        {item.href ? <SourceArticleLink href={item.href}>{item.title}</SourceArticleLink> : item.title}
      </li>)}
    </ol>
  </details>;
}

export function PrelistingCollectionSummary({ summary = loadPrelistingCollectionSummary() }: { summary?: CollectionReport } = {}) {
  const index = summary.indexCoverage;
  const coverage = projectPrelistingCoverage(summary);
  return <section className={styles.section} id="prelisting-collection-summary" aria-labelledby="prelisting-collection-heading">
    <div className={styles.heading}>
      <div><span>COLLECTION &amp; PUBLICATION</span><h2 id="prelisting-collection-heading">42家逐企业采集进度</h2></div>
      <p>点企业名进入公司档案或搜索，点索引篇数查看对应企业或赛道的原文。展开「近期原文」可查看主快照中最近的三篇文章。</p>
    </div>
    <dl className={styles.metrics}>
      <div><dt>跟踪企业</dt><dd>{summary.rows.length}<small> 家</small></dd></div>
      <div><dt>官网路线已接入</dt><dd>{summary.officialConnectedCount ?? "待核验"}<small> / 42</small></dd></div>
      <div><dt>45 天索引覆盖</dt><dd>{index ? <>{index.counts.size}<small> / 42 家 · {index.articleCount} 篇</small></> : "待核验"}</dd></div>
      <div><dt>主快照有文章</dt><dd>{summary.retainedCompanyCount ?? "待核验"}<small> / 42</small></dd></div>
      <div><dt>网页已逐企业核验</dt><dd>{summary.verifiedCompanyPages || "待核验"}{summary.verifiedCompanyPages > 0 && <small> / 42</small>}</dd></div>
      <div><dt>本轮最终保留覆盖</dt><dd>{coverage.currentRunLabel}</dd></div>
    </dl>
    <div className={styles.timestamps}>
      <span>当前快照<SnapshotTime value={summary.snapshotGeneratedAt} /></span>
      <span>本轮开始<SnapshotTime value={summary.batchObservedAt} /></span>
      <span>网页核验<SnapshotTime value={summary.displayObservedAt} /></span>
    </div>
    <p className={styles.notice}>
      45 天索引收录主快照中符合条件的文章和独立留存的文章。两者覆盖的企业可能重叠。
      {summary.snapshotState !== "matched"
        ? "本轮汇总与当前快照尚未完成一致性核验，采集与网页展示数暂记待核验。快照保留数按当前文章数据独立统计。"
        : summary.evidenceKind === "runtime-final-snapshot"
          ? "本轮计数来自最终快照对账。网页展示数取自独立的生产页面核验记录。"
          : "本轮结果与当前快照一致；网页展示数仅采用同一快照对应的逐企业页面核验。"}
    </p>
    <div className={styles.tableScroll} role="region" aria-label="42家企业采集进度，窄屏可横向滚动" tabIndex={0}>
      <table className={styles.table}>
        <caption>42家完整名单 · 窄屏可横向滚动 · ≥ 表示已确认下界</caption>
        <thead><tr>
          <th scope="col">企业</th><th scope="col">45 天索引</th><th scope="col">本轮发现</th><th scope="col">正文抓取成功</th>
          <th scope="col">解析候选</th><th scope="col">质量筛选移除</th><th scope="col">本轮最终保留</th><th scope="col">主快照全部保留</th>
          <th scope="col">主快照网页核验</th><th scope="col">状态 / 官网接入</th>
        </tr></thead>
        <tbody>{summary.rows.map((row) => <tr key={row.company} data-collection-company={row.company}>
          <th scope="row" className={styles.company} aria-label={row.company}>
            <Link href={row.href} prefetch={false}>{row.company}</Link>
            <small><Link href={`/technology/${row.trackSlug}/`} prefetch={false}>{row.trackName}</Link></small>
            <CompanyHistory row={row} />
          </th>
          <td className={styles.number}>
            {!index ? <span className={styles.unknown}>待核验</span> : index.counts.has(row.company)
              ? <Link prefetch={false} href={row.companySlug ? row.href : `/technology/${row.trackSlug}/`}
                  aria-label={`查看${row.company}的 ${index.counts.get(row.company)} 篇索引原文`}>{index.counts.get(row.company)} 篇</Link>
              : "0 篇"}
          </td>
          <Count count={row.discovered} /><Count count={row.fetched} /><Count count={row.parsed} />
          <QualityReasons reasons={row.qualityReasons} />
          <td className={`${styles.number} ${row.retained.kind === "unknown" ? styles.unknown : ""}`} title={row.retained.explanation}>
            <span>{collectionCountLabel(row.retained)}</span>
            <small title={row.retainedNew.explanation}>较上版新增 {collectionCountLabel(row.retainedNew)}</small>
          </td>
          <Count count={row.snapshotRetained} /><Count count={row.displayed} />
          <td className={styles.status}>
            <span className={`${styles.badge} ${row.status === "observed" ? styles.observed : ""}`}>{row.officialStatus}</span>
            {row.officialDetail && <small>{row.officialDetail}</small>}
          </td>
        </tr>)}</tbody>
      </table>
    </div>
    <div className={styles.notes}>
      <p>「较上版新增」统计本轮保留中未出现在采集前基线的文章，旧闻首次收录也会计入。主快照暂无文章时，可在「45 天索引」栏查找独立留存的原文。</p>
      <p>网页核验以公司档案或对应赛道页的实际展示为准。按名称搜索还会找到仅提及该企业的线索，统计留存时只计算归属明确的文章。</p>
      <p>质量筛选移除仅统计本轮首次在质量筛选阶段移除的候选身份；原因四类互斥，对账失败或缺少同一批次证据时显示待核验，而不是零。原因未知表示已确认移除但具体原因未核实。这些计数不代表误杀、最终发布结论或融资确证。同一候选可能归属于多家企业。</p>
      <p>本轮发现、抓取和解析按已接入来源的本轮尝试计数，同一事件可能被多个来源计入。发现范围限于本次扫描。证据不完整时显示下界，空白或失败索引显示待核验。</p>
      <p>本轮最终保留按候选与最终快照对账。主快照全部保留包含历史文章，仅按明确企业身份归属。网页显示须有对应企业页面的独立核验。官网更新日志的带日期条目单列说明。</p>
    </div>
  </section>;
}
