import type { VentureDisclosure } from "./venture-disclosures";
import type { ContactSource } from "./venture-contacts";

const prospectus = "https://www.hkexnews.hk/listedco/listconews/sehk/2026/0518/2026051800024_c.pdf";
const listing = "https://www.hkexnews.hk/listedco/listconews/sehk/2026/0526/2026052602299_c.pdf";
const interim = "https://www.hkexnews.hk/listedco/listconews/sehk/2026/0925/2026092500416_c.pdf#page=27";
const eclick = "https://reportdocs.static.szse.cn/UpFiles/rasinfodisc/RAS_000172BB3CFFB43FDD895C872EA0F23F.pdf#page=40";
const eclickIpo = "https://static.cninfo.com.cn/finalpage/2022-08-12/1214277043.PDF";
const meetsocial = "https://www.baijing.cn/article/29600";
const csrc = "https://www.csrc.gov.cn/csrc/c105984/cc4ccffc31c174868badcf8768eaccfbe/content.shtml";
const growth = "https://www.cmccap.com/news/detail/441";
const noumena = "物自体科技（Noumena）";
const registry = "https://www.guandian.cn/m/show/535157";
const whale = "https://www.prnewswire.com/il/news-releases/triple-whale-raises-27-7m-to-develop-default-ecommerce-operating-system-for-shopify-brands-301510122.html";
const whaleB = "https://www.webwire.com/ViewPressRel.asp?aId=300093";
const skai = "https://www.prnewswire.com/news-releases/kenshoo-secures-20-million-in-growth-financing-round-led-by-bain-capital-ventures-254513651.html";
const skaiLate = "https://www.prnewswire.com/news-releases/kenshoo-secures-12-million-late-stage-funding-for-opportunistic-product-innovation-and-global-expansion-177398071.html";
const peak = "https://www.peakspancapital.com/partnership/madgicx";
const ort = "https://mayafiles.tase.co.il/rpdf/1731001-1732000/P1731580-00.pdf#page=13";
const overseas = "海外";
type Investment = Extract<VentureDisclosure, {kind: "investment"}>;

// Older transactions use original announcement or documented settlement dates.
// No new deal for a subsequent prospectus, a share transfer or a fund manager.
export const peerHistory: Investment[] = [
  { kind: "investment", title: "深演智能", dealId: "peer-deepzero-d", sector: "程序化广告投放", date: "2016-05-30",
    institutionId: "中移基金", role: "参投", round: "D 轮", roundAmount: "2.84201 亿元人民币",
    coInvestors: [["北广文歌", "参投"], ["珠海达安", "参投（已退出）"], ["深创投集团", "参投"], ["红土成长", "参投"], ["品友传奇", "参投（已退出）"]],
    publisher: "港交所 · 深演招股书第 124、129 页", url: prospectus + "#page=133",
    note: "按对价结清日归档。总额包含个人认购。珠海达安、创始人持股平台品友传奇后续已退出，见招股书第 131 页。" },
  { kind: "investment", title: "深演智能", dealId: "peer-deepzero-e", sector: "程序化广告投放", date: "2017-11-20",
    institutionId: "北海起点壹号", role: "认购", round: "E 轮", roundAmount: "约 6000 万元人民币",
    publisher: "港交所 · 深演招股书第 125、129 页", url: prospectus + "#page=134",
    note: "2017 年 10 月 31 日签约，按结清日归档。起点创投为基金普通合伙人。" },
  { kind: "investment", title: "易点天下", dealId: "peer-eclicktech-placement", sector: "出海营销", date: "2016-12-09",
    institutionId: "北京渤海通宸", role: "认购", round: "定向发行",
    coInvestors: ["南京华文弘盛", "深圳前海博创", "杭州先锋基石", "深圳国信众创", "前海股权投资基金", "济宁先锋基石",
      "陕西文化产业投资管理有限公司", "红土创新红石51号新三板资产管理计划", "银杉科创战略新兴产业基金", "深圳协和聚翔",
      "新干县东正投资", "陕西文化产业投资基金", "武汉华工科技投资管理有限公司"].map(name => [name, ["深圳协和聚翔", "红土创新红石51号新三板资产管理计划"].includes(name) ? "认购（已退出）" : "认购"]),
    publisher: "深交所 · 易点天下招股说明书申报稿", url: eclick, confirmation: eclickIpo,
    note: "按验资截至日归档。14 名认购方合计认购 10,914,832 股，实际发行股数与拟发行上限不同。正式招股书第 106 页确认，红石 51 号与协和投资截至 2018 年 5 月均已全部退出。" },
  { kind: "investment", title: "飞书深诺", dealId: "peer-meetsocial-c", sector: "出海营销", date: "2020-07-30",
    institutionId: "达晨财智", role: "领投", round: "C 轮", coInvestors: [["洪泰基金", "跟投"]],
    publisher: "飞书深诺集团 · 白鲸出海", url: meetsocial, note: "集团披露投资方及角色，未列融资金额。老股转让对价不并入本轮。" },
  { kind: "investment", title: noumena, dealId: "peer-noumena-angel", sector: "AI 品牌营销", date: "2024-03-18",
    institutionId: "靖亚资本", role: "参投", round: "天使轮", coInvestors: [["临港科创投", "参投"], ["范式基金", "参投"]],
    publisher: "英诺嘿呀 · 物自体融资历史", url: "https://www.innohere.com/ir/140515/finance.html",
    confirmation: "https://vc.pedaily.cn/company/703386.html",
    note: "融资库记录日，按原文简称列示。高鹄资本的 Pre-A 轮披露另证靖亚系首轮投资方。" },
  { kind: "investment", title: "Triple Whale", dealId: "peer-whale-seed", sector: "广告效果测量", date: "2022-03-24",
    institutionId: "NFX", role: "领投", round: "种子轮", roundAmount: "270 万美元", defaultInvestorRegion: overseas,
    publisher: "Triple Whale · PR Newswire", url: whale, note: "种子轮首次随 A 轮一同披露。实际投资时间更早，未披露具体日期。" },
  { kind: "investment", title: "Triple Whale", dealId: "peer-whale-a", sector: "广告效果测量", date: "2022-03-24",
    institutionId: "Elephant", role: "领投", round: "A 轮", roundAmount: "2400 万美元", defaultInvestorRegion: overseas,
    publisher: "Triple Whale · PR Newswire", url: whale,
    note: "同期公告合计 2770 万美元，含种子轮 270 万和另筹 100 万。后者提及个人投资者 Shaan Puri，不推算个人出资额。" },
  { kind: "investment", title: "Triple Whale", dealId: "peer-whale-b", sector: "广告效果测量", date: "2023-02-02",
    institutionId: "NFX", role: "参投", round: "B 轮", roundAmount: "2500 万美元", defaultInvestorRegion: overseas,
    coInvestors: [["Elephant", "参投"], ["Shopify", "战略参投"]], publisher: "Triple Whale · WebWire", url: whaleB,
    note: "未列明领投。Shopify 以战略投资方身份参与。" },
  { kind: "investment", title: "Skai", dealId: "peer-kenshoo-late", sector: "广告投放优化", date: "2012-11-06",
    institutionId: "Tenaya Capital", role: "领投", round: "后期融资", roundAmount: "1200 万美元", defaultInvestorRegion: overseas,
    coInvestors: [["Sequoia Capital", "参投"], ["Sequoia Growth Fund", "参投"], ["Arts Alliance", "参投"]],
    publisher: "Kenshoo · PR Newswire", url: skaiLate, note: "Kenshoo 后更名为 Skai。按公告保留各投资实体原名。" },
  { kind: "investment", title: "Skai", dealId: "peer-kenshoo-growth", sector: "广告投放优化", date: "2014-04-09",
    institutionId: "Bain Capital Ventures", role: "领投", round: "成长融资", roundAmount: "2000 万美元", defaultInvestorRegion: overseas,
    coInvestors: [["Sequoia Capital", "参投"], ["Arts Alliance", "参投"], ["Tenaya Capital", "参投"]],
    publisher: "Kenshoo · PR Newswire", url: skai, note: "Kenshoo 历史成长融资，未据此关联其他地区的同品牌基金。" },
];

function speaker(firm: string, name: string, role: string, asOf: string, company: string, url: string, relation: string,
  evidence: "board" | "comment" = "comment"): ContactSource {
  return { firm, name, role, sectors: [], url, asOf, project: { name: company, evidence, relation, url } };
}
export const peerContacts: ContactSource[] = [
  speaker("达晨财智", "何士祥", "时任合伙人", "2020-07-30", "飞书深诺", meetsocial, "代表领投方评价出海营销布局，未确认个人主投"),
  speaker("洪泰基金", "班妮", "时任董事总经理", "2020-07-30", "飞书深诺", meetsocial, "代表跟投方评价出海服务，未确认个人经办"),
  speaker("华宝新能", "温美婵", "副董事长、副总经理", "2026-09-03", noumena,
    "https://www3.xinhuanet.com/tech/20260903/143bee77838241c79f58e024e46bab41/c.html", "从品牌合作方角度解释战略投资原因"),
  speaker("Elephant", "Andrew Hunt", "创始人、普通合伙人", "2022-03-24", "Triple Whale", whale, "A 轮公告中评价电商分析产品"),
  speaker("Shopify", "Sabrina Frias", "企业发展经理", "2023-02-02", "Triple Whale", whaleB, "就战略参投及商户价值发言"),
  speaker("Sequoia Capital", "Shmil Levy", "时任合伙人", "2014-04-09", "Skai", skai, "公告披露当时担任 Kenshoo 董事", "board"),
  speaker("Tenaya Capital", "Tom Banahan", "时任董事总经理", "2012-11-06", "Skai", skaiLate, "代表当轮领投机构评价公司发展"),
];

// A path is evidence about one entity only. Parent, manager and LP names in
// the explanation are never parsed into new investments or portfolio ties.
export type PathKind = "历史投资" | "股东快照" | "管理关联" | "待核线索" | "主体与控制" | "出资路径";
export type CapitalPath = {
  peer: string; kind: PathKind; firm?: string; asOf: string; detail: string; refs: string[];
};
export const capitalPaths: CapitalPath[] = [];
function path(peer: string, kind: PathKind, firm: string | undefined, asOf: string, detail: string, ...refs: string[]) {
  capitalPaths.push({ peer, kind, firm, asOf, detail, refs });
}
const checked = "2026-12-30";
path("LeapMind Growth", "出资路径", "CMC资本", "2026-04-29",
  "CMC资本领投天使+轮，由 CMC AI 创意基金出资。香港投资管理有限公司与 CMC 共同发起基金，未据此列作项目直投。", growth);
path("LeapMind Growth", "历史投资", "绿洲资本", "2026-05-07",
  "绿洲资本月报将 GrowthGPT 列为天使轮已投项目。此处为月报披露日，投资日和金额未披露，未并入天使+轮。",
  "https://elsewhere.news/zh/vitalbridge/vital-monthly-1786192468641");
path("LeapMind Growth", "主体与控制", undefined, checked,
  "服务条款列示 LEAPMIND GROWTH PTE. LTD.。未核实创始人及各轮投资方现持股比例。",
  "https://growthgpt.com/terms-of-service");

path("深演智能", "主体与控制", undefined, "2026-05-26",
  "配发公告列黄晓南 18.86%、谢鹏 13.29%。两位创始人一致行动，合计约 32.15%。", listing + "#page=5", prospectus);
for (const [firm, pct] of [["深创投集团", "1.01%"], ["红土成长", "1.01%"], ["北海起点壹号", "2.92%"],
  ["北京合音", "12.63%"], ["北广文歌", "3.11%"]]) {
  path("深演智能", "股东快照", firm, "2026-05-26", "全球发售配发结果列示持股 " + pct + "。此比例仅适用于当期股本。", listing + "#page=6");
}
path("深演智能", "股东快照", "中移基金", "2026-09-25",
  "截至 2026-06-30，中移创新产业基金（深圳）直接持股 9.83%。中国移动通信和国家开发持有该基金 55.42% 和 36.95% 的合伙权益，不能相加。", interim);
path("深演智能", "管理关联", "中移国投", "2026-09-25",
  "中移国投创新投资管理有限公司 → 中移基金（普通合伙人）→ 深演。招股书披露非执行董事黄海波兼任中移国投董事总经理。", interim, prospectus + "#page=220");
path("深演智能", "管理关联", "国投创新", "2026-05-18",
  "国投创新 → 中移国投（持有管理公司 46%）→ 中移基金 → 深演。未认定国投创新为直接股东。", prospectus + "#page=141");
path("深演智能", "管理关联", "九弦资本", "2026-09-25",
  "黄昊 → 九弦资本（持股 85%）→ 北京合音及北广文歌（普通合伙人）→ 深演。中报列示的 15.74% 视同权益与两家股东重叠。", interim);
path("深演智能", "出资路径", "深创投集团", "2026-05-18",
  "深创投持有红土成长三分之一股本。两者分别参与 D 轮，不将红土成长持股全部归到深创投。", prospectus + "#page=143");
path("深演智能", "管理关联", "起点创投", "2026-05-18",
  "起点创投为起点壹号的普通合伙人，亦全资持有其有限合伙人北海旭冉。", prospectus + "#page=143");

path("易点天下", "主体与控制", undefined, "2026-10-28",
  "三季报列邹小武 25.14%、一致行动人宁波众点易 4.57%。集团经西安点告全资持有 Click Tech Limited，后者运营 AdsGo.ai。",
  "https://static.cninfo.com.cn/finalpage/2026-10-28/1225629731.PDF",
  "https://static.cninfo.com.cn/finalpage/2026-09-11/1225556893.PDF", "https://www.adsgo.ai/terms");
path("易点天下", "历史投资", "基石资本", "2022-08-19",
  "基石资本官网明确列为已投项目。招股书另列杭州先锋基石和济宁先锋基石，机构口径与基金载体可能重叠，不另增一轮。",
  "https://stonevc.com/InformationCentre/info.aspx?itemid=1378", eclickIpo);
path("易点天下", "股东快照", "天津金星创投", "2022-08-12",
  "天津金星创业投资有限公司上市前占 3.8017%。后续披露显示其由小米科技全资持有。不能据此推断顺为或其他小米系基金直接投资。", eclickIpo,
  "https://static.cninfo.com.cn/finalpage/2026-02-11/1224976099.pdf#page=200");
path("易点天下", "股东快照", "上海金浦文创", "2022-08-12",
  "上市前上海金浦文创股权投资基金占 0.7568%，普通合伙人为上海金浦鲲文投资管理有限公司。", eclickIpo);
path("易点天下", "管理关联", "金浦投资", checked,
  "金浦投资 → 旗下管理人金浦鲲文 → 上海金浦文创 → 易点天下。官网履历将薛峰列为主持该私募融资项目的人士，未披露当下经办人。",
  "https://www.gpcapital.com.cn/index.php?a=lists&c=index&catid=14&m=content", eclickIpo,
  "https://kw.gpcapital.com.cn/index.php?a=lists&c=index&catid=186&m=content");

path("飞书深诺", "主体与控制", undefined, "2021-06-24",
  "证监会转股批复列出新余晨诺、重庆亚克及多家投资基金。批复仅核准股份转换，无法证明完成上市、当前持股或新增融资。", csrc);
path("飞书深诺", "出资路径", "达晨财智", "2021-06-24",
  "C 轮领投方为达晨财智。转股批复另列东莞市达晨创景与深圳市达晨创通，各核准转换 1,553,820 股。未将其当作新增轮次。", meetsocial, csrc);
path("飞书深诺", "出资路径", "洪泰基金", "2021-06-24",
  "C 轮跟投方为洪泰基金。转股批复列西藏国调洪泰核准转换 3,090,300 股，未披露各轮出资拆分。", meetsocial, csrc);
path("飞书深诺", "股东快照", "湖南天择先导基金", "2021-06-24",
  "湖南天择先导文化传媒产业投资基金企业列入历史股东，核准转换 621,540 股。", csrc);
path("飞书深诺", "股东快照", "湖南文化旅游创业投资基金", "2021-06-24",
  "湖南文化旅游创业投资基金企业列入历史股东，核准转换 2,486,100 股。", csrc);

path(noumena, "主体与控制", undefined, "2026-01-04",
  "工商变更报道列出北京百度网讯、广州华侨电声宇狮、上海靖亚明沛及北京范式人工智能股权投资基金。注册资本增量不能当作融资额。", registry);
path(noumena, "管理关联", "宇新狮城", "2026-01-04",
  "基金公告列宇新狮城（厦门）为广州华侨电声宇狮基金的普通合伙人及管理人。工商报道列基金为物自体股东，不按简称自动归并投资方。",
  registry, "https://static.cninfo.com.cn/finalpage/2022-09-26/1214683268.PDF#page=6");
path(noumena, "出资路径", "靖亚资本", "2026-01-15",
  "靖亚资本首轮投资并在 Pre-A 轮追加，狮城资本与百度战投参投。高鹄担任独家财务顾问，未归为投资方。",
  "https://www.cygnusequity.com/news/1163.html");
path(noumena, "出资路径", "华宝新能", "2026-09-03",
  "副董事长温美婵披露，华宝新能先与物自体开展业务合作，再领投战略融资。品牌 Jackery 不另计为投资方。",
  "https://www3.xinhuanet.com/tech/20260903/143bee77838241c79f58e024e46bab41/c.html");

path("Triple Whale", "出资路径", "Shopify", "2023-02-02",
  "B 轮公告明确 Shopify 战略参投。NFX 和 Elephant 也参加该轮，三方持股比例未披露。", whaleB);
path("Madgicx", "历史投资", "PeakSpan Capital", checked,
  "投资方项目页列 2021 年 B 轮 1400 万美元，项目团队包括 Phil Dur、Kyle Reitinger。未披露具体日期或个人主投，未计入按日统计。", peak);
path("Skai", "股东快照", "O.R.T. Technologies", checked,
  "O.R.T. 2025 年报第 8.2 节披露，2021 年 Signals Analytics 与 Kenshoo 合并换股。年报发布前后持股约 3.17%，完全稀释后约 2.6%。", ort);
path("Skai", "主体与控制", undefined, checked,
  "Kenshoo 更名为 Skai。公司页另列 Qumra Capital，未将其分配给历史融资轮次。Sequoia Capital 与红杉中国分别处理。",
  "https://skai.io/press-releases/skai-pr/", "https://skai.io/company/");
path("AdAmigo.ai", "主体与控制", undefined, checked,
  "服务条款列 AdAmigo.ai Inc.。创业支持计划或渠道合作均不足以认定投资，暂未确认外部出资方。", "https://www.adamigo.ai/terms-of-service");
path("Ryze AI", "待核线索", "Andreessen Horowitz", checked,
  "Ryze 招聘页自述获 a16z 投资，尚缺投资方印证、交易日期与轮次。仅提示核对，不算已投。", "https://www.get-ryze.ai/roles/analyst");
path("Ryze AI", "主体与控制", undefined, checked,
  "按产品条款识别 Autonomous Marketing SF, Inc.，不合并其他同名公司。", "https://www.get-ryze.ai/mcp-terms");
