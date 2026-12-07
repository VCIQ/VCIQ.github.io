"use client";

import { useEffect, useState } from "react";
import { REVIEWED_RSS_MAX_ITEMS, readReviewedRssResponse, reviewedRssBootstrap,
  type ReviewedRssBootstrap } from "@/lib/reviewed-rss";

export function useReviewedRss(initial: ReviewedRssBootstrap, active = false) {
  const [snapshot, setSnapshot] = useState(initial);
  const [enabled, setEnabled] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);
  useEffect(() => {
    const activate = () => setEnabled(true);
    window.addEventListener("pointerdown", activate, { once: true, passive: true });
    window.addEventListener("keydown", activate, { once: true });
    return () => {
      window.removeEventListener("pointerdown", activate);
      window.removeEventListener("keydown", activate);
    };
  }, []);
  useEffect(() => {
    if (!enabled && !active) return;
    const abort = new AbortController();
    let inFlight = false;
    const refresh = async () => {
      if (inFlight || document.visibilityState === "hidden" || abort.signal.aborted) return;
      inFlight = true;
      setLoading(true);
      try {
        const response = await fetch("/data/reviewed-rss.json", { cache: "no-store", signal: abort.signal });
        const feed = await readReviewedRssResponse(response);
        if (!abort.signal.aborted) {
          setSnapshot(reviewedRssBootstrap(feed, REVIEWED_RSS_MAX_ITEMS));
          setError(false);
        }
      } catch {
        if (!abort.signal.aborted) setError(true);
      } finally {
        inFlight = false;
        if (!abort.signal.aborted) setLoading(false);
      }
    };
    void refresh();
    const resume = () => { if (active) void refresh(); };
    const timer = window.setInterval(() => void refresh(), active ? 60_000 : 30 * 60_000);
    window.addEventListener("focus", resume);
    document.addEventListener("visibilitychange", resume);
    return () => {
      abort.abort();
      window.clearInterval(timer);
      window.removeEventListener("focus", resume);
      document.removeEventListener("visibilitychange", resume);
    };
  }, [enabled, active]);
  return { snapshot, loading, error };
}
