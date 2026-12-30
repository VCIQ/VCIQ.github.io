"use client";

import Link from "next/link";
import { createContext, useContext, useId, useMemo, useState, useSyncExternalStore } from "react";
import type { ventureActivity } from "@/lib/venture-activity";
import type { VentureContact } from "@/lib/venture-contacts";
import { materialPlan } from "@/lib/venture-materials";
import { dashboardNames } from "@/lib/venture-dashboard";
import { priorityList } from "@/lib/venture-priority";
import { conversation } from "@/lib/venture-plan";
import type { Updates } from "@/lib/venture-followup";
import type { Pulse } from "@/lib/venture-pulse";
import { InvestorBrief } from "./venture-brief";
import { PulseCard } from "./venture-pulse";
import { ProgressDashboard } from "./venture-dashboard";
import { MaterialGuide } from "./venture-materials";
import { OfficialRoute } from "./venture-outreach";
import { PoolContext } from "./venture-alerts";
import { poolKey, tiers } from "@/lib/venture-pool";
import { addSchedule, type Pipeline, type ScheduleSlot, PIPELINE_KEY, parsePipeline, pipelineMetrics, pipelineRows, saveEntry, steps, type Due, type Entry, type Step } from "@/lib/venture-pipeline";
import styles from "./venture-channel.module.css";

const changed = "vciq:venture-pipeline";
const labels: Record<Due, string> = {
  overdue: "已逾期", today: "今日待办", soon: "未来 3 天", later: "稍后跟进", none: "未排期", closed: "暂缓或已结束",
};
function subscribe(callback: () => void) {
  const sync = (e: StorageEvent) => { if (e.key === null || e.key === PIPELINE_KEY) callback(); };
  window.addEventListener("storage", sync);
  window.addEventListener(changed, callback);
  return () => {
    window.removeEventListener("storage", sync);
    window.removeEventListener(changed, callback);
  };
}

function snapshot() {
  try { return localStorage.getItem(PIPELINE_KEY); } catch { return ""; }
}

export function usePipeline(open: () => void) {
  const raw = useSyncExternalStore(subscribe, snapshot, () => null);
  const state = useMemo(() => parsePipeline(raw), [raw]);
  const [error, setError] = useState("");
  function persist(next: Pipeline) {
    try { localStorage.setItem(PIPELINE_KEY, JSON.stringify(next)); }
    catch {
      setError("无法保存，请检查当前浏览器的本地存储权限和可用空间。");
      return false;
    }
    setError("");
    window.dispatchEvent(new Event(changed));
    return true;
  }
  function write(name: string, expected: number | null, values: Parameters<typeof saveEntry>[3]) {
    const current = parsePipeline(snapshot());
    const next = current && saveEntry(current, name, expected, values, Date.now());
    if (!next) {
      setError("保存失败。请检查日期和内容，或复制草稿后重新打开已在其他页面修改的记录。");
      return false;
    }
    return persist(next);
  }
  function schedule(slots: ScheduleSlot[], poolSnapshot: string | null) {
    const current = parsePipeline(snapshot());
    const next = current && addSchedule(current, slots, Date.now());
    let samePool = false;
    try { samePool = localStorage.getItem(poolKey) === poolSnapshot; } catch { /* fail closed */ }
    if (!next || !samePool) {
      setError("排期未保存。请核对最新竞品设置、已有跟进和时间，重新选择。");
      return false;
    }
    return persist(next);
  }
  return { entries: state?.entries ?? [], available: !!state, write, schedule, open, error: state ? error :
    "无法读取本地对接清单。请检查浏览器存储权限或数据版本，原记录不会被覆盖。" };
}

export const PipelineContext = createContext<ReturnType<typeof usePipeline> | null>(null);

export function PipelineButton({ name, contact = "" }: { name: string; contact?: string }) {
  const store = useContext(PipelineContext);
  if (!store) return null;
  const saved = store.entries.some(e => e.name === name);
  const label = saved ? "已加入 · 去跟进" : "加入对接清单";
  return <button className={styles.inline} type="button" disabled={!store.available}
    aria-label={label + " · " + name + (contact ? " · " + contact : "")}
    onClick={() => saved ? store.open() : store.write(name, null, { step: "待联系", contact, notes: "", next: "" })}>
    {label}
  </button>;
}

export function PipelineNotice({ now, open, updates }: { now: number; open: boolean; updates: Updates }) {
  const store = useContext(PipelineContext)!;
  const { overdue, today, soon, attention } = pipelineRows(store.entries.filter(e => !updates.blocked.has(e.name)), now);
  return <>
    {store.error && <p role="alert">{store.error}</p>}
    {!open && (attention > 0 || updates.fresh.size > 0) && <div className={styles.reminder} role="status">
      <strong>融资跟进</strong><span>逾期 {overdue} · 今日待办 {today} · 未来 3 天 {soon}</span>
      {updates.fresh.size > 0 && <span>上次保存后有新披露 · {updates.fresh.size} 家可跟进</span>}
      <button type="button" onClick={store.open}>查看清单 →</button>
    </div>}
  </>;
}

type PublicFirm = Pick<ReturnType<typeof ventureActivity>["profiles"][number], "name" | "disclosures">;

export function FollowEditor({ draft, setDraft, contacts, done }: {
  draft: Entry; setDraft: (next: Entry) => void; contacts: VentureContact[]; done: (saved: boolean) => void;
}) {
  const store = useContext(PipelineContext)!;
  const list = useId();
  const name = draft.name;
  return <form autoComplete="off" className={styles.editor} onSubmit={event => {
      event.preventDefault();
      if (store.write(name, draft.updated || null, draft)) done(true);
    }}>
      <label>联系人<input spellCheck={false} list={list} maxLength={120} value={draft.contact} placeholder="输入姓名或选择公开团队成员"
        onChange={e => setDraft({ ...draft, contact: e.target.value })} /></label>
      <datalist id={list}>{contacts.map(p => <option key={p.name} value={p.name}>{p.role}</option>)}</datalist>
      <label>联系进度<select aria-label="联系进度" value={draft.step} onChange={e => setDraft({ ...draft, step: e.target.value as Step })}>
        {steps.map(s => <option key={s}>{s}</option>)}</select></label>
      <label>下次跟进（北京时间）<input type="datetime-local" value={draft.next}
        onChange={e => setDraft({ ...draft, next: e.target.value })} /></label>
      {draft.next && <button type="button" className={styles.inline} onClick={() => setDraft({ ...draft, next: "" })}>清除跟进时间</button>}
      <label>备注<textarea spellCheck={false} maxLength={3000} rows={4} value={draft.notes}
        onChange={e => setDraft({ ...draft, notes: e.target.value })} /></label>
      {store.error && <small role="alert">{store.error}</small>}
      <div className={styles.actions}>
        <button type="submit" className={styles.primary}>保存跟进</button>
        <button type="button" className={styles.inline} onClick={() => done(false)}>取消</button>
      </div>
    </form>;
}

function SavedGuide({ entry }: { entry: Entry }) {
  const pool = useContext(PoolContext)!;
  const [approved, setApproved] = useState(false);
  const plan = materialPlan(pool.available ? pool.byFirm.get(entry.name) : undefined,
    entry, pool.state.rivals, approved, pool.pending);
  return <details>
    <summary>材料建议 · {plan.version}</summary>
    <MaterialGuide plan={plan} approved={approved} onApprove={setApproved} />
  </details>;
}

function PipelineCard({ entry, when, contacts, firm, now, pulse, blocked }: {
  now: number; pulse?: Pulse; blocked: boolean;
  entry: Entry; when: Due; contacts: VentureContact[]; firm?: PublicFirm;
}) {
  const store = useContext(PipelineContext)!;
  const [draft, setDraft] = useState<Entry | null>(null);
  const [removing, setRemoving] = useState<number | null>(null);
  const name = entry.name;
  const pool = useContext(PoolContext);
  const rank = pool?.available ? pool.byFirm.get(name) : undefined;
  const item = rank && pool && !pulse?.blocked ? priorityList([rank], [entry], now,
    { region: "all", rivals: pool.state.rivals }).items[0] : undefined;
  const guide = pool && item && materialPlan(rank, entry, pool.state.rivals, false, pool.pending);
  function edit(next: Entry) { setRemoving(null); setDraft(next); }
  return <article>
    <small><strong>{entry.step}</strong> · <span className={when === "overdue" ? styles.urgent : undefined}>
      {blocked ? "需先复核" : labels[when]}</span></small>
    <h3>{name}</h3>
    {rank && <Link prefetch={false} href="/?channel=venture&view=pool">广告候选池 · {rank.level} · {tiers[rank.level]} →</Link>}
    {pool && !draft && <SavedGuide key={JSON.stringify([entry.updated, entry.contact, pool.raw, pool.pending, rank?.level,
      rank?.exposure, rank?.similar.length, rank?.paused, rank?.best?.url])} entry={entry} />}
    {firm && <OfficialRoute firm={firm.name} />}
    {item && guide && guide.version !== "暂缓发送" && <details>
      <summary>个性化沟通 · {item.name}</summary>
      <InvestorBrief item={item} entry={entry} contacts={contacts} paths={[]} talk={conversation(item, [], blocked)}
        news={pulse?.latest} guide={blocked ? { ...guide, review: true } : guide} editing={!!draft}
        onChoose={contact => edit({ ...(draft ?? entry), contact })} />
    </details>}
    <PulseCard pulse={pulse} base={entry} draft={draft} onDraft={edit} />
    {draft ? <FollowEditor draft={draft} setDraft={edit} contacts={contacts} done={() => setDraft(null)} /> : <>
      {entry.contact && <p>联系人 · {entry.contact}</p>}
      {entry.reached && <small>首次记录顺序 · {entry.reached.join(" → ")}</small>}
      {entry.next && when !== "closed" && <p>下次跟进 · <time dateTime={entry.next + "+08:00"}>{entry.next.replace("T", " ")}</time></p>}
      {entry.notes && <p className={styles.notes}>{entry.notes}</p>}
      <div className={styles.actions}>
        {removing !== null ? <>
          <small>同时删除联系人、时间和备注？</small>
          <button type="button" className={styles.inline} onClick={() => store.write(name, removing, null)}>确认移除</button>
          <button type="button" className={styles.inline} onClick={() => setRemoving(null)}>保留</button>
        </> : <>
          <button type="button" className={styles.inline} onClick={() => edit(entry)}>编辑跟进</button>
          {firm && <Link prefetch={false}
            href={"/?channel=venture&view=directory&q=" + encodeURIComponent(firm.name)}>机构画像</Link>}
          {firm?.disclosures.some(d => d.kind === "investment" && !d.automatic) && <Link prefetch={false}
            href={"/?channel=venture&view=investments&facet=verified&q=" + encodeURIComponent(firm.name)}>投资披露</Link>}
          <button type="button" className={styles.inline} onClick={() => setRemoving(entry.updated)}>移出清单</button>
        </>}
      </div>
    </>}
  </article>;
}

export function PipelinePanel({ now, contacts, firms, onView, updates }: {
  updates: Updates;
  now: number; contacts: VentureContact[]; firms: ReadonlyMap<string, PublicFirm>; onView: (view: string) => void;
}) {
  const { entries, available } = useContext(PipelineContext)!;
  const [query, setQuery] = useState("");
  const [stage, setStage] = useState("");
  const [filter, setFilter] = useState("");
  const [selected, setSelected] = useState("");
  const { fresh, blocked } = updates;
  const { stages, conversions } = pipelineMetrics(entries, now);
  const { attention } = pipelineRows(entries.filter(e => !blocked.has(e.name)), now);
  function select(step: string, due = "", group = "") {
    setSelected(group);
    setStage(step);
    setFilter(due);
    setQuery("");
  }
  const names = selected ? dashboardNames(entries, now, fresh, blocked, selected) : null;
  const rows = pipelineRows(entries.filter(e => !blocked.has(e.name)), now, query, stage, filter);
  const { overdue, today, soon } = rows;
  const all = names ? entries.filter(e => names.has(e.name)) : entries;
  const { matched } = ["attention", "overdue", "today", "soon", "later", "none"].includes(filter) ?
    rows : pipelineRows(all, now, query, stage, filter);
  if (!available) return null;
  return <section className={styles.matcher} aria-label="个人融资对接清单">
    <h2>融资对接清单</h2>
    <Link prefetch={false} href="/?channel=venture&view=pool&facet=plan">融资对接作战表 →</Link>
    <p>仅保存在当前浏览器。清除站点数据会删除清单。新动态只计近 90 天已核对的投资或募资完成披露，披露日期须晚于上次保存日。</p>
    <ProgressDashboard entries={entries} now={now} fresh={fresh} blocked={blocked} selected={selected}
      onSelect={id => select("", "", id)} />
    <section className={styles.progressPanel} aria-label="融资对接进度看板">
      <h3>融资对接进度 · {entries.length} 家</h3>
      <div className={styles.stageGrid} role="group" aria-label="按当前进度查看机构">
        {[{ step: "全部机构", count: entries.length }, ...stages, { step: "待跟进", count: attention }].map(({ step, count }) => {
          const key = step === "全部机构" || step === "待跟进" ? "" : step;
          const period = step === "待跟进" ? "attention" : "";
          return <button key={step} type="button" aria-pressed={!selected && !query && stage === key && filter === period}
            onClick={() => select(key, period)}>
            {step}<strong>{count}</strong>
          </button>;
        })}
      </div>
      <div className={styles.rates}>
        {conversions.map(r => <div key={r.from}>
          <span>{r.from} → {r.to}</span>
          <strong>{r.percent === null ? "—" : r.percent + "%"}</strong>
          <small>{r.base ? r.converted + " / " + r.base + " 家" : "尚无起始记录"}</small>
        </div>)}
      </div>
      <small>点击阶段筛选。待跟进含可推进机构中逾期、今日和未来 3 天的安排。</small>
      <details>
        <summary>转化率怎么算</summary>
        <p>以清单里记录过起始阶段的机构为分母，首次记录目标阶段晚于起始阶段的机构为分子，每家计一次。
          旧记录从原有状态开始统计，跳过的阶段不补记。移出清单后不再计入。“已完成”指你标记该次对接结束，不代表融资到账。</p>
      </details>
    </section>
    <div className={styles.filters}>
      <button type="button" onClick={() => onView("pool")}>查看分级与竞品预警</button>
      <button type="button" onClick={() => onView("project")}>从项目匹配添加</button>
      <button type="button" onClick={() => onView("contacts")}>从投资人画像添加</button>
      <button type="button" onClick={() => onView("directory")}>从机构画像添加</button>
    </div>
    {entries.length === 0 ? <p>还没有候选机构。点击“加入对接清单”，即可在这里记录联系人和下次跟进时间。</p> : <>
      <div className={styles.filters}>
        <input className={styles.privateSearch} type="search" spellCheck={false} autoComplete="off" value={query}
          aria-label="搜索本地清单" placeholder="搜索机构、联系人或备注" onChange={e => { setSelected(""); setQuery(e.target.value); }} />
        <select aria-label="按联系进度筛选" value={stage} onChange={e => { setSelected(""); setStage(e.target.value); }}>
          <option value="">全部进度</option>{steps.map(s => <option key={s}>{s}</option>)}
        </select>
      </div>
      <div className={styles.filters} role="group" aria-label="按跟进时间筛选">
        {[["", "全部"], ["overdue", "已逾期 " + overdue], ["today", "今日待办 " + today], ["soon", "未来 3 天 " + soon],
          ["later", "稍后跟进"], ["none", "未排期"], ["closed", "暂缓或已结束"]].map(([id, title]) =>
          <button key={id} type="button" aria-pressed={!selected && filter === id} onClick={() => { setSelected(""); setFilter(id); }}>{title}</button>)}
        <span role="status">{filter === "attention" && "待跟进 · "}{matched.length} 家</span>
      </div>
      {!matched.length && <p>没有符合条件的记录。</p>}
      <div className={styles.grid}>{matched.map(({ entry, when }) =>
        <PipelineCard key={entry.name} entry={entry} when={when} now={now} pulse={updates.byName.get(entry.name)}
          blocked={blocked.has(entry.name)} firm={firms.get(entry.name)}
          contacts={contacts.filter(p => p.firm === entry.name && p.kind !== "author")} />)}</div>
    </>}
  </section>;
}
