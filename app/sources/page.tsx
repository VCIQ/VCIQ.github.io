import type { Metadata } from "next";
import { ShieldCheck } from "lucide-react";
import {
  sourceDirectory,
  sourceDirectoryStats,
} from "@/lib/source-directory";
import {
  sourceNeedsEvidence,
} from "@/lib/source-decision-dashboard";
import { sourceCoreEligible } from "@/lib/source-governance";
import { loadSourceCollectionAudit } from "@/lib/source-collection-audit-loader";
import { fallbackRuntimeLabels, loadFallbackCoverage } from "@/lib/source-fallback-coverage";
import SourceOperationsClient from "./source-operations-client";
import SourceQaQueue from "./source-qa-queue";
import styles from "./page.module.css";

export const metadata: Metadata = {
  title: "重点信源",
  description: "将微信公众号、X 发现源、原始研究论文、专业媒体、公司官方来源与监管材料统一纳入 Source Entity 模型，并公开呈现角色、生命周期、覆盖缺口与采集健康。",
};

export default function SourcesPage() {
  const issueCount = sourceDirectoryStats.partial + sourceDirectoryStats.error;
  const coreEvidencePending = sourceDirectory.filter(sourceNeedsEvidence).length;
  const discoveryOnly = sourceDirectory.filter((source) => !sourceCoreEligible(source)).length;
  const coreReady = sourceDirectory.filter(
    (source) => sourceCoreEligible(source) && source.promotion?.state === "review_pending",
  ).length;
  const snapshotAt = new Date().toISOString();
  const collectionAudit = loadSourceCollectionAudit(sourceDirectory);
  const fallbackSourceLabels = fallbackRuntimeLabels(sourceDirectory);
  const fallbackCoverage = loadFallbackCoverage(new Set(fallbackSourceLabels.keys()));

  return (
    <main className="page-shell subpage">
      <header className={`page-header ${styles.channelHeader}`}>
        <p className="eyebrow">05 / SOURCE GOVERNANCE</p>
        <h1>重点信源</h1>
        <div className="hero-chips">
          <span>{sourceDirectoryStats.total} 个 Source Entity（当前治理目录）</span>
          <span>{sourceDirectoryStats.primary} 个 Primary Source</span>
          <span>{sourceDirectoryStats.papers} 个原始研究源</span>
          <span>{sourceDirectoryStats.xProfiles} 个 X Discovery Source</span>
          <span>{sourceDirectoryStats.healthy} 个当前健康</span>
          <span>{issueCount} 个存在采集异常</span>
          <span>{sourceDirectoryStats.unknown} 个 Unobserved / 未建立观测</span>
          <span>{coreEvidencePending} 个 Core 候选等待证据</span>
          <span>{discoveryOnly} 个 Discovery-only</span>
          <span>{coreReady} 个 Core Ready</span>
        </div>
      </header>

      <section className={styles.group} aria-label="采集通道覆盖审计">
        <div className={styles.groupHeader}><div>
          <span>COLLECTION COVERAGE AUDIT</span><h2>治理目录不等于全部采集通道</h2>
        </div></div>
        {collectionAudit.available ? <>
          <p>采集健康数据时间：{collectionAudit.observedAt || "未提供"}。此时间来自采集快照，不是网页构建时间。</p>
          <div className="hero-chips">
            <span>{collectionAudit.currentRuntimeChannels} 个本轮记录通道</span>
            <span>{collectionAudit.representedRuntimeChannels} 个已关联当前目录</span>
            <span>{collectionAudit.unrepresentedRuntimeChannels} 个尚未关联当前目录</span>
            <span>{collectionAudit.historicalRuntimeChannels} 个仅保留历史记录</span>
          </div>
          <p>通道状态：成功 {collectionAudit.statuses.ok}；部分成功 {collectionAudit.statuses.partial}；错误 {collectionAudit.statuses.error}；空结果 {collectionAudit.statuses.empty}；禁用 {collectionAudit.statuses.disabled}；未知 {collectionAudit.statuses.unknown}。</p>
          <p>空结果不等于网络故障；抓取成功不保证文章进入首页。当前文章快照中有 {collectionAudit.acceptedWithoutPublication} 个通道接受了记录但最终发布数为零，可能涉及去重、筛选或暂缓，需要结合逐项诊断判断。</p>
          {collectionAudit.examples.length > 0 ? <details>
            <summary>尚未关联治理目录的通道示例（最多 12 条，不是完整列表）</summary>
            <ul>{collectionAudit.examples.map((row) => <li key={row.id}>{row.name} · {row.status} · <code>{row.id}</code></li>)}</ul>
          </details> : null}
        </> : <p>采集健康快照不可读取；不能据此认定没有信源或全部健康。</p>}
        <p>Source Entity 是媒体、机构或账号；运行通道是独立采集入口，两者不能直接相加或互相替代。私有 Google Alerts RSS 地址不在此公开。</p>
      </section>

      <section className={styles.group} aria-label="备用媒体影子覆盖状态">
        <div className={styles.groupHeader}><div>
          <span>ALTERNATE SOURCE COVERAGE</span><h2>备用媒体覆盖（独立于原信源恢复）</h2>
        </div></div>
        {fallbackCoverage ? <>
          <p>备用覆盖观测时间：{fallbackCoverage.observedAt}（UTC，超过48小时自动隐藏）。已记录 {fallbackCoverage.observed} 项经过审核映射的影子观测，涉及 {fallbackCoverage.targets.length} 个原信源；其中 {fallbackCoverage.shadowEligible} 项仅符合影子预筛选。无效映射忽略 {fallbackCoverage.ignored} 项。</p>
          <p>影子状态分布（仅为只读证据诊断，不是实际发布）：授权或抓取规则不满足 {fallbackCoverage.states.blocked}；WAF 阻挡 {fallbackCoverage.states.waf_challenge}；媒体身份待核实 {fallbackCoverage.states.identity_pending}；仅取得列表 {fallbackCoverage.states.listing_only}；发布日期缺少可靠证据 {fallbackCoverage.states.date_unverified}；文章过期 {fallbackCoverage.states.stale}；满足影子预筛选 {fallbackCoverage.states.shadow_eligible}。</p>
          <p>自动采集与发布授权：未启用。影子预筛选通过不等于文章可发布，也不代表原媒体已恢复。</p>
          {fallbackCoverage.targets.length > 0 ? <ul>
            {fallbackCoverage.targets.map(target => {
              const sourceLabel = fallbackSourceLabels.get(target.targetSourceId) ?? target.targetSourceId;
              return <li key={target.targetSourceId}>{sourceLabel}：{target.alternateCount} 个备用媒体，{target.observed} 项观测，{target.shadowEligible} 项影子候选；原信源健康状态不因此变更。</li>;
            })}
          </ul> : <p>暂无可验证的备用媒体观测记录。</p>}
        </> : <p>尚未建立可验证的备用媒体覆盖快照。当前仅显示原信源采集健康与覆盖缺口；RSS / 官网 / 同步账号的研究候选不代表原媒体已经恢复。</p>}
        <p>备用媒体影子候选并非已验证事实或获准发布的文章；必须完成来源身份、授权、日期和事件级去重审核。此处不公开私人 RSS 地址、文章正文或阅读偏好。</p>
      </section>

      <SourceOperationsClient sources={sourceDirectory} snapshotAt={snapshotAt} />
      <SourceQaQueue sources={sourceDirectory} />

      <details className={styles.lifecycle}>
        <summary>
          <span>SOURCE LIFECYCLE</span>
          <strong>Candidate → Tracked → Core</strong>
          <small>生命周期、晋级就绪度、证据角色与采集健康相互独立</small>
        </summary>
        <div className={styles.lifecycleDetails}>
          <p>
            Candidate 表示已进入信源图但尚未建立稳定采集入口；Tracked 表示已配置持续采集；Core 只会在滚动运行、跨日稳定性、可用率、有效产出、人工抽查全部达到版本化 Policy 后，再经过显式人工 Core 审批产生。
            人工批准不能绕过量化证据门，量化门达标也不能绕过人工批准。Primary / Corroboration 默认可进入 Core 候选流程；微信公众号与 X Profiles 默认 Discovery-only，不进入 Core 晋级或 Core QA 队列。
            Evidence Role、Lifecycle 与 Collector Health 分轴展示，不再压缩成一个“需要处理”状态。
          </p>
          <div className={styles.lifecycleFlow}>
            <div>
              <strong>Candidate</strong>
              <p>已有明确 Source Entity，但稳定采集入口或质量证据仍不足。</p>
            </div>
            <div>
              <strong>Tracked</strong>
              <p>已配置持续抓取与滚动质量观测；Core 候选继续区分 EVIDENCE PENDING 与 CORE READY，Discovery-only 保持发现角色。</p>
            </div>
            <div>
              <strong>Core</strong>
              <p>默认可晋级角色在跨运行证据、人工抽查与显式审批全部满足后，才成为长期研究入口。</p>
            </div>
          </div>
        </div>
      </details>

      <details className={styles.methodology}>
        <summary>
          <span>SOURCE RESEARCH METHOD</span>
          <strong>证据角色与信源频道说明</strong>
          <small>展开查看</small>
        </summary>
        <p>
          Primary Source 包括公司官网、监管/交易所披露、论文与原始研究材料；Corroboration Source 用于独立交叉验证；Discovery Source 包括微信公众号与 X Profiles，负责高召回和高时效发现。
          Source Entity 表示媒体、机构、公司、研究仓库或公开账号本身，Collection Endpoint 表示微信索引、官网、RSS、论文 API、X 公开时间线、监管接口或公开网页等采集通道。
        </p>
      </details>

      <section className={styles.group} aria-label="信源治理原则">
        <div className={styles.groupHeader}>
          <div>
            <span>SOURCE GOVERNANCE</span>
            <h2>信源进入核心层的约束</h2>
          </div>
          <ShieldCheck size={20} aria-hidden="true" />
        </div>
        <div className={styles.governance}>
          <article>
            <strong>文章价值 ≠ 媒体价值</strong>
            <p>单篇优秀文章只产生候选信号；不因一次收藏就把整个公众号或媒体升级为核心信源。</p>
          </article>
          <article>
            <strong>Source Entity ≠ Collection Endpoint</strong>
            <p>同一实体的微信、官网、RSS、论文 API 与公开时间线分别记录健康；可靠备用通道可用时，不把实体整体误判为失效。</p>
          </article>
          <article>
            <strong>发现 ≠ 事实确认</strong>
            <p>微信公众号与 X Profiles 默认只负责发现；重大公司、融资、监管、产品和研究结论必须回溯公司官网、论文、交易所、监管文件或其他原始材料。</p>
          </article>
          <article>
            <strong>Core 必须经过质量门槛</strong>
            <p>Tracked 不自动升级为 Core；持续可用性、有效产出、跨日稳定性、人工抽查和显式人工批准共同决定是否晋级。</p>
          </article>
        </div>
      </section>
    </main>
  );
}
