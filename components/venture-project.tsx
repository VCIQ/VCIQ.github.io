"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import type { FitRow } from "@/lib/venture-fit";
import type { VentureContact } from "@/lib/venture-contacts";
import { matchProject, overlap, projectRounds, projectTracks, type ProjectInput, type ProjectResult } from "@/lib/venture-project";
import { Follow } from "./venture-personal";
import { PipelineButton } from "./venture-pipeline";
import { OfficialRoute, PersonEvidence } from "./venture-outreach";
import { acceptsPitch, outreachFor } from "@/lib/venture-outreach";
import styles from "./venture-channel.module.css";

const presets = new Map([["auto-angel", "AI 自动投放优化，天使轮"], ["ads-angel", "AI4广告，天使轮"],
  ["placement", "广告投放，天使轮"], ["dialogue", "AI 对话广告，A 轮"]]);
const examples = ["AI4广告，天使轮", "AI 自动投放优化，天使轮", "广告投放，天使轮", "AI 对话广告，A 轮", "广告效果测量，A 轮",
  "AI 制药，种子轮", "硅光芯片，A 轮", "灵巧手，C3 轮", "视觉脑机接口，C+ 轮"];
const empty: ProjectInput = { brief: "", track: "", round: "" };
const reader = (view: string, name: string) =>
  "/?channel=venture&view=" + view + "&q=" + encodeURIComponent(name);

type Firm = FitRow["firm"];
type Row = ProjectResult["rows"][number];
type Goal = ProjectResult["goal"];

function Candidate({ firm, contacts, goal, row, sectors, rank }: {
  firm: Firm; contacts: VentureContact[]; goal: Goal; row?: Row; sectors?: string[]; rank?: number;
}) {
  const best = row?.cases[0];
  const similar = best?.labels.length;
  const team = contacts.filter(p => p.firm === firm.name);
  const named = team.filter(p => p.project && row?.evidence.cases.some(c => c.deal.title === p.project?.name));
  const related = team.filter(p => !p.project).map(p => ({ person: p, fields: p.sectors.filter(s => overlap(s, goal)) }))
    .filter(p => p.fields.length).sort((a, b) => b.fields.length - a.fields.length);
  const caseLink = (c: Row["cases"][number]) => <div className={styles.event}
    key={JSON.stringify([c.deal.title, c.deal.round, c.deal.url])}>
    <small>{[c.deal.date, c.deal.sector, c.deal.round, c.deal.role].filter(Boolean).join(" · ")}</small>
    <a href={c.deal.url} target="_blank" rel="noopener noreferrer">{c.deal.title} ↗</a>
    {c.deal.note && <p>{c.deal.note}</p>}
    <small>{c.deal.publisher}{c.deal.roundAmount && " · 整轮融资 " + c.deal.roundAmount}</small>
  </div>;
  return <article>
    <Follow name={firm.name} />
    <small>{rank && <strong className={styles.rank}>第 {rank} 名</strong>}<strong>{!best ? "仅机构画像" : similar ? "同细分方向" : "同赛道"}</strong>
      {best && goal.round ? (best.exact ? " · 同轮次" : " · 同阶段，轮次不同") : ""}</small>
    <h3><Link prefetch={false} href={reader("directory", firm.name)}>{firm.name} →</Link></h3>
    {row && best ? <>
      <p>匹配方向 · {(similar ? best.labels : best.topics).join("、")}</p>
      {row.signals.length > 0 && <div className={styles.rankReasons}>{row.signals.map(s => <strong key={s}>{s}</strong>)}</div>}
      <small>近一年 {row.projects} 个匹配项目 · 近 90 天 {row.recent} 个 · 近一年领投或独投 {row.leads} 个</small>
      {caseLink(best)}
      {row.cases.length > 1 && <details><summary>再看 {row.cases.length - 1} 轮相关投资</summary>
        {row.cases.slice(1).map(caseLink)}</details>}
      {row.close && <p>近半年募资 · <a href={row.close.url} target="_blank" rel="noopener noreferrer">
        {row.close.title} ↗</a> · {row.close.date}</p>}
    </> : <><p>公开方向 · {sectors?.join("、")}</p><small>近一年未见对应投资案例，轮次偏好待核。</small></>}
    <OfficialRoute firm={firm.name} />
    {named.length > 0 && <div className={styles.event}>
      <small>案例相关投资人</small>
      {named.map(p => <p key={p.name}><a href={p.url} target="_blank" rel="noopener noreferrer">{p.name} ↗</a> · {p.role}
        <PersonEvidence person={p} /></p>)}
    </div>}
    {related.length > 0 && <div className={styles.event}>
      <small>个人方向有交集 · 未确认经办该项目</small>
      {related.slice(0, 2).map(({ person: p, fields }) => <p key={p.name}><a href={p.url} target="_blank"
        rel="noopener noreferrer">{p.name} ↗</a> · {p.role}<small>{fields.join(" · ")}</small><PersonEvidence person={p} /></p>)}
    </div>}
    <div className={styles.actions}>
      <PipelineButton name={firm.name} />
      {team.length > 0 && <Link prefetch={false} href={reader("contacts", firm.name)}>公开团队 {team.length}</Link>}
      {firm.officialUrl && <a href={firm.officialUrl} target="_blank" rel="noopener noreferrer">机构官网 ↗</a>}
      {firm.entry?.source && <a href={firm.entry.source} target="_blank" rel="noopener noreferrer">画像来源 ↗</a>}
      {row && <Link prefetch={false} href={reader("investments", firm.name) + "&facet=verified"}>投资明细</Link>}
    </div>
  </article>;
}

function Candidates({ result, contacts }: { result: ProjectResult; contacts: VentureContact[] }) {
  const { goal, rows, references, otherPhase } = result;
  const [filter, setFilter] = useState(result.detail.length ? "detail" : rows.length ? "deals" :
    references.length ? "profiles" : "deals");
  const [limit, setLimit] = useState(12);
  const [outreach, setOutreach] = useState("");
  const { exact, detail: close } = result;
  const ranked = filter === "precise" ? result.precise : filter === "detail" ? close : filter === "round" ? exact : rows;
  const candidates = ranked.filter(row => outreach === "bp" ? acceptsPitch(row.firm.name) :
    outreach === "route" ? !!outreachFor(row.firm.name) : outreach === "lead" ? row.evidence.leads > 0 :
    outreach === "close" ? !!row.close : true);
  const size = filter === "profiles" ? references.length : candidates.length;
  if (!result.ready) return <p role="status">未识别出具体方向。请手动选择赛道，或补充产品、技术和应用场景。</p>;
  return <section aria-label="候选投资机构">
    <h2>{filter === "profiles" ? "机构画像参考" : "投资机构推荐排名"}</h2>
    <p>匹配条件　<strong>{[...new Set([...goal.topics.map(t => t.label), ...goal.labels])].join(" · ")}</strong>
      {"　"}{goal.round ? goal.round + "（" + goal.phase + "）" : "不限轮次"}</p>
    <div className={styles.filters} role="group" aria-label="筛选匹配依据">
      {[
        ["deals", "有投资案例", rows.length],
        ...(goal.labels.length ? [["detail", "同细分方向", close.length]] : []),
        ...(goal.round && goal.labels.length ? [["precise", "同细分且同轮次", result.precise.length]] : []),
        ...(goal.round ? [["round", "仅同轮次", exact.length]] : []),
        ["profiles", "仅画像参考", references.length],
      ].map(([id, label, n]) => <button type="button" key={id} aria-pressed={filter === id}
        onClick={() => { setFilter(String(id)); setOutreach(""); setLimit(12); }}>{label} {n}</button>)}
      {filter !== "profiles" && <label>进一步筛选
        <select value={outreach} onChange={e => { setOutreach(e.target.value); setLimit(12); }}>
          <option value="">全部候选</option>
          <option value="bp">有 BP 入口（{ranked.filter(r => acceptsPitch(r.firm.name)).length}）</option>
          <option value="route">有机构对接渠道（{ranked.filter(r => outreachFor(r.firm.name)).length}）</option>
          <option value="lead">有相关领投或独投（{ranked.filter(r => r.evidence.leads).length}）</option>
          <option value="close">近半年完成募资（{ranked.filter(r => r.close).length}）</option>
        </select>
      </label>}
      <span role="status">{size} 家</span>
    </div>
    {filter !== "profiles" && <details className={styles.note}>
      <summary>排名依据 · 同方向、同轮次优先</summary>
      <p>近 365 天内，先比较同一笔投资是否匹配细分方向、是否同轮次，再比较匹配的方向数量。
        匹配程度相同时，领投或独投、近 180 天完成募资、近 90 天有投资各算一项，符合项多的在前。
        再按相关领投项目数、近期项目数、披露日期排序。联合领投计入领投，投资只看最匹配的案例。</p>
      <p>仅计已核对披露，募资只计终关或募集完成。历史记录无法证明当前资金余额或投资意愿。
        {otherPhase > 0 && "另有 " + otherPhase + " 家因阶段不同或不明已排除。"}</p>
    </details>}
    {filter === "profiles" && <p>仅按机构方向列为备选。这里没有相应的投资案例，无法据此确认融资轮次偏好。</p>}
    {filter === "detail" && goal.round && !result.precise.length && close.length > 0 &&
      <p role="status">暂未找到同方向的{goal.round}案例。以下机构投过同一阶段的其他轮次。</p>}
    {filter === "deals" && goal.labels.length > 0 && !close.length && rows.length > 0 &&
      <p role="status">没有同细分方向的案例。下方机构只在大类赛道有交集。</p>}
    {!size && <p role="status">{filter === "profiles" ? "暂无仅凭画像匹配的机构。" : outreach ?
      "当前没有符合条件的公开记录，请切换至全部候选。" :
      "当前条件没有匹配案例。可切换到有投资案例、仅画像参考，或将融资轮次设为不限。"}</p>}
    <div className={styles.grid}>
      {filter === "profiles" ? references.slice(0, limit).map(r =>
        <Candidate key={r.firm.name} {...r} contacts={contacts} goal={goal} />) :
        candidates.slice(0, limit).map((r, i) =>
          <Candidate key={r.firm.name} firm={r.firm} rank={i + 1} row={r} contacts={contacts} goal={goal} />)}
    </div>
    {size > limit && <button type="button" className={styles.more}
      onClick={() => setLimit(n => n + 12)}>继续查看 · 还有 {size - limit} 家</button>}
  </section>;
}

export function ProjectMatcher({ profiles, contacts, now, preset = "" }: {
  profiles: Firm[]; contacts: VentureContact[]; now: number; preset?: string;
}) {
  // Only public examples can be preselected. Never restore a private brief from a URL.
  const [draft, setDraft] = useState(() => ({ ...empty, brief: presets.get(preset) ?? "" }));
  const [input, setInput] = useState<ProjectInput | null>(draft.brief ? draft : null);
  const result = useMemo(() => input ? matchProject(profiles, input, now) : null, [profiles, input, now]);
  function update(patch: Partial<ProjectInput>) {
    setDraft(old => ({ ...old, ...patch }));
    setInput(null);
  }
  const ready = !!draft.brief.trim() || !!draft.track;
  return <section className={styles.matcher} aria-label="项目反向匹配">
    <h2>给项目找投资机构</h2>
    <p>写明产品、核心技术和目标客户。简介仅在本页匹配，不上传、不保存，离开后清空。</p>
    <form onSubmit={e => { e.preventDefault(); if (ready) setInput(draft); }} autoComplete="off">
      <label className={styles.pitch}>项目简介
        <textarea value={draft.brief} rows={3} maxLength={1200} spellCheck={false} autoComplete="off"
          onChange={e => update({ brief: e.target.value })}
          placeholder="例如，面向药企开发 AI 制药平台，通过机器学习筛选候选分子，计划募集种子轮。" />
      </label>
      <div className={styles.projectControls}>
        <label>项目赛道<select value={draft.track} onChange={e => update({ track: e.target.value })}>
          <option value="">从简介识别</option>
          {projectTracks.map(t => <option key={t.id} value={t.id}>{t.label}</option>)}
        </select></label>
        <label>融资轮次<select value={draft.round} onChange={e => update({ round: e.target.value })}>
          <option value="">从简介识别</option><option value="any">不限轮次</option>
          {projectRounds.map(r => <option key={r} value={r}>{r}</option>)}
        </select></label>
        <button type="submit" disabled={!ready} className={styles.primary}>匹配机构</button>
        <button type="button" className={styles.inline} onClick={() => update(empty)}>清空</button>
      </div>
    </form>
    <div className={styles.examples}>试用示例
      <Link prefetch={false} href="/?channel=venture&view=pool">AI4广告候选池与竞品预警 →</Link>
      {examples.map(brief => <button type="button" className={styles.inline} key={brief}
        onClick={() => { const next = { ...empty, brief }; setDraft(next); setInput(next); }}>{brief}</button>)}
    </div>
    {result && <Candidates key={JSON.stringify(input)} result={result} contacts={contacts} />}
  </section>;
}
