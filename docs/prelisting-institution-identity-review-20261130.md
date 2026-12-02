# P0 Investor Identity Review — 2026-11-30

See the later [event review packet](prelisting-p0-event-review-packet-20261130.md) for source-specific identity candidates and open actions, and the [follow-up research](prelisting-source-research-followup-20261130.md) for additional primary checks. No mapping below has been promoted to an approved identity.

Status: identity research notes only. This document does not assign reviewer decisions, canonical event IDs, canonical investor IDs, or Gold status.

## Resolution policy

- Keep the disclosed investor label exactly as printed in the financing source.
- Distinguish a fund, fund manager, investment platform, brand, and legal investment vehicle.
- A verified platform/manager name is not proof that the platform or manager itself subscribed in the round.
- Do not split compound labels or infer a specific fund vehicle without primary evidence.
- Preserve source-specific investor lists and unresolved aliases.

## Financing-subject names supported by inspected sources

| Tracked label | Source-level company name | Evidence and limit |
|---|---|---|
| 杉数科技 | 杉数科技（上海）有限公司 | [科创板日报, 2026-11-24](https://api3.cls.cn/share/article/2542959?app=stib&os=android&sv=815) uses this name for the D-round subject. [普陀区政府, body dated 2026-07-27](https://www.shpt.gov.cn/tupianxinwen/20260729/971780.html) corroborates the company name, but its 10亿元 is a project total. Do not merge the Shanghai and historical Beijing entities or transfer historical rounds on this basis alone. |
| 凌川科技 | 北京凌川科技有限公司 | [北京经开区 / 亦城时报, 2026-11-09](https://kfqgw.beijing.gov.cn/cxyzkfq/yzal/202611/t20261109_4938448.html) explicitly identifies the company reporting the 10亿元 B round. No registration identifier or investor-fund vehicle is resolved by this name alone. |
| 芯联动力 | 芯联动力科技（绍兴）有限公司 | [浙江省创新投资集团, 2026-11-04](https://www.zjfh.cn/newsDetail_6_1410) names the C-round subject and separately describes its own 2024 A-round investment. The page does not establish a new C-round subscription by 浙江省产业基金. |

These are source-supported name candidates for human review, not canonical-registry changes.

## 杉数科技 — D轮

| Disclosed label | Public identity evidence | Current treatment |
|---|---|---|
| 国家绿色发展基金 | The Ministry of Finance's Shanghai finance bulletin identifies 国家绿色发展基金股份有限公司 as the national fund company. The fund's own site separately identifies 绿色发展基金私募股权投资管理（上海）有限公司 as the entrusted manager responsible for investment operations. | Candidate legal-entity mapping for the fund label: 国家绿色发展基金股份有限公司. Keep the manager as a separate related entity; do not substitute it for the investor. The specific subscribed vehicle remains unverified. |
| 上海集成电路产业投资基金 | Shanghai State-owned Capital Investment's official page identifies 上海集成电路产业投资基金管理有限公司 (上海国投IC) as the organization that established and manages three funds. | The disclosed label appears to refer to a fund family/platform. 上海集成电路产业投资基金管理有限公司 is a manager candidate, not a confirmed investor legal entity. Specific fund vehicle not disclosed in the financing source. |
| 普陀资本 | The Putuo District government identifies 上海普陀国有资本投资有限公司 as 普陀资本公司, a wholly state-owned capital investment platform under the district government. | Candidate platform mapping: 上海普陀国有资本投资有限公司. Underlying investment fund/vehicle remains unverified. |
| 中银国际 | Koocool assigns it as D-round lead while mixing old-round cross-references. The inspected 财新 report dated 2021-06-10 places this lead role in the near-2亿元 C round announced June 9, 2021. Koocool's cited 2026 钛媒体 article does not support the D-round assignment. | Retain the conflicting raw claim with proposed `unsupported_for_target_round` and `historical_round_contamination_suspected` research labels. No D-round identity or role promotion. |
| 天任投资 | The same 2021 财新 report supports its C-round follow role. Koocool lists it under the 2026 D round, but its current-round source does not support that attribution. | Preserve the historical source and conflicting aggregate separately; no D-round identity or role promotion. This does not prove non-participation if new round-specific evidence emerges. |

Sources:
- Ministry of Finance / Shanghai finance bulletin: https://www.mof.gov.cn/zhengwuxinxi/xinwenlianbo/shanghaicaizhengxinxilianbo/202007/t20200722_3554610.htm
- National Green Development Fund, company/manager structure: https://www.ngd-fund.com/about
- National Green Development Fund, entrusted manager establishment: https://www.ngd-fund.com/article/54
- Shanghai State-owned Capital Investment, 上海国投IC profile: https://www.sh-ssci.com/tdjs/gtic/index.html
- Putuo District government, 上海普陀国有资本投资有限公司: https://www.shpt.gov.cn/zhengwu/qgqyjbqk-qsgqhggqsydwxxgk/2024/108/184087.html
- Koocool D-round record (secondary, with mixed-round cross-references): original https://koocool.cn/event/11649 ; inspected https://www.koocool.cn/event/11649
- Current-round source linked by Koocool, 钛媒体, 2026-11-23: https://www.tmtpost.com/8214351.html
- Historical C-round report, 财新, 2021-06-10: https://other.caixin.com/2021-06-10/101725925.html
- C-round cross-reference linked by Koocool: https://www.jiemian.com/article/6216135.html

## 凌川科技 — B轮

| Disclosed label | Public identity evidence | Current treatment |
|---|---|---|
| 亦庄国投屹唐盛和基金 | 亦庄国投's official site identifies 北京亦庄国际投资发展有限公司 behind the 亦庄国投 name. The financing reports preserve the compound investor label. 华兴证券's transaction announcement identifies 郑浩 as both 亦庄国投集成电路投资事业部总经理 and 屹唐盛和基金董事总经理, supporting an affiliation without naming the subscribed legal vehicle. | The platform component and affiliation have support; the exact fund legal name, subscribing entity, and registration identifier remain unresolved. Preserve the full investor label; do not split it into two investors or replace it with the platform company. |
| 启明创投 | Qiming's official website terms identify 启明维创创业投资管理（上海）有限公司 as the website operator and define “启明创投” to include that company and its affiliates. Qiming's official About page states it manages multiple USD and RMB funds. | Brand/manager-family mapping only. Do not treat the website operator as the specific B-round subscribing entity; exact fund vehicle remains unverified. |
| 朝晖资本 | 36Kr's institution directory maps the brand to 深圳市朝晖管理咨询有限公司, but lists no fund manager and provides no official website. | Secondary-source operating-company candidate only. Actual subscribing fund/vehicle and legal entity remain unverified. |

Sources:
- 亦庄国投 official company profile: https://www.etowncapital.com/profile.html
- Qiming official website terms: https://www.qimingvc.com/cn/legal
- Qiming official About page: https://www.qimingvc.com/cn/about
- 36Kr institution directory, 朝晖资本: https://pitchhub.36kr.com/organization/1728263684423425
- 华兴证券 official transaction announcement, 2026-11-05: https://www.huajingsec.com/cn/news/newsdetail/4967.shtml

## 芯联动力 — C轮

| Disclosed label | Public identity evidence | Current treatment |
|---|---|---|
| 中国移动链长基金 | Financing reports and the Zhejiang industry fund's official release identify this label as the C-round lead investor. A 同花顺 article dated 2026-02-26 reproduces an investor-relations answer attributed to 初灵信息 saying the umbrella label includes Beijing and Shanghai funds. The original exchange-platform response has not been independently inspected. | Treat the umbrella/brand explanation as a secondary-source identity lead. The specific Beijing or Shanghai vehicle that subscribed in this C round is not established by the reviewed financing sources. Do not map it to a particular subfund or manager. |
| 和创数字私募股权基金管理（北京）有限公司 | Industry reporting identifies this as a manager of the Beijing mobile digital-economy industry fund. | Related manager candidate only. No evidence yet links this manager or its Beijing fund to the C-round subscription. |
| 浙江省产业基金 | Zhejiang's official release describes 芯联动力 as a direct-investment project of the Zhejiang industry fund and states that Zhejiang invested in the company's A round in 2024. | Historical investor/source of confirmation, not evidence of a new C-round subscription. Keep it separate from the C-round investor list. |
| 北方华创诺华资本 | The Zhejiang and 长江产业投资集团 official publications both retain this combined investor wording for the C round. Neither identifies the exact legal vehicle or explains whether the wording denotes one brand/vehicle or two parties. | Preserve the full disclosed label. Do not automatically split it into 北方华创 and 诺华资本 or assign a canonical entity. |

Sources:
- Zhejiang Province Innovation Investment Group, C-round announcement: https://www.zjfh.cn/newsDetail_6_1410
- China Securities Journal / China Securities Network, C-round announcement: https://www.cs.com.cn/ssgs/01/2026/11/02/detail_2026110210049164.html
- 同花顺 reproduction of an 初灵信息 investor-relations answer about the Beijing/Shanghai chain-leader funds (original exchange response not inspected): https://yuanchuang.10jqka.com.cn/20260226/c674949644.shtml
- Industry report on 和创数字私募股权基金管理（北京）有限公司 and 北京中移数字新经济产业基金: https://www.chinainvestor.cn/newsinfo/6912369.html
- 长江产业投资集团 official update, 2026-11-09, from a historical investor's group: https://www.cjtouzi.com/xwzx/jtyw/202611/t20261109_35878.shtml

## Open identity actions

1. Obtain primary evidence identifying the exact fund/partnership behind “亦庄国投屹唐盛和基金”.
2. Obtain issuer/investor confirmation of which China Mobile chain-leader subfund subscribed in 芯联动力's C round.
3. Obtain round-specific legal vehicle names for the 上海集成电路产业投资基金 and 普陀资本 labels.
4. Confirm whether 深圳市朝晖管理咨询有限公司 is only the brand operator/advisor or has a distinct subscribing fund vehicle.
5. Have the reviewer adjudicate the documented C-round provenance of Koocool's 中银国际 and 天任投资 claims; require new round-specific evidence before accepting either for the D round.
6. Obtain explicit primary identification of the legal vehicle or parties behind the combined 北方华创诺华资本 label; the two official publications alone do not resolve this.

No canonical investor registry entry should be approved solely on the basis of these brand/platform mappings. All identities remain pending human adjudication.

## Supplemental primary identity evidence for 诺华资本

[NAURA announcement 2024-082, dated 2024-12-17](https://static.cninfo.com.cn/finalpage/2024-12-17/1222038346.PDF), PDF pages 6–7, identifies 北京诺华资本投资管理有限公司 with unified social credit code `91110302MA01Q51U5F` and records its proposed second fund's general-partner and fund-manager roles. The dated ownership disclosure lists NAURA at 14%.

A later [CNINFO-hosted legal opinion, URL dated 2026-07-30](https://static.cninfo.com.cn/finalpage/2026-07-30/1225447100.PDF), PDF page 38, instead identifies NAURA's wholly owned 华创创投 as the 14% shareholder and describes 诺华资本 as manager of the equipment M&A fund. Preserve these as separate dated disclosures; do not infer that the ownership structure was unchanged.

This supports a legal-name candidate for the manager component and an affiliation with NAURA. It does not identify the actual subscriber in 芯联动力's C round, prove that either the first or second fund subscribed, or resolve the composite-versus-split label conflict. The [中国基金报 report](https://www.chnfund.com/article/AR667b735b-a819-6546-38d4-3a24ad054aed) explicitly separates the names, while other inspected sources do not.

[Sinopec Capital's investment disclosure](https://capital.sinopec.com/capital/news/qyxw/2026/11/I1574348590204059648.shtml) additionally supports an investment through a fund under its platform. The fund is unnamed; do not automatically equate the manager, the platform, and 中石化氢能基金.

Canonical identity and event decisions remain pending.

