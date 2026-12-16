"use client";

import { selectedOption, useDirectoryQuery } from "./directory-query";
import { ProjectConnections } from "./project-links";
import type { ProjectLinks } from "./project-evidence";
import { ExternalLink } from "lucide-react";
import checks from "@/config/innovation_project_checks.json";
import lifecycle from "@/config/innovation_listing_lifecycle.json";
import styles from "./page.module.css";

const routeLabels: Record<string, string> = {
  STAR: "科创板",
  ChiNext: "创业板",
  "A-share-TBD": "A股待定",
  HK: "港股",
};

const statusLabels: Record<string, string> = {
  "exchange-review": "交易所审核",
  "registration-review": "注册阶段",
  registered: "注册",
  issuing: "发行",
  listed: "已上市",
  withdrawn: "撤回申请",
};

export function InnovationListingLifecycle({ links = {}, brokers }: { links?: ProjectLinks; brokers: string[] }) {
  const { params } = useDirectoryQuery("listing-lifecycle");
  const query = (params.get("q") ?? "").trim();
  const broker = selectedOption(params.get("broker"), brokers);
  const visible = lifecycle.projects.filter((item) =>
    (broker === "all" || broker === item.broker) &&
    [item.company, ...(item.aliases ?? []), item.broker, item.stage, item.stockCode, item.sector,
      item.subsector, item.latestEvent, ...item.fifteenthTags].join(" ").toLowerCase().includes(query.toLowerCase()),
  );
  const reviews = new Map(checks.checks.map(row => [row.projectId, row]));
  const pendingRows: { projectId: string; note: string }[] = checks.pendingChecks;
  const pending = new Map(pendingRows.map(row => [row.projectId, row]));
  return (
    <section className={styles.lifecycleSection} id="listing-lifecycle">
      <div className={styles.sectionHeader}>
        <div>
          <span>LISTING LIFECYCLE</span>
          <h2>科创上市生命周期</h2>
        </div>
        <p>
          项目一旦从辅导储备进入交易所审核、注册、发行或上市，不从体系中删除，而是迁入生命周期层持续跟踪。
          状态以交易所/监管一级公开证据为准。
        </p>
      </div>

      {(query || broker !== "all") && (
        <div className={styles.connections}>
          <span role="status">{[query, broker === "all" ? "" : broker].filter(Boolean).join(" · ")} · 匹配 {visible.length} / {lifecycle.projects.length} 家</span>
          <a href="#projects">调整项目筛选</a>
          <a href="/innovation-capital/#listing-lifecycle">查看全部上市进展</a>
          {query && <a href={`/search/?q=${encodeURIComponent(query)}`}>全站检索</a>}
        </div>
      )}
      <div className={styles.lifecycleGrid}>
        {visible.map((project) => (
          <article className={styles.lifecycleCard} key={project.id}>
            <header>
              <div>
                <span className={styles.broker}>{project.broker}</span>
                <h3>{project.company}</h3>
              </div>
              <span className={styles.lifecycleStatus}>
                {project.stage.startsWith("中止") ? "中止审核" : statusLabels[project.lifecycleStatus] ?? project.stage}
              </span>
            </header>

            <div className={styles.badges}>
              <span className={styles.routeBadge}>{routeLabels[project.route] ?? project.route}</span>
              <span>{project.stage}</span>
              {project.stockCode ? <span>{project.stockCode}</span> : null}
            </div>

            <p className={styles.sector}>{project.sector} · {project.subsector}</p>
            <p className={styles.event}>{project.latestEvent}</p>

            <dl className={styles.metaGrid}>
              <div><dt>首次辅导</dt><dd>{project.firstGuidanceDate}</dd></div>
              <div><dt>已记录事件日期</dt><dd>{project.latestEventDate}</dd></div>
              <div><dt>最近具体节点核查</dt><dd>{reviews.get(project.id)?.checkedAt ?? "待复核"}</dd></div>
              <div><dt>辅导/保荐机构</dt><dd>{project.broker}</dd></div>
              <div><dt>资本路径</dt><dd>{project.capitalMarketPath}</dd></div>
            </dl>

            <p className={styles.scopeNote}>
              {reviews.get(project.id)?.note ?? pending.get(project.id)?.note ?? "尚未完成本轮节点核查。"}
            </p>

            <div className={styles.themeRow}>
              {project.fifteenthTags.map((tag) => <span key={tag}>{tag}</span>)}
            </div>

            <ProjectConnections project={project} links={links} />
            <div className={styles.lifecycleSources}>
              {project.sources.map((source) => (
                <a href={source.url} target="_blank" rel="noreferrer" key={source.url}>
                  <span>{source.title}</span>
                  <ExternalLink size={12} aria-hidden="true" />
                </a>
              ))}
            </div>
          </article>
        ))}
      </div>

      <p className={styles.scopeNote}>{lifecycle.scopeNote}</p>
    </section>
  );
}
