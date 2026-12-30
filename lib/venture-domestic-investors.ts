import type { ContactSource } from "./venture-contacts";

const ccv = "https://www.ccvcap.cn/team";
const kaiTai = "https://www.kaitaicapital.com/team";
const monad = "https://www.monadventures.com/zh/team/";
const frees = "https://www.freesvc.com/team?lang=zh";
const zeroOne = "https://01vc.com/cn/team";

// Personal mandates come from the named investor's bio or interview. A public
// account of an investment does not establish who led the transaction.
export const domesticInvestors: ContactSource[] = [
  { firm: "联想创投", name: "宋春雨", role: "首席投资官、高级合伙人",
    sectors: ["人工智能", "AI 智能体", "AI 终端"],
    url: "https://capital.lenovo.com/team/coreteam.html",
    focusSource: "https://capital.lenovo.com/news/detail/id/1107/s/3.html",
    project: { evidence: "comment", name: "AhaCreator", relation: "在投资复盘中介绍 Aha Lab 达人营销案例，未披露个人经办角色",
      url: "https://www.tmtpost.com/7804421.html" } },
  { firm: "创世伙伴创投", name: "梁宇", role: "合伙人", url: ccv,
    sectors: ["AI 应用", "电商广告创意", "AI 视频生成", "AI 音乐", "AI 编程"],
    focusSource: "https://finance.sina.com.cn/hy/hyjz/2025-10-18/doc-infuiari0456296.shtml" },
  { firm: "创世伙伴创投", name: "刘一昂", role: "合伙人", url: ccv,
    sectors: ["人工智能", "机器人", "企业出海"],
    focusSource: "https://fund.eastmoney.com/a/202606083763965741.html" },
  { firm: "凯泰资本", name: "于英飞", role: "董事总裁", url: kaiTai,
    sectors: ["人工智能", "大模型及行业应用", "Web3.0 应用"] },
  { firm: "凯泰资本", name: "李逸欣", role: "投资经理", url: kaiTai,
    sectors: ["AI 大模型", "AIGC 社交与娱乐"] },
  { firm: "初心资本", name: "许旸洋", role: "合伙人", url: monad,
    sectors: ["AI 应用", "生产力工具", "软件全球化"] },
  { firm: "初心资本", name: "高萌雅", role: "执行董事兼投后管理负责人", url: monad,
    sectors: ["人工智能"] },
  { firm: "明势创投", name: "徐玥晨", role: "投资副总裁", asOf: "2025-03-31",
    sectors: ["人工智能", "应用软件", "消费硬件"],
    url: "https://www.mingshivc.com/index/article?id=373" },
  { firm: "云启资本", name: "韩义", role: "执行董事",
    sectors: ["企业科技", "企业级 AI 应用", "先进制造"],
    url: "https://yunqi.vc/%E5%9B%A2%E9%98%9F/%E9%9F%A9%E4%B9%89" },
  { firm: "云启资本", name: "梁昊", role: "执行董事",
    sectors: ["AI 前沿科技", "跨境出口基础设施"],
    url: "https://yunqi.vc/%E5%9B%A2%E9%98%9F/%E6%A2%81%E6%98%8A" },
  { firm: "峰瑞资本", name: "陈石", role: "投资合伙人", url: frees,
    sectors: ["AI 应用", "AI 基础设施", "AI 硬件", "企业服务", "具身智能", "出海"] },
  { firm: "峰瑞资本", name: "刘鹏琦", role: "执行董事", url: frees,
    sectors: ["人工智能", "企业服务", "金融科技", "硬科技"] },
  { firm: "峰瑞资本", name: "沈颖", role: "执行董事", url: frees,
    sectors: ["企业服务", "消费", "出海"] },
  { firm: "零一创投", name: "陶洋峰", role: "执行董事", url: zeroOne,
    sectors: ["品牌出海", "服务出海"] },
  { firm: "零一创投", name: "余璐", role: "管理合伙人", url: zeroOne,
    sectors: ["供应链科技", "产业数字化", "智能制造", "物流科技"] },
];
