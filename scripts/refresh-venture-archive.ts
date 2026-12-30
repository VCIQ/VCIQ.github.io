import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { applyArticleMetadataReviews } from "../lib/article-metadata-reviews";
import { parseAutomaticRssFeed, rssChannelItemToArticle } from "../lib/automatic-rss";
import { mergeRankedIntelligenceIntoArticlePayload } from "../lib/ranked-intelligence";
import { parseReviewedRssFeed, reviewedRssItemToArticle } from "../lib/reviewed-rss";
import type { ArticlePayload, LiveIntelligenceEvent } from "../lib/use-articles";
import { removed, tracks, ventureArchive, venturePublicFeed } from "../lib/venture-public-feed";
import { mergeSources, type VentureArchive, type VentureBatch } from "../lib/venture-retention";
import { retainPeerNews } from "../lib/venture-peer-retention";

const paths = ["articles.json", "ranked-intelligence.json", "automatic-rss.json", "reviewed-rss.json"]
  .map(file => "public/data/" + file);
const git = (...args: string[]) => execFileSync("git", args, { encoding: "utf8", maxBuffer: 20_000_000 }).trim();
const checkpoint = ventureArchive.checkpoint;
if (checkpoint && !/^[a-f0-9]{40}$/u.test(checkpoint)) throw Error("Invalid archive checkpoint");

// Replay only the changing public data blobs, newest first. This catches
// short-lived RSS rows between daily runs without a second two-hour crawler.
function collectChanges() {
  const history: LiveIntelligenceEvent[] = [];
  const since = checkpoint ? checkpoint + "..HEAD" : "--since=48 hours ago";
  const commits = git("log", "--first-parent", "--format=%H", since, "--", ...paths).split("\n").filter(Boolean);
  const seen = new Set<string>();
  for (const sha of commits) {
    for (const entry of git("ls-tree", sha, "--", ...paths).split("\n")) {
      const [, hash, path] = entry.match(/blob ([a-f0-9]{40})\t(.+)$/u) ?? [];
      if (!path || seen.has(hash)) continue;
      seen.add(hash);
      const raw = JSON.parse(git("cat-file", "blob", hash));
      if (path === paths[0]) {
        history.push(...applyArticleMetadataReviews(raw).articles);
      } else if (path === paths[1]) {
        const empty = { articles: [] } as unknown as ArticlePayload;
        history.push(...applyArticleMetadataReviews(mergeRankedIntelligenceIntoArticlePayload(empty, raw)).articles);
      } else if (path === paths[2]) {
        history.push(...parseAutomaticRssFeed(raw, tracks).items.map(row =>
          rssChannelItemToArticle({ ...row, selection: "automatic" })));
      } else {
        history.push(...parseReviewedRssFeed(raw).items.map(reviewedRssItemToArticle));
      }
    }
  }
  return { history, latest: commits[0] || checkpoint };
}

const scan: VentureBatch = JSON.parse(readFileSync(process.argv[2], "utf8"));
if (!/^\d{4}-\d\d-\d\d$/u.test(scan.checked) || !Array.isArray(scan.items) || !scan.sources.length) {
  throw Error("Invalid public-source scan");
}
const { history, latest } = collectChanges();
const archive: VentureArchive = {
  peerScans: scan.peerScans ?? [],
  peerItems: retainPeerNews(ventureArchive.peerItems ?? [], scan.peerItems ?? [], history, scan.checked, removed),
  funds: ventureArchive.funds ?? [],
  version: 1, checkpoint: latest, checked: scan.checked, sources: scan.sources,
  items: mergeSources(ventureArchive.items, scan.items, scan.checked, removed), investments: ventureArchive.investments,
};
const feed = venturePublicFeed(archive, history);
archive.funds = feed.fundLeads;
archive.investments = feed.automatic.map(row => {
  const saved = { ...row };
  delete saved.retained;
  return saved;
});
const content = JSON.stringify(archive, null, 2) + "\n";
if (process.argv.includes("--write")) {
  writeFileSync("config/venture_archive.json", content);
  console.log({ funds: archive.funds.length, events: archive.investments.length, sources: archive.items.length, replayed: history.length });
  console.table(scan.sources);
  console.table(scan.peerScans ?? []);
} else {
  process.stdout.write(content);
}
