import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { FavoriteButton } from "@/components/favorite-button";
import { companies } from "@/lib/catalog-data";
import {
  excludedResearchReportBySlug,
  getResearchReportLinks,
  researchReportBySlug,
  researchReportSlugs,
} from "@/lib/research-report-data";
import styles from "./reader.module.css";

export const dynamicParams = false;

const coreCompanySlugs = new Set(companies.map((company) => company.slug));

export function generateStaticParams() {
  return researchReportSlugs.map((slug) => ({ slug }));
}

export async function generateMetadata({
  params,
}: {
  params: Promise<{ slug: string }>;
}): Promise<Metadata> {
  const { slug } = await params;
  const report = researchReportBySlug.get(slug);
  return {
    title: report ? `${report.title} · 研报原文` : "研报索引说明",
    description: report?.summary,
  };
}

export default async function ResearchReportPdfReader({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  const report = researchReportBySlug.get(slug);
  if (!report) {
    const excluded = excludedResearchReportBySlug.get(slug);
    if (!excluded) notFound();
    return (
      <main className={styles.page}>
        <section className={styles.reader}>
          <h1>该条目已移出研报索引</h1>
          <p>{excluded.reason}</p>
          <Link href="/reports">返回研究报告</Link>
        </section>
      </main>
    );
  }
  const links = getResearchReportLinks(report);

  const companyHref =
    report.companySlug && coreCompanySlugs.has(report.companySlug)
      ? `/companies/${report.companySlug}`
      : "";

  return (
    <main className={styles.page}>
      <header className={styles.header}>
        <div className={styles.breadcrumbs}>
          <Link href="/reports">辅助资料 / 研究报告</Link>
          {companyHref ? (
            <Link href={companyHref}>{report.companyName || report.ticker}</Link>
          ) : report.companyName || report.ticker ? (
            <span>{report.companyName || report.ticker}</span>
          ) : null}
        </div>
        <div className={styles.titleRow}>
          <div>
            <p className="eyebrow">
              {report.reportType} · {report.publishedAt || "发布日期待核实"}
            </p>
            <h1>{report.title}</h1>
            <p>{report.summary}</p>
          </div>
          <div className={styles.actions}>
            <FavoriteButton
              item={{
                id: `report-pdf:${report.slug}`,
                href: `/reports/pdf/${report.slug}`,
                title: report.title,
                summary: report.summary,
                channel: "reports",
                channelLabel: "研究报告",
                keywords: [report.sector],
                sectors: [report.sector],
                sources: [
                  {
                    name: report.sourceName,
                    url: links.source,
                    level: "原始材料",
                  },
                ],
                region: report.market === "美股" ? "美国" : report.market ? "中国" : "全球",
                ...(report.companyName ? { company: report.companyName } : {}),
              }}
            />
            {links.original && <a href={links.original} target="_blank" rel="noopener noreferrer">
              打开原文 PDF ↗
            </a>}
            {links.source && <a href={links.source} target="_blank" rel="noopener noreferrer">
              查看原始来源 ↗
            </a>}
          </div>
        </div>
        <dl className={styles.meta}>
          <div>
            <dt>发布机构</dt>
            <dd>{report.institution || report.sourceName}</dd>
          </div>
          <div>
            <dt>关联公司</dt>
            <dd>{report.companyName || "行业研究"}</dd>
          </div>
          <div>
            <dt>证券代码</dt>
            <dd>{report.ticker || "—"}</dd>
          </div>
          <div>
            <dt>行业</dt>
            <dd>{report.sector}</dd>
          </div>
          <div>
            <dt>访问方式</dt>
            <dd>来源网站原文</dd>
          </div>
          <div>
            <dt>索引时间</dt>
            <dd>{report.indexedAt.slice(0, 10)}</dd>
          </div>
        </dl>
      </header>

      <section className={styles.reader} aria-labelledby="original-report-heading">
        <h2 id="original-report-heading">前往来源阅读</h2>
        <p>本站保留报告摘要与原文入口。点击上方链接后，可在来源网站阅读或下载文件。</p>
        <p>第三方可能调整地址或访问要求；原文打不开时，可尝试来源页{links.alternatives.length ? "或下方备用原文" : ""}。</p>
        {links.alternatives.length > 0 && <ul>
          {links.alternatives.map((url, index) => <li key={url}>
            <a href={url} target="_blank" rel="noopener noreferrer">备用原文 {index + 1} ↗</a>
          </li>)}
        </ul>}
      </section>

      <footer className={styles.footer}>
        <p>
          原始文件由来源网站提供。报告版权、观点和免责声明归原作者及发布机构所有；内容仅用于资料检索与研究记录，不构成投资建议。
        </p>
      </footer>
    </main>
  );
}
