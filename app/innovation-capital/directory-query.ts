"use client";

import { useEffect, useSyncExternalStore } from "react";

const changed = "vciq:directory-search";
const getSearch = () => window.location.search;
const emptySearch = () => "";

function subscribe(onChange: () => void) {
  const events = ["popstate", "pageshow", changed];
  for (const type of events) window.addEventListener(type, onChange);
  return () => {
    for (const type of events) window.removeEventListener(type, onChange);
  };
}

export function selectedOption(value: string | null, options: readonly string[], fallback = "all") {
  return value && options.includes(value) ? value : fallback;
}

export function replaceFilters(url: URL, patch: Record<string, string | null>, anchor: string) {
  const next = new URL(url);
  for (const [key, value] of Object.entries(patch)) {
    if (value) next.searchParams.set(key, value);
    else next.searchParams.delete(key);
  }
  next.hash = anchor;
  return next;
}

// Keep the complete static render. Apply shared links only after hydration,
// and update the current history entry so back returns to the filtered list.
export function useDirectoryQuery(anchor: string) {
  const search = useSyncExternalStore(subscribe, getSearch, emptySearch);
  const params = new URLSearchParams(search);
  function change(patch: Record<string, string | null>, section = anchor) {
    const next = replaceFilters(new URL(window.location.href), patch, section);
    window.history.replaceState(window.history.state, "", next);
    window.dispatchEvent(new Event(changed));
  }
  useEffect(() => {
    const url = new URL(window.location.href);
    if (!url.search || (performance.getEntriesByType("navigation")[0] as PerformanceNavigationTiming | undefined)?.type === "back_forward") return;
    // Filtering preceding sections changes anchor positions on the static page.
    const target = url.hash.slice(1) || anchor;
    const applies = target === anchor || (anchor === "directory" && target === "evidence");
    if (!applies || (!url.hash && anchor !== "projects" && anchor !== "directory")) return;
    const frame = window.requestAnimationFrame(() => document.getElementById(target)?.scrollIntoView());
    return () => window.cancelAnimationFrame(frame);
  }, [anchor]);
  return { params, change };
}
