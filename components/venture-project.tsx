"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import type { FitRow } from "@/lib/venture-fit";
import type { VentureContact } from "@/lib/venture-contacts";
import { matchProject, overlap, projectRounds, projectTracks, type ProjectInput, type ProjectResult } from "@/lib/venture-project";
import { Follow } from "./venture-personal";
import { PipelineButton } from "./venture-pipeline";
import styles from "./venture-channel.module.css";

const examples = ["AI4广告，天使轮", "自动投放优化，天使+轮", "AI 对话广告，A 轮", "广告效果测量，A 轮",
  "AI 制药，种子轮", "硅光芯片，A 轮", "灵巧手，C3 轮", "视觉脑机接口，C+ 轮"];
const empty: ProjectInput = { brief: "", track: "", round: "" };
const reader = (view: string, name: string) =>
  "/?channel=venture&view=" + view + "&q=" + encodeURIComponent(name);

type Firm = FitRow["firm"];
type Row = ProjectResult["rows"][number];
type Goal = ProjectResult["goal"];

function Candidate({ firm, contacts, goal, row, sectors }: {
  firm: Firm; contacts: VentureContact[]; goal: Goal; row?: Row; sectors?: string[];
}) {
  const best = row?.cases[0];
  const similar = best?.labels.length;
  const team = contacts.filter(p => p.firm === firm.name);
  const related = team.map(p => ({ person: p, fields: p.sectors.filter(s => overlap(s, goal)) }))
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
    <small><strong>{!best ? "仅机构画像" : similar ? "同细分方向" : "同赛道"}</strong>
      {best && goal.round ? (best.exact ? " · 同轮次" : " · 同阶段，轮次不同") : ""}</small>
    <h3><Link prefetch={false} href={reader("directory", firm.name)}>{firm.name} →</Link></h3>
    {row && best ? <>
      <p>匹配方向 · {(similar ? best.labels : best.topics).join("、")}</p>
      <small>近一年 {row.projects} 个匹配项目 · 近 90 天 {row.recent} 个 · 近一年领投或独投 {row.leads} 个</small>
      {caseLink(best)}
      {row.cases.length > 1 && <details><summary>再看 {row.cases.length - 1} 轮相关投资</summary>
        {row.cases.slice(1).map(caseLink)}</details>}
      {row.close && <p>近半年募资 · <a href={row.close.url} target="_blank" rel="noopener noreferrer">
        {row.close.title} ↗</a> · {row.close.date}</p>}
    </> : <><p>公开方向 · {sectors?.join("、")}</p><small>近一年未见对应投资案例，轮次偏好待核。</small></>}
    {related.length > 0 && <div className={styles.event}>
      <small>个人公开方向有交集</small>
      {related.slice(0, 2).map(({ person: p, fields }) => <p key={p.name}><a href={p.url} target="_blank"
        rel="noopener noreferrer">{p.name} ↗</a> · {p.role}<small>{fields.join(" · ")}</small></p>)}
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
  const { exact, detail: close } = result;
  const candidates = filter === "precise" ? result.precise : filter === "detail" ? close : filter === "round" ? exact : rows;
  const size = filter === "profiles" ? references.length : candidates.length;
  if (!result.ready) return <p role="status">未识别出具体方向。请手动选择赛道，或补充产品、技术和应用场景。</p>;
  return <section aria-label="候选投资机构">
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
        onClick={() => { setFilter(String(id)); setLimit(12); }}>{label} {n}</button>)}
      <span role="status">{size} 家</span>
    </div>
    <small className={styles.note}>按近 365 天已核对投资筛选，同一笔投资须匹配方向和所选融资阶段。
      依次优先考虑细分方向、赛道交集、相同轮次、近期项目数和领投记录。{otherPhase > 0 &&
        "另有 " + otherPhase + " 家方向相近，因阶段不同或不明已排除。"}机构过去的投资不代表本轮投资意愿。</small>
    {filter === "profiles" && <p>仅按机构方向列为备选。这里没有相应的投资案例，无法据此确认融资轮次偏好。</p>}
    {filter === "detail" && goal.round && !result.precise.length && close.length > 0 &&
      <p role="status">暂未找到同方向的{goal.round}案例。以下机构投过同一阶段的其他轮次。</p>}
    {filter === "deals" && goal.labels.length > 0 && !close.length && rows.length > 0 &&
      <p role="status">没有同细分方向的案例。下方机构只在大类赛道有交集。</p>}
    {!size && <p role="status">{filter === "profiles" ? "暂无仅凭画像匹配的机构。" :
      "当前条件没有匹配案例。可切换到有投资案例、仅画像参考，或将融资轮次设为不限。"}</p>}
    <div className={styles.grid}>
      {filter === "profiles" ? references.slice(0, limit).map(r =>
        <Candidate key={r.firm.name} {...r} contacts={contacts} goal={goal} />) :
        candidates.slice(0, limit).map(r =>
          <Candidate key={r.firm.name} firm={r.firm} row={r} contacts={contacts} goal={goal} />)}
    </div>
    {size > limit && <button type="button" className={styles.more}
      onClick={() => setLimit(n => n + 12)}>继续查看 · 还有 {size - limit} 家</button>}
  </section>;
}

export function ProjectMatcher({ profiles, contacts, now }: {
  profiles: Firm[]; contacts: VentureContact[]; now: number;
}) {
  const [draft, setDraft] = useState(empty);
  const [input, setInput] = useState<ProjectInput | null>(null);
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
      {examples.map(brief => <button type="button" className={styles.inline} key={brief}
        onClick={() => { const next = { ...empty, brief }; setDraft(next); setInput(next); }}>{brief}</button>)}
    </div>
    {result && <Candidates key={JSON.stringify(input)} result={result} contacts={contacts} />}
  </section>;
}
