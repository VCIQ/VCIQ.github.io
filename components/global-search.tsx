"use client";

import { Search } from "lucide-react";
import Link from "next/link";
import { SourceArticleLink } from "@/components/source-article-link";
import { useEffect, useMemo, useRef, useState } from "react";
import {
  SEARCH_TYPES, readSearchLocation, searchPath, searchTimeline,
  type ArticleSearchIndexPayload, type SearchLocation, type SearchRecord,
} from "@/lib/search-index";
import { normalizeSearchText, searchTextIncludesQuery } from "@/lib/search-normalization";
import styles from "./global-search.module.css";

const SEARCH_LIMIT = 30;
const EVENT_QUERY_MIN_LENGTH = 2;
const SEARCH_DEBOUNCE_MS = 120;

function normalizeQuery(value: string): string {
  return normalizeSearchText(value);
}

function parseArticleSearchIndex(value: unknown): ArticleSearchIndexPayload {
  if (!value || typeof value !== "object") throw new Error("事件搜索索引格式无效");
  const payload = value as Partial<ArticleSearchIndexPayload>;
  if (payload.schemaVersion !== 1 || !Array.isArray(payload.records)) {
    throw new Error("事件搜索索引缺少必要字段");
  }
  return payload as ArticleSearchIndexPayload;
}

function recordMatches(record: SearchRecord, query: string): boolean {
  return searchTextIncludesQuery(
    `${record.title} ${record.text} ${record.region}`,
    query,
  );
}

function uniqueRecords(records: SearchRecord[]): SearchRecord[] {
  const seen = new Set<string>();
  return records.filter((record) => {
    const key = `${record.type}\u0000${record.href}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

type Result = { record: SearchRecord; day?: string };

function ResultLink({ record, day }: Result) {
  const metadata = day
    ? record.text.split(" · ").filter((field) => field !== day).join(" · ")
    : record.text;
  const content = (
    <>
      <span>{record.type}</span>
      <div>
        {record.type === "事件" && (
          <div className={styles.date}>
            {day ? <time dateTime={day}>{day}</time> : "来源日期待核实"}
            {record.href.startsWith("/companies/") && "　·　查看公司档案"}
          </div>
        )}
        <h2>{record.title}</h2>
        {metadata && <p>{metadata}</p>}
      </div>
      <small>{record.region}</small>
    </>
  );

  if (/^https?:\/\//i.test(record.href)) {
    return (
      <SourceArticleLink href={record.href} fallbackAs="div">
        {content}
      </SourceArticleLink>
    );
  }

  if (!/^\/(?![\/\\])/u.test(record.href)) return <div>{content}</div>;
  return <Link href={record.href}>{content}</Link>;
}

function Results({ heading, rows }: { heading: string; rows: Result[] }) {
  const [limit, setLimit] = useState(SEARCH_LIMIT);
  if (!rows.length) return null;
  return (
    <section className={styles.section} aria-label={heading}>
      <h2>{heading} · {rows.length}</h2>
      <div className="search-results">
        {rows.slice(0, limit).map((item, index) => (
          <ResultLink {...item} key={`${item.record.href}-${index}`} />
        ))}
      </div>
      {rows.length > limit && (
        <button type="button" className={styles.more} onClick={() => setLimit((n) => n + SEARCH_LIMIT)}>
          继续查看{heading}（剩余 {rows.length - limit} 条）
        </button>
      )}
    </section>
  );
}

export function GlobalSearch({ staticRecords }: { staticRecords: SearchRecord[] }) {
  const [location, setLocation] = useState<SearchLocation | null>(null);
  const { query, type } = location ?? { query: "", type: "全部" };
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [eventRecords, setEventRecords] = useState<SearchRecord[]>([]);
  const [eventStatus, setEventStatus] = useState<"idle" | "ready" | "error">("idle");
  const eventLoadStarted = useRef(false);

  // Read the browser URL only after static export has hydrated. Do not let the
  // initial empty render overwrite a deep link, or add a history entry per key.
  useEffect(() => {
    const restore = () => setLocation(readSearchLocation(window.location.search));
    const initial = window.setTimeout(restore, 0);
    window.addEventListener("popstate", restore);
    return () => {
      window.clearTimeout(initial);
      window.removeEventListener("popstate", restore);
    };
  }, []);

  function updateLocation(next: SearchLocation) {
    setLocation(next);
    window.history.replaceState(window.history.state, "", searchPath(window.location.href, next));
  }

  useEffect(() => {
    const timer = window.setTimeout(
      () => setDebouncedQuery(normalizeQuery(query)),
      SEARCH_DEBOUNCE_MS,
    );
    return () => window.clearTimeout(timer);
  }, [query]);

  const normalized = normalizeQuery(query);
  const settled = normalized === debouncedQuery;
  const includesEvents = type === "全部" || type === "事件";
  const needsMoreText = includesEvents && normalized.length < EVENT_QUERY_MIN_LENGTH;
  const shouldLoadEvents = settled && includesEvents && !needsMoreText;

  useEffect(() => {
    if (
      !shouldLoadEvents ||
      eventStatus !== "idle" ||
      eventLoadStarted.current
    ) {
      return;
    }
    eventLoadStarted.current = true;
    void fetch("/data/article_search_index.json", { cache: "default" })
      .then((response) => {
        if (!response.ok) throw new Error(`事件搜索索引返回 ${response.status}`);
        return response.json();
      })
      .then((value) => {
        const payload = parseArticleSearchIndex(value);
        setEventRecords(payload.records);
        setEventStatus("ready");
      })
      .catch(() => {
        eventLoadStarted.current = false;
        setEventStatus("error");
      });
  }, [eventStatus, shouldLoadEvents]);

  const { objects, events } = useMemo(() => {
    if (!debouncedQuery || !settled) return { objects: [], events: [] };
    const staticMatches = staticRecords.filter(
      (item) =>
        (type === "全部" || item.type === type) &&
        recordMatches(item, debouncedQuery),
    );
    const dynamicMatches =
      shouldLoadEvents
        ? eventRecords.filter((item) => recordMatches(item, debouncedQuery))
        : [];
    return {
      objects: uniqueRecords(staticMatches).map((record) => ({ record })),
      events: searchTimeline(dynamicMatches),
    };
  }, [debouncedQuery, eventRecords, staticRecords, type, settled, shouldLoadEvents]);

  const waitingForEvents = shouldLoadEvents && eventStatus === "idle";

  return (
    <div className="search-workspace">
      <div className="global-search-box">
        <Search size={22} />
        <input
          autoFocus
          value={query}
          type="search"
          onChange={(event) => updateLocation({ query: event.target.value, type })}
          placeholder="搜索核心技术、赛道、人物、公司或证据资料"
          aria-label="全局搜索关键词"
        />
      </div>
      <div className={`search-types ${styles.filters}`} role="group" aria-label="结果类型">
        {SEARCH_TYPES.map((item) => (
          <button
            type="button"
            aria-pressed={type === item}
            className={type === item ? "active" : ""}
            onClick={() => updateLocation({ query, type: item })}
            key={item}
          >
            {item}
          </button>
        ))}
      </div>
      {location && !normalized && (
        <div className="search-guide">
          <strong>从四类研究对象开始</strong>
          <p>试试推理芯片、具身智能、某位创始人或一家核心公司。</p>
        </div>
      )}
      {normalized && (
        <p className={styles.summary} role="status">
          “{query.trim()}” · {type}
          {!settled && " · 正在检索…"}
          {settled && needsMoreText && " · 输入至少 2 个字符可检索事件"}
          {waitingForEvents && " · 正在加载事件索引…"}
          {shouldLoadEvents && eventStatus === "ready" && ` · 相关事件记录 ${events.length} 条`}
        </p>
      )}
      {eventStatus === "error" && shouldLoadEvents ? (
        <div className={styles.summary} role="status">
          <strong>事件索引暂时不可用</strong>
          <p>核心对象和辅助资料仍可正常搜索。</p>
          <button type="button" className={styles.more} onClick={() => setEventStatus("idle")}>
            重新加载事件
          </button>
        </div>
      ) : null}
      {normalized && settled && !objects.length && !events.length &&
       (!includesEvents || (shouldLoadEvents && eventStatus === "ready")) && (
        <div className="empty-state">
          <Search size={22} />
          <strong>{type === "全部" ? "当前索引中没有匹配记录" : "当前类型没有匹配记录"}</strong>
          <p>可尝试公司全称或简称。未检索到报道不代表没有公开披露。</p>
          {type !== "全部" && (
            <button type="button" className={styles.more} onClick={() => updateLocation({ query, type: "全部" })}>
              搜索全部类型
            </button>
          )}
        </div>
      )}
      <Results key={`objects-${type}-${debouncedQuery}`} heading="研究对象与资料" rows={objects} />
      <Results key={`events-${type}-${debouncedQuery}`} heading="相关报道时间轴" rows={events} />
    </div>
  );
}
