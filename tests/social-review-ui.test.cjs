'use strict';
// Dynamic imports keep this explicit CJS test entry compatible with the
// repository's no-require-imports lint rule without disabling that rule.
(async function main() {
  const {default: test} = await import('node:test');
  const {default: assert} = await import('node:assert/strict');
  const {default: fs} = await import('node:fs');
  const {default: path} = await import('node:path');
  const {default: vm} = await import('node:vm');
  // Evaluate the unchanged classic browser asset independently of package mode.
  const sandbox = {module: {exports: {}}, URL};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../tools/social/review_ui/app.js'), 'utf8'), sandbox, {filename: 'review-app.js'});
  const {makeDecision, safeLink, timestampWarning, topicCardData, bodyExcerptData, bodyReviewCardData} = sandbox.module.exports;
  const VERSION = 'a'.repeat(64), ID = '00000000-0000-4000-8000-000000000099';
  function row() { return {active:true,item:{status:'pending',queueVersion:VERSION,candidateKey:'shadow-social:synthetic:revision',candidateFingerprint:'b'.repeat(64)}}; }
  function decide(value = row(), action = 'accepted', actor = 'local-reviewer', note = '仅审核线索') { return makeDecision(value, action, actor, note, ID, VERSION); }

  test('exports exactly the frozen DecisionRequest fields', () => {
    assert.deepEqual(Object.keys(decide()).sort(), ['schemaVersion','kind','requestId','candidateKey','candidateFingerprint','decision','reviewedBy','note','seenQueueVersion'].sort());
    assert.equal(decide().kind,'decision_request'); assert.equal(decide().decision,'accepted');
  });
  test('rejection is distinct and input remains unchanged', () => {
    const value=row(), before=structuredClone(value); assert.equal(decide(value,'rejected').decision,'rejected'); assert.deepEqual(value,before);
  });
  test('history and terminal states cannot export fresh decisions', () => {
    for(const status of ['accepted','rejected']) assert.throws(()=>decide({active:true,item:{...row().item,status}}));
    assert.throws(()=>decide({...row(),active:false}));
  });
  test('actor must be nonblank, trimmed, bounded and not email', () => {
    for(const actor of ['', ' ', ' reviewer', 'x@example.invalid', 'x\ny', 'x'.repeat(161)]) assert.throws(()=>decide(row(),'accepted',actor));
  });
  test('invalid action, note and identity are rejected', () => {
    assert.throws(()=>decide(row(),'promote')); assert.throws(()=>decide(row(),'accepted','reviewer','x'.repeat(601)));
    assert.throws(()=>makeDecision(row(),'accepted','reviewer','', 'bad', VERSION));
    assert.throws(()=>decide({active:true,item:{...row().item,candidateFingerprint:'invalid'}}));
  });
  test('queue version mismatch cannot be silently overwritten', () => {
    assert.throws(()=>makeDecision(row(),'accepted','reviewer','',ID,'c'.repeat(64)));
  });
  test('decision does not invent production or verification flags', () => {
    const result = decide(); for(const key of ['publish','factVerified','companyId','promotionStatus']) assert.equal(Object.hasOwn(result,key),false);
  });
  test('known canonical URLs are accepted without fetching', () => {
    for(const url of ['https://www.bilibili.com/video/BV1abcDEF234','https://www.zhihu.com/question/123/answer/456','https://zhuanlan.zhihu.com/p/123','https://mp.weixin.qq.com/s?__biz=123&mid=1&idx=1','https://m.weibo.cn/detail/123']) assert.equal(safeLink(url),url);
  });
  test('script, credentials, tokens and spoofed hosts are blocked', () => {
    for(const url of ['javascript:alert(1)','http://m.weibo.cn/detail/1','https://u:p@m.weibo.cn/detail/1','https://m.weibo.cn.evil.invalid/detail/1','https://m.weibo.cn/detail/1?token=secret','https://m.weibo.cn/detail/1#x','https://www.zhihu.com/people/person','https://m.weibo.cn:9999/detail/1']) assert.equal(safeLink(url),null);
  });
  test('unknown and missing URLs remain unavailable', () => { for(const value of [null,undefined,{},'','https://unknown.invalid/x']) assert.equal(safeLink(value),null); });
  test('BVID case is preserved', () => { assert.equal(safeLink('https://www.bilibili.com/video/BV1abcDEF234'),'https://www.bilibili.com/video/BV1abcDEF234'); });
  test('XHS source chronology conflict is explicit without changing evidence', () => {
    const doc = {platform:'xhs',publishedPrecision:'second',publishedAt:'2026-10-22T12:00:00+00:00',updatedAt:'2026-10-21T12:00:00+00:00'};
    const before = structuredClone(doc);
    assert.match(timestampWarning(doc), /来源时间矛盾/);
    assert.deepEqual(doc,before);
  });
  test('unknown, day precision and other platforms do not invent a conflict', () => {
    for (const doc of [null, {}, {platform:'wb'}, {platform:'xhs',publishedPrecision:'day',publishedAt:'2026-10-22',updatedAt:'2026-10-21'}]) assert.equal(timestampWarning(doc),null);
  });
  test('equal or later update and invalid timestamps have no chronology warning', () => {
    const doc = {platform:'xhs',publishedPrecision:'second',publishedAt:'2026-10-22T12:00:00+00:00'};
    for (const updatedAt of [null,'invalid','2026-10-22T12:00:00+00:00','2026-10-23T12:00:00+00:00']) assert.equal(timestampWarning({...doc,updatedAt}),null);
  });
  function topic() {
    return {kind:'rss_topic_review_item',status:'pending-attribution',
      companyId:null,factVerified:false,originalVerified:false,entityConfirmed:false,publish:false,
      title:'<img src=x onerror=alert(1)> Agent 实践',category:'recent-topic',
      topicLiteralHits:['Agent'],canonicalUrl:'https://mp.weixin.qq.com/s?__biz=123&mid=1&idx=1'};
  }
  test('topic cards keep title text and unverified provenance without mutation', () => {
    const item=topic(), before=structuredClone(item), value=topicCardData(item);
    assert.equal(value.title,item.title);
    assert.equal(value.category,'近期技术研究');
    assert.equal(value.href,item.canonicalUrl);
    assert.deepEqual(item,before);
  });
  test('topic cards reject confirmed entities and promoted verification flags', () => {
    for(const changed of [
      {companyId:'some-company'}, {factVerified:true}, {originalVerified:true},
      {entityConfirmed:true}, {publish:true}, {status:'accepted'},
      {category:'funding'}, {kind:'review_item'}
    ]) assert.throws(()=>topicCardData({...topic(),...changed}));
  });
  test('topic materials cannot be exported as main-review decisions', () => {
    assert.throws(()=>decide({active:true,item:topic()}));
    assert.throws(()=>decide({active:true,item:{...row().item,candidateKey:'rss-topic-review:synthetic'}}));
    assert.equal(topicCardData({...topic(),canonicalUrl:'https://mp.weixin.qq.com/s?token=secret'}).href,null);
  });
  function body() { return {kind:'rss_body_auxiliary_item', contentOrigin:'rss-aggregator', linkageScope:'article-identity',
    fullBodyRetained:false, fullBodyReplayable:false, originalVerified:false, factVerified:false,
    entityConfirmed:false, publish:false, excerpt:'RSS 短摘录 <script>只作为文本</script>',
    bodyObservedAt:'2026-12-06T08:00:00Z', topicLiteralHits:['智能体'], revisionComparison:'fixed-snapshot-metadata-match'}; }
  test('auxiliary excerpt remains plain text and independent unverified evidence', () => {
    const item=body(), before=structuredClone(item), value=bodyExcerptData(item);
    assert.equal(value.excerpt,item.excerpt); assert.equal(value.observedAt,item.bodyObservedAt);
    assert.deepEqual(item,before); assert.match(value.revision,/仍待核验/);
  });
  test('auxiliary excerpt rejects original/full-body promotions and oversized content', () => {
    for(const field of ['fullBodyRetained','fullBodyReplayable','originalVerified','factVerified','entityConfirmed','publish']) {
      assert.throws(()=>bodyExcerptData({...body(),[field]:true}));
    }
    for(const excerpt of ['', ' ', '字'.repeat(241)]) assert.throws(()=>bodyExcerptData({...body(),excerpt}));
    assert.throws(()=>bodyExcerptData({...body(),contentOrigin:'wechat-original'}));
    assert.throws(()=>bodyExcerptData({...body(),linkageScope:'verified-original'}));
  });
  test('new RSS body revision is explicitly separated from the frozen record', () => {
    assert.match(bodyExcerptData({...body(),revisionComparison:'new-rss-revision'}).revision,/有变化/);
    assert.throws(()=>bodyExcerptData({...body(),revisionComparison:'verified'}));
  });
  function bodyCard() { return {...body(), companyId:null, status:'auxiliary-only',
    observedTitle:'<img src=x> 合成标题', sourceName:'合成来源', sourceId:'source-a',
    signalId:'wechat:article:'+'a'.repeat(64), contentHash:'b'.repeat(64),
    canonicalUrl:'https://mp.weixin.qq.com/s?__biz=123&mid=1&idx=1'}; }
  test('focused excerpt card preserves source, title and excerpt without mutation', () => {
    const item=bodyCard(), before=structuredClone(item), value=bodyReviewCardData(item);
    assert.equal(value.title,item.observedTitle); assert.equal(value.source,item.sourceName);
    assert.equal(value.excerpt,item.excerpt); assert.equal(value.href,item.canonicalUrl);
    assert.deepEqual(item,before);
  });
  test('focused excerpt card refuses identity or company and verification promotion', () => {
    for (const change of [{companyId:'confirmed-company'},{status:'accepted'},{originalVerified:true},
      {factVerified:true},{sourceId:'../private'},{signalId:'other:123'},{contentHash:'not-a-hash'}]) {
      assert.throws(()=>bodyReviewCardData({...bodyCard(),...change}));
    }
  });
  test('focused excerpts cannot become decision requests and unsafe links stay unavailable', () => {
    assert.throws(()=>decide({active:true,item:bodyCard()}));
    assert.equal(bodyReviewCardData({...bodyCard(),canonicalUrl:'javascript:alert(1)'}).href,null);
  });
})().catch(error => { console.error(error); process.exitCode = 1; });
