import { socialObservationLabel, socialPlatformLabel, socialPublicationDateLabel, socialPublicationsForArticle } from "@/lib/social-reviewed-publications";

export function SocialPublicationProvenance({article}: {article: unknown}) {
  const sources = socialPublicationsForArticle(article);
  if (!sources.length) return null;
  return <div aria-label="已审核媒体来源">
    {sources.map(row => <div key={row.releaseId} className="source-card">
      <a href={row.source.url} target="_blank" rel="noreferrer">{socialPlatformLabel(row.source.platform)} · {row.source.publisher} · 原文 ↗</a>
      <small>{socialPublicationDateLabel(row.source)}。
        {row.event.relationship === "same_event_restatement" ? "同事件转述；未认定独立佐证。" : "报道事件；原创关系未认定。"}
      </small>
      <small>首次发现 <time dateTime={row.firstSeenAt}>{socialObservationLabel(row.firstSeenAt)}</time>（美国太平洋时间）；
        {row.collection.method === "bounded_worker" ? "本次为自动限量采集" : "本次为操作员导入原文"}，
        {row.review.method === "human" ? "人工审核" : "已授权助手审核"}（{row.review.reviewedBy}）。
        审核时间 <time dateTime={row.review.reviewedAt}>{socialObservationLabel(row.review.reviewedAt)}</time>（美国太平洋时间）。
      </small>
    </div>)}
  </div>;
}
