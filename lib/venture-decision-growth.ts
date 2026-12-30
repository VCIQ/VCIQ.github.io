import type { ContactSource } from "./venture-contacts";
import type { OutreachRoute } from "./venture-outreach";

// Dates on undated team pages indicate review dates. A deal from a biography
// neither dates a financing nor attributes other deals by the same fund.
const checked = "2026-12-30";
const yunqi = "https://yunqi.vc/%E5%9B%A2%E9%98%9F/";
const chen = yunqi + "%E9%99%88%E6%98%B1";
const han = yunqi + "%E9%9F%A9%E4%B9%89";
const mao = yunqi + "%E6%AF%9B%E4%B8%9E%E5%AE%87";
const liang = yunqi + "%E6%A2%81%E6%98%8A";
const cmc = "https://www.cmccap.com/team";
const shen = "https://www.chuangxin.com/portfolio/items/shen-wenchao";
const emventures = "https://www.emventures.cn/";
const zhang = "https://www.yicai.com/video/101875596.html";
const lenovo = "https://capital.lenovo.com/news/detail/id/810/s/1.html";
const madgicx = "https://www.peakspancapital.com/partnership/madgicx";

export const decisionGrowth: ContactSource[] = [
  {
    firm: "CMC资本", name: "李伟才", role: "管理合伙人、管理委员会成员", asOf: checked,
    sectors: [], url: cmc,
    project: { name: "新榜", evidence: "lead", url: cmc,
      relation: "官网列新榜为其在 CMC 主要负责的项目。未确认其经办 LeapMind Growth 投资。" },
  },
  {
    firm: "云启资本", name: "陈昱", role: "管理合伙人", asOf: checked,
    sectors: ["基础软件", "人工智能", "开源软件", "智能驾驶", "机器人"], url: chen,
    focusSource: "https://elsewhere.news/zh/yunqipartners/moving-forward-together-chen-yu-promoted-to-managing-partner",
    project: { name: "PingCAP", evidence: "lead", url: "https://www.ccf.org.cn/Media_list/cncc/2021-10-06/745012.shtml",
      relation: "中国计算机学会 2021 年嘉宾履历明确其主导 PingCAP 投资。云启官网还记录了他在力美科技负责移动 DSP 的产品经历。" },
  },
  {
    firm: "云启资本", name: "韩义", role: "执行董事", asOf: checked, url: han,
    sectors: ["企业科技", "企业级 AI 应用", "先进制造"],
    project: { name: "智齿科技", evidence: "portfolio", url: han,
      relation: "官网确认其领导或参与智齿科技等项目的投资，未区分该笔交易的主投与协作分工。" },
  },
  {
    firm: "云启资本", name: "毛丞宇", role: "创始管理合伙人", asOf: checked, url: mao,
    sectors: ["前沿技术", "产业互联网", "金融科技", "企业服务"],
    project: { name: "群核科技", evidence: "portfolio", url: mao,
      relation: "个人履历列举群核科技和 MiniMax，未列明轮次或个人主投职责。" },
  },
  {
    firm: "云启资本", name: "梁昊", role: "执行董事", asOf: checked, url: liang,
    sectors: ["AI 前沿科技", "跨境出口基础设施"],
    project: { name: "Creao AI", evidence: "portfolio", url: liang,
      relation: "个人履历列举 Creao AI 和 XTransfer，未区分投资分工。" },
  },
  {
    firm: "创新工场", name: "申文超", role: "合伙人", asOf: checked, url: shen,
    sectors: ["人工智能", "硬科技"],
    project: { name: "第四范式", evidence: "lead", url: shen,
      relation: "创新工场列明其负责人工智能和硬科技投资，并主导第四范式、迅策科技等项目。" },
  },
  {
    firm: "靖亚资本", name: "骆银银", role: "合伙人", asOf: checked, url: emventures,
    sectors: ["软件出海", "跨境电商", "产业数字化", "企业金融科技"],
    project: { name: "Liga.AI", evidence: "lead", url: emventures,
      relation: "官网列明其参与并主导 Liga.AI 等项目。物自体科技的个人经办关系需另行核实。" },
  },
  {
    firm: "联想创投", name: "王光熙", role: "管理合伙人", asOf: checked,
    sectors: ["企业服务", "云计算", "AR/VR", "机器人"],
    url: "https://capital.lenovo.com/team/coreteam.html", focusSource: lenovo,
    project: { name: "当红齐天", evidence: "lead", url: lenovo,
      relation: "联想创投 2023 年履历列明其主导投资当红齐天等项目。企业服务为当时披露的负责方向。" },
  },
  {
    firm: "北极光创投", name: "张朋", role: "合伙人", asOf: "2023-10-14", url: zhang,
    sectors: ["企业服务", "产业互联网"],
    project: { name: "纷享销客", evidence: "lead", url: zhang,
      relation: "第一财经专访列明其主导纷享销客和 Teambition 投资，接洽前需复核当前分工。" },
  },
  {
    firm: "元璟资本", name: "刘毅然", role: "管理合伙人", asOf: checked,
    url: "https://www.visionpluscapital.com/team.html", sectors: ["人工智能", "智能科技", "跨境出海"],
    project: { name: "新潮传媒", evidence: "lead", url: "https://www.hzctxh.com/article/388",
      relation: "2020 年披露其在元璟主导新潮传媒、直客通等投资。当前是否接收营销项目需再核对。" },
  },
  {
    firm: "Square Peg", name: "Paul Bassat", role: "联合创始人、合伙人", asOf: checked,
    sectors: [], url: "https://www.squarepeg.vc/people/paul-bassat",
    project: { name: "Cuttable", evidence: "portfolio", url: "https://www.squarepeg.vc/portfolio/cuttable",
      relation: "机构项目页列其为 Cuttable 投资团队成员，首次合作为 2024 年种子轮，未注明个人领投。" },
  },
  {
    firm: "NFX", name: "Gigi Levy-Weiss", role: "创始合伙人、以色列业务负责人", asOf: checked,
    url: "https://www.nfx.com/team/gigi-levy-weiss", workEmail: "gigi@nfx.com",
    sectors: ["生成式 AI", "游戏", "生物科技", "航天"],
    project: { name: "Triple Whale", evidence: "portfolio",
      url: "https://www.prnewswire.com/news-releases/triple-whale-raises-27-7m-to-develop-default-ecommerce-operating-system-for-shopify-brands-301510122.html",
      relation: "公司 2022 年公告引述其将 Triple Whale 列入个人早期投资经历，未说明其在各轮的决策权限。" },
  },
  {
    firm: "PeakSpan Capital", name: "Phil Dur", role: "联合创始人、管理合伙人", asOf: checked,
    sectors: ["软件"], url: "https://www.peakspancapital.com/team/phil-dur",
    project: { name: "Madgicx", evidence: "portfolio", url: madgicx,
      relation: "机构将其列入 Madgicx 投资团队，未单列个人主投与签批职责。" },
  },
  {
    firm: "PeakSpan Capital", name: "Kyle Reitinger", role: "Principal", asOf: checked,
    sectors: ["商业科技", "房地产科技"], url: "https://www.peakspancapital.com/team/kyle-reitinger",
    project: { name: "Madgicx", evidence: "portfolio", url: madgicx,
      relation: "官网列为项目投资团队成员。个人页确认其负责商业科技及房地产科技两个方向。" },
  },
  {
    firm: "PeakSpan Capital", name: "Cassie Alexe", role: "投资团队 Associate", asOf: checked,
    sectors: ["商业科技"], url: "https://www.peakspancapital.com/team/cassie-alexe",
    project: { name: "Madgicx", evidence: "portfolio", url: madgicx,
      relation: "项目页与个人履历均记录其与 Madgicx 的关联，未确认其参与最初出资决策。" },
  },
];

export const routesGrowth: OutreachRoute[] = [
  { firm: "元璟资本", kind: "BP 邮箱", url: "https://www.visionpluscapital.com/contact.html",
    email: "bp@vplus.vc", note: "官网加载后显示商业计划书邮箱。若网页只显示 example.com 占位地址，请等待加载完成再核对。" },
  { firm: "云启资本", kind: "一般咨询", url: "https://yunqi.vc/team", email: "community@yunqi.vc",
    note: "团队页公布的机构邮箱，可先咨询项目转介方式。" },
  { firm: "北极光创投", kind: "项目介绍", url: "https://nlvc.com/contact-us/",
    note: "选择 Investment Team 联系投资团队，先核对服务地区及材料要求。" },
  { firm: "创新工场", kind: "一般咨询", url: "https://www.chuangxin.com/contact",
    note: "可通过北京办公室公开总机询问项目入口。页面列出的投资人关系、招聘和 ESG 邮箱各有专用用途。" },
  { firm: "Square Peg", kind: "项目介绍", url: "https://www.squarepeg.vc/contact",
    note: "在 Get investment 下进入 Let's start talking，先核对投资地区与阶段。" },
  { firm: "NFX", kind: "项目介绍", url: "https://www.nfx.com/contact",
    note: "官网建议通过共同联系人引荐或使用 Signal 创始人网络接洽。" },
  { firm: "PeakSpan Capital", kind: "一般咨询", url: "https://www.peakspancapital.com/contact",
    email: "info@peakspancapital.com", note: "机构通用邮箱，先确认阶段和对接人。" },
  { firm: "Crane Venture Partners", kind: "一般咨询", url: "https://crane.vc/contact",
    note: "通过官网 Send us a message 表单申请交流。" },
];
