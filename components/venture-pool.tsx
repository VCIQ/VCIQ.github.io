"use client";

import Link from "next/link";
import { useContext, useId, useState } from "react";
import { setLevel, splitRivals, tiers, type PoolRow, type Tier } from "@/lib/venture-pool";
import { marketingFocus } from "@/lib/venture-marketing";
import { PoolContext } from "./venture-alerts";
import { OfficialRoute, PersonEvidence } from "./venture-outreach";
import { PipelineButton } from "./venture-pipeline";
import styles from "./venture-channel.module.css";

function RivalEditor() {
  const { raw, state, available, write, suggestions, pending } = useContext(PoolContext)!;
  const [edit, setEdit] = useState<{ name: string; text: string; original: string | null } | null>(null);
  const [saved, setSaved] = useState(false);
  if (!available) return null;
  const names = splitRivals(edit?.text ?? "");
  return <>
    <div className={styles.filters}>
      <button type="button" aria-expanded={!!edit} onClick={() => {
        setSaved(false);
        setEdit(edit ? null : { name: state.name, text: state.rivals.join("\n"), original: raw });
      }}>{edit ? "取消编辑" : "设置项目名与竞品"}</button>
      <span role="status">{saved && "已保存 · "}指定竞品 {state.rivals.length} 家 · 匹配到名称 {state.rivals.length - pending.length} 个</span>
    </div>
    {edit && <form className={styles.editor} autoComplete="off" onSubmit={e => {
      e.preventDefault();
      if (write({ ...state, name: edit.name.trim(), rivals: names }, edit.original)) {
        setEdit(null); setSaved(true);
      }
    }}>
      <label>本地项目名（可选）<input value={edit.name} autoComplete="off" maxLength={60}
        spellCheck={false} onChange={e => setEdit({ ...edit, name: e.target.value })} /></label>
      <label>直接竞品（每行一个公司全名或已核对别名）
        <textarea rows={4} autoComplete="off" spellCheck={false} value={edit.text}
          placeholder="例如 LeapMind Growth 或 GrowthGPT" onChange={e => setEdit({ ...edit, text: e.target.value })} />
      </label>
      <label>从竞品库或站内融资项目添加
        <select value="" onChange={e => {
          if (e.target.value) setEdit({ ...edit, text: [...names, e.target.value].join("\n") });
        }}>
          <option value="">请选择项目</option>
          {suggestions.map(name => <option key={name} disabled={names.includes(name)}>{name}</option>)}
        </select>
      </label>
      <small>只添加你确认的直接竞品。删除对应行并保存即可取消指定。使用完整名称匹配，不做关键词猜测。</small>
      <div className={styles.actions}>
        <button type="submit" className={styles.primary}>保存项目设置</button>
        <button type="button" className={styles.inline} onClick={() => setEdit(null)}>取消</button>
      </div>
    </form>}
    {pending.length > 0 && <p role="status" className={styles.notes}>未匹配到投资记录的名称有 {pending.join("、")}。请核对别名，仍需自行确认投资关系。</p>}
  </>;
}

function PoolCard({ row }: { row: PoolRow }) {
  const { state, write, available } = useContext(PoolContext)!;
  const { firm, best, relevant, team, latest, direct, level, manual, automatic } = row;
  const name = firm.name;
  const target = encodeURIComponent(name);
  const person = team.find(p => p.project && relevant.some(d => d.title === p.project?.name)) ??
    team.find(p => !p.project && p.workEmail) ?? team.find(p => !p.project);
  return <article>
    <div className={styles.poolGrade} data-grade={level}>
      <strong>{level} · {tiers[level]}</strong>
      <small>{direct.length ? "竞品预警优先" : manual ? "手动分级" : "系统建议"}</small>
    </div>
    <h3><Link href={"/?channel=venture&view=directory&q=" + target} prefetch={false}>{name} →</Link></h3>
    <small>{firm.region} · {row.score} 分 · {row.pitch ? "有 BP 入口" : row.reach ? "有公开联系方式" : "待找对接渠道"}</small>
    {best ? <div className={styles.event}>
      <small>{[marketingFocus(best.sector ?? "")?.[1] ?? best.sector, best.round, best.role, best.date].filter(Boolean).join(" · ")}</small>
      <a href={best.url} target="_blank" rel="noopener noreferrer">{best.title} ↗</a>
      {best.note && <p>{best.note}</p>}
    </div> : <p>{row.mandate ? "公开方向 · " + row.mandate : "已加入个人清单"} · 未见匹配案例</p>}
    <small>近 90 天已投 {row.active} 个项目{latest && <> · 最近
      {" "}<a href={latest.url} target="_blank" rel="noopener noreferrer">{latest.title} ↗</a> · {latest.date}</>}</small>
    <OfficialRoute firm={name} compact />
    {person && <div className={styles.event}>
      <a href={person.url} target="_blank" rel="noopener noreferrer">{person.name} ↗</a> · {person.role}
      {person.project ? null : <small>公开方向 · {person.sectors.join("、")} · 未确认经办</small>}
      <PersonEvidence person={person} />
    </div>}
    <div className={styles.filters}>
      <label>分级
        <select aria-label={name + "分级"} value={direct.length ? "" : manual ?? ""} disabled={!available || !!direct.length}
          onChange={e => write(setLevel(state, name, e.target.value as Tier | ""))}>
          <option value="">自动 · {automatic}</option>
          {Object.entries(tiers).map(([key, title]) => <option key={key} value={key}>{key} · {title}</option>)}
        </select>
      </label>
      {direct.length > 0 && manual && <small>已暂停手动等级 {manual}，解除竞品预警后恢复。</small>}
    </div>
    <div className={styles.actions}>
      <PipelineButton name={name} />
      {team.length > 0 && <Link prefetch={false} href={"/?channel=venture&view=contacts&q=" + target}>查看团队 →</Link>}
      {relevant.length > 1 && <Link prefetch={false} href={"/?channel=venture&view=investments&facet=verified&q=" + target}>其他投资 →</Link>}
    </div>
  </article>;
}

const alert = (row: PoolRow) => Boolean(row.direct.length || row.similar.length);
export function CandidatePool({ facet, onFacet }: { facet: string; onFacet: (id: string) => void }) {
  const { rows, state } = useContext(PoolContext)!;
  const [region, setRegion] = useState("cn");
  const [grade, setGrade] = useState("");
  const [route, setRoute] = useState("");
  const [query, setQuery] = useState("");
  const [limit, setLimit] = useState(12);
  const id = useId();
  const onlyAlerts = facet === "alerts";
  const alerts = rows.filter(alert);
  const direct = alerts.filter(r => r.direct.length);
  const selected = (onlyAlerts ? alerts : rows).filter(r => {
    if (!onlyAlerts && region === "cn" && !r.domestic) return false;
    if (route === "bp" && !r.pitch || route === "saved" && !r.saved || route === "recent" && !r.active) return false;
    return !query.trim() || [r.firm.name, ...r.firm.aliases, ...r.team.map(p => p.name),
      ...[...r.relevant, ...r.direct].flatMap(d => [d.title, d.sector])].join(" ").toLowerCase().includes(query.trim().toLowerCase());
  });
  const matched = selected.filter(row => !grade || row.level === grade);
  function reset() {
    setRegion("cn"); setLimit(12); setGrade(""); setRoute(""); setQuery("");
  }
  return <section className={styles.matcher} aria-label="AI4广告融资候选池">
    <h2 className={styles.notes}>{state.name ? state.name + " · " : ""}AI4广告融资候选池</h2>
    <p>按 AI 自动投放与早期融资筛选。项目名、竞品和手动分级只存在当前浏览器，清除站点数据会删除这些设置。</p>
    <div className={styles.reminder} role="status">
      <strong>竞争性投资预警</strong>
      <span>全部地区 · 投过指定竞品 {direct.length} 家 · 自动投放相近待核 {alerts.length - direct.length} 家</span>
      <button type="button" onClick={() => { reset(); onFacet(onlyAlerts ? "" : "alerts"); }}>
        {onlyAlerts ? "返回候选池" : "查看全部预警 →"}</button>
    </div>
    <p>核对范围包括站内历年已核对投资和共同投资，不限融资阶段。未发现记录仍需确认。自动线索和收购单独处理。</p>
    <RivalEditor />
    <div className={styles.examples}>
      <Link href="/?channel=venture&view=peers" prefetch={false}>打开竞品库，按产品能力对比 →</Link>
    </div>
    <details className={styles.poolRules}>
      <summary>查看分级依据和信息披露建议</summary>
      <p>业务匹配取最高一项。自动投放 4 分，广告采购、B2B 广告、素材、测量、电商及出海营销 3 分，其他广告营销 2 分，AI 应用或企业服务相关案例或方向 1 分。该案例在早期另加 1 分。</p>
      <p>官网 BP 渠道加 2 分，仅有公开咨询渠道或相关人员工作邮箱加 1 分。近 90 天有已核对投资加 1 分，包含其他赛道。国内有对接渠道的相关机构和已加入对接清单的机构一并列入。</p>
      <p>A 级需至少 6 分、早期案例、BP 入口且无预警，先发脱敏简介。B 级需方向相关且至少 4 分，先核实接收方式和业务重叠。其余为 C 级。可手动调整，但投过指定竞品的机构固定为 C 级，暂缓提供客户、算法和账户数据。</p>
    </details>
    <div className={styles.filters} role="group" aria-label="按分级筛选">
      {[["", "全部"], ...Object.entries(tiers)].map(([key, title]) =>
        <button key={key} type="button" aria-pressed={grade === key} onClick={() => { setGrade(key); setLimit(12); }}>
          {key && key + " · "}{title} {selected.filter(r => !key || r.level === key).length}</button>)}
    </div>
    <div className={styles.filters}>
      {!onlyAlerts && <select aria-label="选择机构地区" value={region} onChange={e => { setRegion(e.target.value); setLimit(12); }}>
        <option value="cn">国内机构</option><option value="all">全部地区</option>
      </select>}
      <select aria-label="候选条件" value={route} onChange={e => { setRoute(e.target.value); setLimit(12); }}>
        <option value="">全部条件</option><option value="bp">有 BP 入口</option><option value="recent">近 90 天有投资</option>
        <option value="saved">已加入对接清单</option>
      </select>
      <input type="search" value={query} spellCheck={false} autoComplete="off" className={styles.privateSearch}
        aria-label="搜索候选池" placeholder="搜机构、投资人或项目" onChange={e => { setQuery(e.target.value); setLimit(12); }} />
      <span id={id} role="status">{onlyAlerts ? "全部地区预警" : "当前候选"} · {matched.length} 家</span>
    </div>
    {!matched.length && <p>当前条件没有记录。<button type="button" className={styles.inline} onClick={reset}>重置筛选</button></p>}
    <div className={styles.grid} aria-describedby={id}>
      {matched.slice(0, limit).map(row => <PoolCard key={row.firm.name} row={row} />)}
    </div>
    {matched.length > limit && <button type="button" className={styles.more}
      onClick={() => setLimit(n => n + 12)}>继续查看 · 还有 {matched.length - limit} 家</button>}
  </section>;
}
