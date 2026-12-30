"use client";

import Link from "next/link";
import { useContext, useMemo, useState, useSyncExternalStore } from "react";
import type { VentureContact } from "@/lib/venture-contacts";
import type { ventureNetwork } from "@/lib/venture-network";
import type { Entry, ScheduleSlot } from "@/lib/venture-pipeline";
import type { PriorityItem } from "@/lib/venture-priority";
import { splitRivals } from "@/lib/venture-pool";
import { calendarSource, conversation, knownKey, parseKnown, planSchedule } from "@/lib/venture-plan";
import { materialPlan } from "@/lib/venture-materials";
import { introductions } from "@/lib/venture-introductions";
import { PoolContext } from "./venture-alerts";
import { MaterialGuide } from "./venture-materials";
import { firmPulse } from "@/lib/venture-pulse";
import { InvestorBrief } from "./venture-brief";
import { PulseCard } from "./venture-pulse";
import { OfficialRoute } from "./venture-outreach";
import { FollowEditor, PipelineContext } from "./venture-pipeline";
import styles from "./venture-channel.module.css";

export type PlanSources = { contacts: VentureContact[]; pairs: ReturnType<typeof ventureNetwork>["pairs"] };
type BoardProps = PlanSources & { items: PriorityItem[]; now: number; recent?: boolean };
const change = "vciq:venture-intermediaries";
function subscribe(fn: () => void) {
  const sync = (e: StorageEvent) => { if (e.key === null || e.key === knownKey) fn(); };
  window.addEventListener("storage", sync);
  window.addEventListener(change, fn);
  return () => { window.removeEventListener("storage", sync); window.removeEventListener(change, fn); };
}
function snapshot() {
  try { return localStorage.getItem(knownKey); } catch { return ""; }
}
function useKnown() {
  const raw = useSyncExternalStore(subscribe, snapshot, () => null);
  const known = useMemo(() => parseKnown(raw), [raw]);
  const [error, setError] = useState("");
  function save(names: string[], expected: string | null) {
    const json = JSON.stringify({ version: 1, names });
    if (!known || !parseKnown(json)) { setError("请检查数据。最多 300 个名称，每个不超过 160 字。"); return false; }
    if (snapshot() !== expected) { setError("其他页面已更改熟人记录。请先复制草稿，再重新打开。"); return false; }
    try { localStorage.setItem(knownKey, json); } catch { setError("保存失败，请检查本机存储权限和空间。"); return false; }
    window.dispatchEvent(new Event(change));
    setError("");
    return true;
  }
  return { known: known ?? [], raw, available: !!known, save, error };
}
function KnownEditor({ book }: { book: ReturnType<typeof useKnown> }) {
  const [draft, setDraft] = useState<{ text: string; original: string | null } | null>(null);
  if (!book.available) return <p role="alert">熟人记录无法读取，暂时只显示公开线索，原数据不会被覆盖。</p>;
  return <>
    <button type="button" className={styles.inline} aria-expanded={!!draft}
      onClick={() => setDraft(draft ? null : { text: book.known.join("\n"), original: book.raw })}>
      {draft ? "收起熟人设置" : "设置熟人线索 · " + book.known.length}</button>
    {draft && <form className={styles.editor} autoComplete="off" onSubmit={e => {
      e.preventDefault();
      if (book.save(splitRivals(draft.text), draft.original)) setDraft(null);
    }}>
      <label>我认识的投资人、所在机构或已投企业（每行一个名称）
        <textarea rows={4} maxLength={49000} autoComplete="off" spellCheck={false} placeholder="使用下方引荐路径中的完整名称"
          value={draft.text} onChange={e => setDraft({ ...draft, text: e.target.value })} />
      </label>
      <small>按名称匹配。请核对同名人员与所属机构。只存在本浏览器，删除对应行并保存可取消标记。</small>
      <div className={styles.actions}>
        <button className={styles.primary} type="submit">保存熟人线索</button>
        <button className={styles.inline} type="button" onClick={() => setDraft(null)}>取消</button>
      </div>
      {book.error && <small role="alert">{book.error}</small>}
    </form>}
  </>;
}

type Pool = NonNullable<React.ContextType<typeof PoolContext>>;
function buildPlans({ items, pairs, contacts, now }: BoardProps, pool: Pool, entries: Entry[], known: string[]) {
  return planSchedule(items, entries, now).map(slot => {
    const { item, entry } = slot;
    const material = materialPlan(item.row, entry, pool.state.rivals, false, pool.pending);
    const pulse = firmPulse(item.row.firm, entry, now, pool.state.rivals,
      !!material.review || item.review || material.version === "暂缓发送");
    const review = pulse.risk || pulse.blocked;
    if (pulse.next) pulse.next = slot.next;
    const paths = material.version === "暂缓发送" ? [] :
      introductions(item, pairs, contacts, entries, pool.rows, pool.state.rivals, now, known);
    return { ...slot, paths, review, pulse, material, talk: conversation(item, paths, review) };
  });
}
type Plan = ReturnType<typeof buildPlans>[number];
const times = { none: "建议", today: "今天", overdue: "已逾期", soon: "3 天内", later: "已排期", closed: "已结束" };
const display = (date: string) => date.replace("T", " ");
const meeting = (p: Plan): ScheduleSlot => ({
  name: p.item.name, next: p.next, contact: p.item.person?.name ?? "",
});

function ActionRow({ plan, contacts, report }: { plan: Plan; contacts: VentureContact[]; report: (text: string) => void }) {
  const { state, raw, pending } = useContext(PoolContext)!;
  const store = useContext(PipelineContext)!;
  const { item, entry, next, when, talk, review, paths, rank } = plan;
  const { row, name, close } = item;
  const [draft, setDraft] = useState<Entry | null>(null);
  const [permission, setPermission] = useState("");
  // A confirmation is for this saved recipient and review only. An edit,
  // including an edit in another tab, invalidates it without losing draft text.
  const scope = JSON.stringify([name, entry?.updated, entry?.contact, raw, row.level, plan.material.canApprove]);
  if (permission && permission !== scope) setPermission("");
  const approved = permission === scope && plan.material.canApprove;
  const guide = approved ? materialPlan(row, entry, state.rivals, true, pending) : plan.material;
  const team = contacts.filter(p => p.firm === name && p.kind !== "author");
  const saved = !!entry?.next;
  const familiar = paths.filter(p => p.known);
  const base: Entry = entry ?? { ...meeting(plan), next: "", updated: 0, notes: "", step: "待联系" };
  function edit(nextDraft: Entry) { setPermission(""); setDraft(nextDraft); }
  return <details className={styles.pick + " " + styles.planRow}>
    <summary>
      <span className={styles.position}>{String(rank).padStart(2, "0")}</span>
      <span><strong>{name}</strong><small>{entry?.step ?? "未加入清单"} · {item.total} 分</small></span>
      <span>{entry?.contact || talk.contact}<small>{item.route?.kind ?? (row.reach ? "公开工作邮箱" : "查找引荐")} ·
        {familiar.length ? " 熟人匹配 " + familiar.length : " 引荐线索 " + paths.length}</small></span>
      <span className={review ? styles.hot : undefined}>{talk.action}<small>{plan.pulse.latest ?
        (plan.pulse.fresh ? "新披露 · " : "") + plan.pulse.latest.date.slice(5) + " · " + plan.pulse.latest.title :
        row.best?.title || talk.focus}</small></span>
      <span className={when === "overdue" ? styles.hot : undefined}>{times[when]} · {next ? display(next).slice(5) : "另定时间"}
        <small>{saved ? "已记录" : "尚未保存"}</small></span>
      <strong className={styles.score}>{guide.version}</strong>
    </summary>
    <div className={styles.breakdown}>
      <div>
        <strong>为什么联系这家机构</strong>
        <p>{row.best ? <a href={row.best.url} target="_blank" rel="noopener noreferrer">{talk.reason} ↗</a> : talk.reason}</p>
        {close && <p><a href={close.url} target="_blank" rel="noopener noreferrer">{close.date} · {close.title} ↗</a></p>}
        <strong>沟通重点 · {talk.focus}</strong>
        <p>{talk.topic}？{talk.question}</p>
        <OfficialRoute firm={name} compact />
        <InvestorBrief item={item} entry={entry} paths={paths} talk={talk}
          guide={review ? { ...guide, review: true } : guide} news={plan.pulse.latest} contacts={team}
          editing={!!draft} onChoose={contact => edit({ ...(draft ?? base), contact })} />
        <MaterialGuide plan={guide} approved={approved} onApprove={ok => setPermission(ok ? scope : "")} />
      </div>
      <div>
        <strong>{talk.action}</strong>
        <p>{talk.next}</p>
        {next && <p>{saved ? "下次跟进" : review ? "建议内部核对" : "建议跟进"} · {display(next)}（北京时间）</p>}
        <PulseCard pulse={plan.pulse} base={base} draft={draft} onDraft={edit} />
        {entry?.notes && !draft && <p className={styles.notes}>{entry.notes}</p>}
        {draft ? <FollowEditor draft={draft} setDraft={edit} contacts={team} done={ok => {
          setDraft(null);
          if (ok) { setPermission(""); report(name + " · 已保存跟进，可在对接清单查看。"); }
        }} /> : <div className={styles.actions}>
          {!entry && !review && next && <button type="button" className={styles.primary} onClick={() => {
            if (store.schedule([meeting(plan)], raw)) report(name + " · 已加入清单，跟进时间 " + display(next));
          }}>采用建议排期</button>}
          <button type="button" className={styles.inline} onClick={() => edit({ ...base, next: base.next || next })}>
            {entry ? "编辑跟进" : "自定联系人与时间"}</button>
          <Link prefetch={false} href={"/?channel=venture&view=directory&q=" + encodeURIComponent(name)}>机构画像 →</Link>
        </div>}
        {store.error && <small role="alert">{store.error}</small>}
        <div className={styles.event}>
          <strong>引荐路径 · {paths.length} 条</strong>
          <small>先征得引荐人同意。只询问对接方式，不经第三方转交敏感材料。</small>
          {!paths.length && <p>暂无可核对的路径，请先核实官方渠道。</p>}
          {paths.map(p => <div key={p.kind + p.via} className={styles.signal}>
            <small>{p.known && <strong>本机熟人匹配 · </strong>}{p.kind}
              {(p.review || review) && " · 先复核"}{p.date && " · " + p.date}</small>
            <a href={p.url} target="_blank" rel="noopener noreferrer">{p.via} ↗</a> → {name}
            <small>{p.reason}</small>
          </div>)}
        </div>
      </div>
    </div>
  </details>;
}

const filters = [
  ["", "全部计划"], ["fresh", "新披露可跟进"], ["due", "逾期及近 3 天"], ["unscheduled", "未排期"], ["known", "熟人匹配"],
  ["risk", "先复核"], ["公开版", "公开版"], ["脱敏版", "脱敏及以上"],
];
function filterPlan(p: Plan, filter: string) {
  if (filter === "fresh") return p.pulse.fresh && !p.review;
  if (filter === "known") return p.paths.some(i => i.known);
  if (filter === "due") return ["today", "overdue", "soon"].includes(p.when);
  if (filter === "risk") return p.review;
  if (filter === "unscheduled") return !p.entry?.next;
  return !filter || p.material.version === filter;
}

export function ActionBoard(props: BoardProps) {
  const pool = useContext(PoolContext)!;
  const store = useContext(PipelineContext)!;
  const book = useKnown();
  const [filter, setFilter] = useState("");
  const [query, setQuery] = useState("");
  const [notice, report] = useState("");
  const [preview, setPreview] = useState<{ slots: ScheduleSlot[]; original: string | null } | null>(null);
  const { items, contacts, pairs, now } = props;
  const plans = useMemo(() => buildPlans({ items, contacts, pairs, now }, pool, store.entries, book.known),
    [items, contacts, pairs, now, pool, store.entries, book.known]);
  const source = props.recent ? plans.filter(p => p.pulse.latest) : plans;
  const visible = source.filter(p => !query.trim() || [p.item.name, p.item.person?.name, p.entry?.contact,
    p.item.row.best?.title, p.talk.focus, ...p.paths.map(i => i.via), ...p.item.row.team.map(c => c.name),
    ...p.pulse.events.map(e => e.title)].join(" ").toLowerCase().includes(query.trim().toLowerCase()));
  const shown = visible.filter(p => filterPlan(p, filter));
  if (filter === "due") shown.sort((a, b) => a.next.localeCompare(b.next));
  else if (props.recent || filter === "fresh") shown.sort((a, b) =>
    (b.pulse.latest?.date ?? "").localeCompare(a.pulse.latest?.date ?? "") || a.rank - b.rank);
  const batch = shown.filter(p => !p.entry && !p.review && p.next).slice(0, 3).map(meeting);
  const fresh = preview && preview.original === pool.raw && JSON.stringify(preview.slots) === JSON.stringify(batch);
  const scheduled = plans.filter(p => p.entry?.next).length;
  return <>
    <div className={styles.priorityStats}>
      <strong>{plans.length} 家 · 已排期 {scheduled} 家</strong>
      <span>近 90 天有动态 {plans.filter(p => p.pulse.latest).length} 家</span>
      <span>有引荐线索 {plans.filter(p => p.paths.length).length} 家</span>
      <span>有推荐人选 {plans.filter(p => p.item.person).length} 家</span>
      <span>先复核 {plans.filter(p => p.review).length} 家</span>
    </div>
    <div className={styles.planTools}>
      <KnownEditor book={book} />
      <details className={styles.poolRules}>
        <summary>排期、引荐与材料规则</summary>
        <p>按优先顺序选择北京时间周一至周五 10、14、16 点的空档，与已有安排至少间隔 30 分钟。跳过<a href={calendarSource} target="_blank" rel="noopener noreferrer">2027 年国内公布的假期 ↗</a>，补班周末也留空。其他年份及海外节假日请自行调整。已联系、跟进中、尽调中缺少预约时，从更新日起分别留出 3、2、1 个工作日。建议时间随日期滚动，只有保存后才会提醒。</p>
        <p>只采用近 90 天可核对的投资和募资完成披露，每家展示最近一条与最多两条相关记录。新披露按北京时间与上次保存日期比较，同日不重复提醒。机构的投资记录不代表某位合伙人亲自经办。</p>
        <p>引荐参考近两年核对的同轮投资、已投企业和团队资料。公开关系只说明有询问渠道。熟人需在本机标记并核对身份，每家最多显示 6 条。出现竞争提示时只询问对接方式。</p>
        <p>公开版限公开信息。“脱敏及以上”含可申请完整版的机构。脱敏版去除客户与技术机密。完整版需要进入尽调并单独确认。指定竞品冲突、C 级和暂停或结束的目标会移出名单，已保存的跟进仍可从清单查看。</p>
      </details>
    </div>
    <div className={styles.filters} role="group" aria-label="作战表筛选">
      <input type="search" className={styles.privateSearch} autoComplete="off" spellCheck={false}
        value={query} onChange={e => { setQuery(e.target.value); setPreview(null); }} aria-label="搜索作战表" placeholder="搜机构、联系人、项目或引荐人" />
      {filters.map(([value, name]) => <button key={name} type="button" aria-pressed={filter === value}
        onClick={() => { setFilter(value); setPreview(null); }}>{name} {visible.filter(p => filterPlan(p, value)).length}</button>)}
    </div>
    <div className={styles.planActions}>
      <span role="status">显示 {shown.length} 家 · 北京时间</span>
      {!preview && batch.length > 0 && <button type="button" className={styles.inline}
        onClick={() => { setPreview({ slots: batch, original: pool.raw }); report(""); }}>预览排期 · 前 {batch.length} 家新机构</button>}
      <span role="status">{notice}</span>
    </div>
    {preview && <div className={styles.judgment}>
      <strong>确认加入待联系清单</strong>
      <p>仅新增当前筛选中未入清单且无需先复核的机构。保留已有记录，随时可在清单调整或移除。</p>
      {preview.slots.map(s => <div key={s.name}>{display(s.next)} · {s.name} · {s.contact || "经办人待核"}</div>)}
      {!fresh && <p role="alert">名单、设置或时间已有变化，请取消后重新预览。</p>}
      <div className={styles.actions}>
        <button type="button" className={styles.primary} disabled={!fresh} onClick={() => {
          if (fresh && store.schedule(preview.slots, preview.original)) {
            report("已保存 " + batch.length + " 家提醒，没有发送消息。"); setPreview(null);
          }
        }}>确认保存 {preview.slots.length} 家提醒</button>
        <button type="button" className={styles.inline} onClick={() => setPreview(null)}>取消</button>
      </div>
      {store.error && <small role="alert">{store.error}</small>}
    </div>}
    {!shown.length && <p>没有符合条件的计划。请切换筛选，或到融资对接清单查看已保存记录。</p>}
    {shown.map(p => <ActionRow key={p.item.name} plan={p} contacts={props.contacts} report={report} />)}
  </>;
}
