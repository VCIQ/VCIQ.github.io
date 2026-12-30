import type { ContactSource } from "./venture-contacts";

// The person, firm and project all have to be linked by the cited source.
// A quote alone does not establish either a personal mandate or deal ownership.
const lisa = "https://threshold.vc/team/lisa-xu/";
const dominic = "https://headline.com/team/dominic-wilhelm/";
const signalFire = "https://www.signalfire.com/blog/vector-investor";
const vector = "https://www.prnewswire.com/news-releases/vector-raises-10m-series-a-to-build-the-ai-ad-platform-that-makes-marketers-better-not-obsolete-302770353.html";
const geoSurge = "https://albion.vc/spotlight/news/geosurge-raises-12m-behind-a-new-thesis-for-ai-visibility/";
const justAI = "https://www.prnewswire.com/news-releases/justai-raises-17m-series-a-to-build-an-agentic-marketing-platform-302807090.html";
const pubX = "https://www.prnewswire.com/news-releases/pubx-raises-5m-series-a-led-by-chicago-ventures-and-acquires-compliant-to-build-agent-to-agent-advertising-infrastructure-from-the-ground-up-302899056.html";
const olyzon = "https://www.prnewswire.com/news-releases/sir-martin-sorrells-s4s-ventures-leads-olyzons-10m-series-a-to-build-the-agentic-platform-for-ctv-302782399.html";
const bluefish = "https://www.prnewswire.com/news-releases/bluefish-raises-43-million-series-b-to-power-agentic-marketing-for-the-fortune-500-302741124.html";
const uncover = "https://www.globenewswire.com/news-release/2026/06/03/3306227/0/en/uncover-raises-16-million-to-expand-latin-america-s-leading-media-measurement-platform-to-the-u-s.html";
const concord = "https://www.prnewswire.com/news-releases/concord-raises-3m-to-build-agentic-execution-for-media-buying-302805900.html";

export const dealPeople: ContactSource[] = [
  // Kay Feng described the return from Head to Aha at https://www.linkedin.com/in/kayfengahacreator
  // https://cj.sina.com.cn/articles/view/5229323498/137b124ea0190170m0 confirms Jinqiu's participation from seed.
  { firm: "锦秋基金", name: "杨洁", role: "创始合伙人", sectors: [], url: "https://jinqiucapital.com/",
    project: { name: "AhaCreator", evidence: "lead", relation: "创始人 Kay 回忆，项目早期以 Head AI 名义融资时，杨洁拍板给出投资意向书",
      url: "https://www.aitntnews.com/newDetail.html?newId=15329" } },
  { firm: "蓝色光标", name: "潘飞", role: "副董事长、总经理、首席执行官", sectors: [], url: "https://www.bluefocus.com/about/",
    project: { name: "AhaCreator", evidence: "lead", relation: "创始人列为项目投资人，潘飞在联合访谈中介绍蓝色光标的投资决定",
      url: "https://www.bidclub.ai/e/weishijie-2026-09-12-87-x/transcript?lang=ZH" } },
  { firm: "Threshold Ventures", name: "Lisa Xu", role: "合伙人", sectors: [], url: lisa,
    project: { name: "Bluefish", evidence: "board", relation: "机构履历列为 Bluefish 董事", url: lisa } },
  { firm: "Kleiner Perkins", name: "Ilya Fushman", role: "合伙人", sectors: [], url: "https://www.kleinerperkins.com/people/ilya-fushman/",
    project: { name: "Profound", evidence: "board", relation: "公司 A 轮公告披露其加入董事会", url: "https://www.tryprofound.com/blog/series-a" } },
  { firm: "Headline", name: "Dominic Wilhelm", role: "早期投资人", sectors: ["欧洲 B2B", "基础设施", "应用软件"], url: dominic,
    project: { name: "Searchable", evidence: "portfolio", relation: "机构个人履历列为投资案例", url: dominic } },
  { firm: "SignalFire", name: "Varun Ramakrishnan", role: "Principal", sectors: ["成长阶段软件"], url: signalFire,
    project: { name: "Vector", evidence: "comment", relation: "署名撰写 A 轮投资说明，未披露个人领投", url: signalFire } },
  { firm: "HubSpot Ventures", name: "Adam Coccari", role: "董事总经理", sectors: [], url: vector, asOf: "2026-05-13",
    project: { name: "Vector", evidence: "comment", relation: "在 A 轮公告中评价基于买方意向的广告投放", url: vector } },
  { firm: "Airtree Ventures", name: "James Cameron", role: "合伙人", sectors: ["企业软件", "开发者工具", "人工智能"],
    url: "https://www.airtree.vc/team/james-cameron",
    project: { name: "Cuttable", evidence: "comment", relation: "在 A 轮公告中谈及种子轮以来的增长和广告创意自动化",
      url: "https://www.prnewswire.com/apac/news-releases/cuttable-relaunches-as-the-ai-ad-platform-that-learns-backed-by-a-20-million-series-a-302916406.html" } },
  { firm: "AlbionVC", name: "Valérie Aelbrecht", role: "投资经理", sectors: [], url: geoSurge, asOf: "2026-07-03",
    project: { name: "geoSurge", evidence: "comment", relation: "在种子轮公告中评价技术深度和长期定位", url: geoSurge } },
  { firm: "Base10 Partners", name: "Rexhi Dollaku", role: "普通合伙人", sectors: [], url: justAI, asOf: "2026-06-23",
    project: { name: "JustAI", evidence: "comment", relation: "在 A 轮公告中评价营销决策与效果测量产品", url: justAI } },
  { firm: "Chicago Ventures", name: "Stuart Larkins", role: "联合创始人、普通合伙人", sectors: [], url: pubX, asOf: "2026-10-06",
    project: { name: "pubX", evidence: "comment", relation: "在 A 轮公告中说明收购 Compliant 的业务价值", url: pubX } },
  { firm: "S4S Ventures", name: "Sanja Partalo", role: "联合创始人、管理合伙人", sectors: [], url: olyzon, asOf: "2026-05-27",
    project: { name: "Olyzon", evidence: "comment", relation: "在 A 轮公告中评价联网电视广告规划、投放与测量能力", url: olyzon } },
  { firm: "S4S Ventures", name: "Martin Sorrell", role: "联合创始人", sectors: [], url: olyzon, asOf: "2026-05-27",
    project: { name: "Olyzon", evidence: "comment", relation: "在 A 轮公告中评价智能体与程序化电视广告的融合", url: olyzon } },
  { firm: "Amex Ventures", name: "Kevin Tsang", role: "董事总经理", sectors: [], url: bluefish, asOf: "2026-04-14",
    project: { name: "Bluefish", evidence: "comment", relation: "在 B 轮公告中说明品牌在 AI 渠道提升可见度的价值", url: bluefish } },
  { firm: "Cloud9 Capital", name: "Rafael Serson", role: "合伙人", sectors: [], url: uncover, asOf: "2026-06-03",
    project: { name: "Uncover", evidence: "comment", relation: "在 A 轮公告中评价媒体测量产品与市场需求的契合度", url: uncover } },
  { firm: "A16Z Scout", name: "Mathias Adam", role: "公告列名的 A16Z Scout 代表", sectors: [], url: concord, asOf: "2026-06-23",
    project: { name: "Concord", evidence: "comment", relation: "在种子轮公告中评价程序化媒体购买智能体，仅按 Scout 身份列名", url: concord } },
];
