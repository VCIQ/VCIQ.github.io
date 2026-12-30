"use client";

import Link from "next/link";
import { useContext, useState } from "react";
import { handled } from "@/lib/venture-contacts";
import { marketingFocus } from "@/lib/venture-marketing";
import { priorityList, type PriorityItem, type PriorityOptions } from "@/lib/venture-priority";
import { ActionBoard, type PlanSources } from "./venture-plan";
import { PoolContext } from "./venture-alerts";
import { OfficialRoute, PersonEvidence } from "./venture-outreach";
import { PipelineButton, PipelineContext } from "./venture-pipeline";
import styles from "./venture-channel.module.css";

const filters = [["", "综合"], ["bp", "有 BP 入口"], ["funds", "近期完成募资"], ["handled", "有个人经办记录"],
  ["clear", "未见竞争提示"], ["new", "尚未联系"]] as const;

function Recommendation({ item, rank }: { item: PriorityItem; rank: number }) {
  const { name, row, people, close, route, points, action, total, step, review, resumeHit, activeCase } = item;
  const best = row.best;
  const target = encodeURIComponent(name);
  const person = people[0]?.person;
  const contact = people.find(c => c.person.workEmail)?.person ?? row.team.find(p => p.workEmail);
  const evidence = activeCase ?? row.latest;
  const segment = best ? marketingFocus(best.sector ?? "")?.[1] || best.sector : row.mandate;
  return <details className={styles.pick}>
    <summary>
      <span className={styles.position}>{String(rank).padStart(2, "0")}</span>
      <span><strong>{name}</strong><small>{row.level} 级 · {row.firm.region}{step ? " · " + step : ""}</small></span>
      <span>{segment || "相近方向"}<small>{best ? best.title + " · " + (best.round || "阶段未列明") : "仅有公开方向"}</small></span>
      <span>{person ? "可询 " + person.name : "经办人待核"}<small>{route?.kind ?? (contact ? "工作邮箱" : "渠道待查")}</small></span>
      <span className={review ? styles.hot : undefined}>{action}<small>{close ? "近半年完成募资" : "近90天已投 " + row.active + " 个项目"}</small></span>
      <strong className={styles.score}>{total} 分</strong>
    </summary>
    <div className={styles.breakdown}>
      <div>
        <strong>为什么排在这里</strong>
        <p>方向 {points.match} · 早期与领投 {points.preference} · 出手 {points.activity} · 募资 {points.funds} · 渠道 {points.access} · 人物 {points.personal}
          {points.risk > 0 && " · 竞争复核 −" + points.risk}{points.age > 0 && " · 历史案例 −" + points.age}</p>
        {best ? <p><a href={best.url} target="_blank" rel="noopener noreferrer">{best.title} ↗</a>
          {" · "}{[best.date, best.sector, best.round, best.role].filter(Boolean).join(" · ")}</p> :
          <p>未见已核对的相关投资案例，仅按公开方向“{row.mandate}”计分。</p>}
        {evidence && <p>近90天有 {row.active} 个已核对项目 · {activeCase ? "相关案例" : "其他赛道"}
          {" "}<a href={evidence.url} target="_blank" rel="noopener noreferrer">{evidence.title} ↗</a> · {evidence.date}</p>}
        {close ? <p><a href={close.url} target="_blank" rel="noopener noreferrer">{close.title} ↗</a>
          {" · "}{[close.date, close.stage, close.amount].filter(Boolean).join(" · ")}{close.note && "。" + close.note}</p> :
          <small>近180天未见已核对的募资完成公告。</small>}
        <Link prefetch={false} href={"/?channel=venture&view=directory&q=" + target}>查看机构和投资记录 →</Link>
      </div>
      <div>
        <strong>{action}</strong>
        {resumeHit && <p>个人履历提到指定竞品 {resumeHit.experience?.name}，请核对当时任职机构及现在分工。</p>}
        <OfficialRoute firm={name} compact />
        {!review && <small>未见重叠仍需核对。先确认负责团队及资料接收范围，再按作战表选择材料。</small>}
        {people.length > 0 && <small>按个人方向和履历推荐联系人。经办关系以各人列明的项目为准。</small>}
        {people.slice(0, 3).map(({ person: p }) => <div key={p.name} className={styles.event}>
          <a href={p.url} target="_blank" rel="noopener noreferrer">{p.name} ↗</a> · {p.role}
          {p.asOf && <small>资料日期 {p.asOf}</small>}
          {p.sectors.length > 0 && <small>公开方向 · {p.sectors.join("、")}</small>}
          <PersonEvidence person={p} />
        </div>)}
        {!people.length && <small>尚未核实该方向的项目经办人。</small>}
        {contact && !people.slice(0, 3).some(c => c.person === contact) &&
          <small><a href={contact.url} target="_blank" rel="noopener noreferrer">{contact.name} · 工作邮箱出处 ↗</a> · {contact.workEmail}</small>}
        <div className={styles.actions}>
          <PipelineButton name={name} />
          {!!row.team.length && <Link prefetch={false} href={"/?channel=venture&view=contacts&q=" + target}>机构团队 →</Link>}
        </div>
      </div>
    </div>
  </details>;
}

export function Priority({ now, plan, recent, contacts, pairs }: PlanSources & { now: number; plan: boolean; recent?: boolean }) {
  const { state, rows, available } = useContext(PoolContext)!;
  const pipeline = useContext(PipelineContext)!;
  const [region, setRegion] = useState<PriorityOptions["region"]>("cn");
  const [filter, setFilter] = useState<PriorityOptions["filter"]>("");
  if (!available || !pipeline.available) return <p role="alert">本地竞品设置或对接进度无法读取。请先检查浏览器存储，暂不生成优先名单。</p>;
  const { items, matching, excluded, end } = priorityList(rows, pipeline.entries, now, { region, filter, rivals: state.rivals });
  return <>
    {plan ? <p>{recent ? "按优先名单中最近的已核对披露排序，左侧数字保留原排名。" : "点开机构，按投资人和沟通场景准备对话，查看引荐与材料建议。"}仅在本机保存跟进，不发送消息。</p> : <p>按 AI 广告早期融资筛选，最多列出 30 家。点开机构可查看逐项分数、原文和对接入口。{!state.rivals.length && "目前未指定直接竞品，核心竞品相关投资仍会扣分。"}</p>}
    <div className={styles.filters} role="group" aria-label="优先名单筛选">
      <select aria-label="优先名单地区" value={region} onChange={e => setRegion(e.target.value === "all" ? "all" : "cn")}>
        <option value="cn">国内机构</option><option value="all">全部地区</option>
      </select>
      {filters.map(([key, label]) => <button key={key} type="button" aria-pressed={key === filter} onClick={() => setFilter(key)}>{label}</button>)}
    </div>
    {plan ? <ActionBoard key={recent ? "pulse" : "plan"} recent={recent} items={items} now={now} contacts={contacts} pairs={pairs} /> : <>
    <div className={styles.priorityStats} role="status">
      <strong>{matching} 家符合条件 · 显示 {items.length} 家</strong>
      <span>有 BP 入口 {items.filter(p => p.row.pitch).length} 家</span>
      <span>有经办记录 {items.filter(p => p.people.some(c => handled(c.person))).length} 家</span>
      <span>近半年完成募资 {items.filter(p => p.close).length} 家</span>
      <span>需先复核 {items.filter(p => p.review).length} 家</span>
    </div>
    <details className={styles.poolRules}>
      <summary>排名依据与排除情况 · 北京时间 {end}</summary>
      <p>按所选地区，已排除指定竞品冲突 {excluded.conflict} 家、已完成或暂停跟进 {excluded.stopped} 家、其余 C 级 {excluded.grade} 家、缺少匹配依据 {excluded.mismatch} 家。各项按顺序去重。筛选后重新排名，分数不改变个人分级。</p>
      <p>满分 100。自动投放 35，创意、测量、采购、B2B、电商或出海营销 30，其他广告营销 25，相关 AI 或企业服务案例 15，仅有方向 10。同一案例属早期加 10，领投、联合领投或独投加 5，超过一年扣 6。</p>
      <p>近90天有相关投资加 10，仅有其他投资加 4。近90天完成募资加 15，第91至180天加 10。仅计有日期、已核对的披露。基金规模和剩余可投金额需分别核查。</p>
      <p>BP 邮箱或表单加 20，投递指引加 16，其他公开工作邮箱加 12，咨询或申请渠道加 8，取最高项。个人证据加 1 至 5 分，相关案例明确经办最高，履历和发言分列。个人发言不证明经办。</p>
      <p>同类投放或核心竞品投资关系扣 20，个人履历提到指定竞品扣 12，其他间接或历史关联扣 5，只扣最高一项。已确认的直接冲突优先排除。分数用于安排接触顺序，不能预测融资成功率。</p>
    </details>
    {!items.length && <p>暂无符合条件的机构。可切换地区或选择“综合”，系统保留冲突限制。</p>}
    {items.map((item, i) => <Recommendation key={item.name} item={item} rank={i + 1} />)}
    </>}
  </>;
}
