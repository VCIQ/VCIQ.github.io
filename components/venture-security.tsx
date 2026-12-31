"use client";

import { useState, useSyncExternalStore, type FormEvent } from "react";
import type { LiveIntelligenceEvent } from "@/lib/use-articles";
import { findSecurityFirms, firmFromFacet, securityCohort, chinaDay, parseTouches, progressLabels, securitySelection, securitySignals, securityStore, securityWeek, type Touch } from "@/lib/venture-security";
import { peerIds2026, securityDeals, securityFirms, securityProof } from "@/lib/venture-security-data";
import styles from "./venture-channel.module.css";
import ui from "./venture-security.module.css";

const panes = [["deals","投融资案例"], ["signals","近期线索"], ["proof","源堡公开证据"], ["firms","机构与核心投资人"], ["strategy","融资对接策略"], ["weekly","跟进周报"]];
const filters = ["", "源堡科技", "风险量化与保险", "安全运营", "模型与智能体", "数据与权限", "融资", "并购"];
const questions = [
  ["付费人","技术预算来自谁，采购的是平台、数据还是人工服务？","合同履约项、验收与付款人"],
  ["授权","哪些数据可用于评估、复测、模型训练和对外披露？","用途清单、到期及撤回记录"],
  ["模型","去掉 AI 与现有规则相比，效果会变化多少？","同组盲测、误报和复核总工时"],
  ["减量","整改与出险损失之间还有哪些混杂因素？","匹配基线、观察窗、风险暴露和赔案成熟度"],
  ["收入","剔除保费、转售及一次性交付后还能持续收多少？","分项合同、成本和银行回款"],
  ["复制","第二家机构是否需要再造一套系统？","上线周期、定制比例及人均维护量"],
  ["续约","保单续保时平台是否也获得了续购和再次授权？","到期客户分母、续购凭证与新授权"],
  ["融资","下一次资金拨付前，必须交付什么？","现金缺口、里程碑与不达标时的缩减方案"],
];
const groups = Array.from(new Set(securityFirms.map(f => f.group)));
const labelFor = (name: string) => securityFirms.find(f => f.name === name)?.display ?? name;
const playbook = [
  ["第 1 周 · 核对股权", "董办与财务", "查原协议、交割凭证与现任投后联系人，增资和老股转让分列。先确认谁有权安排下一次沟通。", "股权核对"],
  ["第 1 周 · 回访原投资方", "创始人与股东关系负责人", "向历史投资方核对持股和转介意愿。提交匿名到期续购、交付投入和回款摘要，争取一位行业评审人。", "历史投资"],
  ["第 2 周 · 安全与企服", "融资与产品负责人", "先询问轮次、币种和同业隔离，再选一份可复查的核保采用或部署成本对照。约定下一次评审要看的材料。", "优先外部"],
  ["第 3 周 · 核实适配", "战略合作负责人", "先问基金阶段、地域及业务重合。条件未满足先记录具体原因，不主动发送客户或合作方资料。", "条件接洽"],
  ["第 4 周 · 保险合作", "业务负责人", "根据业务地域和阶段选择保险科技伙伴。先用英文匿名流程图核实采购需求，另行确认是否接受融资提案。", "海外合作"],
];
const change = "vciq:security-ledger";
function subscribe(fn: () => void) {
  window.addEventListener("storage", fn);
  window.addEventListener(change, fn);
  return () => { window.removeEventListener("storage", fn); window.removeEventListener(change, fn); };
}
function snapshot() {
  try { return localStorage.getItem(securityStore); } catch { return "!"; }
}
function Source({ href, label }: { href: string; label: string }) {
  return <a href={href} target="_blank" rel="noopener noreferrer">{label} ↗</a>;
}

function Weekly({ firm, today }: { firm: string; today: string }) {
  const raw = useSyncExternalStore(subscribe, snapshot, () => null);
  const [message, setMessage] = useState("");
  const events = parseTouches(raw);
  if (!events) return <p role="alert">本机记录不可读，已停止写入。请检查浏览器存储权限或备份，原内容未覆盖。</p>;
  const report = securityWeek(events, today);
  function save(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    const get = (key: string) => String(data.get(key) ?? "").trim();
    const row: Touch = { firm: get("firm"), day: get("day"), status: get("status"), proof: get("proof"), next: get("next"), due: get("due") };
    const current = snapshot();
    const prior = parseTouches(current);
    if (!prior || current !== raw) return setMessage("记录已变动，请刷新核对后再保存。");
    if (!parseTouches(JSON.stringify([row])) || row.day > today)
      return setMessage("请核对实际日期、依据与下一步。计划日期应不早于跟进日。");
    if (prior.some(item => item.firm === row.firm && item.day === row.day && item.status === row.status
      && item.proof === row.proof && item.next === row.next && item.due === row.due)) return setMessage("已有相同记录。");
    try {
      localStorage.setItem(securityStore, JSON.stringify([...prior, row]));
      window.dispatchEvent(new Event(change));
      setMessage("已在本机追加记录。");
      e.currentTarget.reset();
    } catch { setMessage("本机保存失败，请检查存储权限和可用空间。"); }
  }
  return <>
    <h3>本周进展　{report.start} 至 {today}（北京时间）</h3>
    <p>本周有记录 {report.active} 家，{report.week.length} 次跟进。当前状态按每家最近的有效记录统计，同日以后录入为准。</p>
    <div className={ui.totals}>{report.counts.map(c => <span key={c.label}>{c.label} <b>{c.count}</b></span>)}<span>无记录待核 <b>{report.unknown}</b></span></div>
    <p>只存当前浏览器，清除站点数据后无法恢复。仅填脱敏凭证编号，不录联系人隐私、客户名称或合同正文。已联系不推断是否回复。</p>
    <form className={ui.form} onSubmit={save} autoComplete="off">
      <label>机构<select name="firm" defaultValue={firm}>{securityFirms.map(f => <option key={f.name} value={f.name}>{f.display}</option>)}</select></label>
      <label>实际跟进日<input name="day" type="date" max={today} defaultValue={today} required /></label>
      <label>明确状态<select name="status" defaultValue="" required><option value="" disabled>请按记录选择</option>{progressLabels.map(s => <option key={s}>{s}</option>)}</select></label>
      <label>依据编号<input name="proof" maxLength={80} required /></label>
      <label>下一步<input name="next" maxLength={100} required /></label>
      <label>计划日期<input name="due" type="date" /></label>
      <button className={styles.more} type="submit">保存至本机</button>
    </form>
    <p role="status">{message}</p>
    <h3>风险及下周任务</h3>
    {report.risk.map(t => <p key={t.firm}>{labelFor(t.firm)}　{t.due ? "计划日期已过" : "缺计划日期"}　{t.next}</p>)}
    {report.tasks.map(t => <p key={t.firm}>{t.due}　{labelFor(t.firm)}　{t.next}</p>)}
    {!report.risk.length && !report.tasks.length && <p>暂无已登记的逾期、缺日期事项或下周任务。无记录的机构仍待核实。</p>}
    <h3>当前跟进状态</h3>
    {[...report.latest.values()].map(t => <p key={t.firm}>{labelFor(t.firm)}　{t.day}　{t.status}　依据 {t.proof}　{t.next}　{t.due}</p>)}
    <details><summary>本周记录明细（{report.week.length}）</summary>{report.week.map((t,i) =>
      <p key={i}>{t.day}　{labelFor(t.firm)}　{t.status}　{t.proof}　{t.next}</p>)}</details>
  </>;
}

export function SecurityWatch({ news, now, facet, onFacet }: {
  news: readonly LiveIntelligenceEvent[]; now: number; facet: string; onFacet: (next: string) => void;
}) {
  const [query, setQuery] = useState("");
  const [firm, setFirm] = useState(securityFirms[0].name);
  const [filter, setFilter] = useState("");
  const [group, setGroup] = useState("");
  const [firmQuery, setFirmQuery] = useState("");
  const selected = firmFromFacet(facet);
  const byDeal = securityDeals.find(d => "deal-" + d.id === facet);
  const linked = byDeal && securityFirms.some(f => f.deals.includes(byDeal.id)) ? byDeal : undefined;
  const pane = selected || linked ? "firms" : facet === "peers26" ? "deals" : panes.some(([id]) => id === facet) ? facet : "deals";
  const peers = facet === "peers26";
  const matches = selected ? [selected] : findSecurityFirms(linked ? "" : group, linked ? "" : firmQuery, linked?.id);
  const ledger = useSyncExternalStore(subscribe, snapshot, () => null);
  const today = chinaDay(Number.isFinite(now) ? now : Date.parse("2026-12-31"));
  const found = securitySelection(filter, query, peers);
  const entries = parseTouches(ledger);
  const last = entries && securityWeek(entries,today).latest;
  function showGroup(target = "") { setGroup(target); setFirmQuery(""); onFacet("firms"); }
  function showDeals(target: string, text = "") { setQuery(text); setFilter(""); onFacet(target); }
  const signals = securitySignals(news, now);
  return <section className={ui.watch} aria-label="AI4安全投融资">
    <h2>AI4安全投融资</h2>
    <p>2026 年同行样本 {securityCohort.disclosures} 条，涉及 {securityCohort.companies} 家公司。收录 {securityFirms.length} 个机构与基金条目。公开资料截至 2026-12-31。</p>
    <nav className={styles.filters} aria-label="安全专题">{panes.map(([id,label]) =>
      <button key={id} type="button" aria-pressed={pane === id} onClick={() => id === "firms" ? showGroup() : id === "deals" ? showDeals(id) : onFacet(id)}>{label}</button>)}</nav>
    {pane === "deals" && <>
      <div className={styles.filters} aria-label="披露范围">
        <button type="button" aria-pressed={!peers} onClick={() => showDeals("deals")}>全部年份</button>
        <button type="button" aria-pressed={peers} onClick={() => showDeals("peers26")}>2026 同行样本</button>
        <button type="button" onClick={() => showGroup("优先外部")}>查看优先外部机构</button>
      </div>
      {peers && <><p>按披露日统计，排除源堡自身、采购和并购。瑞莱智慧 B1、B2 合并公告计一条，Cyera G 轮追加单列。风险类包含供应链和内审参照。</p>
        <div className={ui.totals}>{securityCohort.sectors.map(c => <span key={c.name}>{c.name} <b>{c.count}</b></span>)}</div></>}
      <div className={styles.filters}>{(peers ? ["",...securityCohort.sectors.map(c => c.name)] : filters).map(f =>
        <button type="button" key={f} aria-pressed={filter === f} onClick={() => setFilter(f)}>{f || "全部"}</button>)}
        <input aria-label="搜索安全融资" type="search" placeholder="搜索公司、机构或轮次" value={query} maxLength={100} onChange={e => setQuery(e.target.value)} />
      </div>
      <p role="status">匹配 {found.length} / {peers ? securityCohort.disclosures : securityDeals.length} 条披露。融资 {found.filter(x=>x.kind === "融资").length} 条，并购 {found.filter(x=>x.kind === "并购").length} 条。日期按披露或宣布日，金额保留原币种。</p>
      <div className={styles.grid}>{found.map(r => <article key={r.id}>
        <small>{r.date}　{r.kind} / {r.sector}{!peers && peerIds2026.has(r.id) ? " · 同行样本" : ""}</small><h3>{r.company}　{r.round}</h3>
        <strong>{r.amount}</strong><p>{r.investors}</p><small>研究提示　{r.note}</small>
        <Source href={r.url} label={r.publisher} />
        {securityFirms.some(f => f.deals.includes(r.id)) && <button className={ui.link} onClick={() => onFacet("deal-"+r.id)} type="button">查看关联机构与人物</button>}
      </article>)}</div>
    </>}
    {pane === "signals" && <>
      <p>近 90 天站内标题匹配 {signals.length} 条。需核实事件、原文和金额，不计入上方披露统计。没有匹配时不推断市场没有交易。</p>
      {signals.map(item => <div key={item.url} className={styles.event}><small>{item.date}　{item.publisher}　待核</small><Source href={item.url} label={item.title} /></div>)}
    </>}
    {pane === "proof" && <>
      <p>核实客户授权、风险基线、处置复测、核保或治理采用、财务验收、续购与再授权。以下仅证明公开节点。</p>
      <div className={styles.grid}>{securityProof.map(r => <article key={r.id}><h3>{r.title}</h3><strong>{r.value}</strong><p>{r.note}</p><Source href={r.url} label="原始披露" /></article>)}</div>
    </>}
    {pane === "strategy" && <>
      <h3>四周接洽建议</h3><p>按准备情况推进。建议安排与实际沟通记录分开保存，仅在取得真实依据后登记跟进。</p>
      {playbook.map(([step,who,what,queue]) => <div className={styles.event} key={step}>
        <strong>{step}</strong>　<small>{who}</small><p>{what}</p>
        <button type="button" className={ui.link} onClick={() => showGroup(queue)}>查看{queue}名单</button>
      </div>)}
      <h3>首次会谈</h3><p>先确认投资范围与信息隔离，再说明付款人、复测结果和单位交付成本。结束前明确下一位评审人、缺失材料和日期。会后按纪要记录实际状态。</p>
      <p>“已联系”不自动改为“等待反馈”。超过计划日期只提示风险，不改变对方是否回复的记录。</p>
    </>}
    {pane === "firms" && <>
      <p>人物按公开依据标注。项目团队、机构职务和历史发言含义不同。接洽顺序及模拟问题为研究建议，投资方意愿与经办人须另核。</p>
      {selected || linked ? <div className={styles.filters}>
        <button type="button" onClick={() => showGroup()}>全部机构</button>
        {linked && <><strong>{linked.company} · {linked.round} · {linked.date}</strong><Source href={linked.url} label="交易依据" /></>}
      </div> : <div className={styles.filters}>
        {["",...groups].map(g => <button type="button" key={g} aria-pressed={group===g} onClick={()=>setGroup(g)}>{g||"全部机构"}</button>)}
        <input aria-label="搜索投资人或机构" type="search" placeholder="姓名、机构或历史项目" value={firmQuery} maxLength={100} onChange={e => setFirmQuery(e.target.value)} />
      </div>}
      <p role="status">匹配 {matches.length} / {securityFirms.length} 个条目。闽新信安基金与普通合伙人分别列示，同一投资只计一次。状态仅取本机记录。</p>
      {!matches.length && <button type="button" className={ui.link} onClick={() => showGroup()}>重置筛选</button>}
      <div className={styles.grid}>{matches.map(f => <article key={f.name}>
        <small>{f.group}　·　{f.basis}　·　{last ? last.get(f.name)?.status ?? "无记录待核" : "记录不可读"}</small>
        <h3>{f.display}</h3>
        <p><strong>{f.people}</strong></p>
        <p>{f.history}</p>
        <div className={ui.links}>
          <Source href={f.profile} label={f.basis==="经办待核" ? "核名参考" : "人物依据"} />
          {f.extra && <Source href={f.extra} label="顾问履历" />}
          {f.profile !== f.official && <Source href={f.official} label={f.slug==="mtr" || f.slug==="allianz" ? "官方投递" : "渠道与依据"} />}
        </div>
        <div className={ui.links}>{securityDeals.filter(d=>f.deals.includes(d.id)).map(d=>
          <Source key={d.id} href={d.url} label={d.company+" "+d.round} />)}</div>
        <details open={Boolean(selected || linked)}><summary>接洽路径与首问</summary>
          <p>{f.route}</p><p>建议首问　{f.ask}</p><p>会前准备　{f.evidence}</p>
        </details>
        <details><summary>模拟尽调与反向追问</summary><p>{f.prompt}</p><strong>先备好　{f.evidence}</strong>
          {questions.map(([q,ask,proof]) => <div className={styles.event} key={q}><b>{q}</b>　{ask}<small>核查　{proof}</small></div>)}
          <p>反向确认　贵方如何隔离同业信息？若试点未转为续购，会改变哪些判断？</p>
        </details>
        <div className={ui.links}>{!selected && <button type="button" className={ui.link} onClick={()=>onFacet("firm-"+f.slug)}>机构专页</button>}
        <button type="button" className={ui.link} onClick={() => { setFirm(f.name); onFacet("weekly"); }}>登记实际跟进</button></div>
      </article>)}</div>
    </>}
    {pane === "weekly" && <Weekly key={firm} firm={firm} today={today} />}
  </section>;
}
