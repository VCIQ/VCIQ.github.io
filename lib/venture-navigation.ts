import type { MouseEvent } from "react";

// The homepage reader subscribes to popstate and its own location event.
// Next's same-page Link changes the URL without firing either notification.
export function ventureDestination(from: URL, to: URL, click: Pick<MouseEvent,
  "button" | "defaultPrevented" | "metaKey" | "ctrlKey" | "shiftKey" | "altKey">) {
  if (click.defaultPrevented || click.button !== 0 || click.metaKey || click.ctrlKey || click.shiftKey || click.altKey)
    return false;
  if (from.origin !== to.origin || from.pathname !== to.pathname || to.hash) return false;
  if ([from, to].some(url => url.searchParams.get("channel") !== "venture")) return false;
  return [from, to].some(url => ["peers", "pool"].includes(url.searchParams.get("view") ?? ""));
}

export function followVentureLink(event: MouseEvent<HTMLElement>) {
  const link = event.target instanceof Element ? event.target.closest("a[href]") : null;
  if (!(link instanceof HTMLAnchorElement) || link.hasAttribute("download") ||
    (link.target && link.target !== "_self")) return;
  const from = new URL(window.location.href);
  const to = new URL(link.href);
  if (!ventureDestination(from, to, event)) return;
  if (from.href !== to.href) window.history.pushState(null, "", to.href);
  event.preventDefault();
  window.dispatchEvent(new Event("vciq:homepage-channel-location"));
  // The reader remounts the panel when its view changes.
  window.requestAnimationFrame(() => {
    if (window.location.href === to.href)
      document.querySelector('section[aria-label="创投资料"]')?.scrollIntoView({ block: "start" });
  });
}
