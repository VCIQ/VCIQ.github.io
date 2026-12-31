"use client";

import { useState, useSyncExternalStore, type FormEvent } from "react";
import type { LiveIntelligenceEvent } from "@/lib/use-articles";
import { chinaDay, parseTouches, progressLabels, securitySelection, securitySignals, securityStore, securityWeek, type Touch } from "@/lib/venture-security";
import { securityDeals, securityFirms, securityProof } from "@/lib/venture-security-data";
import styles from "./venture-channel.module.css";
import ui from "./venture-security.module.css";

const panes = [["deals","投融资案例"], ["signals","近期线索"], ["proof","源堡公开证据"], ["firms","机构与模拟尽调"], ["weekly","跟进周报"]];
const filters = ["", "源堡科技", "风险量化与保险", "安全运营", "模型与智能体", "融资", "并购"];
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
      <label>机构<select name="firm" defaultValue={firm}>{securityFirms.map(f => <option key={f.name}>{f.name}</option>)}</select></label>
      <label>实际跟进日<input name="day" type="date" max={today} defaultValue={today} required /></label>
      <label>明确状态<select name="status" defaultValue="" required><option value="" disabled>请按记录选择</option>{progressLabels.map(s => <option key={s}>{s}</option>)}</select></label>
      <label>依据编号<input name="proof" maxLength={80} required /></label>
      <label>下一步<input name="next" maxLength={100} required /></label>
      <label>计划日期<input name="due" type="date" /></label>
      <button className={styles.more} type="submit">保存至本机</button>
    </form>
    <p role="status">{message}</p>
    <h3>风险及下周任务</h3>
    {report.risk.map(t => <p key={t.firm}>{t.firm}　{t.due ? "计划日期已过" : "缺计划日期"}　{t.next}</p>)}
    {report.tasks.map(t => <p key={t.firm}>{t.due}　{t.firm}　{t.next}</p>)}
    {!report.risk.length && !report.tasks.length && <p>暂无已登记的逾期、缺日期事项或下周任务。无记录的机构仍待核实。</p>}
    <h3>当前跟进状态</h3>
    {[...report.latest.values()].map(t => <p key={t.firm}>{t.firm}　{t.day}　{t.status}　依据 {t.proof}　{t.next}　{t.due}</p>)}
    <details><summary>本周记录明细（{report.week.length}）</summary>{report.week.map((t,i) =>
      <p key={i}>{t.day}　{t.firm}　{t.status}　{t.proof}　{t.next}</p>)}</details>
  </>;
}

export function SecurityWatch({ news, now, facet, onFacet }: {
  news: readonly LiveIntelligenceEvent[]; now: number; facet: string; onFacet: (next: string) => void;
}) {
  const [query, setQuery] = useState("");
  const [firm, setFirm] = useState(securityFirms[0].name);
  const [filter, setFilter] = useState("");
  const pane = panes.some(([id]) => id === facet) ? facet : "deals";
  const today = chinaDay(Number.isFinite(now) ? now : Date.parse("2026-12-31"));
  const found = securitySelection(filter, query);
  const signals = securitySignals(news, now);
  return <section className={ui.watch} aria-label="AI4安全投融资">
    <h2>AI4安全投融资</h2>
    <p>风险量化与保险、安全运营、模型与智能体。公开底稿截至 2026-12-31，近期线索随站内资讯更新。</p>
    <nav className={styles.filters} aria-label="安全专题">{panes.map(([id,label]) =>
      <button key={id} type="button" aria-pressed={pane === id} onClick={() => onFacet(id)}>{label}</button>)}</nav>
    {pane === "deals" && <>
      <div className={styles.filters}>{filters.map(f =>
        <button type="button" key={f} aria-pressed={filter === f} onClick={() => setFilter(f)}>{f || "全部"}</button>)}
        <input aria-label="搜索安全融资" type="search" placeholder="搜索公司、机构或轮次" value={query} maxLength={100} onChange={e => setQuery(e.target.value)} />
      </div>
      <p role="status">匹配 {found.length} / {securityDeals.length} 条披露。融资 {found.filter(x=>x.kind === "融资").length} 条，并购 {found.filter(x=>x.kind === "并购").length} 条。日期按披露或宣布日，金额保留原币种。</p>
      <div className={styles.grid}>{found.map(r => <article key={r.id}>
        <small>{r.date}　{r.kind} / {r.sector}</small><h3>{r.company}　{r.round}</h3>
        <strong>{r.amount}</strong><p>{r.investors}</p><small>研究提示　{r.note}</small>
        <Source href={r.url} label={r.publisher} />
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
    {pane === "firms" && <>
      <p>共 {securityFirms.length} 家研究对象。公开职位不代表经办，历史投资不代表当前持股。先核对竞争关系和阶段，模拟提问不代表机构立场。</p>
      <div className={styles.grid}>{securityFirms.map(f => <article key={f.name}>
        <small>{f.group}　<Source href={f.url} label={f.project+"依据"} /></small>
        <h3>{f.name}</h3><p>{f.route} {f.official && <Source href={f.official} label="官方资料" />}</p>
        <details><summary>模拟尽调与反向追问</summary><p>{f.prompt}</p><strong>先备好　{f.evidence}</strong>
          {questions.map(([q,ask,proof]) => <div className={styles.event} key={q}><b>{q}</b>　{ask}<small>核查　{proof}</small></div>)}
          <p>反向确认　贵方如何隔离同业信息？若试点未转为续购，会改变哪些判断？</p>
        </details>
        <button type="button" className={styles.more} onClick={() => { setFirm(f.name); onFacet("weekly"); }}>登记实际跟进</button>
      </article>)}</div>
    </>}
    {pane === "weekly" && <Weekly firm={firm} today={today} />}
  </section>;
}
