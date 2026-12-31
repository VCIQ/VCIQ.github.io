"use client";

import { useState } from "react";
import { briefContacts, investorBrief, scenarios, suggestedScenario, type BriefContext, type Scenario } from "@/lib/venture-brief";
import { DiligencePanel } from "./venture-diligence";
import { PersonEvidence } from "./venture-outreach";
import styles from "./venture-channel.module.css";

type Props = BriefContext & { editing?: boolean; onChoose: (name: string) => void };
export function InvestorBrief(props: Props) {
  return <BriefBody key={JSON.stringify([props.item.name, props.entry?.updated])} {...props} />;
}

function BriefBody(props: Props) {
  const { item, entry, editing, onChoose } = props;
  const team = briefContacts(props);
  const [choice, setChoice] = useState<string>();
  const [scenario, setScenario] = useState<Scenario>();
  const [receipt, setReceipt] = useState<{ script: string; message: string }>();
  const mode = scenario ?? suggestedScenario(props);
  const requested = choice ?? (entry?.contact || item.person?.name);
  const name = team.find(p => p.name === requested)?.name ?? "";
  const draft = investorBrief(props, name, mode);
  if (!draft) return null;
  const { person, script, question, prepare, news } = draft;
  return <section className={styles.judgment} aria-label={item.name + "个性化沟通方案"}>
    <div className={styles.filters}>
      <strong>个性化沟通</strong>
      {team.length > 0 && <select aria-label="沟通对象" value={name} onChange={e => setChoice(e.target.value)}>
        <option value="">机构窗口</option>
        {team.map(p => <option key={p.name} value={p.name}>{p.name} · {p.role}</option>)}
      </select>}
    </div>
    <div className={styles.filters} role="group" aria-label="沟通场景">
      {scenarios.map(s => <button key={s} type="button" aria-pressed={mode === s}
        onClick={() => setScenario(s)}>{s}</button>)}
    </div>
    <p>{script}</p>
    <button type="button" className={styles.inline} onClick={async () => {
      try { await navigator.clipboard.writeText(script); setReceipt({ script, message: "已复制，未发送" }); }
      catch { setReceipt({ script, message: "请选中上方文本复制。" }); }
    }}>复制沟通参考</button>
    {person && (editing || entry?.contact !== person.name) && <> · <button type="button" className={styles.inline}
      onClick={() => onChoose(person.name)}>{editing ? "填入当前草稿" : "填入跟进草稿"}</button></>}
    <span role="status">{receipt?.script === script && " · " + receipt.message}</span>
    <div className={styles.event}>
      {person ? <>
        <a href={person.url} target="_blank" rel="noopener noreferrer">{person.name} ↗</a> · {person.role}
        <small>{person.sectors.length > 0 && "公开方向 · " + person.sectors.join("、")}{person.asOf && " · 资料日期 " + person.asOf}</small>
        <PersonEvidence person={person} />
      </> : <small>使用机构称呼，先核实具体经办人。</small>}
      {news && <small>机构动态 · <a href={news.url} target="_blank" rel="noopener noreferrer">{news.title} ↗</a> · {news.date}</small>}
      <small>可追问 · {question}</small>
      <small>准备 · {prepare}</small>
    </div>
    <DiligencePanel item={item} person={person} />
  </section>;
}
