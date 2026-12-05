import Link from "next/link";
import snapshot from "@/config/prelisting_reviewed_events.json";
import { parsePrelistingReviewedEvents, reviewedEventPlatformLabel, reviewedEventPublicationLabel } from "@/lib/prelisting-reviewed-events";
import styles from "@/app/innovation-capital/page.module.css";

const events = parsePrelistingReviewedEvents(snapshot);

function observedTime(timestamp: string) {
  return new Intl.DateTimeFormat("zh-CN", {
    timeZone: "America/Los_Angeles", year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
  }).format(new Date(timestamp));
}

export function PrelistingReviewedEvents() {
  return <section className={styles.researchSection} id="reviewed-company-events" aria-labelledby="reviewed-company-events-heading">
    <div className={styles.sectionHeader}>
      <div><span>VERIFIED ORIGINAL SOURCES</span><h2 id="reviewed-company-events-heading">42家跟踪 · 跨平台原文核验</h2></div>
      <p>将官网披露与媒体原文对照，按原始事件日期归档。当前公开案例核对官网、媒体网站与微博，各来源的本轮首次核验时间单独记录。</p>
    </div>
    {events.map((event) => <article className={styles.methodSection} key={event.id} data-reviewed-event-id={event.id}>
      <small><time dateTime={event.eventDate}>{event.eventDate}</time> · {event.company} · 科研与产品进展</small>
      <h3>{event.title}</h3>
      <p>{event.summary}</p>
      <p><strong>同一事件 · 媒体转述</strong>：{event.relation.basis}</p>
      <div className={styles.methodGrid}>
        {event.sources.map((source) => <article key={source.id}>
          <small>{reviewedEventPlatformLabel(source.platform)}原文 · {source.publisher}</small>
          <h4>{source.title}</h4>
          <p>{reviewedEventPublicationLabel(source.publication)}</p>
          <p>本轮首次核验 <time dateTime={source.observedAt}>{observedTime(source.observedAt)}（太平洋时间）</time></p>
          <a href={source.url} target="_blank" rel="noreferrer">查看{reviewedEventPlatformLabel(source.platform)}原文 ↗</a>
        </article>)}
      </div>
      <p className={styles.scopeNote}>
        公开原文逐项核验 · 本轮首次发现 <time dateTime={event.firstObservedAt}>{observedTime(event.firstObservedAt)}（太平洋时间）</time>。
        该时间记录本轮发现，不改写原始发布日期；本案例不计入自动采集成功率。
      </p>
      <Link href={`/technology/${event.trackSlug}/`}>查看所属企业跟踪组 →</Link>
    </article>)}
  </section>;
}
