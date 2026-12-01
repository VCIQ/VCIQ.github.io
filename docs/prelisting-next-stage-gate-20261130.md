# 下一阶段复审准备与追踪配置发布预检

本文件为研究和验收准备，不是Gold或生产数据。依据已完成的[63项阶段验收](https://github.com/VCIQ/VCIQ.github.io/blob/09e8db67d582d0014582cbb1cde3be330d8892ec/docs/prelisting-owner-review-acceptance-20261130.md)，不重复录入站长意见。此前54项记录与8条评论经比对未变。

## 一、63项下一步分流

| 类别 | 工作单元数 |
|---|---:|
| 已复访、优先文章级复审准备 | 6 |
| 已有CI正文、但本次原页访问失败（脑虎） | 1 |
| 其他范围接受，逐字段最终复审 | 36 |
| 仅补充/关联证据接受，原文章完整审核待核 | 8 |
| 明确暂缓 | 9 |
| 冻结跨媒体关系最终复审 | 3 |

合计63。历史44/60精确原URL覆盖口径不变；本次复访不改写历史。6项为优先复审准备，不代表Gold合格或已最终裁决。

## 二、首批复审准备（本轮复访）

| 公司/原文 | 拟定分类 | 证据摘要 |
|---|---|---|
| 共绩科技 [原文](http://news.cyol.com/gb/keji/articles/2026-08/22/content_Q4mM8QfpM0.html) | 非融资 | 三方业务合作，无本篇融资或股权投资披露。 |
| 开源中国 [原文](http://news.cyol.com/gb/keji/articles/2026-08/22/content_Q4mM8QfpM0.html) | 非融资 | 与共绩同一篇合作报道；没有融资或股权投资披露。 |
| 劢微机器人 [原文](https://www.leaderobot.com/news/1468) | 非融资 | 智能物流业务合作；市场规模数字与推荐文章不作融资。 |
| 零一万物 [原文](https://www.stdaily.com/web/gdxw/2026-07/07/content_543374.html) | 非融资 | 产品发布，投资官AI为产品名，不是股权投资。 |
| 劢微机器人 [原文](https://startup.aliyun.com/info/105528.html) | 历史融资正例（窗口外） | 窗口外历史融资正例，不是非融资负例；精确交割日未披露。 |
| 普莱信智能 [原文](https://news.qq.com/rain/a/20240529A0927500) | 历史融资正例（窗口外） | 历史D轮报道；源数据非一手，金额及精确交割日期未披露，非生产交易确认。 |
| 脑虎科技 [原文](https://www.21jingji.com/article/20261120/herald/617d8bf7b4ecd701a729e8bd4c73631d.html) | 暂留既有快照，复访失败 | 未重新取得正文，既有快照不删除；不列入本轮复审准备完成的6项。 |

4项非融资来自3个不同URL（共绩与开源中国共用一篇），2项为历史融资正例，不作非融资负例；脑虎技术报道本轮不可访问，既有CI正文不删除。短证据锚点、来源属性、字段及任务映射见[结构化复审清单](prelisting-next-stage-gate-20261130.json)。最终审阅仍须按草案指南检查文章字段、角色、证据、来源关系，解决分歧并取得最终授权；未知、未披露明确区分，不要求虚构信息。

## 三、PR #692 当前main合并候选只读预检

- main `44599568b809bb7868a521226d8582195e5e6fe0`；#692 head `6e7e2f52c774b3775649d4fc34bbf410c7a366cb`；合并候选 `8836dd55ff570e9fc243120b8b97635f6971aba8`，已核对父提交是上述两个提交。
- [PR #692](https://github.com/VCIQ/VCIQ.github.io/pull/692)保持open、未合并；本次原始REST报告clean。树比较仅改变预定9个文件，9个候选blob均与审阅分支匹配，1570个既有main文件blob不变。
- 旧CI对应原base `867ebd3f9aecff2c36b207fbb5e3c93b089f2f15`；不能替代当前main候选整合验证。本次不触发发布、不刷新分支、不执行代码。
- 下一关：以最新main重新核验整合CI，经单独批准后仅发布42家追踪配置，线上核对20+22名单、9组RSS、8条路线、旧关注/拒绝及正式融资数据不变。#693继续Draft，Gold、别名及融资事实写入另行审批。

- `.github/workflows/web-test.yml`
- `config/tracking_intents.json`
- `config/user_tracking.json`
- `docs/prelisting-tracking-intents-validation-20261130.json`
- `scripts/validate-tracking-snapshot.mjs`
- `tests/fixtures/prelisting_tracking_intents_backfill_input.json`
- `tests/test_prelisting_tracking_intents.py`
- `tools/backfill_prelisting_tracking_intents.py`
- `tools/validate_prelisting_track_routes.py`

所有63项分流及发布边界见JSON。未合并PR，未新增Gold、别名、正式融资事实。
