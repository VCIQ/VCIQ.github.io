export type SearchRecordType = "技术" | "赛道" | "人物" | "公司" | "资料" | "事件";

export type SearchRecord = {
  type: SearchRecordType;
  title: string;
  text: string;
  href: string;
  region: string;
};

export type ArticleSearchIndexPayload = {
  schemaVersion: 1;
  generatedAt: string;
  recordCount: number;
  records: SearchRecord[];
};

type CompactArticleSearchRecord = Omit<SearchRecord, "type"> & {
  type?: "事件";
};

type CompactArticleSearchIndexPayload = Omit<ArticleSearchIndexPayload, "records"> & {
  records: CompactArticleSearchRecord[];
};

export function parseArticleSearchIndex(value: unknown): ArticleSearchIndexPayload {
  if (!value || typeof value !== "object") throw new Error("事件搜索索引格式无效");
  const payload = value as Partial<CompactArticleSearchIndexPayload>;
  if (payload.schemaVersion !== 1 || !Array.isArray(payload.records)) {
    throw new Error("事件搜索索引缺少必要字段");
  }

  const records = payload.records.map((record) => {
    if (!record || typeof record !== "object") throw new Error("事件搜索记录格式无效");
    if (record.type !== undefined && record.type !== "事件") {
      throw new Error("事件搜索记录类型无效");
    }
    if (
      typeof record.title !== "string" ||
      typeof record.text !== "string" ||
      typeof record.href !== "string" ||
      typeof record.region !== "string"
    ) {
      throw new Error("事件搜索记录缺少必要字段");
    }
    return { ...record, type: "事件" as const };
  });

  return {
    schemaVersion: 1,
    generatedAt: typeof payload.generatedAt === "string" ? payload.generatedAt : "",
    recordCount: typeof payload.recordCount === "number" ? payload.recordCount : records.length,
    records,
  };
}

export const SEARCH_TYPES = ["全部", "技术", "赛道", "人物", "公司", "资料", "事件"] as const;
export type SearchLocation = { query: string; type: (typeof SEARCH_TYPES)[number] };

export function readSearchLocation(search: string): SearchLocation {
  const params = new URLSearchParams(search);
  const filter = params.get("type");
  return {
    query: params.get("q") ?? "",
    type: SEARCH_TYPES.find((item) => item === filter) ?? "全部",
  };
}

export function searchPath(href: string, { query, type }: SearchLocation): string {
  const url = new URL(href);
  if (query.trim()) url.searchParams.set("q", query);
  else url.searchParams.delete("q");
  if (type !== "全部") url.searchParams.set("type", type);
  else url.searchParams.delete("type");
  return url.pathname + url.search + url.hash;
}

// v1 encodes the publication day as a standalone metadata field. Never sort by a
// date mentioned in the headline or a phrase in the summary.
function publicationDay(text: string): string {
  const day = text.match(/(?:^| · )(\d{4}-\d{2}-\d{2})(?= · |$)/u)?.[1];
  if (!day) return "";
  const date = new Date(day);
  return Number.isFinite(date.getTime()) && date.toISOString().startsWith(day) ? day : "";
}

export function searchTimeline(records: SearchRecord[]) {
  const seen = new Set<string>();
  return records
    .map((record) => ({ record, day: publicationDay(record.text) }))
    .filter(({ record, day }) => {
      // A company profile is a shared destination for many distinct events.
      const key = record.href.startsWith("/companies/")
        ? JSON.stringify([record.href, record.title, day || record.text])
        : record.href;
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    })
    .sort((a, b) => b.day.localeCompare(a.day));
}
