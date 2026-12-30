import type { Dossier } from "./venture-intel";

// Public list prices retain the billing unit and eligibility conditions.
// Case outcomes are attributed to the publisher, not used as benchmarks.
export const overseasDossiers: Dossier[] = [
  {
    name: "Triple Whale",
    aliases: ["TripleWhale", "Moby Creative Mode", "Moby Media Buyer"],
    sources: [
      { label: "官方套餐与计费说明", url: "https://www.triplewhale.com/pricing" },
      { label: "创始团队与沿革", url: "https://www.triplewhale.com/about" },
      { label: "创始人说明 AI 用量计费", url: "https://triplewhale.com/blog/were-changing-how-we-price-ai-heres-why" },
      { label: "Moby 创意模式发布与增购价", url: "https://www.triplewhale.com/blog/moby-updates-dec-2026" },
      { label: "Gorilla Mind 增量实验", url: "https://www.triplewhale.com/case-studies/gorilla-mind" },
    ],
    facts: {
      customer: ["从 Shopify 商家起步，服务跨渠道电商和零售品牌。适合要核对独立站与亚马逊销售贡献、统一调整广告预算的团队。", 2, 5],
      model: ["免费版引流，付费版按年度商品交易总额和套餐分档，订期 12 个月，可月付或年付。付费套餐不限席位和接入店铺数。", 1],
      pricing: ["主套餐需按交易额询价。创意模式已含在 Automate 和 Enterprise 中，单独增购为每月 250 美元起，可试用 3 天。", 1, 4],
      technology: ["Compass 结合多触点归因、营销组合模型和增量实验。Moby 可按规则检查消耗、调整预算、暂停广告并生成新素材。", 1, 4],
      team: ["2021 年由前电商运营者 Maxx Blank、AJ Orbach 和 Ivan Chernykh 创办。Blank 在 2026 年 3 月署名总裁。", 2, 3],
      proof: ["据厂商案例，Gorilla Mind 的 21 天 Meta 实验测得增量广告支出回报为 5.7 倍，但新增客户证据不足，团队维持原预算。", 5],
    },
    hypothesis: "若商家能把多店订单、退货和实验结果持续用于预算决策，重新校准归因和实验基准的成本可能阻碍其更换工具。",
    experiment: "将同类地区随机分为调预算组和保留原预算组。待退货期结束，比较每万元广告费带来的新增客户数和增量毛利。",
    events: [
      { date: "2026-12-10", kind: "产品", title: "Moby 推出创意模式，支持从已有广告制作图片和视频变体", source: 4 },
      { date: "2026-03-26", kind: "产品", title: "公布 Moby 数据查询、自动化和创意生成的用量计费规则", source: 3 },
    ],
  },
  {
    name: "AdAmigo.ai",
    aliases: ["AdAmigo", "AdAmigo Autopilot"],
    sources: [
      { label: "工作区订阅与托管报价", url: "https://www.adamigo.ai/pricing" },
      { label: "联合创始人介绍", url: "https://www.adamigo.ai/about" },
      { label: "Autopilot 执行与审批机制", url: "https://www.adamigo.ai/help/autopilot" },
      { label: "Stilnovo Shoes 新账户案例", url: "https://www.adamigo.ai/case-studies/stilnovo-launched-meta-ads-from-scratch-with-ai-media-buyer" },
      { label: "工作区功能发布", url: "https://www.adamigo.ai/blog/manage-multiple-ad-accounts-ai-agent" },
      { label: "Facebook 即时表单更新", url: "https://www.adamigo.ai/blog/adamigo-supports-facebook-instant-lead-forms-lead-form-ads" },
    ],
    facts: {
      customer: ["服务运营 Meta 和 Google 广告的品牌、代理商和投手，覆盖首次开投的电商商家，以及需跨地区账户分配预算的团队。", 1, 4, 5],
      model: ["按品牌工作区订阅，成员不另收费。自助版可升级到指定投手托管，含 Unlimited 权限、素材制作、投放和报告。", 1],
      pricing: ["每个工作区月费 99、349 或 899 美元，依次为入门、无限和人工托管。官网建议月广告费低于 2,000 美元的账户选入门版。", 1],
      technology: ["策略、媒介、创意与保护智能体按职责分工，结合历史实验和预算波动反馈给出建议。各智能体可单独暂停或开启自动执行。", 3],
      team: ["联合创始人兼 CEO Chris Pechau 在公开信中介绍了自己的投放及培训投手经历，并称与 Ahmad Iftikhar 共同开发产品。", 2],
      proof: ["厂商称 Stilnovo Shoes 新 Meta 账户前 10 天的广告回报比目标高 55%。新账户没有投放前基线，无法据此估计相对人工的提升。", 4],
    },
    hypothesis: "若同品牌不同市场的历史测试能复用，并且代理商可按风险分配各智能体权限，品牌扩张时的运营成本可能下降。",
    experiment: "在同一品牌的相似地区账户分别使用独立策略和共享策略。固定总预算及审批权限，比较首次达标天数、误调预算次数和人工工时。",
    events: [
      { date: "2026-09-10", kind: "产品", title: "发布工作区，支持同品牌跨账户投放、汇总报告和调拨预算", source: 5 },
      { date: "2026-04-28", kind: "产品", title: "接入 Facebook 即时表单及线索广告，支持批量投放和预算调整", source: 6 },
    ],
  },
  {
    name: "Madgicx",
    aliases: ["Madgicx AI Marketer", "Madgicx Ltd."],
    sources: [
      { label: "官方产品与月付示例", url: "https://madgicx.com/" },
      { label: "Pro Complete 与 Tracking Pro 价格", url: "https://madgicx.com/pricing" },
      { label: "公司与联合创始人", url: "https://madgicx.com/about-us" },
      { label: "MediaBoostr 历史案例", url: "https://madgicx.com/case-studies/mediaboostr" },
      { label: "批量变更审批更新", url: "https://madgicx.com/changelog/approve-several-changes-in-ai-chat" },
      { label: "对话创建视频广告更新", url: "https://madgicx.com/changelog/video-ads-in-madgicx-ai-chat" },
    ],
    facts: {
      customer: ["主要面向 Facebook 与 Instagram 广告主和代理商。帮助电商品牌对照新客订单与广告回报，判断哪些素材和广告组值得增加预算。", 1, 3],
      model: ["按月广告支出分档，可月付、季付或年付。服务端追踪及增强转化功能以 Tracking Pro 插件按接入账户另收费用。", 1, 2],
      pricing: ["Pro Complete 月付示例为月广告费低于 1,000 美元时每月 45 美元，投放 1,500 美元时每月 99 美元。追踪插件另计。", 1, 2],
      technology: ["AI Marketer 可建议或自动执行优化。聊天工具将多项修改汇入一张审批卡，整批批准或取消，预设规则可在满足条件时暂停广告。", 3, 5],
      team: ["运营主体 Madgicx Ltd. 在公司页列出联合创始人 Yahav Hartman，并展示他与一线投手讨论广告停投条件的访谈。", 3],
      proof: ["代理商 MediaBoostr 自报 2020 年一个月内广告费增 40%，广告支出回报为 2.2 倍。该历史案例无法验证现版聊天工具的效果。", 4],
    },
    hypothesis: "如果团队在批量审批时仍能发现超支和冲突建议，围绕账户变更形成的协作习惯可能增加留存。",
    experiment: "用同一批匿名调价建议，随机交叉测试逐条审批和批量审批。在其中预埋超预算、素材过期等异常，比较耗时和漏审率。",
    events: [
      { date: "2026-12-10", kind: "产品", title: "AI 聊天增加批量审批和广告总预算调整", source: 5 },
      { date: "2026-11-12", kind: "产品", title: "支持通过聊天为 Facebook 和 Instagram 创建视频广告", source: 6 },
    ],
  },
  {
    name: "Skai",
    aliases: ["Skai Studio", "Skai Agent Connect", "Skai Celeste AI"],
    sources: [
      { label: "年度套餐价格", url: "https://skai.io/pricing/" },
      { label: "Skai Studio 与统一数据服务", url: "https://skai.io/press-releases/skai-unveils-the-industrys-first-agent-native-operating-system-for-marketing/" },
      { label: "全球销售负责人任命", url: "https://skai.io/press-releases/skai-promotes-ashley-a-jenkins-to-lead-global-sales-and-join-executive-management-team/" },
      { label: "Power Digital 合作公告", url: "https://skai.io/press-releases/power-digital-and-skai-partner-to-expand-omegas-ai-intelligence-across-omnichannel-retail-media/" },
    ],
    facts: {
      customer: ["服务横跨零售媒体、搜索和社交投放的品牌与代理商，亦支持已有自研智能体、希望接入多家零售网络数据的团队。", 1, 4],
      model: ["按广告主年度投放规模划分平台年费，基础档包含 Celeste AI 和客户成功服务。年投放超过 3,500 万美元可定制方案。", 1],
      pricing: ["Standard 对应年投放不超过 400 万美元，年费 11.4 万美元。Advanced 对应不超过 1,000 万美元，年费 27.6 万美元。", 1],
      technology: ["Data Hub 统一不同来源数据，Measurement Hub 衡量利润、新客及客户终身价值。Studio 编排专用智能体，也能对接代理商自有系统。", 2, 4],
      team: ["2026 年 5 月公告列 Yoav Izhar-Prato 为 CEO。10 月 Ashley A. Jenkins 升任全球销售董事总经理。", 2, 3],
      proof: ["公告称 Power Digital 将 Omega 接入 Agent Connect，获得逾 200 个零售媒体网络的统一数据。公告未披露交易金额和投放增量。", 4],
    },
    hypothesis: "若跨零售商口径对齐和接口维护占用大量人力，拥有标准化数据和稳定连接的服务商可能比单一出价工具更难替换。",
    experiment: "选三家零售渠道及一套含退货的订单，分别用手工和自动映射核对消耗与利润。模拟字段调整，比较对账误差和修复工时。",
    events: [
      { date: "2026-10-20", kind: "客户", title: "宣布与 Power Digital 合作，将零售媒体数据接入其 Omega 系统", source: 4 },
      { date: "2026-10-07", kind: "团队", title: "Ashley A. Jenkins 升任全球销售董事总经理并加入管理团队", source: 3 },
      { date: "2026-05-13", kind: "产品", title: "发布 Skai Studio，整合营销智能体编排与跨渠道效果衡量", source: 2 },
    ],
  },
  {
    name: "Ryze AI",
    aliases: ["get-ryze.ai", "Ryze Pixel"],
    sources: [
      { label: "官方帮助中心套餐与用量", url: "https://help.get-ryze.ai/plans/overview" },
      { label: "联合创始人履历", url: "https://www.get-ryze.ai/authors/ira-bodnar" },
      { label: "Sanar AI 搜索获客案例", url: "https://www.get-ryze.ai/case-studies/sanar-ai" },
      { label: "产品更新日志", url: "https://changelog.get-ryze.ai/" },
    ],
    facts: {
      customer: ["面向管理 Google、Meta、TikTok、LinkedIn 等多平台广告的团队和多客户代理商，也有面向企业软件的搜索广告获客案例。", 1, 3],
      model: ["自助广告版与代理商版分别规定工作区数和每月使用额度。代理商可自定义品牌标识、域名、发件人及各工作区成员权限。", 1],
      pricing: ["Paid Ads 每月 89 美元，最多 3 个工作区。Agency 每月 279 美元，包含 10 个工作区，每增加一个另付 25 美元月费。", 1],
      technology: ["搜索词分析可辅助筛除无效查询。托管广告的自动扩量默认关闭，开启后美元日预算每次最多提高 20%，每 7 天最多一次，受设定上限约束。", 3, 4],
      team: ["官网作者资料将 Ira Bodnar 列为联合创始人，专业方向为搜索引擎优化与增长，曾供职麦肯锡。", 2],
      proof: ["厂商称 Sanar AI 调整有效线索定义、否定关键词和预算后，8 周内 Google 搜索广告回报达到 4.3 倍。各项改动的单独贡献未披露。", 3],
    },
    hypothesis: "如果小型代理商能以统一价格管理更多账户，并用相同权限体系交付客户报告，较低的新增客户服务成本可能构成优势。",
    experiment: "以 3、10、15 个客户工作区分别测算软件费和服务工时。让两组投手完成相同的无效搜索词排查，比较每条有效线索的综合成本。",
    events: [
      { date: "2026-12-27", kind: "产品", title: "新增 Amazon Ads 接入，Ryze Pixel 可向该渠道传递数据", source: 4 },
      { date: "2026-12-22", kind: "产品", title: "托管广告新增自动扩量，可设日预算上限，每 7 天最多提额一次", source: 4 },
    ],
  },
];
