import { admitHomepageEvents } from "../lib/homepage-publication-quality";
import { excludeDisplayedHomepageEvents, homepageMaterialUrl } from "../lib/homepage-event-identity";
import { isNonDurableWeChatArticleUrl } from "../lib/wechat-link-policy";
import { isReviewedRssArticle } from "../lib/reviewed-rss";
import type { LiveIntelligenceEvent } from "../lib/use-articles";

const channels = {
  index: ["精选", "每日选读"],
  tech: ["科创", "科创追踪"],
  business: ["商业", "商业研究"],
  reports: ["研究", "研究简报"],
  books: ["书库", "免费书库"],
} as const;
type Channel = keyof typeof channels;
type Story = LiveIntelligenceEvent;
export type Entry = { title: string; meta: string; href: string; note?: string; publisherPage?: string };
const pageSize = 6;

// The date on a day-only source is authoritative. Convert instants to UTC+8.
export function localTime(value: string): string {
  const ms = Date.parse(value);
  if (!Number.isFinite(ms)) return "";
  if (/^\d{4}-\d\d-\d\d$/.test(value)) return new Date(ms).toISOString().startsWith(value) ? value : "";
  return new Date(ms + 8 * 3600000).toISOString().slice(0, 16).replace("T", " ");
}

export function selectStories(rows: Story[], snapshot: string, days: number): Story[] {
  const date = localTime(snapshot).slice(0, 10);
  const first = Date.parse(date) - (days - 1) * 86400000;
  const sorted = admitHomepageEvents(rows).filter(row => {
    const stamp = localTime(row.publishedAt);
    return stamp && Date.parse(stamp.slice(0, 10)) >= first && stamp.slice(0, 10) <= date
      && (stamp.length === 10 || Date.parse(row.publishedAt) <= Date.parse(snapshot))
      && row.qualityStatus !== "低可信"
      && (row.source.level !== "待交叉验证" || isReviewedRssArticle(row))
      && !isNonDurableWeChatArticleUrl(row.source.url);
  }).sort((a, b) =>
    localTime(b.publishedAt).slice(0, 10).localeCompare(localTime(a.publishedAt).slice(0, 10))
    || b.importance - a.importance || b.publishedAt.localeCompare(a.publishedAt) || a.id.localeCompare(b.id));
  const titles = new Set<string>();
  return excludeDisplayedHomepageEvents(sorted, []).filter(item => {
    const key = item.title.normalize("NFKC").toLowerCase().replace(/[\s\p{P}]/gu, "");
    if (!key || titles.has(key)) return false;
    titles.add(key);
    return true;
  });
}

export function storyEntry(item: Story, label?: string): Entry {
  const credit = [item.source.name, item.source.level === "待交叉验证" ? "待交叉验证" : ""].filter(Boolean).join(" · ");
  return { title: item.title, href: item.source.url,
    meta: [label || item.sector, credit, localTime(item.publishedAt).slice(5, 10)].join(" · ") };
}

function plain(value: string) {
  return value.replace(/[\p{Cc}\u202a-\u202e\u2066-\u2069\s]+/gu, " ").trim();
}
export function escapeText(value: string): string {
  return plain(value).replaceAll("&","&amp;").replaceAll("<","&lt;").replaceAll(">","&gt;")
    .replaceAll('"',"&quot;").replaceAll("'","&#39;");
}

// Keep the original publisher query string, including signed WeChat links.
export function renderEntry(entry: Entry) {
  const { title, href, meta, note } = entry;
  if (!/^\/kindle\/[a-z0-9-]+\.html$/.test(href) &&
      (!/^https?:\/\//i.test(href) || !homepageMaterialUrl(href) || /[\s\p{Cc}]/u.test(href))) return "";
  const publisher = entry.publisherPage;
  const alternative = publisher && publisher !== href && /^https:\/\//i.test(publisher) &&
    homepageMaterialUrl(publisher) && !/[\s\p{Cc}]/u.test(publisher)
    ? `<a class="publisher" href="${escapeText(publisher)}">机构发布页</a>` : "";
  return `<a class="entry" href="${escapeText(href)}"><strong>${escapeText(title)}</strong>` +
    (note ? `<span class="note">${escapeText(note)}</span>` : "") +
    `<span class="meta">${escapeText(meta)}</span></a>` + alternative;
}

export function digest(rows: Entry[], date: string) {
  return "\uFEFF" + ["VCIQ 每日选读", date + "（北京时间）", "",
    ...rows.flatMap((r, i) => [String(i+1) + ". " + plain(r.title), plain(r.meta), ""]),
    "原文索引", ...rows.map((r, i) => String(i+1) + ". " + r.href), "",
    "https://vciq.github.io/kindle/", ""].join("\r\n");
}

// No script, web font, icon library, grid, flexbox or client-side history required.
const css = `
*{box-sizing:border-box}
body{margin:0 auto;padding:0 4%;max-width:810px;color:#111;background:#fff;font:20px/1.55 Arial,"Noto Sans CJK SC",sans-serif;word-wrap:break-word}
a{color:#111;text-decoration:none}
a:focus,a:hover{text-decoration:underline}
a:active{color:#fff;background:#111}
.mast,.tabs,.bar,.pager{display:table;width:100%;border-collapse:collapse}
.mast{padding:0;border-bottom:4px double #111}
.mast a,.mast span,.tabs a,.bar h1,.bar a,.pager a,.pager span{display:table-cell;vertical-align:middle}
.mast a{font:bold 1.87em/1.2 Georgia,"Times New Roman",serif;letter-spacing:-.055em;padding:.33em 0}
.mast b{font:normal .51em/1.4 "Songti SC",serif;letter-spacing:.06em;margin-left:.7em;vertical-align:middle}
.mast span{text-align:right;font-size:.73em;line-height:1.4}
.tabs,.pager{table-layout:fixed;text-align:center}
.tabs{border-bottom:1px solid #111}
.tabs a{font-weight:bold;padding:.58em 0}
.on{background:#111;color:white}
.bar h1{padding:.73em 0 .57em;font-size:1.06em;letter-spacing:.05em}
.bar a{font-size:.81em;text-align:right;text-decoration:underline}
.entry{display:block;border-top:1px solid #888;padding:.74em 0}
.entry strong,h1,h2,h3{font-family:"Songti SC","Noto Serif CJK SC",Georgia,serif;line-height:1.45}
.entry strong{display:block;font-size:1.13em}
.lead .entry{border-top:3px solid #111;padding:.85em 0}
.lead strong{font-size:1.38em;line-height:1.36}
.meta,.note{display:block;margin-top:.33em}
.meta,.foot{font-size:.8em;color:#333}
.note{font-size:.95em}
.publisher{display:inline-block;padding:.45em 1em .5em 0;font-size:.9em;text-decoration:underline}
.pager{margin:1em 0}
.pager a{border:1px solid #111;font-weight:bold;padding:.55em 0}
.foot{border-top:3px double #111;padding:1em 0 2em}
.foot a,.jump a{display:inline-block;text-decoration:underline;padding:.5em 1em .5em 0}
.foot a:last-child{float:right;padding-right:0}
h1{font-size:1.4em}h2{font-size:1.15em;border-top:2px solid #111;padding-top:.68em;margin:1em 0 .5em}
h3{font-size:1.03em;margin:1em 0 .25em}p{margin:.3em 0 1em}
.jump{font-size:.92em}
@media(min-width:560px){body{font-size:23px}}
@media(min-width:780px){body{font-size:25px;padding:0 32px}}
@media(max-width:390px){body{font-size:18px}.mast b{display:none}}
@media(max-width:310px){body{font-size:16px}}
`;

export function page(key: Channel, stamp: string, body: string, title: string = channels[key][1]) {
  const nav = (Object.keys(channels) as Channel[]).map(k =>
    `<a href="${pageLink(k)}"${k===key?' class="on" aria-current="page"':""}>${channels[k][0]}</a>`).join("");
  return `<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="referrer" content="no-referrer"><title>${escapeText(title)} · VCIQ</title><style>${css}</style></head>
<body id="top"><div class="mast"><a href="/kindle/">VCIQ<b>丽泽路1号</b></a><span>${escapeText(stamp.slice(0,10))}<br>北京时间 ${escapeText(stamp.slice(11,16))}</span></div>
<div class="tabs" role="navigation">${nav}</div>
<div role="main">${body}</div>
<div class="foot"><a href="#top">回到顶部</a><a href="/kindle/">精选首页</a><a href="/">完整版网站</a></div></body></html>\n`;
}

type ListKey = Channel | "library";
function pageLink(key: ListKey, number = 1) {
  if (key === "index" && number === 1) return "/kindle/";
  return "/kindle/" + key + (number === 1 ? "" : "-" + number) + ".html";
}

export function lists(key: ListKey, stamp: string, entries: Entry[], extra = "") {
  const navKey = key === "library" ? "reports" : key;
  const heading = key === "library" ? "研报与公告" : channels[key][1];
  const items = entries.map(renderEntry).filter(Boolean);
  const count = Math.max(1, Math.ceil(items.length / pageSize));
  const pages: Record<string,string> = {};
  for (let n=1; n<=count; n++) {
    const visible = items.slice((n-1)*pageSize, n*pageSize);
    const previous = n === 1 ? '<a href="/kindle/books.html">免费书库</a>' : `<a rel="prev" href="${pageLink(key,n-1)}">上一页</a>`;
    const next = n === count ? `<a href="${pageLink(key)}">第一页</a>` : `<a rel="next" href="${pageLink(key,n+1)}">下一页</a>`;
    const pager = count>1 ? `<div class="pager">${previous}<span>${n} / ${count}</span>${next}</div>` : "";
    const rows = visible.map((line,i)=> key==="index" && n===1 && i===0 ? '<div class="lead">'+line+'</div>' : line).join("\n");
    const html = `<div class="bar"><h1>${heading}</h1>${extra}</div>` +
      (rows || '<p>本期暂无符合条件的内容。</p>') + pager;
    const name = pageLink(key,n).slice("/kindle/".length) || "index.html";
    pages[name] = page(navKey, stamp, html, heading);
  }
  return pages;
}
