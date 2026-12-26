import type { LiveIntelligenceEvent } from "./use-articles";

type ReviewedBusinessArchiveArticle = LiveIntelligenceEvent & {
  source: LiveIntelligenceEvent["source"] & {
    evidenceGrade?: string;
    evidenceLabel?: string;
    evidencePolicy?: string;
    sourceRole?: string;
    sourceRoleLabel?: string;
  };
  professionalMediaId?: string;
  professionalMediaUrl?: string;
  professionalMediaFocus?: string[];
  sourceRole?: string;
  sourcePortfolioTier?: string;
  firstSeenEstimated?: boolean;
  lastVerifiedAt?: string;
  lastVerifiedEstimated?: boolean;
};

export type ReviewedBusinessArchiveRecord = Readonly<{
  approvalReference: "owner-approved-pr-884";
  sourceSnapshotCommit: string;
  article: ReviewedBusinessArchiveArticle;
}>;

// Exact canonical rows copied from the formal snapshot admitted by PR #884.
// This bounded index is only a capacity-loss fallback. The business projection
// owns admission, identity, evidence, quality and duplicate checks. To
// withdraw a row, remove its approval from the business projection registry.
// No publisher text, score, date or attribution is rewritten here.
export const REVIEWED_BUSINESS_ARCHIVE = Object.freeze([
  Object.freeze({
    approvalReference: "owner-approved-pr-884",
    sourceSnapshotCommit: "a34f40839c4e9711b0749f90c746876470e3c8ad",
    article: {
      id: "professional-media-cmswire-97c67b33b1f6eb12",
      sourceId: "professional-media-cmswire",
      title: "2027 Customer Experience Predictions: Your Next Caller May Be an AI Agent",
      summary: "39 CX leaders, 12 predictions. Personal AI agents will dispute charges, book returns and test your verification, and that changes your queues and your metrics. Continue reading...",
      type: "商业进展",
      region: "美国",
      sector: "AI / AGI",
      company: "科技产业",
      publishedAt: "2026-12-14",
      importance: 84,
      source: {
        name: "CMSWire",
        url: "https://www.cmswire.com/customer-experience/2027-customer-experience-predictions-your-next-caller-may-be-an-ai-agent",
        level: "媒体报道",
        platform: "CMSWire",
        evidenceGrade: "C",
        evidenceLabel: "专业媒体/数据库",
        evidencePolicy: "作为媒体或数据库报道使用，重大资本事实宜交叉核验",
        sourceRole: "corroboration",
        sourceRoleLabel: "交叉核验参考来源",
      },
      professionalMediaId: "cmswire",
      professionalMediaUrl: "https://www.cmswire.com/",
      professionalMediaFocus: ["企业协作", "数字体验", "内容管理"],
      sourceRole: "corroboration",
      sourcePortfolioTier: "core",
      firstSeenAt: "2026-12-14T14:32:18+00:00",
      firstSeenEstimated: false,
      lastVerifiedAt: "2026-12-14T20:38:42+00:00",
      lastVerifiedEstimated: false,
      trackSlugs: ["ai", "robotics", "semiconductor", "track-1ccjq49", "innovation-capital"],
    } satisfies ReviewedBusinessArchiveArticle,
  }),
  Object.freeze({
    approvalReference: "owner-approved-pr-884",
    sourceSnapshotCommit: "a34f40839c4e9711b0749f90c746876470e3c8ad",
    article: {
      id: "tmtpost-a64ce7ce62731bbd",
      sourceId: "tmtpost",
      title: "智驾收费困局：AI犯错，谁来买单？",
      summary: "智驾收费不是终点，真正的竞争，是谁先学会给AI犯错定价。",
      type: "公司动态",
      region: "中国",
      sector: "AI / AGI",
      company: "科技产业",
      publishedAt: "2026-12-14",
      importance: 76,
      source: {
        name: "钛媒体",
        url: "https://www.tmtpost.com/8239379.html",
        level: "媒体报道",
        platform: "专业媒体",
        evidenceGrade: "C",
        evidenceLabel: "专业媒体/数据库",
        evidencePolicy: "作为媒体或数据库报道使用，重大资本事实宜交叉核验",
        sourceRole: "corroboration",
        sourceRoleLabel: "交叉核验参考来源",
      },
      firstSeenAt: "2026-12-14T08:55:11+00:00",
      firstSeenEstimated: false,
      lastVerifiedAt: "2026-12-14T08:55:11+00:00",
      lastVerifiedEstimated: false,
      sourceRole: "corroboration",
      trackSlugs: ["ai", "biotech", "track-1ccjq49"],
    } satisfies ReviewedBusinessArchiveArticle,
  }),
] satisfies readonly ReviewedBusinessArchiveRecord[]);

export const REVIEWED_BUSINESS_ARCHIVE_ARTICLES: readonly LiveIntelligenceEvent[] =
  REVIEWED_BUSINESS_ARCHIVE.map(record => record.article);
