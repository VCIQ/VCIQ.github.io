"use client";

import { useEffect, useMemo, useState } from "react";
import { readReviewedRssResponse, REVIEWED_RSS_MAX_ITEMS, type ReviewedRssFeed } from "@/lib/reviewed-rss";
import { businessRssItems, readAutomaticRssResponse, rssChannelBootstrap, type RssChannelBootstrap } from "@/lib/automatic-rss";

// Read both ownership sets as one state transition: an automatic refresh cannot
// briefly resurrect an item whose current manual tombstone is still loading.
export function useRssChannel(initial: RssChannelBootstrap, tracks: readonly string[], active = false) {
  const [snapshot, setSnapshot] = useState(initial);
  const [reviewed, setReviewed] = useState<ReviewedRssFeed | null>(null);
  const [enabled, setEnabled] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);
  useEffect(() => {
    const activate = () => setEnabled(true);
    window.addEventListener("pointerdown", activate, { once: true, passive: true });
    window.addEventListener("keydown", activate, { once: true });
    return () => { window.removeEventListener("pointerdown", activate); window.removeEventListener("keydown", activate); };
  }, []);
  useEffect(() => {
    if (!enabled && !active) return;
    const abort = new AbortController(); let inFlight = false;
    const refresh = async () => {
      if (inFlight || document.visibilityState === "hidden" || abort.signal.aborted) return;
      inFlight = true; setLoading(true);
      try {
        const [manual, automatic] = await Promise.allSettled([
          fetch("/data/reviewed-rss.json", { cache: "no-store", signal: abort.signal })
            .then(readReviewedRssResponse)
            .then(feed => {
              if (!abort.signal.aborted) setReviewed(feed);
              return feed;
            }),
          fetch("/data/automatic-rss.json", { cache: "no-store", signal: abort.signal }).then((response) => readAutomaticRssResponse(response, tracks)),
        ]);
        if (!abort.signal.aborted) {
          if (manual.status === "fulfilled" && automatic.status === "fulfilled") {
            setSnapshot(rssChannelBootstrap(manual.value, automatic.value, REVIEWED_RSS_MAX_ITEMS * 2));
            setError(false);
          } else setError(true);
        }
      } catch { if (!abort.signal.aborted) setError(true); }
      finally { inFlight = false; if (!abort.signal.aborted) setLoading(false); }
    };
    void refresh();
    const resume = () => { if (active) void refresh(); };
    const timer = window.setInterval(() => void refresh(), active ? 60_000 : 30 * 60_000);
    window.addEventListener("focus", resume); document.addEventListener("visibilitychange", resume);
    return () => { abort.abort(); window.clearInterval(timer); window.removeEventListener("focus", resume); document.removeEventListener("visibilitychange", resume); };
  }, [enabled, active, tracks]);
  const businessItems = useMemo(() => businessRssItems(reviewed, snapshot.items), [reviewed, snapshot.items]);
  return { snapshot, businessItems, loading, error };
}
