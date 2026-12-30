"use client";

import Link from "next/link";
import { useContext, useState } from "react";
import { asReported, capitalLink, corePeers, exited, holding, matchesRival } from "@/lib/venture-capital";
import { domestic, abroad } from "@/lib/venture-intel";
import { projectRoles } from "@/lib/venture-contacts";
import { matchesPeer, type Peer } from "@/lib/venture-peers";
import { ventureWindow } from "@/lib/venture-network";
import { tiers } from "@/lib/venture-pool";
import { PoolContext } from "./venture-alerts";
import { PipelineButton } from "./venture-pipeline";
import styles from "./venture-channel.module.css";

export function Capital({ peers, name, now, choose, open }: {
  peers: Peer[]; name: string; now: number; choose: (name: string) => void; open: (name: string) => void;
}) {
  const { state, write, available, rows } = useContext(PoolContext)!;
  const [search, setSearch] = useState("");
  const dates = asReported(ventureWindow(now).end);
  const q = search.trim().normalize("NFKC").toLowerCase();
  const companies = peers.filter(p => corePeers.includes(p.name));
  const hits = companies.filter(p => [p.name, ...p.aliases, p.product, ...p.firms,
    ...p.people.map(c => c.name), ...dates.filter(d => d.peer === p.name).flatMap(d => [d.firm, d.detail])]
    .join(" ").normalize("NFKC").toLowerCase().includes(q));
  const p = hits.find(item => item.name === name) ?? hits[0];
  const related = rows.filter(r => r.exposure.length);
  const marked = p && matchesRival(p.name, state.rivals);
  const paths = dates.filter(d => d.peer === p?.name);
  const linked = related.filter(r => r.exposure.includes(p?.name));
  const confirmed = linked.filter(r => p.firms.includes(r.firm.name) || paths.some(d => d.firm === r.firm.name && holding(d)));
  const exitedOnly = (firm: string) => p.firms.includes(firm) &&
    p.rounds.filter(t => t.firms.has(firm)).every(t => exited(t.firms.get(firm)!)) && !paths.some(d => d.firm === firm && holding(d));
  const paused = confirmed.filter(r => r.paused && !exitedOnly(r.firm.name));
  const invested = new Set(companies.flatMap(c => [...c.firms, ...dates.filter(d =>
    d.peer === c.name && d.firm && holding(d)).map(d => d.firm!)]));
  function mark() {
    const rivals = marked ? state.rivals.filter(r => !matchesPeer(p.aliases, r)) : [...state.rivals, p.name];
    write({ ...state, rivals });
  }
  return <section aria-label="竞品融资与股东穿透">
    <div className={styles.reminder}>
      <strong>{companies.length} 家核心竞品 · {companies.reduce((n, c) => n + c.rounds.length, 0)} 笔有明确日期的融资</strong>
      <span>{invested.size} 个投资或持股主体 · {related.filter(r => r.paused).length} 个暂缓披露</span>
      <Link prefetch={false} href={capitalLink("pool")}>全部关联候选 →</Link>
    </div>
    <p>按机构或载体名称去重，管理人、基金及持股平台可能重叠。股比和人物身份以披露时点为准。仅披露年份或未披露融资日的记录单列。</p>
    <div className={styles.filters}>
      <input className={styles.privateSearch} autoComplete="off" spellCheck={false} type="search" aria-label="搜索股东和投资人"
        placeholder="搜机构、股东、投资人或产品" value={search} onChange={e => setSearch(e.target.value)} />
      {q && <button type="button" onClick={() => setSearch("")}>清空搜索</button>}
      <span role="status">{hits.length} 家匹配</span>
    </div>
    {[domestic, abroad].map((list, i) => <div key={i} className={styles.filters}>
      <strong>{i ? "海外" : "国内"}</strong>
      {list.filter(doc => hits.some(c => c.name === doc.name)).map(doc => <button type="button" key={doc.name}
        onClick={() => choose(doc.name)} aria-pressed={doc.name === p?.name}>{doc.name}</button>)}
    </div>)}
    {!p ? <p>未收录匹配的股东或项目，请尝试公司全名。</p> : <div className={styles.portrait} key={p.name}>
      <small>{p.product} · <button type="button" className={styles.inline} onClick={() => open(p.name)}>查产品画像 →</button></small>
      <h3>{p.name} · 融资与股东穿透</h3>
      <div className={styles.judgment}>
        <strong role="status">{marked ? "已指定竞品" : "尚未指定"} · {confirmed.length} 个投资或持股主体 · {linked.length - confirmed.length} 个间接关联或线索</strong>
        <p>{marked ? "本项目命中 " + paused.length + " 个暂缓披露档案。取消指定后重新计算，保留原手动分级。" :
          "指定后，有直接投资或持股证据的候选机构暂列 C 级。明确已退出的记录、管理关联和待核线索仅提示核查。设置保存在本浏览器。"}</p>
        <div className={styles.filters}>
          <button type="button" aria-pressed={marked} disabled={!available} onClick={mark}>{marked ? "取消竞品指定" : "列为直接竞品"}</button>
          <Link prefetch={false} href={capitalLink("pool", p.name)}>查看关联候选 {linked.length} →</Link>
        </div>
      </div>
      <div className={styles.intelFacts}>
        <div><strong>历次融资 · {p.rounds.length} 笔</strong>
          {p.rounds.map(({deal, firms}) => <div key={deal.dealId || deal.url} className={styles.signal}>
            <a href={deal.url} target="_blank" rel="noopener noreferrer">{deal.date} · {deal.round || "未明轮次"} · {deal.roundAmount || "金额待核"} ↗</a>
            <p>{[...firms].map(([firm, role]) => firm + "（" + role + "）").join("、")}</p>
            <small>{deal.note}</small>
            <small>{deal.publisher} {deal.confirmation && <a href={deal.confirmation} target="_blank" rel="noopener noreferrer">补充披露 ↗</a>}</small>
          </div>)}
          {!p.rounds.length && <p>暂无日期明确的轮次。请查看股东及出资路径，资料不足无法排除投资关系。</p>}
          <div className={styles.signal}><strong>项目关联人物 · {p.people.length} 人</strong>
            {p.people.map(c => c.project && <p key={c.name + c.firm}>
              <a href={c.project.url} target="_blank" rel="noopener noreferrer">{c.name} · {c.firm} ↗</a>
              <small>{c.asOf} {c.role} · {projectRoles[c.project.evidence]} · {c.project.relation}</small>
            </p>)}
            <small>发言、董事席位和个人经办分别标注。其他管理人及团队线索列在出资路径中。</small>
          </div>
        </div>
        <div><strong>股东及出资路径</strong>
          {paths.map(d => <div className={styles.signal} key={d.kind + d.firm}>
            <small>{d.kind} · {d.asOf === "2026-12-30" ? "核对" : "披露"} {d.asOf}</small>
            {d.firm && <strong>{d.firm}</strong>}
            <p>{d.detail} {d.refs.map((ref, i) => <a key={ref} href={ref} target="_blank" rel="noopener noreferrer"
              aria-label={(d.firm || p.name) + " " + d.kind + "来源 " + (i + 1)}>[{i + 1}] </a>)}</p>
          </div>)}
        </div>
      </div>
      <h4>融资候选池 · {linked.length} 个关联档案</h4>
      {!linked.length && <small>暂未匹配到关联机构。缺少资料不能证明没有潜在冲突。</small>}
      {linked.length > 0 && <div className={styles.peerCompare}><table aria-label="关联候选">
        <thead><tr><th>当前分级</th><th>机构或持股载体</th><th>关联依据</th><th>对接建议</th></tr></thead>
        <tbody>{[...confirmed, ...linked.filter(r => !confirmed.includes(r))].map(r => {
          const firm = r.firm.name;
          const labels = [...p.rounds.filter(t => t.firms.has(firm)).map(t => [t.deal.round, t.firms.get(firm)].join(" ")),
            ...paths.filter(d => d.firm === firm && d.kind !== "出资路径").map(d => d.kind)];
          return <tr key={firm}>
            <td><strong>{r.level} · {tiers[r.level]}</strong>{r.manual && <small>{r.paused ? "原分级已暂停" : "手动分级"}</small>}</td>
            <td><Link prefetch={false} href={"/?channel=venture&view=directory&q=" + encodeURIComponent(firm)}>{firm} →</Link></td>
            <td>{labels.join("、")}</td>
            <td>{r.paused ? "暂缓披露，先确认隔离机制" : exitedOnly(firm) ? "已披露退出，仅查历史" : confirmed.includes(r) ? "核对当前持股与经办团队" : "先核对主体及决策关系"}
              <div><PipelineButton name={firm} /></div></td>
          </tr>;
        })}</tbody>
      </table></div>}
    </div>}
  </section>;
}
