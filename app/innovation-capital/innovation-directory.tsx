"use client";

import { useMemo } from "react";
import { selectedOption, useDirectoryQuery } from "./directory-query";
import { ProjectConnections } from "./project-links";
import type { ProjectLinks } from "./project-evidence";
import { ExternalLink, Search } from "lucide-react";
import watchlist from "@/config/innovation_listing_watchlist.json";
import styles from "./page.module.css";

type Project = (typeof watchlist.projects)[number];

const routeLabels: Record<string, string> = {
  STAR: "科创板",
  BSE: "北交所",
  ChiNext: "创业板",
  "A-share-TBD": "A股待定",
};

const poolLabels: Record<string, string> = {
  core: "核心池",
  refile: "二次申报",
  observation: "观察池",
};

function confidenceLabel(value: string) {
  if (value === "official") return "官方明示";
  if (value === "high") return "高置信";
  if (value === "official-a-share-only") return "A股已确认";
  return "板块待确认";
}

function projectSearchText(project: Project) {
  return [
    project.company,
    ...(project.aliases ?? []),
    project.broker,
    project.sector,
    project.subsector,
    project.route,
    project.stage,
    project.latestEvent,
    ...project.fifteenthTags,
  ]
    .join(" ")
    .toLowerCase();
}

export function InnovationDirectory({ links = {} }: { links?: ProjectLinks }) {
  const { params, change } = useDirectoryQuery("projects");
  const query = params.get("q") ?? "";
  const broker = selectedOption(params.get("broker"), watchlist.brokers);
  const route = selectedOption(params.get("route"), Object.keys(routeLabels));
  const pool = selectedOption(params.get("pool"), Object.keys(poolLabels));
  const projects = watchlist.projects as Project[];
  const themes = useMemo(
    () => Array.from(new Set(projects.flatMap((item) => item.fifteenthTags))).sort(),
    [projects],
  );

  const theme = selectedOption(params.get("theme"), themes);
  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return projects
      .filter((item) => broker === "all" || item.broker === broker)
      .filter((item) => route === "all" || item.route === route)
      .filter((item) => pool === "all" || item.pool === pool)
      .filter((item) => theme === "all" || item.fifteenthTags.includes(theme))
      .filter((item) => !needle || projectSearchText(item).includes(needle))
      .sort((a, b) => b.latestEventDate.localeCompare(a.latestEventDate));
  }, [broker, pool, projects, query, route, theme]);

  return (
    <section className={styles.directorySection} id="projects">
      <div className={styles.sectionHeader}>
        <div>
          <span>PROJECT PIPELINE</span>
          <h2>重点券商科创项目储备</h2>
        </div>
        <p role="status">
          当前显示 {filtered.length} / {projects.length} 个项目。路线、辅导阶段、历史递表与港股状态分别记录，避免把“科技属性”误当成“已确定科创板”。
        </p>
      </div>

      <div className={styles.filters}>
        <label className={styles.searchBox}>
          <Search size={15} aria-hidden="true" />
          <input
            value={query}
            onChange={(event) => change({ q: event.target.value })}
            placeholder="搜索公司、赛道、券商、十五五主题"
            aria-label="搜索项目"
          />
        </label>
        <select value={broker} onChange={(event) => change({ broker: event.target.value === "all" ? null : event.target.value })} aria-label="筛选券商">
          <option value="all">全部券商</option>
          {watchlist.brokers.map((item) => <option value={item} key={item}>{item}</option>)}
        </select>
        <select value={route} onChange={(event) => change({ route: event.target.value === "all" ? null : event.target.value })} aria-label="筛选上市路线">
          <option value="all">全部A股路线</option>
          <option value="BSE">北交所</option>
          <option value="STAR">科创板</option>
          <option value="ChiNext">创业板</option>
          <option value="A-share-TBD">A股待定</option>
        </select>
        <select value={pool} onChange={(event) => change({ pool: event.target.value === "all" ? null : event.target.value })} aria-label="筛选项目池">
          <option value="all">全部项目池</option>
          <option value="core">核心池</option>
          <option value="refile">二次申报</option>
          <option value="observation">观察池</option>
        </select>
        <select value={theme} onChange={(event) => change({ theme: event.target.value === "all" ? null : event.target.value })} aria-label="筛选十五五主题">
          <option value="all">全部硬科技主题</option>
          {themes.map((item) => <option value={item} key={item}>{item}</option>)}
        </select>
      </div>

      <div className={styles.connections}>
        <a href="#listing-lifecycle">另查上市生命周期 · 沿用关键词和券商</a>
        {query.trim() && <a href={`/search/?q=${encodeURIComponent(query.trim())}`}>全站搜索“{query.trim()}”</a>}
        {(query || broker !== "all" || route !== "all" || pool !== "all" || theme !== "all") && (
          <button type="button" onClick={() => change({ q: null, broker: null, route: null, pool: null, theme: null })}>清除筛选</button>
        )}
      </div>

      <div className={styles.projectGrid}>
        {filtered.map((project) => (
          <article className={styles.projectCard} key={project.id}>
            <header className={styles.projectHeader}>
              <div>
                <span className={styles.broker}>{project.broker}</span>
                <h3>{project.company}</h3>
              </div>
              <span className={styles.stage}>{project.stage}</span>
            </header>

            <div className={styles.badges}>
              <span className={styles.routeBadge}>{routeLabels[project.route] ?? project.route}</span>
              <span>{poolLabels[project.pool] ?? project.pool}</span>
              <span>{confidenceLabel(project.routeConfidence)}</span>
              {project.capitalMarketPath === "A+H" || project.capitalMarketPath === "H+A" ? <span>{project.capitalMarketPath}</span> : null}
              {project.everFiledBefore ? <span>历史曾递表</span> : null}
            </div>

            <p className={styles.sector}>{project.sector} · {project.subsector}</p>
            <p className={styles.event}>{project.latestEvent}</p>

            <dl className={styles.metaGrid}>
              <div><dt>首次辅导</dt><dd>{project.firstGuidanceDate}</dd></div>
              <div><dt>最近节点核查</dt><dd>{project.checkedAt ?? "待复核"}</dd></div>
              <div><dt>已记录事件日期</dt><dd>{project.latestEventDate}</dd></div>
              <div><dt>资本路径</dt><dd>{project.capitalMarketPath}</dd></div>
              <div><dt>港股状态</dt><dd>{project.hkStatus === "none" ? "—" : project.hkStatus}</dd></div>
            </dl>

            {project.priorFilingSummary ? (
              <p className={styles.history}><strong>历史：</strong>{project.priorFilingSummary}</p>
            ) : null}

            <div className={styles.themeRow}>
              {project.fifteenthTags.map((tag) => <span key={tag}>{tag}</span>)}
            </div>

            <ProjectConnections project={project} links={links} />
            <a className={styles.evidence} href={project.source.url} target="_blank" rel="noreferrer">
              {project.source.title}
              <ExternalLink size={13} aria-hidden="true" />
            </a>
            {project.supportingSources?.length ? (
              <details>
                <summary>补充证据与历史资料</summary>
                {project.supportingSources.map(source => (
                  <a key={source.url} className={styles.evidence} href={source.url} target="_blank" rel="noreferrer">
                    {source.title}
                  </a>
                ))}
              </details>
            ) : null}
          </article>
        ))}
      </div>

      {filtered.length === 0 ? (
        <div className={styles.empty}>当前筛选条件下没有项目。</div>
      ) : null}
    </section>
  );
}
