import type { Dossier } from "./venture-intel";

export const growthDossiers: Dossier[] = [
  {
    name: "LeapMind Growth",
    aliases: ["GrowthGPT", "Growth GPT", "Halo × LEAPMIND", "LEAPMIND GROWTH PTE. LTD."],
    sources: [
      { label: "官网 · GrowthGPT 更名公告", url: "https://growthgpt.com/growthGPT" },
      { label: "官网 · Halo 套餐与积分", url: "https://growthgpt.com/pricing" },
      { label: "官方文档 · 2.0 发布说明", url: "https://docs.growthgpt.com/zh/blog/growthgpt-2-0-continuous-growth-system" },
      { label: "CMC 资本 · 团队与产品", url: "https://www.cmccap.com/news/detail/441" },
      { label: "官网 · 电商与游戏案例", url: "https://growthgpt.com/resources/customer-stories" },
      { label: "官网 · Halo 服务提供方", url: "https://growthgpt.com/terms-of-service" },
      { label: "官网 · 亚马逊店铺的结算、费用和利润", url: "https://growthgpt.com/solutions/amazon" },
      { label: "官方教程 · 购买目标与像素回传检查", url: "https://docs.growthgpt.com/zh/tutorials/launch-optimize/launch-campaign" },
    ],
    facts: {
      customer: ["面向出海电商、游戏发行和消费科技团队。官网游戏案例中，投手跨 Meta、Google、TikTok 批量建广告、匹配素材并巡检账户。", 1, 5],
      model: ["GrowthGPT 已更名为 Halo。团队按月订阅，分析、素材生成和自动投放共用积分，超额可另购。服务主体为新加坡的 LeapMind Growth。", 1, 2, 6],
      pricing: ["官网单平台月费为 Sprout 19.9 美元含 2,000 积分，Root 99 美元含 10,000 共享积分。另购 9,900 积分为 99 美元。", 2],
      technology: ["将账户诊断和素材复盘规则存为可复用技能，定时检查消耗和转化。在授权范围内自动调整，重大预算变动和例外情况交负责人确认。", 3],
      team: ["据 2026 年 4 月投资方披露，创始人兼 CEO 马如平曾负责米哈游全球用户增长、快手增长策略，团队兼有增长运营和 AI 工程经验。", 4],
      proof: ["官网匿名电商案例对比同账户等长时段，广告支出回报率约增 5%，订单量和花费均约增五成。预算和素材也有变化，无法单独归因于工具。", 5],
    },
    hypothesis: "若跨平台执行规则能延续到新账户，团队迁移时就需重建权限、校验和异常处理流程。能否减少人工复核，是这种优势成立的关键。",
    experiment: "用同批脱敏账户日志回放人工规则和自动策略，模拟延迟转化与数据中断。固定目标成本，比较误停率、越权动作数和每百账户人工复核时长。",
    events: [
      { date: "2026-12-23", kind: "产品", title: "GrowthGPT 更名为 Halo，保留广告管理并扩展至跨团队协作", source: 1 },
      { date: "2026-07-30", kind: "产品", title: "2.0 版本上线，支持定时巡检、自定义技能及越界操作审批", source: 3 },
    ],
  },
  {
    name: "物自体科技（Noumena）",
    aliases: ["物自体科技", "物自体（上海）科技有限公司", "Noumena 物自体", "GrowX 营销工作台", "GrowX AI 营销工作台"],
    sources: [
      { label: "官网 · GrowX 发布与 GrowClaw 展示", url: "https://www.noumena.com.cn/news/growx-launch.html" },
      { label: "官网 · 品牌服务与案例", url: "https://www.noumena.com.cn/solutions/brand/" },
      { label: "IPO 早知道 · 裴沵思访谈", url: "https://www.bianews.com/news/details?id=227292" },
      { label: "官网 · 核心团队", url: "https://www.noumena.com.cn/about-us/" },
      { label: "投资界 · BOOT 交付与华宝新能合作", url: "https://news.pedaily.cn/202609/568487.shtml" },
      { label: "官网 · 开云中国创新日演示", url: "https://www.noumena.com.cn/news/kering-innovation-day.html" },
    ],
    facts: {
      customer: ["面向需要社媒种草、达人筛选和投放复盘的品牌营销团队，涵盖美妆、食品和出海消费电子。华宝新能在投资前已与其开展业务合作。", 1, 2, 5],
      model: ["品牌可选择由团队承接营销全案，或由专家驻场、验证场景再移交给品牌。BOOT 是企业转型方法，GrowX 是具体营销工作台。", 1, 2, 5],
      pricing: ["2025 年 12 月访谈称当时按交付结果收取一定比例，未公开比例或当前标准价。发布材料所列每篇五图笔记约十余元是生成成本估算。", 1, 2, 3],
      technology: ["GrowX 诊断问题、批量制作图文并用投放反馈修正选题。GrowClaw 分析用户原创内容和品牌资料，把消费者意图与团队策略整理为可复用知识。", 1],
      team: ["官网列出联合创始人裴沵思（CEO，原第四范式总裁）、蒋骧慧（COO，原小红书大客户业务负责人）、赵欢（首席科学家）和李佳骏（CTO）。", 4],
      proof: ["官网称三胖蛋的达人提报通过率由 5% 升至 50%。这是品牌筛选效率指标，未披露同等预算下的增量销售额，不能替代投放回报率。", 2],
    },
    hypothesis: "若团队能将品牌驳回理由和投放反馈转成下一轮可复用的选题规则，撤场后仍保持效果，客户就有持续使用的理由。否则优势可能依赖驻场人员。",
    experiment: "同品牌、同预算下随机分配选题，一组读取历史审稿与投放反馈，另一组仅看本次需求。分开记录首稿通过率、每条有效线索成本及取消专家辅导后的变化。",
    events: [
      { date: "2026-09-03", kind: "客户", title: "华宝新能披露双方已开展 Jackery 品牌营销合作，未披露签约日期", source: 5 },
      { date: "2026-07-28", kind: "产品", title: "披露在开云中国创新日演示美妆内容策略与投放反馈流程", source: 6 },
      { date: "2026-07-18", kind: "产品", title: "在世界人工智能大会发布 GrowX 营销工作台并展示 GrowClaw", source: 1 },
    ],
  },
];
