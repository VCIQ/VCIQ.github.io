# 融资来源补取与正文复核 — 2026-11-30

本文件是首轮研究的追加记录。所有63项人工任务仍待裁决，Gold=0。研究发现与补充来源不直接进入正式事件库。

## 已取得的进展

- 复核首轮未取得正文的23项：22项重新访问原URL，另1项检视已取得的CI原URL快照。
- 3项新增精确原URL正文证据：虎嗅/DeepSeek（本轮Web）、园区世界/杉数及盖世汽车/艾利特（已有CI）。累计40/60项已有精确原URL正文证据；这不是40笔已确认融资。
- 艾利特另1项中文URL获得同页canonical关联证据，保留为独立任务；不重复计算一份报道。
- 其余20项尚无精确原URL正文，其中14项取得其他直接来源补证，另1项有上述canonical证据。补充来源不替代原来源访问记录。
- 134条历史观察、原taskId、原URL及63项人工任务保持原值。

## 修正最新历史产物的正文统计

[运行46444498345的artifact 15390354618](https://github.com/VCIQ/VCIQ.github.io/actions/runs/46444498345/artifacts/15390354618)对应代码`54212b11`。原程序报告20条可用正文和10条零投资方提及。逐条复核定位到两条页面壳：

| 企业 | 实际内容 | 误计影响 |
|---|---|---|
| 后摩智能 | 上观442字符未渲染模板，24个占位符及不可用提示 | 可用正文及零提及各多计1 |
| 欣旺达动力 | 东方财富458字符APP跳转/推荐/排行界面，没有本篇正文 | 可用正文及零提及各多计1 |

**仅剔除这两条后的口径为18条可用、8条零提及。** 原artifact不倒写；这一纠正不表示剩余18条内容已全部经过事实审核。UTF-8成功和无替换字符也不能证明文章正文存在。具体URL、字节哈希、页面证据和测试记录见配套JSON。两类壳的识别均保留原文并给出不可用原因；正文提取19项、fetch到summary25项，共44项离线测试通过，其中7项新增。使用原样基线依赖，没有导入stub；完整CI在提交后另行验证。

## 关键融资证据与来源关系

### 杉数：一手投资确认与D轮关联仍须分开

[国家绿色发展基金官网](https://ngd-fund.com/article/472)在2026年5月15日披露对杉数科技（上海）有限公司的新一轮增资，没有轮次、金额及共同投资者名单。不能直接将该披露与11月D轮报道合并，也不能把5月15日当交割日。园区世界原URL的CI正文另支持D轮数亿元及三名普通投资方表述，但未说明领投/跟投和来源独立性。

### 墨芯：C与C+、单轮与累计分别保留

[新京报11月3日正文](https://www.bjnews.com.cn/detail/1793677885129012.html)转述墨芯公众号的近10亿元C+轮；[投中同日正文](https://www.chinaventure.com.cn/news/113-20261103-393886.html)另写两轮间隔约五个月、累计近20亿元。公司5月C轮的官网索引仅作为线索，未取得该页正文；SEMI原文尚不可读，不能仅按标题认定C是C+漏字。

### 柯力与知行：单方出资、持股比例及总轮次不同

[柯力传感2026-036公告的新浪展示版](https://money.finance.sina.com.cn/corp/view/vCB_AllBulletinDetail.php?id=12722013&stockid=603662)及其[PDF镜像](https://file.finance.sina.com.cn/211.154.219.97:9494/MRGG/CNSESH_STOCK/2026/2026-11/2026-11-25/12722013.PDF)披露近期投入800万元、取得知行机器人1.1976%股权。它支持柯力的单方投资，不支持整轮总额或按比例反推并写入已确认估值。两种展示属于同一公告；交易所原URL尚未取得可读副本，镜像身份与访问边界均保留。

### 脑虎：融资公告与后续技术进展分别记录

[公司10月28日正式公告](https://www.neuroxess.com/news/naohukejiwancheng7yiyuanblunrongziguotoujulishenchuangtouyuqinzhizibenlingtou/)支持7亿元B轮，区分三家联合领投、十家跟投与仅表述持续支持的老股东。[11月16日公司技术更新](https://www.neuroxess.com/news/naohukejidazaomonirenshengweilaishiyanchangtuijinnaodiandashujuzhenshiwulishijiemoxingai/)不据此新建另一笔融资；21财经原文仍未读，不能替它完成分类。

### 同页、转载和间接投资有明确区分

- 艾利特CI页面canonical精确指向另一固定中文URL。正文轮次为D+，URL中的d-不覆盖正文；两任务保留，不能计两份独立报道。
- [趋境36氪桌面正文](https://www.36kr.com/p/4042597516399751)可读，固定移动URL仍是安全检测；[新浪同题页](https://finance.sina.com.cn/wm/2026-10-26/doc-iniwqarp9204815.shtml)明确标注36氪来源，不计为独立来源。超13亿元为B轮，24亿元为年内累计。
- 虎嗅当前标题与固定队列标题不同，正文含融资及间接持股段落，不能按旧标题判非融资；页面明确来自大橘财经，匿名消息和企业披露分开。
- 辉羲同ID新浪桌面报道仅支持首程资本旗下公司管理的未具名基金投资；不把管理人或母公司替换成认购方。

## 23项逐项状态

| 原队列索引 | 企业 | 本轮证据状态 | 原任务ID |
|---:|---|---|---|
| 1 | DeepSeek | 精确原URL正文（Web） | `article-review-de2999d0f2e9a96f` |
| 5 | 亿铸科技 | 其他来源正文补证；原URL仍未读 | `article-review-429bfb40d0d5d5d3` |
| 15 | 后摩智能 | 其他来源正文补证；原URL仍未读 | `article-review-d8cb373a1a2e4148` |
| 16 | 后摩智能 | 原链接跳转后为模板；另有媒体补证 | `article-review-09b4d3aa8ae5c77e` |
| 19 | 墨芯人工智能 | 其他来源正文补证；原URL仍未读 | `article-review-c7627548712aa9f8` |
| 20 | 墨芯人工智能 | 其他来源正文补证；原URL仍未读 | `article-review-9bf57a43ac725104` |
| 21 | 墨芯人工智能 | 其他来源正文补证；原URL仍未读 | `article-review-3a43c4e8a7d38378` |
| 26 | 杉数科技 | 原URL未读；无新增可用正文 | `article-review-2e482e43a99e74d7` |
| 27 | 杉数科技 | 精确原URL正文（CI快照） | `article-review-a88d71299284518c` |
| 29 | 知行机器人 | 其他来源正文补证；原URL仍未读 | `article-review-a5f78c0c07194b91` |
| 30 | 知行机器人 | 其他来源正文补证；原URL仍未读 | `article-review-04aac4e902a2acac` |
| 32 | 知行机器人 | 其他来源正文补证；原URL仍未读 | `article-review-7d205550c5cffd1a` |
| 36 | 聚时科技 | 其他来源正文补证；原URL仍未读 | `article-review-e07d1d46cf42cb30` |
| 38 | 脑虎科技 | 其他来源正文补证；原URL仍未读 | `article-review-124ecd449a92ec63` |
| 39 | 艾利特机器人 | 精确原URL正文（CI快照） | `article-review-7bf072fdb13d099b` |
| 40 | 艾利特机器人 | 同页canonical关联；原URL复访未读 | `article-review-78e09283cf316951` |
| 46 | 蓝点触控 | 原URL未读；无新增可用正文 | `article-review-75e96069c83babfb` |
| 47 | 诺瓦聚变 | 原URL未读；无新增可用正文 | `article-review-f62c619b806b7f58` |
| 48 | 诺瓦聚变 | 原URL未读；无新增可用正文 | `article-review-a1eb43100bd25479` |
| 50 | 趋境科技 | 其他来源正文补证；原URL仍未读 | `article-review-913f230c049619a0` |
| 53 | 辉羲智能 | 其他来源正文补证；原URL仍未读 | `article-review-91ffcebd2291e1a2` |
| 54 | 辉羲智能 | 其他来源正文补证；原URL仍未读 | `article-review-9e22a64bf4cea326` |
| 57 | 零一万物 | 原URL未读；无新增可用正文 | `article-review-737d1273c3165cc3` |

完整访问记录、来源主张与未决问题见[配套JSON](prelisting-source-research-followup-20261130.json)。三组重点事件的具体待审字段见[事件审阅包](prelisting-p0-event-review-packet-20261130.md)。

本轮没有批准事件合并、机构规范名称、人工裁决或Gold。未取得正文、法律认购主体、原始披露和交割日期的字段继续保留为空或待核状态。
