// Server-side projection. Keep the raw registries and source notes off the client.
import watchlist from "@/config/innovation_listing_watchlist.json";
import lifecycle from "@/config/innovation_listing_lifecycle.json";

export function recentInnovationNodes() {
  const nodes = [
    ...watchlist.projects.map(item => ({ company: item.company, date: item.latestEventDate,
      stage: item.stage, broker: item.broker, url: item.source.url, type: "project" as const })),
    ...lifecycle.projects.map(item => ({ company: item.company, date: item.latestEventDate,
      stage: item.stage, broker: item.broker, url: item.sources[0]?.url ?? "", type: "lifecycle-project" as const })),
  ].filter(node => node.date && /^https?:\/\//iu.test(node.url))
    .sort((a, b) => b.date.localeCompare(a.date));
  return [...new Map(nodes.map(node => [JSON.stringify([node.company, node.date, node.url]), node])).values()].slice(0, 3);
}
