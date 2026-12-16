import type { MouseEvent as ReactMouseEvent } from "react";

const KEY = "vciqInnovationPosition";
const route = () => location.pathname + location.search + location.hash;

export function recordReadingPosition(event: ReactMouseEvent<HTMLElement>) {
  if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey
    || event.defaultPrevented || !(event.target instanceof Element)) return;
  const link = event.target.closest("a[href]");
  const article = link?.closest<HTMLElement>("article[data-id]");
  if (!(link instanceof HTMLAnchorElement) || !article?.dataset.id || link.origin !== location.origin
    || (link.target && link.target !== "_self") || link.hasAttribute("download")
    || link.pathname === location.pathname) return;
  // Keep the marker on this history entry only. Two tabs can read the same URL
  // independently, and the framework's own routing fields remain untouched.
  const marker = { url: route(), id: article.dataset.id, top: article.getBoundingClientRect().top };
  try {
    history.replaceState({ ...history.state, [KEY]: marker }, "");
  } catch { /* Navigation and native scroll restoration are still available. */ }
}

export function readingAnchor(value: unknown, url: string) {
  if (!value || typeof value !== "object") return null;
  const { url: saved, id, top } = value as Record<string, unknown>;
  return saved === url && typeof id === "string" && id && typeof top === "number" && Number.isFinite(top)
    ? { id, top } : null;
}

// A cold back navigation can restore the scroll offset while only the short
// bootstrap list exists. Wait for the actual filtered list before correcting it.
export function restoreReadingPosition(ready: boolean) {
  const url = route();
  const anchor = readingAnchor(history.state?.[KEY], url);
  if (!anchor) return;
  let frame = 0;
  const inputs = ["wheel", "touchstart", "pointerdown", "keydown"];
  function cleanup() {
    cancelAnimationFrame(frame);
    for (const type of inputs) window.removeEventListener(type, cancel);
  }
  function cancel() {
    cleanup();
    if (url !== route() || history.state?.[KEY]?.id !== anchor?.id) return;
    const next = { ...history.state };
    delete next[KEY];
    try { history.replaceState(next, ""); } catch { /* best effort */ }
  }
  for (const type of inputs) window.addEventListener(type, cancel, { passive: true });
  if (ready) {
    frame = requestAnimationFrame(() => {
      frame = requestAnimationFrame(() => {
        if (route() === url && history.state?.[KEY]?.id === anchor.id) {
          const card = Array.from(document.querySelectorAll<HTMLElement>("article[data-id]"))
            .find(item => item.dataset.id === anchor.id);
          if (card) {
            const delta = card.getBoundingClientRect().top - anchor.top;
            if (Math.abs(delta) >= 1) window.scrollBy({ top: delta, behavior: "instant" });
          }
        }
        cancel();
      });
    });
  }
  return cleanup;
}
