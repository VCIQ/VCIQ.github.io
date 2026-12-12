/* Local-only review UI. Untrusted evidence is rendered as text, never markup. */
(function (global) {
  'use strict';
  const TYPES = {company_discovery: '公司发现', funding: '融资线索', product: '产品线索', technology: '技术线索', listing: '上市线索'};
  const STATES = {pending: '待审核', accepted: '已接受 · 等待一手证据', rejected: '已拒绝'};
  const TOPIC_CATEGORIES = {'recent-topic': '近期技术研究', history: '历史背景', promotion: '招聘、活动与推广', insufficient: '需进一步浏览'};
  function safeLink(value) {
    if (typeof value !== 'string' || /[\\\s]/.test(value)) return null;
    try {
      const url = new URL(value);
      if (url.protocol !== 'https:' || url.username || url.password || url.port || url.hash) return null;
      const patterns = {
        'mp.weixin.qq.com': /^\/s(?:\/[A-Za-z0-9_-]+)?$/,
        'www.xiaohongshu.com': /^\/(?:explore|discovery\/item)\/[A-Za-z0-9_-]+$/,
        'xiaohongshu.com': /^\/(?:explore|discovery\/item)\/[A-Za-z0-9_-]+$/,
        'm.weibo.cn': /^\/detail\/\d+$/,
        'weibo.com': /^\/\d+\/[A-Za-z0-9]+$/,
        'www.weibo.com': /^\/\d+\/[A-Za-z0-9]+$/,
        'www.bilibili.com': /^\/video\/(?:av\d+|BV[A-Za-z0-9]+)\/?$/,
        'bilibili.com': /^\/video\/(?:av\d+|BV[A-Za-z0-9]+)\/?$/,
        'www.zhihu.com': /^\/(?:question\/\d+\/answer\/\d+|zvideo\/\d+)$/,
        'zhihu.com': /^\/(?:question\/\d+\/answer\/\d+|zvideo\/\d+)$/,
        'zhuanlan.zhihu.com': /^\/p\/\d+$/
      };
      if (!patterns[url.hostname] || !patterns[url.hostname].test(url.pathname)) return null;
      const permitted = url.hostname === 'mp.weixin.qq.com' ? ['__biz', 'mid', 'idx'] : [];
      if (Array.from(url.searchParams.keys()).some(k => !permitted.includes(k))) return null;
      return url.href;
    } catch (_) { return null; }
  }
  function makeDecision(row, action, actor, note, requestId, queueVersion) {
    const item = row && row.item;
    if (!item || row.active !== true || item.status !== 'pending') throw new Error('只能审核当前待处理版本');
    if (!['accepted', 'rejected'].includes(action)) throw new Error('决定类型无效');
    if (typeof actor !== 'string' || !actor.trim() || actor !== actor.trim() || actor.length > 160 || /[@\r\n]/.test(actor)) throw new Error('请输入有效的审核者标记，不使用邮箱');
    if (typeof note !== 'string' || note.length > 600) throw new Error('备注过长');
    if (!/^[0-9a-f-]{36}$/.test(requestId) || !/^[0-9a-f]{64}$/.test(queueVersion) || item.queueVersion !== queueVersion) throw new Error('队列版本无效，请刷新');
    if (!/^[0-9a-f]{64}$/.test(item.candidateFingerprint) || typeof item.candidateKey !== 'string' || !item.candidateKey.startsWith('shadow-social:')) throw new Error('候选指纹无效');
    return {schemaVersion: 1, kind: 'decision_request', requestId, candidateKey: item.candidateKey,
      candidateFingerprint: item.candidateFingerprint, decision: action, reviewedBy: actor,
      note, seenQueueVersion: queueVersion};
  }
  function timestampWarning(doc) {
    if (!doc || doc.platform !== 'xhs' || doc.publishedPrecision !== 'second' ||
        typeof doc.publishedAt !== 'string' || typeof doc.updatedAt !== 'string') return null;
    const published = Date.parse(doc.publishedAt), updated = Date.parse(doc.updatedAt);
    return Number.isFinite(published) && Number.isFinite(updated) && updated < published
      ? '来源时间矛盾：记录的更新时间早于发布时间。两者按原值保留，不能据此确认事件发生时间。'
      : null;
  }
  function topicCardData(item) {
    if (!item || item.kind !== 'rss_topic_review_item' || item.companyId !== null ||
        item.factVerified !== false || item.originalVerified !== false ||
        item.entityConfirmed !== false || item.publish !== false ||
        item.status !== 'pending-attribution' || !Object.hasOwn(TOPIC_CATEGORIES, item.category) ||
        typeof item.title !== 'string' || !Array.isArray(item.topicLiteralHits)) {
      throw new Error('主题材料状态无效');
    }
    return {title: item.title, category: TOPIC_CATEGORIES[item.category],
      href: safeLink(item.canonicalUrl), topics: item.topicLiteralHits.join('、')};
  }
  function bodyExcerptData(item) {
    if (!item || item.kind !== 'rss_body_auxiliary_item' ||
        item.contentOrigin !== 'rss-aggregator' || item.linkageScope !== 'article-identity' ||
        item.fullBodyRetained !== false || item.fullBodyReplayable !== false ||
        item.originalVerified !== false || item.factVerified !== false ||
        item.entityConfirmed !== false || item.publish !== false ||
        typeof item.excerpt !== 'string' || !item.excerpt.trim() ||
        Array.from(item.excerpt).length > 240 || typeof item.bodyObservedAt !== 'string' ||
        !Array.isArray(item.topicLiteralHits) || !['fixed-snapshot-metadata-match', 'new-rss-revision'].includes(item.revisionComparison)) {
      throw new Error('RSS 摘录状态无效');
    }
    return {excerpt: item.excerpt, observedAt: item.bodyObservedAt,
      topics: item.topicLiteralHits.join('、'),
      revision: item.revisionComparison === 'new-rss-revision'
        ? '本次 RSS 内容或元数据与旧记录有变化，需结合原始链接核对'
        : '本次 RSS 标题和日期与旧记录匹配；事实与原文仍待核验'};
  }
  function bodyReviewCardData(item) {
    const excerpt = bodyExcerptData(item);
    if (item.companyId !== null || item.status !== 'auxiliary-only' ||
        typeof item.observedTitle !== 'string' || !item.observedTitle.trim() ||
        typeof item.sourceName !== 'string' || !item.sourceName.trim() ||
        typeof item.sourceId !== 'string' || !/^[a-z0-9][a-z0-9-]{0,99}$/.test(item.sourceId) ||
        !/^wechat:article:[0-9a-f]{64}$/.test(item.signalId) || !/^[0-9a-f]{64}$/.test(item.contentHash)) {
      throw new Error('RSS 摘录来源或身份无效');
    }
    return {...excerpt, title: item.observedTitle, source: item.sourceName, href: safeLink(item.canonicalUrl)};
  }
  const api = {safeLink, makeDecision, timestampWarning, topicCardData, bodyExcerptData, bodyReviewCardData};
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  if (typeof document === 'undefined') return;
  global.VCIQReview = api;
  const $ = id => document.getElementById(id);
  const state = {offset: 0, next: null, version: '', pending: null, generation: 0};
  function node(tag, text, className) {
    const el = document.createElement(tag);
    if (text !== undefined) el.textContent = text;
    if (className) el.className = className;
    return el;
  }
  function field(parent, label, value) {
    const p = node('p'); p.append(node('strong', label + '：'), node('span', value || '未知')); parent.append(p);
  }
  function appendRssExcerpt(card, body) {
    if (!body) return;
    let value;
    try { value = bodyExcerptData(body); }
    catch (_) { card.append(node('p', 'RSS 补充摘录暂不可用，已固定的审核材料仍可查看。')); return; }
    const details = node('details'); details.append(node('summary', '查看 RSS 二手正文摘录'));
    details.append(node('p', '来自 RSS 聚合源的短摘录，微信原文与内容真实性尚未核验。'));
    details.append(node('blockquote', value.excerpt));
    field(details, '本次采样时间', value.observedAt);
    field(details, '正文主题提示', value.topics);
    field(details, '与旧记录的关系', value.revision);
    if (body.excerptTruncated) details.append(node('p', '这里只保留短摘录，完整正文未保存。'));
    card.append(details);
  }
  function begin(row, action) {
    state.pending = {row, action, version: state.version};
    $('decision-label').textContent = (action === 'accepted' ? '接受为待核验线索：' : '拒绝线索：') + (row.snapshot.observation.title || '无标题');
    $('ack').checked = false; $('dialog-error').textContent = ''; $('decision-dialog').showModal();
  }
  function renderRow(row) {
    const item = row.item, doc = row.snapshot.observation;
    const card = node('article', undefined, 'card');
    const top = node('div', undefined, 'card-top');
    top.append(node('span', TYPES[item.leadType] || item.leadType, 'badge'), node('span', STATES[item.status] || item.status, 'status'));
    card.append(top, node('h2', doc.title || '无标题材料'));
    const warning = timestampWarning(doc);
    if (warning) { const p = node('p'); p.append(node('strong', warning)); card.append(p); }
    const claim = node('blockquote'); item.claims.forEach(text => claim.append(node('p', text))); card.append(claim);
    const details = node('details'); details.append(node('summary', '查看固定证据与来源'));
    field(details, '平台 / 内容类型', doc.platform + ' / ' + doc.contentType);
    field(details, '发表时间', doc.publishedAt); field(details, '证据观察时间', doc.observedAt);
    field(details, '来源更新时间', doc.updatedAt);
    field(details, '文本范围', doc.textScope); field(details, '摘录', doc.excerpt);
    field(details, '主体消歧', item.subject.resolution === 'ambiguous' ? '存在同名或多个候选，未绑定' : '未确认主体身份');
    const suggestions = row.snapshot.companySuggestions || [];
    field(details, '名称匹配候选（不是身份确认）', suggestions.map(s => s.companyName + ' [' + s.companyId + ']').join('；'));
    field(details, '内容哈希', item.evidence[0].contentHash);
    field(details, '候选指纹', item.candidateFingerprint);
    const href = safeLink(item.evidence[0].canonicalUrl);
    if (href) { const a = node('a', '打开原始链接（可访问性未保证）'); a.href = href; a.target = '_blank'; a.rel = 'noopener noreferrer'; details.append(a); }
    else details.append(node('p', '没有可安全打开的规范链接。'));
    if (row.decision) { field(details, '审核者', row.decision.request.reviewedBy); field(details, '审核备注', row.decision.request.note); field(details, '记录时间', row.decision.decidedAt); }
    card.append(details);
    appendRssExcerpt(card, row.rssBodyAuxiliary);
    if (row.active && item.status === 'pending') {
      const actions = node('div', undefined, 'actions');
      for (const [action, label] of [['accepted', '接受为线索'], ['rejected', '拒绝']]) {
        const button = node('button', label); button.type = 'button'; button.addEventListener('click', () => begin(row, action)); actions.append(button);
      }
      card.append(actions);
    }
    return card;
  }
  function renderTopic(item) {
    const value = topicCardData(item);
    const card = node('article', undefined, 'card');
    const top = node('div', undefined, 'card-top');
    top.append(node('span', value.category, 'badge'), node('span', '公司与事实待确认', 'status'));
    card.append(top, node('h2', value.title || '无标题材料'));
    field(card, '标题主题提示', value.topics);
    field(card, '分流理由', item.routingReason);
    field(card, '下一步核查', item.nextReviewStep);
    const details = node('details'); details.append(node('summary', '查看固定证据与来源'));
    field(details, 'RSS 来源名称', item.sourceName);
    field(details, '文章日期（RSS）', item.publishedAt);
    field(details, '主体', '尚未确认；来源名称不作为公司归属');
    field(details, '内容哈希', item.contentHash);
    const revisions = {
      'current-rss-title-snapshot': '与当前保存的 RSS 标题版本一致',
      'historical-rss-snapshot-newer-source-available': '这是已固定的 RSS 标题快照；内容库已有更新材料'
    };
    const coverage = {
      'also-in-main-review': '该文章也已进入公司审核队列，请结合查看',
      'not-in-main-review': '尚未进入公司审核队列'
    };
    field(details, '证据版本状态', revisions[item.sourceRevisionStatus] || '未能核对当前版本');
    field(details, '公司审核队列', coverage[item.mainQueueCoverageStatus] || '未能核对当前队列状态');
    field(details, '审查条目', item.itemKey);
    if (value.href) {
      const link = node('a', '打开规范链接（原文尚未核验）');
      link.href = value.href; link.target = '_blank'; link.rel = 'noopener noreferrer'; details.append(link);
    }
    card.append(details);
    appendRssExcerpt(card, item.rssBodyAuxiliary);
    return card;
  }
  function renderBody(item) {
    const value = bodyReviewCardData(item);
    const card = node('article', undefined, 'card');
    const top = node('div', undefined, 'card-top');
    top.append(node('span', 'RSS 二手摘录', 'badge'), node('span', '原文与事实待核验', 'status'));
    card.append(top, node('h2', value.title));
    field(card, '来源', value.source);
    field(card, 'RSS 文章日期', item.observedPublishedAt);
    field(card, '本次摘录采样时间', value.observedAt);
    card.append(node('blockquote', value.excerpt));
    card.append(node('p', '这里只显示已保存的短摘录，完整正文未保存。标题与摘录中的陈述仍需核对。'));
    field(card, '与旧记录的关系', value.revision);
    const details = node('details'); details.append(node('summary', '查看摘录来源与固定证据'));
    field(details, '旧文章观察时间', item.frozenSnapshotObservedAt);
    field(details, '旧内容版本', item.contentHash);
    field(details, '摘录校验值', item.excerptSha256);
    field(details, '来源批次', item.sourceRunId);
    field(details, '采样回执', item.receiptId);
    if (value.href) {
      const link = node('a', '打开规范链接（可访问性未保证）');
      link.href = value.href; link.target = '_blank'; link.rel = 'noopener noreferrer'; details.append(link);
    }
    card.append(details);
    return card;
  }
  function updateBodySources(value) {
    const select = $('body-source'), current = value.sourceFilter;
    select.replaceChildren();
    const all = node('option', '全部来源 (' + value.catalogTotal + ')'); all.value = 'all'; select.append(all);
    for (const source of value.sourceCounts) {
      const option = node('option', source.sourceName + ' (' + source.count + ')');
      option.value = source.sourceId; select.append(option);
    }
    if (current !== 'all' && !value.sourceCounts.some(source => source.sourceId === current)) {
      const option = node('option', '该来源当前无摘录'); option.value = current; select.append(option);
    }
    select.value = current;
  }
  async function refresh() {
    const generation = ++state.generation, topics = $('scope').value === 'topics', bodies = $('scope').value === 'bodies';
    state.pending = null; state.version = '';
    $('decision-dialog').close();
    $('topic-filter').hidden = !topics;
    $('body-filter').hidden = !bodies;
    $('main-instructions').hidden = topics || bodies; $('topic-instructions').hidden = !topics;
    $('body-instructions').hidden = !bodies;
    $('refresh').disabled = true; $('message').textContent = ''; $('items').replaceChildren();
    $('previous').disabled = true; $('next').disabled = true;
    try {
      const target = bodies
        ? '/api/rss-bodies?offset=' + state.offset + '&limit=25&source=' + encodeURIComponent($('body-source').value)
        : topics ? '/api/rss-topics?offset=' + state.offset + '&limit=25&category=' + encodeURIComponent($('topic-category').value)
          : '/api/queue?offset=' + state.offset + '&limit=25&history=' + ($('scope').value === 'history');
      const response = await fetch(target, {cache: 'no-store', credentials: 'omit'});
      if (!response.ok) throw new Error('队列不可用，请检查本地数据库与服务');
      const value = await response.json();
      if (generation !== state.generation) return;
      if (!value.ok || value.mode !== 'shadow' || value.publish !== false || !Array.isArray(value.items)) throw new Error('队列结构无效');
      if (value.rssBodyAvailable === false) $('message').textContent = 'RSS 补充摘录暂不可用，当前显示已固定的审核材料。';
      if (bodies) updateBodySources(value);
      state.version = topics || bodies ? '' : value.queueVersion; state.next = value.nextOffset;
      const extra = bodies ? ' · 已保存摘录共 ' + value.catalogTotal + ' 条 · 仅供阅读核查'
        : topics ? ' · 补充目录共 ' + value.catalogTotal + ' 条 · 公司待归属' : '';
      $('summary').textContent = '本范围共 ' + value.total + ' 条 · 本页 ' + value.items.length + ' 条' + extra;
      $('page').textContent = '第 ' + (Math.floor(state.offset / 25) + 1) + ' 页';
      if (!value.items.length) $('items').append(node('p', bodies ? '当前筛选下暂无已取得的 RSS 摘录。'
        : topics ? '本分类暂无补充材料。' : '暂无候选。先完成内容入库，再执行 review_cli sync --apply。', 'empty'));
      else value.items.forEach(row => $('items').append(bodies ? renderBody(row) : topics ? renderTopic(row) : renderRow(row)));
      $('previous').disabled = state.offset === 0; $('next').disabled = state.next === null;
    } catch (_) {
      if (generation === state.generation) {
        $('items').replaceChildren();
        $('message').textContent = '读取失败。未执行任何写入；请检查服务状态并重试。'; $('summary').textContent = '队列未加载';
      }
    }
    finally { if (generation === state.generation) $('refresh').disabled = false; }
  }
  $('refresh').addEventListener('click', refresh);
  $('scope').addEventListener('change', () => { state.offset = 0; refresh(); });
  $('topic-category').addEventListener('change', () => { state.offset = 0; refresh(); });
  $('body-source').addEventListener('change', () => { state.offset = 0; refresh(); });
  $('previous').addEventListener('click', () => { state.offset = Math.max(0, state.offset - 25); refresh(); });
  $('next').addEventListener('click', () => { if (state.next !== null) { state.offset = state.next; refresh(); } });
  $('cancel').addEventListener('click', () => $('decision-dialog').close());
  $('export').addEventListener('click', () => {
    try {
      if (!$('ack').checked || !state.pending) throw new Error('请先确认审核边界');
      const {row, action, version} = state.pending;
      const request = makeDecision(row, action, $('reviewer').value, $('note').value, crypto.randomUUID(), version);
      const blob = new Blob([JSON.stringify(request, null, 2) + '\n'], {type: 'application/json'});
      const url = URL.createObjectURL(blob), a = node('a'); a.href = url; a.download = 'decision-' + request.requestId + '.json';
      document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
      $('decision-dialog').close(); $('message').textContent = '决定文件已导出，但尚未应用。请通过 CLI 校验并记录，再刷新队列。';
    } catch (error) { $('dialog-error').textContent = error.message; }
  });
  refresh();
})(typeof globalThis !== 'undefined' ? globalThis : this);
