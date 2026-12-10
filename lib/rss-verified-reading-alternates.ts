/**
 * Explicitly reviewed, independently accessible licensed republications.
 *
 * This is an allowlist, not automated cross-domain URL guessing: publisher,
 * title and stable RSS article ID must all match. The original WeChat href
 * remains the canonical provenance link and is never overwritten here.
 */
export type RssLicensedAlternate = {
  href: string;
  label: string;
  verifiedOn: string;
  evidence: string;
};

type RssArticleRef = { id: string; title: string; publisher: string };

const LICENSED_REPUBLICATIONS: Readonly<Record<string, Readonly<RssArticleRef & RssLicensedAlternate>>> = {
  "rss-261e248fd9f6238716ecf8ea": {
    id: "rss-261e248fd9f6238716ecf8ea",
    title: "创业方向靠不靠谱？这12条原则帮你看清真相",
    publisher: "哈佛商业评论",
    href: "https://eu.36kr.com/zh/p/4102822538348040",
    label: "36氪授权转载",
    verifiedOn: "2026-12-09",
    evidence: "36氪页面署名哈佛商业评论，并声明经授权发布。",
  },
};

export function licensedRssReadingAlternate(article: RssArticleRef): RssLicensedAlternate | null {
  const alternate = LICENSED_REPUBLICATIONS[article.id];
  if (!alternate || alternate.title !== article.title || alternate.publisher !== article.publisher) return null;
  return {
    href: alternate.href,
    label: alternate.label,
    verifiedOn: alternate.verifiedOn,
    evidence: alternate.evidence,
  };
}
