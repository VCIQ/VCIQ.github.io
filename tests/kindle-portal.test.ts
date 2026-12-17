import assert from "node:assert/strict";
import test from "node:test";
import { digest, lists, localTime, renderEntry, selectStories, storyEntry } from "../scripts/kindle-portal";
import type { LiveIntelligenceEvent } from "../lib/use-articles";

const stamp = "2026-05-05T17:00:00Z";
const item: LiveIntelligenceEvent = {
  id:"one", title:"算力与成本", summary:"not for redistribution", sector:"半导体", company:"",
  type:"商业进展", region:"中国", source:{ name:"机构", url:"https://example.org/article", level:"官方披露" },
  publishedAt:"2026-05-06", importance:88,
};

test("Kindle: preserve source days, filter by Beijing snapshot and deduplicate", () => {
  assert.equal(localTime(stamp),"2026-05-06 01:00");
  assert.equal(localTime(item.publishedAt),item.publishedAt);
  const candidates = [
    {...item, publishedAt:"2026-05-05T19:00:00Z"},
    {...item, publishedAt:"2026-05-03"}, {...item, publishedAt:"not-a-date"},
    {...item, qualityStatus:"低可信" as const},
    {...item, source:{...item.source,level:"待交叉验证" as const}},
  ];
  assert.deepEqual(selectStories(candidates,stamp,3),[]);
  assert.equal(selectStories([{...item,publishedAt:"2026-05-04"}],stamp,3).length,1);
  const duplicate = {...item, id:"two", title:"新标题", source:{...item.source,url:item.source.url+"?utm_source=a"}};
  assert.equal(selectStories([item,duplicate],stamp,3).length,1);
});

test("Kindle: escape labels, keep publisher query strings, reject unsafe URLs", () => {
  const entry = storyEntry({...item,title:"<script> & 新品"});
  for (const href of ["javascript:alert(1)", "//bad.example", "https://user@host/", "data:text/html,s"]) {
    assert.equal(renderEntry({...entry,href}),"");
  }
  const html = renderEntry({...entry,href:"https://example.org/a?x=1&idx=2"});
  assert.match(html,/&lt;script&gt; &amp; 新品/);
  assert.match(html,/x=1&amp;idx=2/);
  assert.doesNotMatch(html, /not for redistribution/);
  const txt = digest([entry], "2026-05-06");
  assert.ok(txt.startsWith("\uFEFFVCIQ"));
  assert.doesNotMatch(txt, /not for redistribution/);
});

test("Kindle: no hydration, functional static pagination including a short last page", () => {
  for (const channel of ["index","tech","business","library"] as const) {
    const pages = lists(channel, localTime(stamp), Array.from({length:13},()=>storyEntry(item)));
    assert.equal(Object.keys(pages).length,3);
    for (const html of Object.values(pages)) {
      assert.doesNotMatch(html,/<script|<iframe|onclick=|target=/i);
      for (const match of html.matchAll(/rel="(?:prev|next)" href="\/kindle\/([^"]*)"/g)) {
        assert.ok(pages[match[1] || "index.html"]);
      }
    }
    assert.match(pages[channel+".html"], /rel="next"/);
    assert.doesNotMatch(pages[channel+"-3.html"], /rel="next"/);
    assert.match(pages[channel+"-3.html"], /rel="prev"/);
  }
  assert.match(lists("business", localTime(stamp),[])["business.html"], /暂无/);
});

test("Kindle: preserve distinct report files even when publishers share a directory", () => {
  const publisherPage = "https://example.org/catalog";
  const rows = ["a", "b"].map(name => ({
    title: name, meta: "PDF 原文", href: "https://example.org/"+name+".pdf", publisherPage,
  }));
  const html = lists("library", localTime(stamp), rows)["library.html"];
  assert.ok(rows.every(row => html.includes(row.href)));
  assert.ok(html.includes(publisherPage));
  assert.ok(!renderEntry({...rows[0], publisherPage:"javascript:alert(1)"}).includes("javascript:"));
});
