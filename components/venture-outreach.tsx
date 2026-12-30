import { projectRoles, type VentureContact } from "@/lib/venture-contacts";
import { checkedAt, outreachFor } from "@/lib/venture-outreach";
import { InvestmentAlert } from "./venture-alerts";
import styles from "./venture-channel.module.css";

export function OfficialRoute({ firm, compact = false }: { firm: string; compact?: boolean }) {
  const route = outreachFor(firm);
  return <>
    <InvestmentAlert firm={firm} compact={compact} />
    {route && <div className={styles.route}>
    <strong>{route.kind}</strong>
    {route.email && <a href={"mailto:" + route.email}>{route.email}</a>}
    <a href={route.url} target="_blank" rel="noopener noreferrer" title={"核对日期 " + checkedAt}>
      {route.email ? "官网依据" : "官网入口"} ↗</a>
    {route.note && <small>{route.note}</small>}
    </div>}
  </>;
}

export function PersonEvidence({ person }: { person: VentureContact }) {
  const { workEmail, focusSource, project, experience } = person;
  return <>
    {experience && <small>个人履历 · {projectRoles[experience.evidence]} · <a href={experience.url} target="_blank" rel="noopener noreferrer">
      {experience.name} ↗</a> · {experience.relation}</small>}
    {project && <small>项目关联 · {projectRoles[project.evidence] ?? "公开资料"} · <a href={project.url} target="_blank" rel="noopener noreferrer">
      {project.name} ↗</a> · {project.relation}</small>}
    {focusSource && <small><a href={focusSource} target="_blank" rel="noopener noreferrer">投资方向来源 ↗</a></small>}
    {workEmail && /^[a-z0-9._+-]+@[a-z0-9.-]+\.[a-z]{2,}$/iu.test(workEmail) &&
      <small>机构公开工作邮箱 · <a href={"mailto:" + workEmail}>{workEmail}</a></small>}
  </>;
}
