import type { VentureContact } from "./venture-contacts";
import type { PriorityItem } from "./venture-priority";
import { ventureStage } from "./venture-preferences";

export type DiligenceQuestion = {
  id: string;
  theme: string;
  priority: "核心" | "高";
  question: string;
  why: string;
  answerFrame: string;
  evidence: string[];
};

const roleFocus = (person?: VentureContact) => {
  if (!person) return "机构投资团队";
  if (/合伙人|创始|董事总经理|负责人/u.test(person.role)) return "投资决策层";
  if (/投资经理|投资总监|高级投资/u.test(person.role)) return "项目初筛与尽调团队";
  return "机构接收窗口";
};

export function diligenceBrief(item: PriorityItem, person?: VentureContact) {
  const best = item.row.best;
  const stage = best ? ventureStage(best.round) : "";
  const growth = stage === "成长";
  const focus = [...new Set([...(person?.sectors ?? []), ...item.row.firm.sectors, best?.sector ?? ""].filter(Boolean))];
  const caseLine = best
    ? `机构公开投资案例：${best.title}（${[best.date, best.round, best.role].filter(Boolean).join(" · ")}）。该记录仅说明机构参与该项目，不证明当前联系人亲自经办。`
    : "目前没有足以支撑个体经办归属的具体投资案例，以下问题按机构公开方向生成。";
  const stageLine = growth
    ? "机构样本中出现成长阶段投资，答辩应优先准备可复核的收入质量、留存、毛利和规模化证据；不能据此推断该机构本轮只投成长阶段。"
    : stage === "早期"
      ? "机构样本中出现早期投资，答辩应优先证明问题真实性、产品差异、试点转付费路径和创始团队执行力。"
      : "未从当前最佳案例确认明确阶段，建议先询问基金当前投资阶段、单笔范围及领投偏好，不要预设投资额度。";
  const audience = roleFocus(person);
  const adtech = focus.some(s => /广告|营销|媒体|AdTech|MarTech/iu.test(s));
  const auto = focus.some(s => /汽车|出行|智能车/iu.test(s));
  const commerce = focus.some(s => /电商|消费|零售/iu.test(s));
  const positioningQuestion = best
    ? `你们与我们公开投资的“${best.title}”在目标客户、核心工作流、收费方式和技术边界上有何异同？是否存在组合内竞争或信息隔离问题？`
    : "你们与现有媒体原生工具、代理商和营销SaaS的边界是什么？客户为什么需要独立采购？";
  const incrementalQuestion = auto
    ? "汽车线索到试驾、锁单、交付的长链路中，如何处理跨月转化、退订、库存与门店跟进差异，证明增量来自策略而非线索结构变化？"
    : commerce
      ? "跨媒体预算调整后，如何合并全店订单、扣除退货退款并排除自然销量迁移，证明净增贡献而非平台归因增长？"
      : "如何证明优化带来的是增量成交，而不是平台归因、自然转化或预算迁移？有没有对照组、留出组或地域实验？";
  const questions: DiligenceQuestion[] = [
    {
      id: "positioning", theme: "产品定位与机构组合差异", priority: "核心",
      question: positioningQuestion,
      why: "投资人会把项目与机构既有组合、原生平台能力及相邻SaaS比较，重点核查差异化和潜在组合冲突。",
      answerFrame: "先用一句话定义目标客户与决策场景；按客户、工作流、产品层级、收费模式和数据权限逐项对比。明确哪些功能已交付、哪些仍是规划。",
      evidence: ["产品架构图与当前可用功能清单", "机构相关案例与本项目差异对照表", "合同/订单对应的产品模块"]
    },
    {
      id: "incrementality", theme: "效果归因与增量证明", priority: "核心",
      question: incrementalQuestion,
      why: "广告优化最关键的可信度问题是因果归因。平台ROAS和归因转化不能单独证明真实增量。",
      answerFrame: "说明实验假设、随机化/匹配方法、样本量、观察窗口、主要指标、置信区间及失败实验；把平台归因结果与增量结果分开展示。",
      evidence: ["实验方案和预注册指标", "原始曝光/点击/线索/成交数据及时间戳", "对照组结果、统计检验与复现实验"]
    },
    {
      id: "economics", theme: "收入质量与投放流水", priority: "核心",
      question: "媒体投放流水、代投服务收入和软件/技术服务收入分别是多少？你们如何确认净收入、毛利和可持续收费？",
      why: "Adtech公司可能管理很大媒体预算，但并不等于拥有同等规模的软件收入。投资人会核对总额法/净额法和take rate。",
      answerFrame: "按会计口径拆分媒体流水、代投服务费、软件订阅/技术服务费；说明收入确认依据、回款周期、退款与坏账，并提供逐客户毛利桥。",
      evidence: ["合同、发票、回款与收入台账勾稽", "流水与净收入的桥接表", "按客户/产品拆分的毛利及交付成本"]
    },
    {
      id: "unit-economics", theme: "单位经济与客户留存", priority: growth ? "核心" : "高",
      question: "获客成本是否包含销售人力、渠道佣金、售前和实施？客户续费、扩容、流失和回本周期如何按 cohort 计算？",
      why: "单一LTV/CAC比值容易掩盖客户结构差异；必须区分客户规模、行业、渠道及服务投入。",
      answerFrame: "给出按客户分层和获客渠道的 cohort；明确CAC分子、客户数分母、毛利口径、回本周期、GRR/NRR及观察期。样本不足时明确标注样本量和区间。",
      evidence: ["客户 cohort 与续费记录", "全口径CAC计算底稿", "客户分层毛利、流失及回款明细"]
    },
    {
      id: "ai-moat", theme: "AI必要性与技术壁垒", priority: "高",
      question: "哪些环节必须由AI完成？与广告平台原生工具、通用大模型和传统规则引擎相比，持续优势来自哪里？",
      why: "仅把大模型接入既有工作流通常不足以构成壁垒。需要证明质量、成本、数据权利和工作流嵌入。",
      answerFrame: "按任务拆分模型、规则、人工审核和平台API；比较准确率/成功率、单位任务成本、时延与人工接管率。把已验证壁垒与待验证假设分开。",
      evidence: ["模型/规则/人工分工架构", "基准测试与线上评测记录", "数据授权、模型服务协议及迁移预案"]
    },
    {
      id: "go-to-market", theme: "客户获取与规模化", priority: "高",
      question: "从试点到付费、从单客户到多客户复制的转化率和周期是多少？销售增长是否依赖创始人关系或重交付团队？",
      why: "示范客户不等于可重复获客。投资人会核查销售漏斗、实施产能和客户集中度。",
      answerFrame: "按行业和客户层级列出线索、试点、付费、续费的漏斗及周期；拆分直销、渠道和生态伙伴贡献，并说明每新增客户所需实施人天。",
      evidence: ["CRM漏斗及阶段定义", "试点转付费和续费记录", "交付人力、实施周期及客户集中度"]
    },
    {
      id: "risk", theme: "平台依赖、合规与数据权利", priority: "高",
      question: "平台接口、广告账户权限、客户数据授权或模型供应商发生变化时，产品能否持续交付？如何满足个人信息和广告合规要求？",
      why: "跨媒体产品高度依赖平台接口和数据授权；单点平台封禁、权限收回或数据不可迁移会直接影响收入。",
      answerFrame: "逐项列明数据来源、授权主体、处理目的、保存期限、第三方共享、平台API依赖和降级方案；不要把可访问数据等同于可合法训练或再利用的数据。",
      evidence: ["数据处理协议及授权链", "平台API/账户权限清单", "安全、隐私、广告审核与应急预案"]
    },
    {
      id: "capital", theme: "融资规模与资金用途", priority: "高",
      question: "本轮融资金额如何由未来18—24个月的里程碑倒推？资金将如何分配，哪些指标达不到会调整计划？",
      why: "投资人需要判断融资额是否与产品验证、商业化和现金消耗匹配，而不是仅依据市场空间设定目标。",
      answerFrame: "用月度现金流、招聘计划和产品里程碑拆分资金用途；列出基准/下行情景、现金安全线、关键招聘先后顺序及下一轮融资触发条件。",
      evidence: ["月度现金流与预算模型", "招聘及研发投入计划", "18—24个月里程碑和下行情景"]
    }
  ];
  const selected = growth
    ? ["positioning", "economics", "unit-economics", "incrementality", "go-to-market", "risk", "ai-moat", "capital"]
    : ["positioning", "incrementality", "economics", "ai-moat", "go-to-market", "unit-economics", "risk", "capital"];
  return {
    institution: item.name, audience, focus: focus.slice(0, 5), caseLine, stageLine,
    caseUrl: best?.url,
    questions: selected.map(id => questions.find(q => q.id === id)!),
    caution: "以下为基于公开机构画像生成的模拟问题，不代表该机构或该投资人的真实立场、内部尽调清单或投资承诺。公司数据必须由合同、财务台账、实验记录和授权文件支持；没有证据时应明确回答“尚未验证”。"
  };
}
