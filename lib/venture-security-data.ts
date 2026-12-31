// Public disclosures only. One row per announcement, not per underlying round.
// Keep procurement, equity transfer, M&A and subscriptions distinct.
export const securitySources = {
  "bz": "https://api3.cls.cn/share/article/2570762?app=stib&os=ios&sv=221",
  "eg2": "https://www.eaglecloud.com/newsroom/mlpz4f/fugia97qsqncpmox",
  "mna": "https://www.munichre.com/en/company/media-relations/media-information-and-corporate-news/media-information/2026/media-release-2026-08-19.item-8144b4b38fd08c565b9ffceb9f92054e.html",
  "re2": "https://www.chinaventure.com.cn/news/113-20260721-392393.html",
  "eg": "https://www.eaglecloud.com/en/newsroom/mlpz4f/xwfe7zptpv4gvzym",
  "mx": "https://www1.hkexnews.hk/listedco/listconews/sehk/2026/0326/2026032601756.pdf#page=17",
  "safe": "https://safe.security/resources/press-release/safe-series-c-ctem-launch/",
  "pro": "https://investors.paloaltonetworks.com/news-releases/news-release-details/palo-alto-networks-completes-acquisition-protect-ai",
  "jt": "https://www.cyzone.cn/article/778424.html",
  "re": "https://www.nbd.com.cn/articles/2024-04-12/3324227.html",
  "yq": "https://www.36kr.com/p/2683869499145216",
  "zz": "https://www.36kr.com/p/2486879458940804",
  "coal": "https://www.coalitioninc.com/announcements/coalition-closes-250-million-in-series-f-funding",
  "b": "https://finance.cnr.cn/2014jingji/cszg/20211009/t20211009_525627832.shtml",
  "at": "https://www.at-bay.com/press_releases/series-d/",
  "a": "https://www.36kr.com/p/854670357240201",
  "bank": "https://www.hunan.gov.cn/zqt/zcsd/202604/33964772/files/4bb0075cab1a43e0b0967d5818c15672.pdf#page=3",
  "ins": "https://www.cpcr.com.cn/zhzcx/articleFileDir/2025-11/17/0e65d9628223409daf08b654d90e23c3.pdf#page=1",
  "uni": "https://www.cauc.edu.cn/zbcgzx/info/1162/6102.htm",
  "std": "https://std.samr.gov.cn/gb/search/gbDetailed?id=33D40F1161175D92E06397BE0A0A5B93",
  "fund": "https://www.minxin.com.hk/fund_business.php",
  "gk": "https://wxapp.cashcapital.cn/team.html",
  "citic": "https://www.iig.citic.com/index.php?a=show&c=index&catid=17&id=3&m=content",
  "ts": "https://www.tusstar.com/about",
  "nl": "https://www3.nlvc.com/zh/team/dengfeng",
  "mtr": "https://www.mtrlab.com.hk/en/news/eagle-cloud-raises-series-b-plus-backed-by-mtr-lab/",
  "lx": "https://www.linkxcap.com/",
  "ry2": "https://www.winreal.vc/nd.jsp?fromMid=3&groupId=-1&id=258",
  "ry": "https://www.winreal.vc/col.jsp?id=105"
} as const;

export const securityDeals = [
  ["bz", "2026-12-23", "融资", "模型与智能体", "白泽驭智", "天使轮", "金额未披露", "复旦科创领投，德同资本跟投", "科创板日报", "智能体运行时治理。比较真实业务的误拦、延迟和部署覆盖。"],
  ["eg2", "2026-09-14", "融资", "模型与智能体", "亿格云", "B+ 轮", "近亿元人民币", "MTR Lab、北极光创投联合投资", "亿格云", "企业 AI 治理。与同年 B 轮分开，核查扩展至智能体后的独立付费。"],
  ["mna", "2026-08-19", "并购", "风险量化与保险", "At-Bay", "收购协议公告", "企业价值 5.75 亿美元", "慕尼黑再保险集团", "慕尼黑再保险", "公告列有交割条件。与 D 轮融资分列，不推定已完成交割。"],
  ["re2", "2026-07-21", "融资", "模型与智能体", "瑞莱智慧", "B1、B2 合并披露", "合计数亿元人民币", "星连资本、招商局集团旗下数字贸易基金、卓源亚洲、卓源资本、福迪创投、水木清华校友种子基金等", "投中网", "模型安全基础设施。合并披露计一条，未分摊到各轮或各机构。"],
  ["eg", "2026-05-11", "融资", "模型与智能体", "亿格云", "B 轮", "数亿元人民币", "砺思资本领投，未来启创基金跟投", "亿格云", "从办公安全延伸到人和智能体统一治理。关注既有客户加购。"],
  ["mx", "2026-03-26", "融资", "风险量化与保险", "源堡科技", "2 月签约，增资与股权受让", "增资协议 2,987 万元", "闽信系合伙企业", "港交所披露第 17 页", "另有 2,843 万元向第三方购股，不计入公司新增资金。交割后合计约 28.61%，未据此推算估值。"],
  ["safe", "2025-07-31", "融资", "风险量化与保险", "SAFE", "C 轮", "7,000 万美元", "Avataar Ventures 领投，Susquehanna Asia Venture Capital 等参与", "SAFE", "量化第三方风险。重点看供应商评级能否转成复核过的整改。"],
  ["pro", "2025-07-22", "并购", "模型与智能体", "Protect AI", "收购完成公告", "此处不计金额", "Palo Alto Networks", "Palo Alto Networks", "平台吸收 AI 安全能力。检验独立模块相对内置功能的付费理由。"],
  ["jt", "2024-10-16", "融资", "模型与智能体", "君同未来", "天使轮", "数千万元人民币", "德联资本、领汇创投联合领投", "创业邦", "AI 风险治理。比较评测结论与持续治理证据的差异。"],
  ["re", "2024-04-12", "融资", "模型与智能体", "瑞莱智慧", "战略融资", "金额未披露", "北京市人工智能产业投资基金等", "每日经济新闻", "跟踪大模型安全基础设施和行业部署，独立于后续 B 轮披露。"],
  ["yq", "2024-03-11", "融资", "安全运营", "云起无垠", "天使+ 轮", "数千万元人民币", "绿洲资本独家投资", "36氪", "网络安全 AI 智能体。比较节省的复核工时与漏报代价。"],
  ["zz", "2023-10-24", "融资", "安全运营", "众智维科技", "A2 轮", "本条不计金额", "华山资本领投，南京市创新投资集团跟投", "36氪", "安全运营自动化。关注按事件计费和持续交付成本。"],
  ["coal", "2022-07-08", "融资", "风险量化与保险", "Coalition", "F 轮", "2.5 亿美元", "Allianz X、Valor Equity Partners、Kinetic Partners 等", "Coalition", "主动保险模式。需分清风险承担方和技术服务方的资本需求。"],
  ["b", "2021-10-09", "融资", "风险量化与保险", "源堡科技", "B 轮", "过亿元人民币", "中信创投领投，中交鼎信、复奇资本、图灵创投跟投，启迪之星、陆石投资继续跟投", "央广网", "历史投资关系须结合后续转让复核，不等于当前持股名单。"],
  ["at", "2021-07-27", "融资", "风险量化与保险", "At-Bay", "D 轮", "1.85 亿美元", "Icon Ventures、Lightspeed Venture Partners 联合领投", "At-Bay", "比较主动防护与保险分销，注意承保资质和风险资本差异。"],
  ["a", "2020-08-28", "融资", "风险量化与保险", "源堡科技", "A 轮", "数千万元人民币", "高瓴创投领投，睿嘉资产、启迪之星跟投", "36氪", "关注量化评估平台如何进入核保流程。历史投资不推断后续意愿。"]
].map(([id, date, kind, sector, company, round, amount, investors, publisher, note]) =>
  ({ id, date, kind, sector, company, round, amount, investors, publisher, note, url: source(id) }));

export const securityProof = [
  ["bank", "大型银行网络安全保险", "2026 年第二批试点公示第 38 项", "公示方案可验证，须另核银行合同、覆盖范围及验收。"],
  ["ins", "中再产险「再·安」平台二期", "合同采购金额 96.8 万元", "服务期为 2025-11-05 至 2026-12-31。涉及评级、问卷、数据及维护，收入确认、回款和续约待核。"],
  ["uni", "中国民航大学资产管理系统", "中标 68.6 万元", "2025-10-09 校方公告，一套信息化资产全生命周期管理系统。不能计作 AI 订阅收入。"],
  ["std", "网络安全保险应用指南", "GB/T 45576-2025", "源堡列于主要起草单位。标准参与不能证明商业独占或客户采用。"],
  ["fund", "闽信集团基金投资披露", "累计投资 8,170 万元，约占 28.61%", "基金投资成本含多笔交易。与增资、股权转让分开核对，不相加。"]
].map(([id, title, value, note]) => ({ id, title, value, note, url: source(id) }));

export const securityFirms = [
  ["闽信系基金", "股权核对", "fund", "fund", "闽信集团基金投资页", "核对持股主体、董事席位和增资到账。保险协同有无独立采购？", "交割登记及关联方收入拆分"],
  ["国科嘉和", "股权核对", "fund", "gk", "王戈，董事长、管理合伙人。官网 BP 邮箱 bp@cashcapital.cn", "核对基金管理人与直接持股主体。第二家保司的交付代价是否下降？", "两家同口径交付工时及合作权限"],
  ["中信创投", "历史投资", "b", "citic", "中信兴业成员企业页，先核对法律主体", "早期平台项目有多少转为持续的服务采购？", "按签约年份列验收、回款、续购"],
  ["启迪之星", "历史投资", "a", "ts", "启迪之星官网，核对原投资主体", "能否通过园区一次接入多家企业且各自授权？", "分户授权、激活率和边际成本"],
  ["高瓴创投", "历史投资", "a", "", "优先查原股东文件中的投后联系人", "剔除一次性定制，订阅续费后的毛利还有多少？", "续费队列、成本归集和现金周期"],
  ["北极光创投", "同业投资", "eg2", "nl", "邓锋，创始管理合伙人。官网团队页", "与办公安全平台竞争时，保险端为什么另外付费？", "差异化对照与采购科目，先核竞合"],
  ["MTR Lab", "同业投资", "eg2", "mtr", "企业投资公告，城市与交通应用", "如何让交通场景在数据隔离下复用同一风险标准？", "脱敏行业验证，核查地域和业务重合"],
  ["星连资本", "同业投资", "re2", "lx", "官网列明偏早期，先核本轮阶段", "模型安全功能被打包后，风险证据能否被保司采用？", "独立付费合同和模型对照，不发样本"],
  ["容亿投资", "同业投资", "ry2", "ry", "黄金平，创始合伙人、董事长。官网 BP 邮箱 BP@winreal.vc", "现有安全运营工具能否低成本替代整改复核？", "原工具对照、复核时长和误报负担"],
  ["德同资本", "同业投资", "bz", "", "核对智能体安全项目的业务重合", "智能体运行时控制会不会牺牲正常任务完成率？", "独立盲测和误拦复核，只交流公开信息"],
  ["德联资本", "同业投资", "jt", "", "核对风险治理项目边界及当前阶段", "评测报告如何进入持续采购？", "续约条款与持续监测记录"],
  ["绿洲资本", "同业投资", "yq", "", "核对安全智能体方向和投资阶段", "与人工操作相比，每笔有效整改总成本有何变化？", "工时抽样和人工复核成本"]
].map(([name, group, id, official, route, prompt, evidence]) => ({
  name, group, route, prompt, evidence, url: source(id), official: official ? source(official) : "",
  project: securityDeals.find(row => row.id === id)?.company ?? (id === "fund" ? "源堡科技" : "众智维科技"),
}));

function source(id: string) {
  return securitySources[id as keyof typeof securitySources];
}
