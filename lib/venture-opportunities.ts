import type { VentureSource } from "./venture-retention";
import { homepageMaterialUrl } from "./homepage-event-identity";

// Calls for managers are separate from completed fundraises and investment events.
// date is the linked source's publication date, including for reprints.
export type VentureOpportunity = {
  id: string;
  name: string;
  institution: string;
  region: string;
  kind: string;
  sectors: string[];
  amount: string;
  date: string;
  publisher: string;
  url: string;
  reinvestment: string;
  application: string;
  applyUrl?: string;
  discovered?: true;
} & (
  | { deadline: string; rolling: null }
  | { deadline: null; rolling: string | null }
);

export type OpportunityStatus = "upcoming" | "rolling" | "unknown" | "expired";
export type OpportunityFilter = "all" | OpportunityStatus;
export type ListedVentureOpportunity = VentureOpportunity & {
  status: OpportunityStatus;
  statusLabel: string;
  daysLeft: number | null;
};

export const ventureOpportunities: VentureOpportunity[] = [
  {
    id: "jiujiang-tech-2026", name: "九江市工业产业投资引导基金科创子基金",
    institution: "九江鼎汇泓盈基金管理有限公司", region: "江西九江", kind: "子基金管理人",
    sectors: ["新能源", "新材料", "高端精细化工"], amount: "子基金暂定 5 亿元",
    date: "2026-12-24", publisher: "新浪财经转载投资界",
    url: "https://finance.sina.com.cn/jjxw/2026-12-24/doc-inkfezqp7097909.shtml",
    deadline: "2026-12-31", rolling: null,
    reinvestment: "投向九江的金额须至少覆盖九江市各级财政出资与国有成分出资之和。",
    application: "先联系九江鼎汇泓盈，盖章扫描件发至 jjdhhy@163.com，盖章纸质材料 1 正 5 副现场提交或邮寄。",
  },
  {
    id: "jiangxi-innovation-2026", name: "江西省创智未来科技创新产业引导基金",
    institution: "江西国控私募基金管理有限公司", region: "江西", kind: "子基金管理人",
    sectors: ["早期硬科技", "新材料", "脑机接口", "具身智能", "核医疗", "固态电池", "生物制造", "氢能", "低空制造"],
    amount: "母基金注册资本 20 亿元",
    date: "2026-11-18", publisher: "投资界转载江西国控基金",
    url: "https://news.pedaily.cn/202611/572057.shtml",
    deadline: "2027-01-31", rolling: null,
    reinvestment: "省内投资额不低于省科创基金实缴额的 1 倍。符合公告条件的飞地、迁入及产业链协同项目可计入。",
    application: "先联系江西国控基金（0791-83976636，STIfund@jxgkfund.com）并按要求在线填报，初审通过后邮寄盖章正本 2 份。",
  },
  {
    id: "zhengzhou-strategic-2026", name: "郑州市战略新兴产业母基金",
    institution: "河南省国创混改基金管理有限公司", region: "河南郑州", kind: "子基金管理人",
    sectors: ["先进制造", "战略新兴产业", "未来产业", "专精特新"], amount: "母基金 50 亿元",
    date: "2026-11-24", publisher: "投资界转载国创基金",
    url: "https://news.pedaily.cn/202611/572328.shtml",
    deadline: "2027-03-31", rolling: null,
    reinvestment: "聚焦郑州市重点产业链项目落地。公告正文未列返投倍数，具体条件见附件一《申报指南》。",
    application: "邮寄纸质材料 3 份至河南省国创混改基金管理有限公司，同步将 Word 文件与盖章扫描件发至 xgj@zyfh.cn，以邮件接收时间为准。",
  },
  {
    id: "guangzhou-innovation-2026", name: "广州科技创新基金",
    institution: "广州市科学技术局、广州金控基金", region: "广东广州", kind: "参股子基金管理人",
    sectors: ["种子期", "初创期", "硬科技", "科技成果转化"], amount: "单支子基金出资比例原则上不超过 40%",
    date: "2026-10-15", publisher: "广州市科学技术局",
    url: "https://kjj.gz.gov.cn/xxgk/zwdt/tztg/wjgg/content/post_11048940.html",
    deadline: null, rolling: "指南注明常年受理，分种子类和创投类。",
    reinvestment: "指南未列固定返投倍数。种子类投资广州项目可按条件享受超额收益让利。",
    application: "通过线上入口申报，按模板准备纸质材料 1 份，加盖公章及骑缝章后寄至母基金运营部。",
    applyUrl: "https://fund.gzjrkg.com/kjcx/login",
  },
  {
    id: "shaanxi-guidance-2026", name: "陕西省政府投资引导基金",
    institution: "陕西省政府投资引导基金管理有限责任公司", region: "陕西", kind: "母基金及子基金管理人",
    sectors: ["现代能源", "先进制造", "文化旅游", "现代服务业", "硬科技", "科技成果转化"],
    amount: "子基金募集规模不低于 2 亿元",
    date: "2026-06-02", publisher: "陕西财金投资管理有限责任公司",
    url: "https://www.sxcjtz.cn/info/1011/2955.htm",
    deadline: null, rolling: "2026 年度公告注明根据设立需要长期受理。",
    reinvestment: "鼓励投资陕西省内科创项目及重点产业，按省内投资情况给予奖励和让利。公告未列固定返投倍数。",
    application: "按附件清单准备设立方案及材料，盖章装订后邮寄 3 份，同时将扫描件发至 wyj_ydjj@sxcjtz.cn。",
  },
  {
    id: "hangzhou-culture-2026", name: "杭州文化基金",
    institution: "杭州市科创集团有限公司", region: "浙江杭州", kind: "子基金管理人",
    sectors: ["网络文学", "网络影视", "网络游戏", "文化科技", "文化出海"], amount: "行业母基金 10 亿元",
    date: "2026-06-02", publisher: "投资界转载杭州科创集团",
    url: "https://news.pedaily.cn/202606/564747.shtml",
    deadline: null, rolling: "2026 年度公告注明常年受理、滚动决策，以寄出时间为准。",
    reinvestment: "子基金须注册在杭州。公告未列固定返投倍数。",
    application: "将盖章的公司介绍和营业执照副本发至 huazhangvc@126.com，主题为“杭州文化基金申请”。按回复清单提交电子版并寄送盖章原件 3 份。",
  },
  {
    id: "rongchang-industry-2026", name: "重庆荣昌母基金",
    institution: "重庆产业引导股权投资基金有限责任公司", region: "重庆荣昌", kind: "子基金管理人",
    sectors: ["电子信息", "智能网联汽车", "智能制造", "生物医药", "人工智能", "机器人", "低空经济", "食品加工"],
    amount: "母基金 20 亿元",
    date: "2026-02-12", publisher: "投资界转载重庆产业引导股权投资基金",
    url: "https://news.pedaily.cn/202602/560993.shtml",
    deadline: null, rolling: "公告注明常年滚动申报。",
    reinvestment: "认定主体累计返投荣昌区不低于荣昌母基金在该子基金实缴额的 1.5 倍。符合条件的迁入、生产或研发基地落地可计入。",
    application: "纸质材料 3 份加盖首页公章和骑缝章，邮寄至重庆产业引导基金公司，电子版同步发至 s.xu@ciif.com.cn。",
  },
  {
    id: "huaian-industry-2026", name: "淮安市产业投资基金",
    institution: "江苏淮金创业投资有限公司", region: "江苏淮安", kind: "子基金管理人",
    sectors: ["先进制造", "新能源装备", "新能源汽车", "新材料", "生物技术", "集成电路", "人工智能"],
    amount: "母基金 80 亿元，子基金原则上不低于 1 亿元",
    date: "2026-02-05", publisher: "淮安市财政局",
    url: "https://czj.huaian.gov.cn/xwdt/tzgg/content/17698752/1770277201087CtC3u7Sj.html",
    deadline: null, rolling: "公告注明自发布之日起长期有效。",
    reinvestment: "返投金额不低于淮安市国有资本实缴出资额的 1 倍。子基金原则上在淮安注册。",
    application: "纸质材料 1 正 3 副邮寄至江苏淮金创业投资有限公司，内容一致的电子材料发至 hazdcyjj@163.com。",
  },
  {
    id: "xinjiang-tianshan-2026", name: "新疆“天山”基金（一期）",
    institution: "新疆维吾尔自治区财政厅", region: "新疆乌鲁木齐", kind: "直投基金管理人",
    sectors: ["人工智能", "生物制造", "氢基能源", "新材料", "低空经济", "先进装备"],
    amount: "认缴不低于 20 亿元，自治区财政出资 10 亿元",
    date: "2026-11-17", publisher: "新疆维吾尔自治区财政厅",
    url: "https://czt.xinjiang.gov.cn/xjczt/c114971/202611/b561bdbe942c44bb8da2f951cc7b01db.shtml",
    deadline: "2026-12-15 18:00", rolling: null,
    reinvestment: "投向新疆自治区内注册项目实体的金额不低于自治区级财政出资额。",
    application: "先按公告联系邮箱提交盖章扫描件及可编辑 Word、Excel 文件，确认齐备后报送盖章纸质材料 1 正 6 副。",
  },
  {
    id: "liaoning-materials-2026", name: "辽宁新质新材基金",
    institution: "盘锦市国投集团", region: "辽宁盘锦", kind: "子基金管理人",
    sectors: ["先进制造", "新能源", "新材料", "生物医药", "数字经济"], amount: "子基金认缴 2 亿元",
    date: "2026-10-16", publisher: "盘锦市国资委",
    url: "https://gzw.panjin.gov.cn/2026_10/16_16/content-579226.html",
    deadline: "2026-10-21 17:00", rolling: null,
    reinvestment: "辽宁省内实投额须达到各级政府实缴总额与省母基金实缴额 1.5 倍中的较高值。",
    application: "备齐加盖公章及骑缝章的纸质材料和电子材料，报送至盘锦市兴隆台区松林路 43 号。",
  },
];

const statusRank = { upcoming: 0, rolling: 1, unknown: 2, expired: 3 };

// Reviewed records take precedence over syndication, including equivalent
// notices whose original landing pages differ from the press release.
export function discoveredCalls(items: VentureSource[]): VentureOpportunity[] {
  const seen = new Set(ventureOpportunities.map(row => homepageMaterialUrl(row.url)));
  seen.add("https://news.pedaily.cn/202612/573620.shtml"); // 九江科创
  seen.add("https://news.pedaily.cn/202611/572278.shtml"); // 新疆天山
  const titles = new Set<string>();
  const calls: VentureOpportunity[] = [];
  for (const item of items) {
    if (item.kind !== "call") continue;
    const url = homepageMaterialUrl(item.url);
    const title = item.title.normalize("NFKC").replace(/\s+/gu, "");
    const signature = item.date + title;
    if (!url || seen.has(url) || titles.has(signature)) continue;
    seen.add(url);
    titles.add(signature);
    calls.push({
      id: url, url: item.url, date: item.date, name: item.title, publisher: item.publisher,
      discovered: true, institution: "", kind: "征集线索", region: "", sectors: [], amount: "",
      reinvestment: "", application: "", deadline: item.deadline ?? null, rolling: null,
    });
  }
  return calls;
}
const dayMs = 86_400_000;

function classify(row: VentureOpportunity, beijing: string): ListedVentureOpportunity {
  if (row.deadline === null && !row.rolling) {
    return { ...row, status: "unknown", statusLabel: "期限待核", daysLeft: null };
  }
  if (row.deadline === null) {
    return { ...row, status: "rolling", statusLabel: "公告常年受理", daysLeft: null };
  }
  // Compare civil dates, not elapsed hours. A date-only notice states no cut-off
  // time, so keep it under "今日截止" for that whole day without adding a time.
  const today = beijing.slice(0, 10);
  const lastDay = row.deadline.slice(0, 10);
  const expired = row.deadline.length === 10 ? today > lastDay : beijing >= row.deadline;
  const daysLeft = Math.max(0, (Date.parse(lastDay) - Date.parse(today)) / dayMs);
  return {
    ...row, status: expired ? "expired" : "upcoming", daysLeft,
    statusLabel: expired ? "已截止" : daysLeft === 0 ? "今日截止" : `距截止 ${daysLeft} 天`,
  };
}

function compareOpportunities(a: ListedVentureOpportunity, b: ListedVentureOpportunity) {
  if (a.status !== b.status) return statusRank[a.status] - statusRank[b.status];
  if (a.deadline && b.deadline && a.deadline !== b.deadline) {
    return a.status === "expired" ? b.deadline.localeCompare(a.deadline) : a.deadline.localeCompare(b.deadline);
  }
  return b.date.localeCompare(a.date);
}

export function listVentureOpportunities(now: Date, query = "", filter: OpportunityFilter = "all", items: VentureSource[] = []) {
  // All notices use Beijing civil time (UTC+8), regardless of the browser zone.
  const beijing = new Date(now.getTime() + 8 * 3_600_000).toISOString().slice(0, 16).replace("T", " ");
  const terms = query.toLowerCase().split(/\s+/u).filter(Boolean);
  return [...ventureOpportunities, ...discoveredCalls(items)]
    .filter(row => row.date <= beijing.slice(0, 10))
    .map(row => classify(row, beijing))
    .filter(row => {
      if (filter !== "all" && row.status !== filter) return false;
      if (!terms.length) return true;
      const text = [
        row.name, row.institution, row.region, row.kind, ...row.sectors, row.amount, row.date,
        row.publisher, row.deadline, row.rolling, row.reinvestment, row.application, row.statusLabel,
      ].join(" ").toLowerCase().replaceAll("人工智能", "人工智能 ai");
      return terms.every(term => text.includes(term));
    })
    .sort(compareOpportunities);
}
