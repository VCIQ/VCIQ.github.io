import { z } from "zod";

const publicText = (max: number) => z.string().min(1).max(max).refine((value) =>
  value === value.trim() && !/[<>\u0000-\u001f\u007f]/u.test(value));
const identifier = z.string().regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/u);
const utcTimestamp = z.iso.datetime();
const publication = z.discriminatedUnion("precision", [
  z.strictObject({
    precision: z.literal("day"), raw: publicText(60), publishedAt: z.iso.date(),
    basis: z.literal("original_page_explicit_date"),
  }),
  z.strictObject({
    precision: z.literal("month-day-minute"),
    raw: z.string().regex(/^(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01]) (?:[01][0-9]|2[0-3]):[0-5][0-9]$/u)
      .refine((value) => z.iso.date().safeParse(`2000-${value.slice(0, 5)}`).success),
    // A year inferred from the referenced event never becomes a source timestamp.
    publishedAt: z.null(), yearContext: z.number().int().min(2000).max(2100),
    yearContextBasis: z.literal("referenced-official-event"), basisSourceId: identifier,
  }),
]);

const source = z.strictObject({
  id: identifier,
  platform: z.enum(["official", "publisher_website", "weibo"]),
  role: z.enum(["issuer_original", "media_restatement"]),
  publisher: publicText(100), title: publicText(220), url: publicText(2048),
  publication, observedAt: utcTimestamp,
  evidence: z.strictObject({kind: z.literal("original_page_body"), basis: publicText(500)}),
}).superRefine((item, ctx) => {
  const valid = item.platform === "official"
    ? item.role === "issuer_original" && /^https:\/\/www\.neuroxess\.com\/news\/[a-z0-9-]+\/$/u.test(item.url)
    : item.platform === "publisher_website"
      ? item.role === "media_restatement" && /^https:\/\/www\.xkb\.com\.cn\/articleDetail\/[1-9][0-9]*$/u.test(item.url)
        && item.publication.precision === "day"
      : item.role === "media_restatement" && /^https:\/\/weibo\.com\/2\/detail\/[0-9]+$/u.test(item.url);
  if (!valid) ctx.addIssue({code: "custom", message: "Expected a reviewed original platform URL"});
  if (item.platform === "publisher_website" && item.publication.precision === "day") {
    const displayedDate = /^(\d{4}-\d{2}-\d{2})(?: (?:[01][0-9]|2[0-3]):[0-5][0-9])?$/u.exec(item.publication.raw);
    if (!displayedDate || displayedDate[1] !== item.publication.publishedAt)
      ctx.addIssue({code: "custom", message: "Publisher date must match its explicit page display"});
  }
});

const event = z.strictObject({
  id: identifier, company: publicText(100),
  trackSlug: z.enum(["track-jq5v2n", "track-6l9y0y"]),
  eventType: z.literal("research_product_progress"), eventDate: z.iso.date(),
  title: publicText(220), summary: publicText(700),
  firstObservedAt: utcTimestamp, observationScope: z.literal("this_review_run"),
  verificationMethod: z.literal("manual_public_sources"),
  review: z.strictObject({
    status: z.literal("reviewed"), reviewedAt: utcTimestamp,
    reviewedBy: z.literal("project-authorized-assistant"),
    scope: z.literal("same_event_source_comparison"),
  }),
  relation: z.strictObject({
    kind: z.literal("same_event_media_restatement"), originalSourceId: identifier,
    secondarySourceIds: z.array(identifier).min(1).max(5), basis: publicText(700),
  }),
  sources: z.array(source).min(2).max(6),
}).superRefine((item, ctx) => {
  const originals = item.sources.filter((row) => row.role === "issuer_original");
  const secondaries = item.sources.filter((row) => row.role === "media_restatement");
  const original = originals[0];
  const ids = new Set(item.sources.map((row) => row.id));
  const secondaryIds = new Set(item.relation.secondarySourceIds);
  const reject = (message: string) => ctx.addIssue({code: "custom", message});
  if (ids.size !== item.sources.length || new Set(item.sources.map((row) => row.url)).size !== ids.size)
    reject("Duplicate evidence source");
  if (originals.length !== 1 || !original || original.id !== item.relation.originalSourceId
      || original.publication.precision !== "day" || original.publication.publishedAt !== item.eventDate)
    reject("The event date must come from the named original source");
  if (secondaryIds.size !== item.relation.secondarySourceIds.length
      || secondaryIds.size !== secondaries.length || secondaries.some((row) => !secondaryIds.has(row.id)))
    reject("The same-event relationship must cover each secondary source exactly once");
  const firstObserved = Date.parse(item.firstObservedAt);
  if (Date.parse(item.review.reviewedAt) < firstObserved
      || firstObserved !== Math.min(...item.sources.map((row) => Date.parse(row.observedAt))))
    reject("First observation must be the actual earliest source observation in this review");
  for (const row of item.sources) {
    if (Date.parse(row.observedAt) > Date.parse(item.review.reviewedAt))
      reject("A source cannot be observed after its review");
    if (row.publication.precision === "day") {
      if (row.publication.publishedAt > row.observedAt.slice(0, 10)) reject("Source date follows observation");
    } else if (row.publication.basisSourceId !== item.relation.originalSourceId
        || row.publication.yearContext !== Number(item.eventDate.slice(0, 4))) {
      reject("Partial source dates must retain their explicit event-year context");
    }
  }
});

const snapshot = z.strictObject({schemaVersion: z.literal(1), events: z.array(event).max(100)})
  .refine((value) => new Set(value.events.map((row) => row.id)).size === value.events.length);

export function parsePrelistingReviewedEvents(input: unknown) {
  const result = snapshot.safeParse(input);
  if (!result.success) throw new Error("Invalid reviewed prelisting event snapshot");
  // Original event chronology is independent of discovery, review or deployment time.
  return result.data.events.sort((a, b) => b.eventDate.localeCompare(a.eventDate) || a.id.localeCompare(b.id));
}

export type PrelistingReviewedEvent = ReturnType<typeof parsePrelistingReviewedEvents>[number];

export function reviewedEventPlatformLabel(platform: PrelistingReviewedEvent["sources"][number]["platform"]) {
  const labels = {official: "官网", publisher_website: "媒体网站", weibo: "微博"} as const;
  return labels[platform];
}

export function reviewedEventPublicationLabel(value: PrelistingReviewedEvent["sources"][number]["publication"]) {
  if (value.precision === "day") {
    const date = `原文发布日期 ${value.publishedAt}`;
    return /^\d{4}-\d{2}-\d{2} (?:[01][0-9]|2[0-3]):[0-5][0-9]$/u.test(value.raw)
      ? `${date}；页面显示 ${value.raw}（时区未标明）` : date;
  }
  return `原文显示 ${value.raw}；年份未显示，时区未标明，${value.yearContext}年仅为所指事件的上下文`;
}
