import type { Project, ProjectLinks } from "./project-evidence";
import styles from "./page.module.css";

export function ProjectConnections({ project, links }: {
  project: Project & { broker: string }; links: ProjectLinks;
}) {
  return <div className={styles.connections}>
    <a href={`/innovation-capital/?broker=${encodeURIComponent(project.broker)}#projects`}>{project.broker} · 同券商项目</a>
    <a href={`/search/?q=${encodeURIComponent(project.company)}`}>全站查企业</a>
    {links[project.id]?.map((item) => (
      <details key={item.id}>
        <summary>{item.institution} · {item.kind === "investment" ? "投资披露" : "历史组合关系"}</summary>
        <p>{item.summary}</p>
        <a href={`/innovation-capital/investors/?q=${encodeURIComponent(item.institution)}&project=${encodeURIComponent(item.project)}#evidence`}>核对机构记录</a>
        {" · "}
        <a href={item.url} target="_blank" rel="noreferrer">查看原始披露 ↗</a>
      </details>
    ))}
  </div>;
}
