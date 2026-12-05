import { createHash } from "node:crypto";
import { z } from "zod";
import manifest from "@/config/social_reviewed_publications.json";
import tracking from "@/config/user_tracking.json";
import registry from "@/config/company_registry.json";
import { configuredPrelistingCompanies } from "@/lib/prelisting-collection-summary";

const text = (max = 500) => z.string().min(1).max(max).refine(value => value === value.trim()
  && !/[<>\u0000-\u001f\u007f]/u.test(value)
  && !/(?:\/(?:Users|home|workspace|tmp|private)\/|file:\/\/|(?:cookie|token|password|authorization)\s*[:=])/iu.test(value));
const hash = z.string().regex(/^[a-f0-9]{64}$/u).length(64);
const timestamp = z.iso.datetime({offset: true});
const labels = {wechat: "微信", xhs: "小红书", wb: "微博", bili: "B站", zhihu: "知乎"} as const;
const article = z.strictObject({
  id: text(), sourceId: text(), url: text(2048), title: text(), summarySha256: hash,
  publishedAt: z.iso.date(), company: text(), companySlug: z.string().regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/u).nullable(),
  sourceName: text(), sourcePlatform: text(), sourceLevel: text(),
  sourceRole: z.enum(["primary", "corroboration", "discovery"]), evidenceGrade: z.enum(["A", "B", "C", "D"]),
});
const record = z.strictObject({
  releaseId: hash, mode: z.enum(["article", "related_source"]), article,
  trackSlug: z.enum(["track-jq5v2n", "track-6l9y0y"]),
  source: z.strictObject({
    platform: z.enum(["wechat", "xhs", "wb", "bili", "zhihu"]), url: text(2048), title: text(220),
    titleOrigin: z.enum(["upstream", "derived"]), publisher: text(200), publishedAt: text(80),
    publishedPrecision: z.enum(["day", "second"]), publishedAtRaw: text(100),
  }),
  firstSeenAt: timestamp,
  collection: z.strictObject({method: z.enum(["bounded_worker", "operator_html"]),
    provider: z.enum(["sogou-weixin", "bing-rss", "public-wechat-index", "mediacrawler", "operator-html"]),
    observedAt: timestamp, batchSha256: hash, firstSeenBatchSha256: hash, receiptSha256: hash}),
  review: z.strictObject({method: z.enum(["human", "project_authorized_assistant"]), reviewedBy: text(100),
    reviewedAt: timestamp, sourceCheckedAt: timestamp, evidenceSha256: hash}),
  event: z.strictObject({date: z.iso.date(), relationship: z.enum(["originality_unresolved", "same_event_restatement"])}),
});
type SocialPublication = z.infer<typeof record>;
const snapshot = z.strictObject({schemaVersion: z.literal(1), kind: z.literal("social-reviewed-publications"),
  records: z.array(record).max(500)});

function platformUrl(platform: SocialPublication["source"]["platform"], raw: string): boolean {
  try {
    const url = new URL(raw);
    if (url.protocol !== "https:" || url.username || url.password || url.port || url.hash || /[\s\\]/u.test(raw)) return false;
    if (platform === "wechat") {
      if (url.hostname !== "mp.weixin.qq.com") return false;
      if (/^\/s\/[a-zA-Z0-9_-]{1,200}$/u.test(url.pathname)) return !url.search;
      const keys = [...url.searchParams.keys()];
      return url.pathname === "/s" && keys.join(",") === "__biz,mid,idx"
        && /^[a-zA-Z0-9+/=_-]{1,200}$/u.test(url.searchParams.get("__biz") ?? "")
        && /^\d+$/u.test(url.searchParams.get("mid") ?? "") && /^\d+$/u.test(url.searchParams.get("idx") ?? "");
    }
    if (url.search) return false;
    if (platform === "xhs") return url.hostname === "www.xiaohongshu.com" && /^\/explore\/[a-fA-F0-9]{24}$/u.test(url.pathname);
    if (platform === "wb") return url.hostname === "m.weibo.cn" && /^\/detail\/[1-9][0-9]{5,39}$/u.test(url.pathname);
    if (platform === "bili") return url.hostname === "www.bilibili.com" && /^\/video\/(?:av[1-9][0-9]{0,39}|BV[a-zA-Z0-9]{10})$/u.test(url.pathname);
    return url.hostname === "zhuanlan.zhihu.com" && /^\/p\/[1-9][0-9]*$/u.test(url.pathname)
      || url.hostname === "www.zhihu.com" && /^\/(?:question\/[1-9][0-9]*\/answer\/[1-9][0-9]*|zvideo\/[1-9][0-9]*)$/u.test(url.pathname);
  } catch { return false; }
}

function publicationField(source: SocialPublication["source"]): boolean {
  const raw = source.publishedAtRaw;
  if (/^[0-9]{10}(?:[0-9]{3})?$/u.test(raw)) return source.publishedPrecision === "second"
    && Number(raw) * (raw.length === 10 ? 1000 : 1) === Date.parse(source.publishedAt);
  const match = /^(\d{4})[-年/.](\d{1,2})[-月/.](\d{1,2})(?:日)?(?:[ T](\d{2}):(\d{2})(?::(\d{2})(\.\d{1,6})?)?(Z|[+-]\d{2}:\d{2})?)?$/u.exec(raw);
  if (!match) return false;
  const [, year, month, day, hour, minute, second, fraction, zone] = match;
  const date = `${year}-${month.padStart(2, "0")}-${day.padStart(2, "0")}`;
  if (!z.iso.date().safeParse(date).success || ((source.publishedPrecision === "day" || !zone)
    && date !== source.publishedAt.slice(0, 10))) return false;
  const clock = `${date}T${hour}:${minute}:${second ?? "00"}${fraction ?? ""}`;
  if (hour && !timestamp.safeParse(`${clock}${zone ?? "Z"}`).success) return false;
  return source.publishedPrecision === "day" || Boolean(hour && (zone
    ? Date.parse(`${clock}${zone}`) === Date.parse(source.publishedAt)
    : Date.parse(`${clock}Z`) === Date.parse(source.publishedAt.replace(/(?:Z|[+-]\d{2}:\d{2})$/u, "Z"))));
}

export function parseSocialReviewedPublications(input: unknown): SocialPublication[] {
  const rows = snapshot.parse(input).records;
  const companies = configuredPrelistingCompanies(tracking, registry);
  const ids = new Set<string>(); const urls = new Set<string>();
  for (const row of rows) {
    const source = row.source;
    const validDate = source.publishedPrecision === "day" ? z.iso.date().safeParse(source.publishedAt).success
      : timestamp.safeParse(source.publishedAt).success;
    if (ids.has(row.releaseId) || urls.has(source.url) || !platformUrl(source.platform, source.url) || !validDate || !publicationField(source)
      || companies.filter(c => c.company === row.article.company && c.companySlug === row.article.companySlug
        && c.trackSlug === row.trackSlug).length !== 1
      || (row.mode === "related_source") !== (row.event.relationship === "same_event_restatement")
      || (row.collection.method === "operator_html") !== (row.collection.provider === "operator-html")
      || (source.platform === "wechat") !== (row.collection.provider !== "mediacrawler")
      || Date.parse(row.firstSeenAt) > Date.parse(row.collection.observedAt)
      || Date.parse(row.collection.observedAt) > Date.parse(row.review.sourceCheckedAt)
      || Date.parse(row.review.sourceCheckedAt) > Date.parse(row.review.reviewedAt)
      || (source.publishedPrecision === "day"
        ? source.publishedAt > new Date(Date.parse(row.review.sourceCheckedAt) + 14 * 3_600_000).toISOString().slice(0, 10)
        : Date.parse(source.publishedAt) > Date.parse(row.review.sourceCheckedAt))
      || row.event.date > source.publishedAt.slice(0, 10)) throw new Error("Invalid social publication evidence");
    if (row.mode === "article" && (!row.article.id.startsWith("social-reviewed-")
      || row.article.sourceId !== `user-source-social-reviewed-${source.platform}`
      || row.article.url !== source.url || row.article.title !== source.title
      || row.article.publishedAt !== source.publishedAt.slice(0, 10)
      || row.article.sourceName !== source.publisher || row.article.sourcePlatform !== labels[source.platform]
      || row.article.sourceLevel !== "待交叉验证" || row.article.sourceRole !== "discovery" || row.article.evidenceGrade !== "D"))
      throw new Error("Invalid social publication article binding");
    ids.add(row.releaseId); urls.add(source.url);
  }
  return rows;
}

const asRecord = (value: unknown): Record<string, unknown> => value !== null && typeof value === "object" && !Array.isArray(value)
  ? value as Record<string, unknown> : {};

/** Fail closed if a later crawl changed any reviewed material or identity. */
export function socialPublicationsForArticle(value: unknown, input: unknown = manifest): SocialPublication[] {
  const item = asRecord(value); const source = asRecord(item.source);
  const identity = {id: item.id, sourceId: item.sourceId, url: source.url, title: item.title,
    summarySha256: createHash("sha256").update(String(item.summary ?? "")).digest("hex"),
    publishedAt: item.publishedAt, company: item.company, companySlug: item.companySlug ?? null,
    sourceName: source.name, sourcePlatform: source.platform, sourceLevel: source.level,
    sourceRole: source.sourceRole ?? item.sourceRole, evidenceGrade: source.evidenceGrade};
  let rows: SocialPublication[];
  try { rows = parseSocialReviewedPublications(input); } catch { return []; }
  return rows.filter(row => Object.entries(row.article).every(([key, expected]) => identity[key as keyof typeof identity] === expected)
    && (row.mode === "article" ? !item.curated && Date.parse(String(item.firstSeenAt)) === Date.parse(row.firstSeenAt)
      : Array.isArray(item.relatedSources) && item.relatedSources.some(source => asRecord(source).url === row.source.url)));
}

export function socialPlatformLabel(platform: SocialPublication["source"]["platform"]) { return labels[platform]; }

/** A normalized offset does not establish the timezone of an unzoned source field. */
export function socialPublicationDateLabel(source: Pick<SocialPublication["source"],
  "publishedAt" | "publishedPrecision" | "publishedAtRaw">): string {
  const raw = source.publishedAtRaw;
  const epoch = /^[0-9]{10}(?:[0-9]{3})?$/u.test(raw);
  const explicitZone = epoch || /(?:Z|[+-]\d{2}:\d{2})$/u.test(raw);
  const rawLabel = epoch ? "原文时间戳" : source.publishedPrecision === "day" ? "原文日期字段"
    : explicitZone ? "原文发布时间" : "原文时间字段";
  const zoneNote = /\d{1,2}:\d{2}/u.test(raw) && !explicitZone ? "（时区未标明）" : "";
  return `${rawLabel} ${raw}${zoneNote}；归一化${source.publishedPrecision === "day" ? "发布日期" : "时间"} ${source.publishedAt.replace("T", " ")}`;
}

export function socialObservationLabel(value: string): string {
  return new Intl.DateTimeFormat("zh-CN", {timeZone: "America/Los_Angeles", year: "numeric", month: "2-digit",
    day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false}).format(new Date(value));
}
