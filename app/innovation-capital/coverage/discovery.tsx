import { readFileSync } from "node:fs";
import { join } from "node:path";
import { discoveryReceipt } from "@/lib/innovation-discovery-receipt";
import styles from "./coverage.module.css";

function loadReceipt() {
  try {
    return discoveryReceipt(JSON.parse(readFileSync(join(process.cwd(), "public/data/articles.json"), "utf8")));
  } catch {
    return discoveryReceipt(null);
  }
}

function beijing(value: string | null) {
  if (!value) return "待核验";
  return new Intl.DateTimeFormat("zh-CN", { timeZone: "Asia/Shanghai", dateStyle: "medium",
    timeStyle: "short", hourCycle: "h23" }).format(new Date(value));
}

export function DiscoverySummary() {
  const { rows, total, attemptAt, snapshotAt, matched, urls, domains, unresolved } = loadReceipt();
  return <section id="innovation-discovery" className={styles.methodology}
    aria-labelledby="innovation-discovery-heading" style={{ scrollMarginTop: "96px" }}>
    <h2 id="innovation-discovery-heading">科创资本 · 四路发现</h2>
    <p>发现时间 {beijing(attemptAt)} · 资料快照 {beijing(snapshotAt)}，均为北京时间。</p>
    <aside className={styles.methodNote}>
      <strong>{total
        ? <>扫描 {total.scanned} 条 · 初步采纳 {total.accepted} 条 · 最终发布 {total.publishedCount} 条</>
        : "四路合计待核验，暂缺同一轮次的完整记录"}</strong>
      <p>{total && <>进入统计的 {total.candidateCount} 条候选中，重复 {total.duplicateCount} 条，非重复淘汰 {total.droppedCount} 条，暂缓 {total.withheldCount} 条。</>}
        每路独立计数，其他渠道的发布另计。非重复淘汰只表示候选未入选，具体原因需核对逐条审核记录。</p>
    </aside>
    <div className={styles.methodSteps}>
      {rows.map(({name, result}) => <article key={name}>
        <h3>{name}</h3>
        {result ? <>
          {!total && <p>北京时间 {beijing(result.at)}</p>}
          <p>扫描 {result.metrics.scanned} · 初步采纳 {result.metrics.accepted} · 发布 {result.metrics.publishedCount}</p>
          <p>候选 {result.metrics.candidateCount} · 重复 {result.metrics.duplicateCount} · 非重复淘汰 {result.metrics.droppedCount} · 暂缓 {result.metrics.withheldCount}</p>
        </> : <p>明细待核验</p>}
      </article>)}
    </div>
    <p>全站快照中，科创资本匹配 {matched ?? "待核验"} 条，含历史留存与其他渠道。
      不同原文链接 {urls ?? "待核验"}，按域名归并的来源估算 {domains ?? "待核验"}，发布方未识别的文章 {unresolved ?? "待核验"}。
      同一机构可以使用多个域名，不能据此认定独立交叉验证。</p>
    <a href="/innovation-capital/#prelisting-collection-summary">按企业查看留存与原文 →</a>
  </section>;
}
