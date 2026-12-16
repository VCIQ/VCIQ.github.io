"use client";
import { investorEvidenceDateLabel } from "@/lib/investor-evidence-format";

import { useMemo } from "react";
import { selectedOption, useDirectoryQuery } from "../directory-query";
import Link from "next/link";
import type { InnovationInvestor, InvestorEvidenceRecord } from "@/lib/innovation-investor-research";
import styles from "./research.module.css";

const labels: Record<string, string> = { investment:"投资披露", viewpoint:"观点转述", outcome:"结果节点", "portfolio-relationship":"组合关系", "fund-announcement":"基金/主题公告" };
const money = (value: {value:number;currency:string} | null) => value ? `${value.currency} ${value.value.toLocaleString("en-US")}` : "未披露 / 未核验";
const outcomeDescription = (status: string | null) => status === "company-reported-commercial-update"
  ? "公司披露的商业化进展（尚无独立财务或工程验收）"
  : status === "acquired"
    ? "公司披露的收购节点（不代表该投资机构获得现金回报）"
    : (status ?? "尚无结果结论");

type DirectoryProps = {
  institutions: InnovationInvestor[];
  records: InvestorEvidenceRecord[];
  people: {id: string; name: string; institutionId: string | null}[];
  tracking: {name: string; aliases: string[]; sources: string[]}[];
};

export function InvestorResearchDirectory({institutions, records, people, tracking}: DirectoryProps) {
  const { params, change } = useDirectoryQuery("directory");
  const query = params.get("q") ?? "";
  const project = params.get("project");
  const regions = [...new Set(institutions.map((item) => item.regionGroup))];
  const topics = [...new Set(institutions.flatMap((item) => item.researchTopics))].sort();
  const region = selectedOption(params.get("region"), regions, "全部");
  const topic = selectedOption(params.get("topic"), topics, "全部");
  const search = (patch: Record<string, string | null>) => change({ ...patch, firm: null, project: null });
  const needle = query.trim().toLowerCase();
  const leads = needle && region === "全部" && topic === "全部" && !project
    ? tracking.filter((item) => [item.name, ...item.aliases].some((value) => value.toLowerCase() === needle))
    : [];
  const visible = useMemo(() => institutions.filter((item) =>
    (region === "全部" || item.regionGroup === region) &&
    (topic === "全部" || item.researchTopics.includes(topic)) &&
    `${item.name} ${item.aliases.join(" ")} ${item.researchTopics.join(" ")}`.toLowerCase().includes(query.trim().toLowerCase()),
  ), [institutions, query, region, topic]);
  const visibleIds = new Set(visible.map((item) => item.id));
  const selected = selectedOption(params.get("firm"), [...visibleIds], "全部");
  const evidence = records.filter((item) => visibleIds.has(item.institutionId) &&
    (selected === "全部" || selected === item.institutionId) && (!project || project === item.project));
  const byId = new Map(institutions.map((item) => [item.id, item]));
  return <>
    <section className={styles.section} id="directory">
      <header><h2>30家研究样本与官方入口</h2><p>按名称、研究分组或主题筛选。这里的序号不是收益或能力排名。</p></header>
      <div className={styles.filters}>
        <label>搜索<input value={query} onChange={(event) => search({ q: event.target.value })} placeholder="机构、别名、研究主题" /></label>
        <label>研究分组<select value={region} onChange={(event) => search({ region: event.target.value === "全部" ? null : event.target.value })}><option>全部</option>{regions.map((value) => <option key={value}>{value}</option>)}</select></label>
        <label>研究主题<select value={topic} onChange={(event) => search({ topic: event.target.value === "全部" ? null : event.target.value })}><option>全部</option>{topics.map((value) => <option key={value}>{value}</option>)}</select></label>
      </div>
      <p className={styles.note} role="status">显示 {visible.length} / {institutions.length} 家；筛选不会更改生产订阅。</p>
      {Boolean(query || project || region !== "全部" || topic !== "全部" || selected !== "全部") &&
        <div className={styles.links}>
          <a href="/innovation-capital/investors/#directory">还原全部机构</a>
          {needle && <a href={`/search/?q=${encodeURIComponent(query.trim())}`}>全站搜索“{query.trim()}”</a>}
        </div>}
      {leads.map((lead) => <aside key={lead.name} className={styles.boundary}>
        <strong>{lead.name} · 科创跟踪线索</strong>
        <p>下列资料仅供核对机构身份和历史记录。收录线索不代表已核实具体项目、出资角色或轮次。</p>
        <div className={styles.links}>{lead.sources.map((url, index) =>
          <a href={url} key={url} target="_blank" rel="noreferrer">来源 {index + 1} · {new URL(url).hostname} ↗</a>,
        )}</div>
      </aside>)}
      <div className={styles.directory}>
        {visible.map((item) => {
          const count = records.filter((row) => row.institutionId === item.id).length;
          return <article key={item.id} id={`institution-${item.id}`}>
            <span className={styles.tag}>{item.regionGroup} · {item.style}</span>
            <h3>{item.name}</h3><p>{item.researchTopics.join(" · ")}</p>
            <p className={styles.note}>{item.identityNote}</p>
            <div className={styles.links}>{people.filter(p => p.institutionId === item.id).map(p => <Link key={p.id} href={`/innovation-capital/people/#${p.id}`}>核心人物：{p.name} →</Link>)}</div>
            <div className={styles.links}><a href={item.officialUrl} target="_blank" rel="noreferrer">官方入口 ↗</a><a href={item.evidenceUrl} target="_blank" rel="noreferrer">身份/范围依据 ↗</a></div>
            <a className={styles.action} href="#evidence" onClick={() => change({ firm: item.id, project: null }, "evidence")}>{count ? `查看 ${count} 条核验样例` : "查看覆盖说明（尚无核验事件）"}</a>
          </article>;
        })}
      </div>
    </section>
    <section className={styles.section} id="evidence">
      <header><h2>项目、发言、行为与结果证据台账</h2><p>历史案例用于说明核验口径，不冒充今日新闻。当前筛选与上方机构列表一致。</p></header>
      <label>证据机构<select value={selected} onChange={(event) => change({ firm: event.target.value === "全部" ? null : event.target.value, project: null }, "evidence")}><option>全部</option>{visible.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
      {project && <p className={styles.note}>限定项目 <b>{project}</b> · <a href="#evidence" onClick={() => change({ project: null }, "evidence")}>查看机构全部证据</a></p>}
      {!visible.length ? <div className={styles.boundary}><strong>当前筛选未命中全球研究样本</strong><p>科创跟踪线索与已核验样本分别统计。可清除筛选或到全站查找其他资料。</p></div> :
        !evidence.length ? <div className={styles.boundary}><strong>尚无经过核验的事件样例</strong><p>当前筛选没有足够已核验证据。不能把“无记录”写成“没有投资”，也不会用新闻提及自动补造投资关系。</p></div> : null}
      <div className={styles.evidence}>
        {evidence.map((item) => <article key={item.id}>
          <div className={styles.links}><span className={styles.tag}>{labels[item.kind]}</span><span>{byId.get(item.institutionId)?.name}</span><time>{investorEvidenceDateLabel(item.date,item.datePrecision)}</time></div>
          <h3>{item.title}</h3><p>{item.summary}</p>
          <dl><div><dt>项目</dt><dd>{item.project ?? "主题/基金层面，非具体项目融资"}</dd></div><div><dt>轮次/参与角色</dt><dd>{item.round ?? "未披露 / 不适用"} · {item.participation ?? "不据此认定出资角色"}</dd></div><div><dt>本轮融资总额</dt><dd>{money(item.roundAmount)}</dd></div><div><dt>本机构投资额</dt><dd>{money(item.investorAmount)}</dd></div></dl>
          {item.linkedPerson ? <p><b>项目关联人：</b>{item.linkedPerson.name}；{item.linkedPerson.relationship}</p> : null}
          {item.speakers.map((speaker) => <p key={speaker.name}><b>发言/署名：</b>{speaker.name} · {speaker.roleAtPublication}。{speaker.projectResponsibility}。</p>)}
          {item.kind === "outcome" ? <p className={styles.boundary}>结果：{outcomeDescription(item.resultStatus)}；基金实际回报未知。没有完整投入、持股变化、退出分配与现金流日期，不计算收益。</p> : null}
          <p className={styles.next}><b>下一验证：</b>{item.nextCheck}</p>
          <details><summary>证据位置与披露边界</summary><p>{item.source.publisher} · 原文发布日期 {item.source.publishedAt ?? "未标注"}</p><p>{item.source.locator}</p><p>来源类型：{item.source.kind}。机构官网属于关联方一手披露，不等于独立第三方验证。</p><a href={item.source.url} target="_blank" rel="noreferrer">打开具体原文 ↗</a></details>
        </article>)}
      </div>
    </section>
  </>;
}
