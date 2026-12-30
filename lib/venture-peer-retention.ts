import { discover, fromArticle } from "./venture-peer-events";
import { homepageMaterialUrl } from "./homepage-event-identity";
import { ventureWindow } from "./venture-network";
import { mergeSources, type VentureSource, type withdrawals } from "./venture-retention";
import type { LiveIntelligenceEvent } from "./use-articles";

// Replay comes newest first. A subsequent correction or withdrawal replaces an
// older title even when the new version no longer describes a relevant event.
export function retainPeerNews(previous: VentureSource[], pages: VentureSource[],
  replay: LiveIntelligenceEvent[], checked: string, removed: ReturnType<typeof withdrawals>) {
  const period = ventureWindow(Date.parse(checked), 365);
  const ids = new Set<string>();
  const urls = new Set<string>();
  const fresh: VentureSource[] = [];
  for (const item of replay) {
    const url = homepageMaterialUrl(item.source.url);
    if (!url || (item.id && ids.has(item.id)) || urls.has(url)) continue;
    urls.add(url);
    if (item.id) ids.add(item.id);
    const row = fromArticle(item);
    if (row && period.includes(row.date) && discover(row)) fresh.push(row);
  }
  const old = previous.filter(r => r.kind === "official" ||
    (!urls.has(homepageMaterialUrl(r.url)) && !(r.evidenceId && ids.has(r.evidenceId))));
  const newsroom = pages.filter(r => r.kind === "official" && period.includes(r.date));
  const official = new Set([...old, ...newsroom].filter(r => r.kind === "official").map(r => homepageMaterialUrl(r.url)));
  return mergeSources(old, [...fresh.filter(r => !official.has(homepageMaterialUrl(r.url))), ...newsroom], checked, removed)
    .filter(r => period.includes(r.date) && discover(r, true)).slice(0, 600);
}
