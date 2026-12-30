import { routesCN } from "./venture-decision-cn";
import { routesGrowth } from "./venture-decision-growth";

// Public founder-facing routes only. A contact address is not permission to
// label an inbox for pitch decks. Key by the exact reviewed institution.
export type OutreachRoute = {
  firm: string;
  kind: "BP 邮箱" | "BP 投递" | "BP 指引" | "项目介绍" | "申请入口" | "一般咨询" | "AI 合作咨询";
  url: string;
  email?: string;
  note?: string;
};
export const checkedAt = "2026-12-30";

export const publicRoutes: OutreachRoute[] = [
  ...routesCN, ...routesGrowth,
  { firm: "CMC资本", kind: "BP 邮箱", email: "contactus@cmccap.com", url: "https://www.cmccap.com/about" },
  { firm: "凯泰资本", kind: "BP 邮箱", email: "bp@kaitaicapital.com", url: "https://www.kaitaicapital.com/interactive" },
  { firm: "云时资本", kind: "BP 邮箱", email: "bp@seascap.com", url: "https://www.seascap.com/contact?show=0" },
  { firm: "祥峰投资", kind: "BP 邮箱", email: "hello@vertexventures.cn", url: "https://www.vertexventures.cn/contact/" },
  { firm: "金沙江联合资本", kind: "BP 邮箱", email: "bp@gsrunited.com", url: "https://www.gsrunited.com/" },
  { firm: "英诺基金", kind: "BP 邮箱", email: "bp@innoangel.com", url: "https://innoangel.com/about/angel" },
  { firm: "创世伙伴创投", kind: "BP 邮箱", email: "bp@ccvcap.com", url: "https://www.ccvcap.cn/contact" },
  { firm: "初心资本", kind: "BP 邮箱", email: "bp@monadventures.com", url: "https://www.monadventures.com/zh/contact/" },
  { firm: "联想创投", kind: "BP 指引", url: "https://capital.lenovo.com/contact/contact.html",
    note: "在官网扫码关注官方公众号，发送“BP投递”获取邮箱。" },
  { firm: "华控基金", kind: "一般咨询", email: "contact@thcapital.com.cn", url: "https://en.thcapital.com.cn/contactus/" },
  { firm: "靖亚资本", kind: "一般咨询", email: "hello@emventures.cn", url: "https://www.emventures.cn/" },
  { firm: "锦秋基金", kind: "一般咨询", email: "ai@jinqiucapital.com", url: "https://www.jinqiucapital.com/contact" },
  { firm: "Impa Ventures", kind: "一般咨询", email: "jw@impa.ventures", url: "https://impa.ventures/team" },
  { firm: "Motier Ventures", kind: "BP 投递", url: "https://www.motier.vc/", note: "在首页选择 Send us your deck。" },
  { firm: "AlbionVC", kind: "BP 投递", url: "https://albion.vc/contact-us/", note: "选择 Submit your pitch deck。" },
  { firm: "Airtree Ventures", kind: "BP 投递", url: "https://www.airtree.vc/get-in-touch",
    note: "选择 Startups 下的 Submit a pitch，先核对团队与澳新的关联要求。" },
  { firm: "Seed + Speed Ventures", kind: "BP 投递", url: "https://seedandspeed.com/contact", note: "选择 Submit pitch deck。" },
  { firm: "Headline", kind: "BP 投递", url: "https://forms.headline.com/intros-and-ideas", note: "在线介绍项目，可附商业计划书。" },
  { firm: "Theory Ventures", kind: "项目介绍", url: "https://theoryvc.com/portfolio/koah",
    note: "通过页尾 Get started 表单介绍公司。" },
  { firm: "Y Combinator", kind: "申请入口", url: "https://www.ycombinator.com/apply", note: "加速器分批申请，时间以官网为准。" },
  { firm: "Lightspeed Venture Partners", kind: "AI 合作咨询", email: "generativeai@lsvp.com",
    url: "https://lsvp.com/wp-content/uploads/2025/01/Lightspeed-Global-Opportunity-Map.pdf#page=54",
    note: "来自机构 2025 年 AI 报告，未标为 BP 专用。" },
  { firm: "HubSpot Ventures", kind: "一般咨询", email: "contact-hv@hubspot.com", url: "https://www.hubspot.com/ventures" },
  { firm: "Chicago Ventures", kind: "一般咨询", email: "info@chicagoventures.com", url: "https://www.chicagoventures.com/team" },
  { firm: "Cloud9 Capital", kind: "一般咨询", email: "contato@cloud9capital.com.br", url: "https://www.cloud9capital.com.br/pt/uncover" },
  { firm: "S4S Ventures", kind: "一般咨询", email: "hello@s4sventures.com", url: "https://www.s4sventures.com/contacts.html" },
  { firm: "红点创投", kind: "BP 邮箱", email: "BP@aceredpoint.com", url: "https://www.aceredpoint.com/about_mock.html" },
  { firm: "真格基金", kind: "BP 邮箱", email: "dream@zhenfund.com", url: "https://www.zhenfund.com/zh" },
  { firm: "红杉中国", kind: "BP 邮箱", email: "bpchina@hongshan.com", url: "https://www.hongshan.com/contact/" },
  { firm: "启明创投", kind: "BP 邮箱", email: "BP@qimingvc.com", url: "https://www.qimingvc.com/cn/contact" },
  { firm: "联想之星", kind: "BP 邮箱", email: "angel@legendstar.com.cn", url: "https://www.legendstar.com.cn/home/contact" },
  { firm: "君联资本", kind: "BP 邮箱", email: "master@legendcapital.com.cn", url: "https://www.legendcapital.com.cn/c/contact.html" },
  { firm: "明势创投", kind: "BP 邮箱", email: "bp@future-cap.com", url: "https://www.mingshivc.com/index/about" },
  { firm: "线性资本", kind: "BP 邮箱", email: "bp@linear.vc", url: "https://www.linear.vc/home-cn" },
  { firm: "险峰", kind: "BP 邮箱", email: "hi@k2vc.com", url: "https://www.k2vc.com/" },
  { firm: "零一创投", kind: "BP 邮箱", email: "bp@01vc.com", url: "https://01vc.com/cn/contact" },
  { firm: "熊猫资本", kind: "BP 邮箱", email: "bp@pandavcfund.com", url: "https://www.pandavcfund.com/contact.html" },
  { firm: "耀途资本", kind: "BP 邮箱", email: "bp@glory-ventures.com", url: "https://www.glory-ventures.com/" },
  { firm: "峰瑞资本", kind: "BP 邮箱", email: "BP@FREESVC.COM", url: "https://www.freesvc.com/company?lang=zh" },
  { firm: "中科创星", kind: "BP 邮箱", email: "huyang@casstar.com.cn", url: "https://www.casstar.com.cn/contact-us/",
    note: "官网将此邮箱列为商业计划书投递地址。" },
  { firm: "银杏谷资本", kind: "BP 邮箱", email: "bp@yxgzb.com", url: "https://www.yxgzb.com/categories/product" },
  { firm: "蓝驰创投", kind: "BP 投递", url: "https://www.lanchivc.com/connect/",
    note: "选择“融资意向”，填写项目介绍并上传不超过 30 MB 的 BP。" },
  { firm: "源码资本", kind: "BP 指引", url: "https://sourcecodecap.com/contact/",
    note: "按官网指引，进入“团队”选择与项目方向相符的投资经理投递。" },
  { firm: "顺为资本", kind: "BP 指引", url: "https://shunwei.com/",
    note: "在首页“提交商业计划书”下选择“立即提交”。" },
  { firm: "洪泰基金", kind: "BP 指引", url: "https://www.apluscap.com/join/",
    note: "查看“商业计划书请投递至 BP通道”。页面显示地址与邮件链接不同，投递前请先向机构核对。" },
  { firm: "奇绩创坛", kind: "申请入口", url: "https://www.miracleplus.com/",
    note: "选择“进入申请”填写创业营申请，招募批次及条件以官网为准。" },
];

const byName = new Map(publicRoutes.map(r => [r.firm, r]));
export const outreachFor = (firm: string) => byName.get(firm);
export const acceptsPitch = (firm: string) => outreachFor(firm)?.kind.startsWith("BP ") ?? false;
