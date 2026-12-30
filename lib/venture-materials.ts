import { coreName, exited, holding, matchesRival } from "./venture-capital";
import type { Entry } from "./venture-pipeline";
import type { PoolRow } from "./venture-pool";
import { priorityReview } from "./venture-priority";

export type MaterialPlan = {
  version: "暂缓发送" | "公开版" | "脱敏版" | "完整版";
  reason: string;
  allow: string;
  omit: string;
  canApprove: boolean;
  review?: boolean;
};

const pause = (reason: string): MaterialPlan => ({
  version: "暂缓发送", reason, canApprove: false,
  allow: "仅在内部核对机构、经办团队与跟进状态。",
  omit: "暂不发送 BP、案例、数据或资料链接。",
});

const teaser = (reason: string, review = false): MaterialPlan => ({
  version: "公开版", reason, canApprove: false, review,
  allow: "只介绍公开的广告主痛点、产品用途、团队和演示链接。",
  omit: "不附内部 BP、客户信息、投放数据、定价细节或技术方案。",
});

// Both the pool and the stored stage can change after a check. The caller
// scopes the confirmation to one record. Re-evaluate all limits on every read.
export function materialPlan(row: PoolRow | undefined, entry: Entry | undefined,
  rivals: readonly string[], approved: boolean, pending: readonly string[] = []): MaterialPlan {
  if (!row || (entry && row.firm.name !== entry.name)) return pause("缺少对应机构的竞争核对记录。");
  if (row.paused || row.direct.length || row.paths.some(p => holding(p) && matchesRival(p.peer, rivals)) ||
    row.relevant.some(d => !exited(d.role) && matchesRival(d.title, rivals))) {
    return pause("与指定竞品有投资或持股记录。先核实当前持股和信息隔离安排。");
  }
  const step = entry?.step ?? "待联系";
  if (["暂缓", "已完成", "不再跟进"].includes(step)) return pause("当前对接状态为“" + step + "”。");
  if (row.level === "C") return pause("机构处于 C 级暂缓观察名单。");
  if (pending.length) return teaser("仍有指定竞品未匹配到机构记录。请先核实竞品名称、别名与投资方。", true);

  const { review, resumeHit } = priorityReview(row, rivals);
  const person = resumeHit ?? row.team.find(p => [p.experience, p.project].some(d =>
    d && (coreName(d.name) || matchesRival(d.name, rivals))));
  if (person) return teaser(person.name + " 的公开资料涉及竞品。需核对当时任职机构、具体分工与信息隔离。", true);
  if (review || row.relevant.some(d => matchesRival(d.title, rivals))) {
    return teaser("存在相近业务、历史投资或间接关联。先核实当前业务重叠与团队分工。", true);
  }
  if (!row.best || exited(row.best.role)) return teaser("缺少相关投资案例或案例已退出。先询问投资方向和在投项目。");

  const meeting = ["已约谈", "跟进中", "尽调中"].includes(step);
  const contact = !!entry?.contact.trim();
  if (!row.pitch && !(meeting && contact)) {
    return teaser("尚无明确的 BP 入口或已约谈的联系人。先确认接收渠道和经办人。");
  }
  const canApprove = step === "尽调中" && contact;
  if (canApprove && approved) return {
    version: "完整版", canApprove,
    reason: "已进入尽调并完成人工确认。仅向约定的收件人定向披露。",
    allow: "可按约定提供带水印的 BP，列明收入与代投流水口径、单位经济性、财务预测及资金用途。",
    omit: "不附客户原始数据、账号凭据、模型参数、源代码或超出授权的合同。",
  };
  const reason = step === "尽调中" ? (contact ? "尽调披露范围尚待人工确认。" : "先在对接记录中填写并核实收件人。") :
    meeting ? "已进入沟通阶段。按对方问题提供匿名案例，继续核实业务重叠。" :
      step === "已联系" ? "先确认对方收到摘要，约谈前只补充脱敏资料。" :
      "机构有公开 BP 入口。首次接洽仅提供脱敏摘要，先核实接收团队。";
  return {
    version: "脱敏版", reason, canApprove,
    allow: "可列匿名行业案例、转化改善区间与测算口径、收费模式和资金用途。",
    omit: "去除客户名称及标识、账户截图、逐户收入、底价、投放策略和算法细节。",
  };
}
