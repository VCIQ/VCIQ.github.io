import assert from "node:assert/strict";
import test from "node:test";
import { homepageMaterialUrl } from "../lib/homepage-event-identity";
import { buildHomepageInnovationCapitalIndex } from "../lib/homepage-innovation-capital-channel";
import { buildVentureSignals } from "../lib/homepage-venture-channel";
import { ventureActivity } from "../lib/venture-activity";
import { ventureDirectory } from "../lib/venture-directory";
import { extractVentureInvestments, investmentKey } from "../lib/venture-extraction";
import { supplementalMarketingDeals } from "../lib/venture-marketing-supplement";
import { retainedInvestments, sourceEvents, withdrawals } from "../lib/venture-retention";

const data = ventureDirectory();
const activity = (query = "") => ventureActivity(data, [], new Map(), query);
const event = (title: string, url: string) => sourceEvents([{
  kind: "media", publisher: "投融资报道", title, date: "2026-12-01", url,
}])[0];

test("marketing supplement counts rounds once across the directory and preserves original URLs", () => {
  assert.equal(supplementalMarketingDeals.length, 20);
  assert.equal(new Set(supplementalMarketingDeals.map(d => d.title)).size, 19);
  const { investments } = activity();
  const sources = new Set<string>();
  for (const d of supplementalMarketingDeals) {
    assert.ok(d.kind === "investment" && d.round && d.dealId && d.publisher && d.note && d.role);
    assert.match(d.sector ?? "", /广告|营销/u);
    const key = investmentKey(d.title, d.round);
    const hits = investments.filter(({ disclosure: x }) => x?.kind === "investment" && x.round &&
      investmentKey(x.title, x.round) === key);
    assert.equal(hits.length, 1, key);
    assert.equal(hits[0].url, d.url);
    assert.equal(hits[0].names.length, 1 + (d.coInvestors?.length ?? 0));
    for (const url of [d.url, d.confirmation].filter((s): s is string => !!s)) {
      assert.match(url, /^https:\/\//u);
      const normalized = homepageMaterialUrl(url);
      assert.ok(normalized && !sources.has(normalized));
      sources.add(normalized);
    }
  }
  const rabbit = supplementalMarketingDeals.find(d => d.title === "兔展智能");
  assert.ok(rabbit?.kind === "investment" && rabbit.confirmation && !rabbit.roundAmount);
  assert.deepEqual(activity("Profound").investments.map(c => c.disclosure?.kind === "investment" && c.disclosure.round), ["D轮", "C轮"]);
  assert.equal(activity("A16Z Scout").investments[0].title, "Concord");
  assert.ok(!activity("Andreessen Horowitz").investments.some(c => c.title === "Concord"));
  assert.equal(activity().profiles.find(p => p.name === "Theory Ventures")?.region, "境外");
});

test("acquisitions are searchable independently and cannot return as financing or retained news", () => {
  const { acquisitions, investments } = activity();
  assert.equal(new Set(acquisitions.map(d => d.id)).size, 2);
  assert.equal(acquisitions.length, 2);
  assert.equal(activity("钛镁AI").acquisitions[0].stake, "51%");
  assert.equal(activity("siteCORE").acquisitions[0].amount, undefined);
  const urls = acquisitions.flatMap(d => d.confirmation ? [d.url, d.confirmation] : [d.url]);
  assert.equal(new Set(urls.map(homepageMaterialUrl)).size, 3);
  assert.ok(urls.every(url => url.startsWith("https://") && !investments.some(c => c.url === url)));
  const news = urls.map(url => event("样例智造完成A轮融资", url.split("#")[0] + "?utm_source=test"));
  const bare = { ...data, acquisitions: [] };
  const prior = extractVentureInvestments(news, bare);
  assert.ok(prior.length);
  assert.deepEqual(extractVentureInvestments(news, data), []);
  assert.deepEqual(retainedInvestments(data, prior, [], withdrawals(new Set(), new Set())), []);
  const signals = new Map(news.map(n => [n.id, { kind: "投资报道", names: ["分众传媒"], basis: "报道" }]));
  assert.equal(ventureActivity(data, news, signals, "").investments.length, investments.length);
});

test("syndicated coverage of a reviewed round is suppressed without hiding a later round", () => {
  const items = ["C", "D", "E"].map(r => event("Profound raises $30M Series " + r, "https://example.org/story/" + r));
  assert.deepEqual(extractVentureInvestments(items, data).map(r => r.round), ["Series E"]);
});

test("investors with special characters are matched literally", () => {
  const article = event("Bigged raises $1M in pre-seed funding led by super{set}", "https://example.org/bigged");
  const signals = buildVentureSignals([article], data, buildHomepageInnovationCapitalIndex(null));
  assert.ok(signals.get(article.id)?.names.includes("super{set}"));
});
