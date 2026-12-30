import type { ContactSource } from "./venture-contacts";

// An official deal page identifies project participants, not necessarily
// the transaction lead. Individual areas are sourced separately when known.
const kaitai = "https://www.kaitaicapital.com/team";
const gravity = "https://www.lsvp.com/companies/gravity";
const profound = "https://www.lsvp.com/companies/profound";
const creati = "https://www.aceredpoint.com/team_mock.html";
const koah = "https://www.prnewswire.com/news-releases/koah-raises-20-5m-series-a-led-by-theory-ventures-to-scale-ai-native-monetization-302695002.html";
const bluefish = "https://www.prnewswire.com/news-releases/bluefish-raises-43-million-series-b-to-power-agentic-marketing-for-the-fortune-500-302741124.html";

export const adInvestors: ContactSource[] = [
  { firm: "CMC资本", name: "王鹤宇", role: "投资董事", asOf: "2026-09-15",
    sectors: ["人工智能", "企业服务", "泛科技"], url: "https://www.cmccap.com/news/detail/456",
    focusSource: "https://www.cmccap.com/news/detail/346" },
  { firm: "凯泰资本", name: "段钧锴", role: "管理合伙人、人工智能方向投资负责人",
    sectors: ["AI 大模型及应用", "基础软件", "大数据", "产业互联网"], url: kaitai },
  { firm: "凯泰资本", name: "沈好雨", role: "投资经理", sectors: ["AI 智能体"], url: kaitai },
  { firm: "凯泰资本", name: "翁鑫", role: "投资经理", sectors: ["人工智能应用"], url: kaitai },
  { firm: "红点创投", name: "张学思", role: "合伙人", sectors: [], url: creati,
    project: { evidence: "portfolio", name: "感知阶跃（Creati.ai）", relation: "机构履历列为代表案例", url: creati } },
  { firm: "NEA", name: "Ann Bordetsky", role: "Bluefish 董事", sectors: [], url: bluefish, asOf: "2026-04-14",
    project: { evidence: "lead", name: "Bluefish", relation: "负责 NEA 对该项目的投资", url: bluefish } },
  { firm: "Theory Ventures", name: "Tomasz Tunguz", role: "创始人、普通合伙人", sectors: [], url: koah, asOf: "2026-02-24",
    project: { evidence: "board", name: "Koah", relation: "A 轮公告披露将加入董事会", url: koah } },
  { firm: "Lightspeed Venture Partners", name: "Faraz Fatemi", role: "合伙人",
    sectors: ["AI 应用", "消费平台"], url: "https://lsvp.com/team/faraz-fatemi/",
    project: { evidence: "portfolio", name: "Gravity", relation: "官网列名投资人", url: gravity } },
  { firm: "Lightspeed Venture Partners", name: "Raviraj Jain", role: "合伙人",
    sectors: ["企业 IT", "云服务与应用", "机器智能"], url: "https://www.lsvp.com/team/raviraj-jain",
    project: { evidence: "portfolio", name: "Gravity", relation: "官网列名投资人", url: gravity } },
  { firm: "Lightspeed Venture Partners", name: "Bejul Somaia", role: "合伙人",
    sectors: [], url: "https://lsvp.com/team/bejul-somaia/",
    project: { evidence: "portfolio", name: "Gravity", relation: "官网列名投资人", url: gravity } },
  { firm: "Lightspeed Venture Partners", name: "Sachin Patel", role: "项目投资人", sectors: [], url: profound,
    project: { evidence: "portfolio", name: "Profound", relation: "官网列名投资人", url: profound } },
  { firm: "Lightspeed Venture Partners", name: "Eli Conniff", role: "项目投资人", sectors: [], url: profound,
    project: { evidence: "portfolio", name: "Profound", relation: "官网列名投资人", url: profound } },
  { firm: "Sequoia Capital", name: "Anas Biad", role: "合伙人", sectors: [], url: "https://sequoiacap.com/companies/profound",
    project: { evidence: "board", name: "Profound", relation: "B 轮公告明确列为 Profound 董事",
      url: "https://www.tryprofound.com/newsroom/profound-raises-35m-series-b-as-ai-search-becomes-the-next-platform-shift" } },
];
