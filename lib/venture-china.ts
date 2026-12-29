import type { VentureDisclosure } from "./venture-disclosures";

// Government releases refer to different levels of the fund structure.
// Amounts below are labels with their scope, never summable cash balances.
export type GuidanceFund = {
  name: string;
  aliases?: string[];
  region: string;
  sectors: string[];
  date: string;
  status: string;
  detail: string;
  publisher: string;
  url: string;
};

export const guidanceFunds: GuidanceFund[] = [
  {
    name: "深圳天使母基金", aliases: ["深圳市天使投资引导基金有限公司"], region: "深圳", sectors: ["种子期", "初创期", "战略性新兴产业", "未来产业"],
    date: "", status: "基金介绍", detail: "由深圳市引导基金出资设立，官网披露基金规模为 100 亿元。",
    publisher: "深圳市天使投资引导基金", url: "https://www.tsfof.com/tsfof/tsfof-about/brief/index.html",
  },
  {
    name: "上海未来产业基金", region: "上海", sectors: ["种子期", "天使投资", "硬科技", "交叉创新"],
    date: "2024-11-28", status: "科委访谈", detail: "功能性政府投资母基金，重点支持种子、天使和创投子基金，关注前沿平台技术与多学科交叉创新。",
    publisher: "上海市科委", url: "https://stcsm.sh.gov.cn/hdpt/hdzxft/20241129/5f3a51f9972f40809fac7388e1887e35.html",
  },
  {
    name: "国家创业投资引导基金", region: "全国", sectors: ["集成电路", "量子科技", "生物医药", "脑机接口", "航空航天"],
    date: "2025-12-26", status: "启动", detail: "已出资设立京津冀、长三角、粤港澳大湾区三只区域基金。",
    publisher: "国家发展改革委", url: "https://www.ndrc.gov.cn/xwdt/xwfb/202512/t20251226_1402664.html",
  },
  {
    name: "京津冀创业投资引导基金", aliases: ["国家创业投资引导基金京津冀基金"], region: "京津冀", sectors: ["硬科技", "早期"],
    date: "2026-12-27", status: "子基金落地", detail: "年内在天津落地 6 只子基金，合计规模 49 亿元，其中京津冀基金出资超过 13 亿元。",
    publisher: "天津政务网", url: "https://www.tj.gov.cn/sy/tjxw/202612/t20261227_7696300.html",
  },
  {
    name: "长三角创业投资引导基金", region: "长三角", sectors: ["新兴产业", "未来产业"],
    date: "2026-11-11", status: "子基金出资", detail: "初始规模 551 亿元，由国投创合管理。已向南京耀途四期出资，7.8 亿元是子基金首期规模。",
    publisher: "江苏省国资委", url: "https://jsgzw.jiangsu.gov.cn/art/2026/11/11/art_61976_11858595.html",
  },
  {
    name: "粤港澳大湾区创业投资引导基金", region: "粤港澳大湾区", sectors: ["种子期", "初创期", "硬科技"],
    date: "2025-12-30", status: "设立运行", detail: "总规模 504.5 亿元，由深创投管理，采用子基金与直投两种方式。",
    publisher: "江门市发展改革局", url: "https://www.jiangmen.gov.cn/jmfgj/gkmlpt/content/3/3418/post_3418928.html",
  },
  {
    name: "深圳市政府引导基金", aliases: ["深圳市引导基金投资有限公司", "深圳市引导基金"], region: "深圳", sectors: ["新兴产业", "创新创业", "基础设施"],
    date: "", status: "管理人介绍", detail: "规模 1000 亿元，2016 年 10 月委托深创投集团管理。",
    publisher: "深创投集团", url: "https://www.szvc.com.cn/fof",
  },
  {
    name: "北京经开区政府投资基金", aliases: ["亦庄产业基金体系"], region: "北京亦庄", sectors: ["集成电路", "AI", "机器人", "生物技术", "未来产业"],
    date: "2026-12-09", status: "设立计划", detail: "“十五五”期间计划新设 4 只母基金，合计目标规模 200 亿元。该数据为规划口径。",
    publisher: "北京经开区", url: "https://kfqgw.beijing.gov.cn/ywdt/tt/cxzc/202612/t20261209_4979444.html",
  },
  {
    name: "武汉市现代农业产业发展引导基金", region: "武汉", sectors: ["现代农业", "种子期"],
    date: "2026-12-16", status: "拟参股公示", detail: "拟参股湖北武汉洪山实验室科创种子投资基金，公示未披露出资金额。",
    publisher: "武汉市农业农村局", url: "https://nyncj.wuhan.gov.cn/zhlm/tzgg/202612/t20261216_2894959.html",
  },
  {
    name: "广州开发区（黄埔区）科技创新创业投资母基金", region: "广州黄埔", sectors: ["战略性新兴产业", "种子期", "初创期"],
    date: "2026-12-10", status: "管理办法修订", detail: "累计设立 40 只子基金。政策解读列出子基金累计投资 356 项，合计 94.12 亿元。",
    publisher: "广州开发区", url: "https://www.hp.gov.cn/zwgk/zcjd/yspjd/content/post_11147310.html",
  },
  {
    name: "江苏泰州大健康先进制造产业专项母基金", region: "江苏泰州", sectors: ["大健康", "先进制造"],
    date: "2026-12-07", status: "子基金注册", detail: "首只子基金泰州市鼎康战新完成注册，子基金规模 3 亿元，由国金鼎兴投资管理。",
    publisher: "江苏省国资委", url: "https://jsgzw.jiangsu.gov.cn/art/2026/12/7/art_11709_11871502.html",
  },
  {
    name: "江苏泰州新材料产业专项母基金", region: "江苏泰州", sectors: ["新材料"],
    date: "2026-12-02", status: "托管银行遴选", detail: "拟筹建泰州福化战新基金，3 亿元为拟设子基金规模。",
    publisher: "泰兴经济开发区", url: "https://www.taixing.gov.cn/zwgk/xxgk/qt/art/2026/art_50748fdcfecf46c6a7e59eeb79335e28.html",
  },
  {
    name: "无锡市新质生产力母基金", region: "江苏无锡", sectors: ["天使投资", "服务业", "并购", "S 基金"],
    date: "2026-12-16", status: "揭牌", detail: "首批布局 4 只专项母基金，总规模 130 亿元。另披露 300 亿元统筹计划。",
    publisher: "中共江苏省委新闻网", url: "https://www.zgjssw.gov.cn/shixianchuanzhen/wuxi/202612/t20261216_8601235.shtml",
  },
];

// Keep a corporate investment platform distinct from its parent, a fund from
// its manager, and a financial adviser from any deal it merely advised on.
export type ChinaInstitution = {
  name: string;
  aliases: string[];
  type: "创投机构" | "产业资本" | "地方国资平台";
  region: string;
  sectors: string[];
  stages: string;
  source: string;
  officialUrl?: string;
};

export const chinaInstitutions: ChinaInstitution[] = [
  {
    name: "赫励资本", aliases: [], type: "创投机构", region: "中国",
    sectors: ["AI", "具身智能", "脑机接口", "核聚变", "商业航天"], stages: "",
    source: "https://news.pedaily.cn/202612/573822.shtml",
  },
  {
    name: "静水湖创投", aliases: [], type: "创投机构", region: "中国",
    sectors: ["数据智能", "AI 硬件", "AI 应用", "材料与设备", "智能消费硬件"], stages: "早期",
    source: "https://news.pedaily.cn/202610/570827.shtml",
  },
  {
    name: "靖亚资本", aliases: [], type: "创投机构", region: "中国",
    sectors: ["生成式 AI", "企业软件", "企业服务"], stages: "早期",
    source: "https://www.emventures.cn/", officialUrl: "https://www.emventures.cn/",
  },
  {
    name: "朝希资本", aliases: [], type: "创投机构", region: "中国",
    sectors: ["能源", "新材料", "高端装备", "AI 基础设施", "AI 应用"], stages: "以中后期为主，兼顾早期",
    source: "https://news.pedaily.cn/202609/569243.shtml",
  },
  {
    name: "弘卓资本", aliases: [], type: "创投机构", region: "中国",
    sectors: ["人工智能", "半导体", "智能制造"], stages: "早期、成长期、成熟期",
    source: "https://news.pedaily.cn/202608/567296.shtml",
  },
  {
    name: "长石资本", aliases: [], type: "创投机构", region: "中国",
    sectors: ["可控核聚变", "量子计算", "AI 基础设施", "具身智能", "AI 硬件", "AI 智能体"], stages: "",
    source: "https://news.pedaily.cn/202607/566753.shtml",
  },
  {
    name: "元禾厚望", aliases: [], type: "创投机构", region: "中国",
    sectors: ["先进制程与封装", "新型架构芯片", "新材料", "AI 应用", "具身智能", "AI 基础设施"], stages: "高速成长期",
    source: "https://news.pedaily.cn/202607/566630.shtml",
  },
  {
    name: "上实科技", aliases: [], type: "创投机构", region: "中国",
    sectors: ["水务环保", "新型能源", "新型电力系统", "新材料", "AI 应用"], stages: "",
    source: "https://www.siic.com/news/release/656.html",
  },
  {
    name: "杭州比邻星创新投资管理合伙企业（有限合伙）", aliases: [], type: "创投机构", region: "中国",
    sectors: ["高端医疗器械", "生命科学工具", "生物制药", "生物材料"], stages: "",
    source: "https://static.cninfo.com.cn/finalpage/2026-05-13/1225300338.PDF",
  },
  {
    name: "砺思资本", aliases: ["Monolith砺思资本", "Monolith Management"], type: "创投机构", region: "中国",
    sectors: ["科技创新"], stages: "",
    source: "https://monolithmgt.com/?lan=zh",
  },
  {
    name: "博原资本", aliases: ["Boyuan Capital"], type: "产业资本", region: "中国",
    sectors: ["工业 AI", "具身智能", "先进制造"], stages: "",
    source: "https://www.prnasia.com/story/556661-1.shtml",
  },
  {
    name: "金沙江创投", aliases: ["金沙江创业投资基金", "GSR Ventures"], type: "创投机构", region: "中国",
    sectors: ["AI", "企业服务", "消费互联网", "医疗科技"], stages: "早期",
    source: "https://gsrventureschina.com/",
  },
  {
    name: "山行资本", aliases: ["HIKE Capital"], type: "创投机构", region: "中国",
    sectors: ["AI", "出海", "硬科技", "出行", "新能源"], stages: "早期、成长期",
    source: "https://www.hikecapital.com/about-us", officialUrl: "https://www.hikecapital.com/",
  },
  {
    name: "熊猫资本", aliases: [], type: "创投机构", region: "中国",
    sectors: ["AI", "新消费"], stages: "天使轮至 B 轮",
    source: "https://www.pandavcfund.com/team.html",
  },
  {
    name: "德同资本", aliases: [], type: "创投机构", region: "中国",
    sectors: ["先进制造", "医疗健康", "信息技术"], stages: "",
    source: "https://alumni.fudan.edu.cn/d8/6f/c14596a776303/page.htm",
  },
  {
    name: "鼎晖百孚", aliases: [], type: "创投机构", region: "中国",
    sectors: ["半导体", "高端装备", "生物医药", "碳中和", "科技出海"], stages: "",
    source: "https://www.cdhfund.com/business/baifu/",
  },
  {
    name: "云岫资本", aliases: [], type: "创投机构", region: "中国",
    sectors: ["硬科技"], stages: "",
    source: "https://www.yunxiucap.com/",
  },
  {
    name: "芯联资本", aliases: [], type: "产业资本", region: "中国",
    sectors: ["半导体", "AI", "机器人", "新能源"], stages: "",
    source: "https://news.pedaily.cn/202511/557175.shtml",
  },
  {
    name: "海尔资本", aliases: [], type: "产业资本", region: "中国",
    sectors: ["智慧住居", "大健康", "数字经济"], stages: "",
    source: "https://www.haiercapital.com/html/aboutus/intro.html", officialUrl: "https://www.haiercapital.com/html/index.html",
  },
  {
    name: "中兴众投", aliases: ["中兴众创（西安）投资管理有限公司"], type: "产业资本", region: "陕西西安",
    sectors: ["通信", "半导体", "信息技术"], stages: "",
    source: "https://www.amas.org.cn/show/1405.html",
  },
  {
    name: "三一创投", aliases: [], type: "产业资本", region: "中国",
    sectors: ["智能制造", "AI", "工业互联网", "新材料", "新能源"], stages: "",
    source: "https://zsy.sany.com.cn/product/",
  },
  {
    name: "哈勃投资", aliases: ["哈勃科技投资有限公司"], type: "产业资本", region: "中国",
    sectors: ["通信芯片", "半导体"], stages: "",
    source: "https://pe.pedaily.cn/202104/470057.shtml",
  },
  {
    name: "用友产业投资", aliases: ["用友产投", "上海用友产业投资管理有限公司"], type: "产业资本", region: "上海",
    sectors: ["企业服务", "数字经济"], stages: "",
    source: "https://pitchhub.36kr.com/organization/1828830917239722",
  },
  {
    name: "合肥高投", aliases: ["合肥高新创业投资管理合伙企业（有限合伙）"], type: "地方国资平台", region: "安徽合肥",
    sectors: ["科技成果转化", "高新技术"], stages: "种子、天使、VC、PE",
    source: "https://www.hfgxt.com.cn/index.php?a=list&c=content&catid=1",
  },
  {
    name: "兴泰创投", aliases: ["合肥兴泰创业投资管理有限公司"], type: "地方国资平台", region: "安徽合肥",
    sectors: ["信息技术", "高端装备", "先进制造", "生命健康", "新能源", "新材料"], stages: "",
    source: "https://www.xtkg.com/col128/index.html",
  },
  {
    name: "苏高新创投", aliases: ["苏州高新创业投资集团有限公司"], type: "地方国资平台", region: "江苏苏州",
    sectors: ["科技创新", "产业投资"], stages: "天使至并购",
    source: "https://www.sndnt.com/chanye/group2/61.html",
  },
  {
    name: "杭实集团", aliases: ["杭州市实业投资集团有限公司"], type: "地方国资平台", region: "浙江杭州",
    sectors: ["先进制造", "大宗商品", "低空经济"], stages: "",
    source: "https://www.hziam.com/",
  },
  {
    name: "光谷创投集团", aliases: [], type: "地方国资平台", region: "湖北武汉",
    sectors: ["光电子", "生物医药", "集成电路", "智能制造", "AI", "人形机器人", "量子科技"], stages: "",
    source: "https://zrzyhcxjs.wuhan.gov.cn/dhxjskfqfj/dhxjskfqfj_xwdt/dhxjskfqfj_gzdt/202602/t20260205_2724937.shtml",
  },
  {
    name: "西安财金集团", aliases: ["西安财金投资集团有限公司", "西安财金投资管理有限公司"], type: "地方国资平台", region: "陕西西安",
    sectors: ["金融股权投资", "产业投资", "政府投资基金"], stages: "",
    source: "https://jrb.xa.gov.cn/xwzx/xadt/2120326183150219266.html", officialUrl: "https://www.xfigc.com/about",
  },
];

// A selection of firms already in the VCIQ directory. Inclusion is not
// evidence of a transaction and never affects recent activity counts.
export const chinaLists = [
  {
    label: "清科 2026 · 人工智能投资 30 强", url: "https://news.pedaily.cn/202612/573732.shtml",
    names: ["红杉中国", "IDG资本", "腾讯投资", "高瓴投资", "星连资本", "浦东创投", "经纬创投",
      "五源资本", "君联资本", "深创投集团", "云启资本", "启明创投", "英诺基金", "中科创星",
      "顺为资本", "蓝驰创投", "孚腾资本", "真格基金", "东方富海", "华控基金", "联想创投", "纪源资本", "高榕创投", "美团龙珠"],
  },
  {
    label: "清科 2026 · 早期投资 30 强", url: "https://news.pedaily.cn/202612/573709.shtml",
    names: ["中科创星", "星连资本", "真格基金", "联想之星", "创新工场", "初心资本", "云启资本", "峰瑞资本",
      "蓝驰创投", "英诺基金", "耀途资本", "梅花创投", "明势创投", "力合创投", "鼎峰科创", "线性资本",
      "银杏谷资本", "险峰", "水木创投", "元航资本", "荷塘创投", "九合创投"],
  },
];

// Explicit participants only. A single source can report multiple rounds.
// One row represents one round, never a document, a whole company or an LP.
type Round = {
  dealId: string; title: string; round: string; date: string;
  publisher: string; url: string; note?: string; roundAmount?: string;
  sector: string; confirmation?: string; members: [string, string][];
};

const rounds: Round[] = [
  {
    dealId: "wuhan-superconductor-angel", title: "武汉超导", round: "天使轮", date: "2026-12-26", sector: "超导装备",
    roundAmount: "数千万元人民币", publisher: "武汉市政府", url: "https://www.wuhan.gov.cn/sy/whyw/202612/t20261226_2903602.shtml",
    members: [["中关村资本", "联合投资"], ["国核投资", "联合投资"], ["江城基金", "联合投资"], ["吉林中科创投", "联合投资"]],
  },
  {
    dealId: "siclink-202612", title: "曦涟科技（SiClink）", round: "新一轮（未注明阶段）", date: "2026-12-25", sector: "脑机接口",
    roundAmount: "超 1 亿元人民币", publisher: "投资界", url: "https://news.pedaily.cn/202612/573672.shtml",
    members: [["深创投集团", "参投"], ["元璟资本", "参投"], ["东方嘉富", "参投"], ["锡创投", "参投"],
      ["高瓴创投", "追加"], ["蓝驰创投", "追加"]],
  },
  {
    dealId: "inspire-c3", title: "因时科技", round: "C3 轮", date: "2026-12-25", sector: "灵巧手",
    roundAmount: "数亿元人民币", publisher: "证券时报", url: "https://stcn.com/article/detail/4396829.html",
    members: [["中国互联网投资基金", "联合领投"], ["深创投集团", "追加"], ["启明创投", "追加"]],
    confirmation: "https://www.qimingvc.com/cn/node/7726",
    note: "另一联合领投方为中金资本旗下基金，原文未列出具体基金名称。",
  },
  {
    dealId: "intalight-e", title: "赛炜科技", round: "E 轮", date: "2026-12-22", sector: "医疗器械",
    roundAmount: "6 亿元人民币", publisher: "投中网", url: "https://www.chinaventure.com.cn/news/111-20261222-394579.html",
    members: [["洛阳科创集团", "联合领投"], ["国新基金", "联合领投"], ["基石资本", "联合领投"],
      ["道彤投资", "跟投"], ["深创投集团", "追加"]],
  },
  {
    dealId: "runyoung-seed", title: "燃元科技（RunYoung Tech）", round: "种子轮", date: "2026-12-22", sector: "脑机接口",
    publisher: "燃元科技 · 美通社", url: "https://www.prnewswire.com/news-releases/runyoung-tech-closes-over-rmb-300-million-in-early-stage-funding-led-by-ant-group-as-chinas-bci-sector-shifts-from-decoding-signals-to-understanding-the-brain-302973500.html",
    members: [["君联资本", "领投"], ["银杏谷资本", "参投"]],
    note: "种子轮与天使轮累计超 3 亿元，单轮金额未单列。",
  },
  {
    dealId: "runyoung-angel", title: "燃元科技（RunYoung Tech）", round: "天使轮", date: "2026-12-22", sector: "脑机接口",
    publisher: "燃元科技 · 美通社", url: "https://www.prnewswire.com/news-releases/runyoung-tech-closes-over-rmb-300-million-in-early-stage-funding-led-by-ant-group-as-chinas-bci-sector-shifts-from-decoding-signals-to-understanding-the-brain-302973500.html",
    members: [["蚂蚁集团", "领投"], ["君联资本", "追加"]],
    note: "种子轮与天使轮累计超 3 亿元，单轮金额未单列。",
  },
  {
    dealId: "huayi-b", title: "华翊量子", round: "B 轮", date: "2026-12-21", sector: "量子计算",
    roundAmount: "数亿元人民币", publisher: "投中网", url: "https://www.chinaventure.com.cn/news/114-20261221-394549.html",
    members: [["深创投集团", "联合领投"], ["华控基金", "联合领投"], ["联新资本", "跟投"], ["东方嘉富", "跟投"],
      ["IDG资本", "跟投"], ["TCL创投", "跟投"], ["苏创投", "跟投"], ["广发信德", "跟投"], ["君联资本", "追加"]],
  },
  {
    dealId: "biowings-seed", title: "生鹜医药（Biowings）", round: "种子轮", date: "2026-12-18", sector: "AI 制药",
    roundAmount: "超 1 亿元人民币", publisher: "投资界", url: "https://m.pedaily.cn/news/573385",
    members: [["启明创投", "领投"], ["元禾控股", "跟投"], ["本草资本", "跟投"], ["孚腾资本", "跟投"]],
  },
  {
    dealId: "xingyao-angel", title: "星曜同谐", round: "天使轮", date: "2026-12-17", sector: "AI 大模型",
    publisher: "北京市科委", url: "https://kw.beijing.gov.cn/xwdt/kcyx/xwdtyqqy/202612/t20261217_4998079.html", note: "两轮同时披露，合计数亿元。",
    members: [["蓝驰创投", "领投"], ["顺为资本", "参投"], ["德石资本", "参投"], ["图灵基金", "参投"]],
  },
  {
    dealId: "xingyao-angel-plus", title: "星曜同谐", round: "天使+轮", date: "2026-12-17", sector: "AI 大模型",
    publisher: "北京市科委", url: "https://kw.beijing.gov.cn/xwdt/kcyx/xwdtyqqy/202612/t20261217_4998079.html", note: "两轮同时披露，合计数亿元。",
    members: [["蚂蚁集团", "领投"], ["中关村科学城基金", "参投"], ["国开金融", "参投"], ["顺为资本", "追加"]],
  },
  {
    dealId: "shize-d", title: "士泽生物", round: "D 轮", date: "2026-12-16", sector: "生物医药",
    roundAmount: "逾 3 亿元人民币", publisher: "投中网", url: "https://www.chinaventure.com.cn/news/111-20261216-394494.html",
    members: [["深创投集团", "联合领投"], ["上海国投先导", "联合领投"], ["复容投资", "跟投"],
      ["峰瑞资本", "追加"], ["启明创投", "追加"], ["礼来亚洲基金", "追加"]],
  },
  {
    dealId: "tiancheng-a", title: "天成先进", round: "A 轮", date: "2026-12-11", sector: "先进封装",
    roundAmount: "4.8 亿元人民币", publisher: "珠海市政府", url: "https://www.zhuhai.gov.cn/sjb/xw/yw/content/post_3966185.html",
    members: [["深创投集团", "跟投"], ["中信金石", "跟投"]],
    note: "本条收录两家跟投机构，领投方原文列作国家产业投资基金二期。",
  },
  {
    dealId: "hydel-a", title: "海得利兹", round: "A 轮", date: "2026-12-10", sector: "燃料电池",
    roundAmount: "近 1 亿元人民币", publisher: "北京大兴", url: "https://chanye.bjdx.gov.cn/chanye/qyfw8/cydt/2423375/index.html",
    members: [["北京市绿色能源和低碳产业基金", "领投"], ["江苏省战新基金", "联合投资"], ["江苏黄海金控集团", "联合投资"]],
  },
  {
    dealId: "kairos-pre-a", title: "开物纪（Kairos Materials）", round: "Pre-A 轮", date: "2026-12-08", sector: "AI 新材料",
    roundAmount: "近 1 亿美元", publisher: "北京国际科技创新中心", url: "https://www.ncsti.gov.cn/kjdt/xwjj/202612/t20261208_268102.html",
    members: [["北京市人工智能基金", "联合领投"], ["北京市新材料产业基金", "联合领投"], ["中关村科学城基金", "跟投"],
      ["中科创星", "跟投"], ["元禾控股", "跟投"], ["光合创投", "追加"]],
  },
  {
    dealId: "yingxun-a", title: "映讯芯光", round: "A 轮", date: "2026-12-04", sector: "硅光芯片",
    roundAmount: "超 1 亿元人民币", publisher: "投资界", url: "https://news.pedaily.cn/202612/572806.shtml",
    members: [["中芯聚源", "联合领投"], ["上海半导体基金", "联合领投"], ["深创投集团", "追加"]],
  },
  {
    dealId: "oceanbase-a1", title: "OceanBase", round: "A1 轮", date: "2026-12-01", sector: "数据库",
    publisher: "投资界", url: "https://news.pedaily.cn/202612/572663.shtml", note: "报道所述超过 40 亿元为预期规模。",
    members: [["君联资本", "联合领投"], ["鼎晖投资", "联合领投"], ["深创投集团", "联合领投"],
      ["恒生电子", "参投"], ["联想创投", "参投"], ["蚂蚁集团", "参投"]],
  },
  {
    dealId: "ank-b", title: "安领科生物", round: "B 轮", date: "2026-11-30", sector: "生物医药",
    roundAmount: "超 7000 万美元", publisher: "安领科生物 · 美通社", url: "https://www.prnewswire.com/apac/zh/news-releases/7000badc-302952076.html",
    members: [["国投创合", "领投"], ["华盖资本", "参投"], ["高榕创投", "追加"], ["美团龙珠", "追加"],
      ["蓝驰创投", "追加"], ["君联资本", "追加"]],
  },
  {
    dealId: "qisuan-202611", title: "奇算光启", round: "天使系列（本次增资）", date: "2026-11-30", sector: "光计算",
    roundAmount: "超 5 亿元人民币", publisher: "投中网", url: "https://www.chinaventure.com.cn/news/114-20261130-394250.html",
    members: [["方广资本", "参投"], ["复容投资", "参投"], ["深创投集团", "参投"], ["中科创星", "参投"],
      ["博原资本", "参投"], ["同创伟业", "追加"], ["高瓴创投", "追加"]],
    note: "原文未具名两家领投机构，天使系列累计金额未计入本轮。",
  },
  {
    dealId: "sand-a-plus", title: "Sand.ai", round: "A+ 轮", date: "2026-11-05", sector: "视频大模型",
    roundAmount: "2 亿美元", publisher: "投资界", url: "https://news.pedaily.cn/202611/571389.shtml",
    members: [["基石资本", "联合领投"], ["东证资本", "参投"], ["浦东创投", "参投"], ["经纬创投", "追加"], ["中科创星", "追加"]],
  },
];

export const chinaInvestments: VentureDisclosure[] = rounds.map(({ members, ...deal }) => ({
  ...deal, kind: "investment", institutionId: members[0][0], role: members[0][1],
  coInvestors: members.slice(1),
}));
