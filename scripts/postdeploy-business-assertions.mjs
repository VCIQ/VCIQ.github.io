import assert from "node:assert/strict";
export function verifyPostDeploy(business, rss) {
  assert.equal(new Set(business.cards.map(x=>x.id)).size, business.cards.length, "duplicate Business card");
  assert.equal(new Set(rss.cards.map(x=>x.id)).size, rss.cards.length, "duplicate RSS card");
  for (const view of [business, rss]) {
    assert.equal(view.loading, false, "channel still loading");
    assert.equal(view.readError, false, "channel failed to read");
    assert.equal(view.more, false, "not all pages inspected");
  }
  const required = [
    {id:"professional-media-computerworld-6a1f5c3a804c7a85",label:"计费模式分析（计划）",href:"https://www.computerworld.com/article/4259212/ai-agents-are-breaking-the-software-pricing-model-microsoft-is-adjusting-its-meter-2.html"},
    {id:"professional-media-wired-4466085ff41904d3",label:"资产运营模式分析（计划）",href:"https://www.wired.com/story/the-nvidia-scandal-is-reshaping-the-chipmakers-business-model"}
  ];
  for (const expected of required) {
    const card = business.cards.find(x=>x.id===expected.id);
    assert.ok(card, "missing reviewed archive: " + expected.id);
    assert.ok(card.text.includes(expected.label), "wrong planned-model label: " + expected.id);
    assert.equal(card.href, expected.href, "changed canonical link: " + expected.id);
    assert.ok(!rss.cards.some(x=>x.id===expected.id || x.href===expected.href), "archive leaked into RSS");
  }
  const status = business.status.join("\n");
  const archiveCount = status.match(/正式档案经营分析 · (\d+) 篇/u);
  const rssCount = status.match(/商业 RSS · 已加载 (\d+) 篇/u);
  assert.ok(archiveCount && rssCount, "missing separate archive / RSS counts");
  assert.equal(Number(archiveCount[1]), 2, "wrong approved archive count for #860");
  assert.equal(business.cards.length, Number(archiveCount[1]) + Number(rssCount[1]), "status count differs from actual rendered cards");
  return {businessCount:business.cards.length,commercialRssCount:Number(rssCount[1]),archiveCount:Number(archiveCount[1]),rssCount:rss.cards.length,businessIds:business.cards.map(x=>x.id),microsoftVisible:true,nvidiaVisible:true,archiveLeakedIntoRss:false,passed:true};
}
