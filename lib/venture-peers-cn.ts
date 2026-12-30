import type { PeerSource } from "./venture-peers";

// Product coverage only. Do not transfer investment relationships between
// brands, including tools that share a parent or a distribution platform.
export const cnPeers: PeerSource[] = [
  {
    name: "深演智能", product: "DeepAgent · AI Media Buyer", region: "国内", kind: "工具商",
    areas: ["buying", "agent"], aliases: ["DeepZero", "iPinYou"],
    detail: "面向品牌广告主和代理商优化师，由多个智能体批量搭建广告、诊断账户并按规则调整投放时段。",
    url: "https://www.ipinyou.com/agentic/ai_ads/", publisher: "深演智能",
  },
  {
    name: "易点天下", product: "AI Drive 2.0 · AdsGo.ai", region: "国内", kind: "服务商",
    areas: ["buying", "agent", "creative"], aliases: ["AdsGo.ai"],
    detail: "为出海企业协调素材生成和跨渠道投放，旗下 AdsGo.ai 可按初创商家的目标生成广告方案、分配预算并发布。",
    url: "https://www.eclicktech.com.cn/html/company/1033.html", publisher: "易点天下",
  },
  {
    name: "飞书深诺", product: "Marvy 2.0", region: "国内", kind: "服务商",
    areas: ["buying", "agent", "creative"], aliases: ["Meetsocial", "Marvy 2.0"],
    detail: "为出海品牌组织市场洞察、创意、媒介策略、投放和分析智能体，协同创建并优化广告活动。",
    url: "https://www.meetsocial.com/news/124", publisher: "飞书深诺",
  },
  {
    name: "悠易科技", product: "OneDesk", region: "国内", kind: "工具商",
    areas: ["buying", "measurement"],
    detail: "帮助广告主托管跨平台投放，监测媒体表现，并实时优化预算、素材和人群策略。",
    url: "https://www.yoyi.com.cn/OneDeskzhinengguanggaopingtai.html", publisher: "悠易科技",
  },
  {
    name: "AdsPolar", product: "AdsPolar AI 助手", region: "国内", kind: "工具商",
    areas: ["buying"],
    detail: "商家可按广告支出回报、用户留存或花费设置巡检条件，触发预算调整、止损或重启广告。",
    url: "https://www.adspolar.com/cn/feature/ai-assistant", publisher: "AdsPolar",
  },
  {
    name: "Convertlab", product: "Ad Hub", region: "国内", kind: "工具商",
    areas: ["buying", "measurement"],
    detail: "帮助品牌团队连接投放、客户运营和交易数据，根据用户行为执行重定向并衡量各渠道回报。",
    url: "https://www.convertlab.com/industryinsight/20220331-1119/", publisher: "Convertlab",
  },
  {
    name: "赛诸葛", product: "赛诸葛广告投放系统", region: "国内", kind: "工具商",
    areas: ["buying", "creative", "measurement"],
    detail: "让优化师跨媒体批量搭建计划、生成创意、设置自动预警，并跟踪广告消耗至后端转化。",
    url: "https://www.saizhuge.com/index/product/index/id/1.html", publisher: "赛诸葛",
  },
  {
    name: "Mintegral", product: "Target ROAS Campaign", region: "国内", kind: "平台",
    areas: ["buying"],
    detail: "面向移动应用广告主，在安装优化活动中根据用户行为自动出价，支持按广告变现、内购或混合收入设定回报目标。",
    url: "https://helpcenter.mintegral.com/cn/docs/target-roas", publisher: "Mintegral 帮助中心",
  },
  {
    name: "巨量引擎", product: "抖音电商自动化托管", region: "国内", kind: "平台",
    areas: ["buying"],
    detail: "抖音电商商家可选择商品或直播间作为推广目标，按经营场景投放或启用自动化托管。",
    url: "https://www.oceanengine.com/products", publisher: "巨量引擎",
  },
  {
    name: "腾讯广告", product: "投放自动化规则", region: "国内", kind: "平台",
    areas: ["buying"],
    detail: "广告主可按账户、推广计划或单条广告设置检查条件，触发启停、修改日限额或调整出价。",
    url: "https://tencentads.com/Faqlist/Detail/677", publisher: "腾讯广告",
  },
  {
    name: "百度营销", product: "AI 营销智能体", region: "国内", kind: "平台",
    areas: ["agent"],
    detail: "通过与潜在客户多轮对话澄清需求，帮助广告主识别符合业务条件的销售线索。",
    url: "https://ir.baidu.com/baidu-general-business/", publisher: "百度投资者关系",
  },
  {
    name: "火山引擎", product: "KickArt", region: "国内", kind: "工具商",
    areas: ["creative", "agent"],
    detail: "为电商团队生成带货视频，支持调整分镜、突出商品卖点，并在发布前检查素材合规风险。",
    url: "https://www.volcengine.com/product/kickart", publisher: "火山引擎",
  },
  {
    name: "美图公司", product: "美图设计室", region: "国内", kind: "工具商",
    areas: ["creative", "agent"],
    detail: "电商内容团队可使用专家模式智能体复刻带货视频，并将批量生成任务交给夜间托管。",
    url: "https://www.meitu.com/zh/media/437", publisher: "美图公司",
  },
  {
    name: "创客贴", product: "商品主图 AI", region: "国内", kind: "工具商",
    areas: ["creative"],
    detail: "电商商家上传商品图片后可自动抠图、匹配背景与版式，再按店铺和平台要求编辑主图。",
    url: "https://www.chuangkit.com/lpad/productai.html", publisher: "创客贴",
  },
  {
    name: "闪剪", product: "闪剪 AI", region: "国内", kind: "工具商",
    areas: ["creative"],
    detail: "帮助电商和新媒体团队根据图片与文案生成广告视频画面、营销海报和商品主图。",
    url: "https://www.shanjian.tv/ziyuan/blog/news-43/", publisher: "闪剪",
  },
  {
    name: "秒针系统", product: "MET 广告投资归因", region: "国内", kind: "服务商",
    areas: ["measurement"],
    detail: "帮助品牌广告主评估广告曝光与电商搜索、成交金额及投资回报的关联，并提供持续监测报告。",
    url: "https://www.miaozhen.com/advertising-attribution", publisher: "秒针系统",
  },
  {
    name: "热云数据", product: "TrackingIO", region: "国内", kind: "工具商",
    areas: ["measurement"],
    detail: "移动广告主可按渠道和素材追踪激活、注册及付费转化，区分自然新增与广告带来的用户。",
    url: "https://www.reyun.com/products/trackingio/", publisher: "热云数据",
  },
  {
    name: "GrowingIO", product: "GrowingIO 广告分析", region: "国内", kind: "工具商",
    areas: ["measurement"],
    detail: "帮助获客团队把注册和付费行为归因到推广活动及媒体渠道，结合站内行为评估渠道回报。",
    url: "https://link.growingio.com/", publisher: "GrowingIO",
  },
  {
    name: "神策数据", product: "神策广告分析", region: "国内", kind: "工具商",
    areas: ["measurement"],
    detail: "帮助企业连接公域广告触点和私域用户行为，比较渠道贡献并分析广告转化路径。",
    url: "https://www.sensorsdata.cn/product/ad.html", publisher: "神策数据",
  },
  {
    name: "TalkingData", product: "品牌营销数据服务", region: "国内", kind: "服务商",
    areas: ["measurement"],
    detail: "为品牌主和零售企业提供投前人群筛选、投中广告监测及投后效果归因与价值评估。",
    url: "https://www.talkingdata.com/analytics-marketing.jsp?languagetype=zh_cn", publisher: "TalkingData",
  },
];
