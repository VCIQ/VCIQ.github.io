import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";
import articles from "../public/data/articles.json";
import innovationFeed from "../public/data/innovation-capital-feed.json";
import automatic from "../public/data/automatic-rss.json";
import reviewed from "../public/data/reviewed-rss.json";
import tracking from "../config/user_tracking.json";
import { applyArticleMetadataReviews } from "../lib/article-metadata-reviews";
import { combinedRssItems, isBusinessRssArticle, mergeRssChannelArticles, parseAutomaticRssFeed } from "../lib/automatic-rss";
import { isInnovationReviewedRssArticle, isReviewedRssArticle, parseReviewedRssFeed } from "../lib/reviewed-rss";
import { businessArchiveLabel, projectBusinessArchive } from "../lib/business-archive-projection";
import { buildHomepageInnovationCapitalIndex, matchesHomepageInnovationCapitalChannel } from "../lib/homepage-innovation-capital-channel";
import { reports } from "../lib/catalog-data";
import { reportContent } from "../lib/research-content";
import { getResearchReportLinks, researchReports } from "../lib/research-report-data";
import { buildTopicResearchBrief } from "../lib/topic-research-brief";
import type { ArticlePayload, LiveIntelligenceEvent } from "../lib/use-articles";
import { digest, type Entry, escapeText as esc, lists, localTime, page, renderEntry, selectStories, storyEntry } from "./kindle-portal";

const snapshot = applyArticleMetadataReviews(articles as unknown as ArticlePayload);
if (!snapshot.qualityGate?.passed || !localTime(snapshot.generatedAt)) throw new Error("Kindle: invalid public snapshot");
const stamp = localTime(snapshot.generatedAt);
const tracks = tracking.tracks.filter(t => t.enabled).map(t => t.name);
const rss = combinedRssItems(parseReviewedRssFeed(reviewed), parseAutomaticRssFeed(automatic, tracks));
const index = buildHomepageInnovationCapitalIndex(innovationFeed);
const innovation = (item: LiveIntelligenceEvent) =>
  isInnovationReviewedRssArticle(item) || matchesHomepageInnovationCapitalChannel(item, index);

// No browser preferences, draft candidates, or separately time-limited website grants.
const eligible = mergeRssChannelArticles(snapshot.articles, rss).filter(item =>
  item.sourceId !== "website-research-link-reviewed" &&
  (item.curated || isReviewedRssArticle(item) || tracks.includes(item.sector) || innovation(item)));
const recent = selectStories(eligible, snapshot.generatedAt, 7);
const approved = new Set(projectBusinessArchive(recent, tracks, Date.parse(snapshot.generatedAt)).map(a => a.id));
const business = recent.filter(item => approved.has(item.id) || isBusinessRssArticle(item))
  .slice(0, 24).map(item => storyEntry(item, businessArchiveLabel(item.id) || "商业"));
const tech = recent.filter(innovation).slice(0, 24).map(item => storyEntry(item));
// Balance sources in the daily reading list, without changing homepage rankings.
const counts = new Map<string, number>();
const daily = selectStories(eligible, snapshot.generatedAt, 3).filter(item => {
  const count = counts.get(item.source.name) ?? 0;
  counts.set(item.source.name, count + 1);
  return count < 2;
}).slice(0, 18).map(item => storyEntry(item));
const edition = "VCIQ-Reading-" + stamp.slice(0, 10) + ".txt";
const download = daily.length ? `<a href="/kindle/${edition}" download>下载本期 TXT</a>` : "";
const files: Record<string,string> = {
  ...lists("index", stamp, daily, download),
  ...lists("tech", stamp, tech, '<a href="/innovation-capital/">科创完整版</a>'),
  ...lists("business", stamp, business, '<a href="/kindle/reports.html">研究简报</a>'),
};
if (daily.length) files[edition] = digest(daily, stamp);

// Reuse first-party research and evidence selection. No external article bodies.
const topics: Entry[] = [];
const evidencePool = selectStories(eligible.filter(a=>!isReviewedRssArticle(a)), snapshot.generatedAt, 90);
for (const report of reports) {
  const {slug, title, summary} = report;
  const content = reportContent[slug];
  if (!content || !/^[a-z0-9-]+$/.test(slug)) continue;
  const brief = buildTopicResearchBrief({slug, content, events:evidencePool, snapshotDate:stamp.slice(0,10)});
  const file = `topic-${slug}.html`;
  topics.push({title, meta:report.type, href:"/kindle/"+file, note:summary});
  const points = content.points.map(p => `<h3>${esc(p.title)}</h3><p>${esc(p.body)}</p>`).join("");
  const evidence = brief.evidence.slice(0, 4).map(({event}) =>
    renderEntry({title:event.title, meta:event.source.name+" · "+localTime(event.publishedAt).slice(0,10), href:event.source.url})).join("");
  files[file] = page("reports", stamp,
    `<div class="jump"><a href="/kindle/reports.html">返回简报目录</a></div><h1>${esc(title)}</h1>` +
    `<p>${esc(content.thesis)}</p>${points}<h2>跟踪指标</h2><p>${esc(content.watchlist.join("、"))}</p>` +
    (evidence ? `<h2>相关报道</h2>${evidence}` : "") +
    `<div class="jump"><a href="/reports/${slug}/">完整研究与来源</a></div>`, title);
}
const publications = researchReports.flatMap(report => {
  const { source, original } = getResearchReportLinks(report);
  const href = original || source;
  if (!href) return [];
  const title = report.title.replace(/, PDF file, \(opens in new window\)$/i, "");
  return [{title, href, publisherPage:source, meta:[report.companyName || report.sourceName,
    report.reportType, report.publishedAt?.slice(0,10), original ? "PDF 原文" : "发布页"].filter(Boolean).join(" · ")}];
});
files["reports.html"] = page("reports",stamp,
  '<div class="bar"><h1>研究简报</h1><a href="/kindle/library.html">研报与公告</a></div>' +
  topics.map(renderEntry).join("") + '<div class="jump"><a href="/kindle/library.html">研报与公告</a></div>');
Object.assign(files, lists("library", stamp, publications, '<a href="/kindle/reports.html">简报目录</a>'));

const shelves = [
  {id:"zh", name:"中文", rows:[
    ["史记", "司马迁 · 维基文库", "https://zh.wikisource.org/wiki/史記"],
    ["论语 · 学而第一", "维基文库", "https://zh.wikisource.org/wiki/論語/學而第一"],
    ["红楼梦", "曹雪芹 · 古腾堡计划", "https://www.gutenberg.org/ebooks/24264"],
    ["中国小说史略", "鲁迅 · 古腾堡计划", "https://www.gutenberg.org/ebooks/25559"],
    ["中文维基文库", "作品目录", "https://zh.wikisource.org/"],
    ["中国哲学书电子化计划", "古籍原文与检索", "https://ctext.org/zh"],
    ["书格", "影印古籍 · 大幅 PDF 建议用电脑下载", "https://www.shuge.org/"],
  ]},
  {id:"en", name:"英文", rows:[
    ["Pride and Prejudice", "Jane Austen · 傲慢与偏见", "https://www.gutenberg.org/ebooks/1342"],
    ["Frankenstein", "Mary Shelley · 弗兰肯斯坦", "https://www.gutenberg.org/ebooks/84"],
    ["Project Gutenberg", "古腾堡计划 · 搜索书名或作者", "https://www.gutenberg.org/ebooks/"],
    ["Standard Ebooks", "英文经典 · 在线阅读与 AZW3", "https://standardebooks.org/ebooks"],
  ]},
  {id:"sci", name:"科技", rows:[
    ["动手学深度学习", "深度学习与编程实践 · 中文版", "https://zh.d2l.ai/"],
    ["Deep Learning", "Goodfellow、Bengio、Courville · 英文原版", "https://www.deeplearningbook.org/"],
  ]},
];
files["books.html"] = page("books",stamp,'<h1>免费书库</h1><div class="jump">' +
  shelves.map(s=>`<a href="#${s.id}">${s.name}图书</a>`).join("") + '</div>' +
  '<p class="meta">古腾堡计划选 Read online now 在线读，选 Older Kindles 下载。外站兼容性各异。</p>' +
  shelves.map(s=>`<h2 id="${s.id}">${s.name}图书</h2>` +
    s.rows.map(([title,meta,href])=>renderEntry({title,meta,href})).join("")).join(""));

const out = path.resolve("out","kindle");
mkdirSync(out,{recursive:true});
for (const [name, data] of Object.entries(files)) {
  if (!/^[a-zA-Z0-9-]+\.(html|txt)$/.test(name)) throw new Error("Invalid Kindle output name");
  writeFileSync(path.join(out,name),data);
}
console.log("Kindle static portal", {files:Object.keys(files).length, stamp,
  daily:daily.length, tech:tech.length, business:business.length, topics:topics.length, reports:publications.length});
