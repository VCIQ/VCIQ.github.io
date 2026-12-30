import type { PeerSource } from "./venture-peers";

// Overseas products, grouped by their workflows. A product page supports a
// capability description only, not a financing event or investor relationship.
export const globalPeers: PeerSource[] = [
  {
    name: "AdAmigo.ai", product: "AdAmigo Autopilot", region: "海外", kind: "工具商",
    areas: ["buying", "agent", "creative"],
    detail: "面向代理商和广告主，按设定目标调整 Meta 和 Google 广告预算、暂停低效广告，也可保留逐项审批。",
    url: "https://www.adamigo.ai/features/automate-ads", publisher: "AdAmigo.ai",
  },
  {
    name: "Madgicx", product: "AI Marketer", region: "海外", kind: "工具商",
    areas: ["buying", "agent", "creative"],
    detail: "帮助 Facebook 和 Instagram 投放团队识别浪费的预算、生成测试素材，并按所选授权模式执行优化建议。",
    url: "https://madgicx.com/", publisher: "Madgicx",
  },
  {
    name: "Ryze AI", product: "Ryze AI", region: "海外", kind: "工具商",
    areas: ["buying", "agent", "creative"],
    detail: "为多渠道广告主持续检查 Google、Meta 等账户的投放表现，生成素材并提供可一键执行的出价和预算调整。",
    url: "https://www.get-ryze.ai/", publisher: "Ryze AI",
  },
  {
    name: "Triple Whale", product: "Moby AI / Compass", region: "海外", kind: "工具商",
    areas: ["agent", "buying", "creative", "measurement"],
    detail: "电商品牌可用 Compass 结合归因、增量实验与营销组合模型判断渠道贡献，再由 Moby 调预算、换素材和启动广告。",
    url: "https://www.triplewhale.com/", publisher: "Triple Whale",
  },
  {
    name: "Skai", aliases: ["Kenshoo"], product: "Celeste AI", region: "海外", kind: "工具商",
    areas: ["agent", "buying", "measurement"],
    detail: "为跨渠道媒体团队提供投放规划、执行、优化和效果衡量建议，支持将自有智能体接入广告数据及执行工具。",
    url: "https://skai.io/", publisher: "Skai",
  },
  {
    name: "Fluency", product: "Agentic Advertising Operating System", region: "海外", kind: "工具商",
    areas: ["agent", "buying"],
    detail: "为批量管理广告的团队按已审批方案生成本地化活动，持续监测预算消耗进度和异常，遇到需人工判断的情况发出提醒。",
    url: "https://www.fluency.inc/", publisher: "Fluency",
  },
  {
    name: "Smartly", product: "Smartly Media", region: "海外", kind: "工具商", aliases: ["Smartly.io"],
    areas: ["buying", "measurement"],
    detail: "帮助品牌跨渠道预测转化、自动重新分配预算和轮换广告，并在投放期间衡量去重后的受众覆盖。",
    url: "https://www.smartly.io/media-suite", publisher: "Smartly",
  },
  {
    name: "AdScale", product: "AdScale AI Platform", region: "海外", kind: "工具商",
    areas: ["buying", "creative"],
    detail: "为电商卖家同步 Shopify 等店铺的商品、订单和客户数据，用于受众分群、广告素材生成及预算优化。",
    url: "https://adscale.com/ai-platform/", publisher: "AdScale",
  },
  {
    name: "Optmyzr", product: "Optmyzr PPC", region: "海外", kind: "工具商",
    areas: ["buying"],
    detail: "帮助按点击付费的广告投手持续监控搜索和购物广告，审查优化建议并设置自动执行规则。",
    url: "https://www.optmyzr.com/", publisher: "Optmyzr",
  },
  {
    name: "Albert.ai", product: "Agnostic DSP", region: "海外", kind: "工具商",
    areas: ["buying"],
    detail: "将广告主的需求简报转为待审批的跨媒体计划，统一管理展示、视频、音频、联网电视和数字户外广告投放。",
    url: "https://albert.ai/", publisher: "Albert.ai",
  },
  {
    name: "Google Ads", product: "Performance Max", region: "海外", kind: "平台",
    areas: ["buying"],
    detail: "广告主设定转化目标和预算后，系统在搜索、YouTube、展示广告和地图等 Google 渠道间分配花费。",
    url: "https://support.google.com/google-ads/answer/10724817?hl=en", publisher: "Google Ads 帮助中心",
  },
  {
    name: "Meta", product: "Advantage+ Shopping Campaigns", region: "海外", kind: "平台",
    areas: ["buying", "creative"],
    detail: "为电商和零售广告主自动组合与测试多种广告素材，按购物转化表现优化广告投放。",
    url: "https://about.fb.com/news/2022/08/introducing-new-automation-tools-to-increase-sales-and-drive-growth/",
    publisher: "Meta Newsroom",
  },
  {
    name: "TikTok for Business", product: "Smart+ App Campaigns", region: "海外", kind: "平台",
    areas: ["buying"],
    detail: "为应用推广团队自动配置广告活动，按表现调整出价与预算，分配新素材测试流量并停用低效广告。",
    url: "https://ads.tiktok.com/resources/help/article/about-smart-plus-app-campaigns?lang=en",
    publisher: "TikTok Ads Manager",
  },
  {
    name: "AppLovin", product: "AppLovin Ads / Axon AI", region: "海外", kind: "平台",
    areas: ["buying"],
    detail: "广告主设置广告支出回报目标后，Axon AI 评估潜在曝光机会，将投放需求与媒体广告位匹配。",
    url: "https://legal.applovin.com/about-applovins-axon-ai/", publisher: "AppLovin",
  },
  {
    name: "Creatify", product: "Creatify Ad Agent", region: "海外", kind: "工具商",
    areas: ["creative", "agent"],
    detail: "营销人员通过对话描述视频广告需求，智能体撰写创意和脚本、生成视频，再根据逐段反馈修改成片。",
    url: "https://help.creatify.ai/en/articles/17323796-ad-agent", publisher: "Creatify 帮助中心",
  },
  {
    name: "Pencil", product: "Pencil Pro", region: "海外", kind: "工具商",
    areas: ["creative", "agent"],
    detail: "面向企业品牌团队，在统一环境调用不同生成模型，让智能体按品牌要求协作制作图像和视频广告。",
    url: "https://trypencil.com/", publisher: "Pencil",
  },
  {
    name: "AdCreative.ai", product: "AdCreative.ai", region: "海外", kind: "工具商",
    areas: ["creative"],
    detail: "为电商品牌从商品照片生成广告图片和用户分享风格的视频，制作多版素材用于对照测试。",
    url: "https://www.adcreative.ai/", publisher: "AdCreative.ai",
  },
  {
    name: "Hunch", product: "Hunch Creative Automation", region: "海外", kind: "工具商",
    areas: ["creative"],
    detail: "帮助零售广告主从商品目录批量生成包含动态商品信息和场景背景的视频广告，并按计划刷新内容。",
    url: "https://www.hunchads.com/", publisher: "Hunch",
  },
  {
    name: "AppsFlyer", product: "Measurement Suite", region: "海外", kind: "工具商",
    areas: ["measurement"],
    detail: "为增长团队汇总移动应用、网页、联网电视及游戏设备的归因、增量效果与收入数据，比较各渠道贡献。",
    url: "https://www.appsflyer.com/products/measurement/", publisher: "AppsFlyer",
  },
  {
    name: "Adjust", product: "Adjust Measure", region: "海外", kind: "工具商",
    areas: ["measurement"],
    detail: "为应用增长团队汇总广告支出、购买和订阅收入，跨移动端、网页和联网电视核算广告回报。",
    url: "https://www.adjust.com/", publisher: "Adjust",
  },
  {
    name: "Singular", product: "Singular", region: "海外", kind: "工具商",
    areas: ["measurement"],
    detail: "帮助跨设备投放团队统一广告成本、创意表现与转化归因数据，分析用户从接触广告到产生收入的路径。",
    url: "https://www.singular.net/", publisher: "Singular",
  },
  {
    name: "Northbeam", product: "Northbeam MMM Plus", region: "海外", kind: "工具商",
    areas: ["measurement"],
    detail: "为品牌营销团队提供多触点归因、增量衡量和媒体组合建模，用不同预算方案预测渠道投放效果。",
    url: "https://www.northbeam.io/", publisher: "Northbeam",
  },
  {
    name: "Rockerbox", product: "Rockerbox Incrementality Testing", region: "海外", kind: "工具商",
    areas: ["measurement"],
    detail: "帮助广告主在实验地区启动或暂停投放，与对照地区比较转化差异，计算增量获客成本和广告回报。",
    url: "https://help.rockerbox.com/getting-started/use-case-guides/priority-use-cases/channel-incrementality/testing-methodology",
    publisher: "Rockerbox 帮助中心",
  },
  {
    name: "Measured", product: "Incrementality Testing", region: "海外", kind: "工具商",
    areas: ["measurement"],
    detail: "为大型品牌开展按地区或受众拆分的增量实验，用实验结果校准媒体组合模型，评估广告预算的实际贡献。",
    url: "https://www.measured.com/incrementality-testing/", publisher: "Measured",
  },
];
