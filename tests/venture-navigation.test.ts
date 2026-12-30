import assert from "node:assert/strict";
import test from "node:test";
import { ventureDestination } from "../lib/venture-navigation";
import { capitalLink } from "../lib/venture-capital";

const click = { button: 0, defaultPrevented: false, metaKey: false, ctrlKey: false, shiftKey: false, altKey: false };
const url = (path: string) => new URL(path, "https://vciq.github.io");
const peer = url(capitalLink("peers", "深演智能"));
const pool = url(capitalLink("pool", "深演智能"));

test("same-page pool, competitor, directory and radar links notify the reader", () => {
  for (const [from, to] of [[peer, pool], [pool, peer], [peer, url(capitalLink("pool"))],
    [pool, url("/?channel=venture&view=peers&facet=radar")], [peer, url("/?channel=venture&view=directory&q=CMC")]]) {
    assert.ok(ventureDestination(from, to, click));
  }
});

test("keep native shortcuts, cross-page navigation and unrelated reader links intact", () => {
  for (const key of ["metaKey", "ctrlKey", "shiftKey", "altKey", "defaultPrevented"]) {
    assert.equal(ventureDestination(peer, pool, { ...click, [key]: true }), false);
  }
  assert.equal(ventureDestination(peer, pool, { ...click, button: 1 }), false);
  for (const to of ["/?channel=rss", "/?channel=venture#news", "/companies/?channel=venture",
    "https://example.org/?channel=venture&view=pool", "mailto:demo@example.org"]) {
    assert.equal(ventureDestination(peer, url(to), click), false);
  }
  assert.equal(ventureDestination(url("/?channel=venture&view=contacts"),
    url("/?channel=venture&view=fit"), click), false);
});
