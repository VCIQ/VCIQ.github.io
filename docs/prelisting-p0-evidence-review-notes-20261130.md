# P0 Financing Evidence Review Notes — 2026-11-30

Later evidence is recorded in the [three-event review packet](prelisting-p0-event-review-packet-20261130.md) and [source follow-up](prelisting-source-research-followup-20261130.md). ParkWorld's exact URL subsequently yielded a CI body snapshot; the May investor disclosure about 杉数 is not automatically linked to its November D-round claim. Earlier access failures below remain historical observations.

Status: research preparation only; not a reviewer decision, canonical event record, or Gold annotation.

Scope: seven unique article-source work items and three cross-media identity tasks for 杉数科技, 凌川科技, and 芯联动力. Repeated observations across crawler runs remain provenance records, not additional independent articles. Additional pages inspected on 2026-11-30 are supplemental research linked to these tasks; the historical machine-observation queue is preserved separately.

## Global handling rules

- Publication date is not the financing event date. Keep `eventDate` null unless a source explicitly states the transaction/closing date.
- Preserve each publisher's investor list as its own source claim. Do not union differing lists into an assumed complete investor roster.
- Distinguish new-round investors, explicitly named lead/co-lead investors, general participants, and existing shareholders adding capital.
- A company/investor announcement and media republication may establish a claim but do not automatically count as independent reporting.
- This note does not change any queue adjudication field. All decisions remain pending; Gold eligible remains false.

## 1. 杉数科技 — D轮，数亿元人民币

### Directly inspected evidence

1. [36氪快讯, 2026-11-23](https://www.36kr.com/newsflashes/4082182799250307): states that 杉数科技 announced completion of a several-hundred-million-RMB D round and names 国家绿色发展基金、上海集成电路产业投资基金、普陀资本. It does not allocate individual investor roles.
2. [中华网财经, 2026-11-24](https://finance.china.com/TMT/13004688/20261124/49902817.html): explicitly labels the source as 北京商报 and repeats the D-round claim and the same three investors. Treat this page as a Beijing Business Daily-sourced republication, not as a second independent source merely because it appears on another domain.
3. [证券之星, 2026-11-23](https://finance.stockstar.com/IG2026112300030631.shtml): present in the review queue; direct page inspection timed out in this review pass. Retain as pending evidence, not as verified support.
4. [ParkWorld, 2026-11-24](https://www.parkworld.net/post/8df4a195bd0f092): present in the review queue; page could not be retrieved in this review pass. Do not infer source independence or full article content from its title.
5. [Koocool event record, original URL](https://koocool.cn/event/11649), also inspected at its [www URL](https://www.koocool.cn/event/11649): displays 中银国际 as lead and 天任投资 as follow investor for the D round. Its own source link is the November 2026 TMTPost article below, while its cross-reference list mixes in older B- and C-round reports. Retain both URLs and this conflicting source claim; the displayed verification badge is not verification by this project.
6. [钛媒体, 2026-11-23](https://www.tmtpost.com/8214351.html): the article linked by Koocool supports the D round, several hundred million RMB, and 国家绿色发展基金、上海集成电路产业投资基金、普陀资本. It does not support assigning 中银国际 or 天任投资 to this round, or a lead/follow split for the three disclosed names.
7. [财新, 2021-06-10](https://other.caixin.com/2021-06-10/101725925.html): reports the June 9 announcement of a near-200-million-RMB C round led by 中银国际 with 天任投资 following. Koocool also links a [界面新闻 C-round report](https://www.jiemian.com/article/6216135.html) and a [36氪 older B-round report](https://www.36kr.com/p/975360477363716). This is concrete evidence for a suspected historical-round mix-up, not proof that either institution could never have participated again.
8. [科创板日报 / 财联社, 2026-11-24](https://api3.cls.cn/share/article/2542959?app=stib&os=android&sv=815): identifies the D-round subject as 杉数科技（上海）有限公司 and names the same three disclosed investors. A [普陀区政府 page, body dated 2026-07-27](https://www.shpt.gov.cn/tupianxinwen/20260729/971780.html) separately supports that company name; its 10亿元 figure is a project investment total, not this financing amount. Do not merge the Shanghai and historical Beijing legal entities without separate identity evidence.

### Provisional source-level conclusion

- Event claim: supported by direct text from 36氪, 钛媒体, 科创板日报, and a Beijing Business Daily-sourced republication. Issuer or round-investor original disclosure has not been established for this event in this review.
- Investor names supported by inspected direct text: 国家绿色发展基金、上海集成电路产业投资基金、普陀资本.
- Investor roles: unspecified in the inspected 36氪 and 中华网正文. Do not assign lead/follow roles.
- Conflicting candidates: 中银国际、天任投资 are supported for the 2021 C round. Their placement in the 2026 D-round aggregate is `unsupported_for_target_round`, with `historical_round_contamination_suspected` as a research finding. Preserve the original conflicting claim; do not promote these names or roles into the D-round roster. These labels are research recommendations, not signed queue decisions.
- Event date: not established; publication dates 2026-11-23 and 2026-11-24 must not be copied into `eventDate`.

## 2. 凌川科技 — B轮，10亿元人民币

### Directly inspected evidence

1. [华尔街见闻, 2026-11-04](https://wallstreetcn.com/articles/3785164): states that 凌川科技 announced a 10亿元 B round. It explicitly identifies 亦庄国投屹唐盛和基金、启明创投、朝晖资本 as joint leads; lists other participating institutions and industry investors; and separately says 顺禧基金、水木投资集团、九智资本 continued follow-on investment.
2. [启明创投 official portfolio news, 2026-11-04](https://www.qimingvc.com/cn/news/%E5%90%AF%E6%98%8E%E6%98%9F-%E5%BF%AB%E6%89%8B%E7%B3%BB%E8%8A%AF%E7%89%87%E5%85%AC%E5%8F%B8%E5%87%8C%E5%B7%9D%E7%A7%91%E6%8A%80%E5%AE%8C%E6%88%9010%E4%BA%BF%E5%85%83b%E8%BD%AE%E8%9E%8D%E8%B5%84%EF%BC%8C%E5%90%AF%E6%98%8E%E5%88%9B%E6%8A%95%E8%81%94%E5%90%88%E9%A2%86%E6%8A%95): confirms the 10亿元 B round and says Qiming was a joint lead. Its detailed investor paragraph names the same three joint leads, participating institutions, industry investors, and three existing-shareholder follow-ons.
3. [36氪硬氪, 2026-11-04](https://www.36kr.com/p/4054776980378758): an additional accessible media article with the same event, three joint leads, participating investors, and follow-on shareholders. It also gives a fuller list of participants than some shorter reports; separate accessibility does not establish source independence.
4. [新京报贝壳财经, 2026-11-05](https://www.bjnews.com.cn/detail/1793864353129735.html): reports the same 10亿元 B round and the same three joint leads, with a broad participant list and three existing shareholders continuing to invest.
5. [华兴证券 official transaction announcement, 2026-11-05](https://www.huajingsec.com/cn/news/newsdetail/4967.shtml): the financial adviser confirms the B round and 10亿元 amount. Its three joint leads are 亦庄国投屹唐盛和基金、启明创投、朝晖资本. Other disclosed institutions and industry investors are 国泰海通开元、华控投资、国寿长三角科创基金、北工投资、建信（北京）投资、沛坤资本、香港科技园创投基金、鼎晖百孚、金舵投资、厦门恒兴、铭时资本、石溪资本、龙芯创投、安徽文旅投. It separates existing-shareholder follow-ons 顺禧基金、水木投资集团、九智资本 from those groups. 华兴证券 is the adviser, not an investor on this evidence.
6. [北京经开区 government site / 亦城时报, 2026-11-09](https://kfqgw.beijing.gov.cn/cxyzkfq/yzal/202611/t20261109_4938448.html): explicitly identifies 北京凌川科技有限公司 as the company reporting the 10亿元 B round. It also supports the same three joint leads and three existing-shareholder follow-ons. This supports the financing subject's displayed legal name, not the legal vehicles behind investor brands.

### Provisional source-level conclusion

- Event claim and round/amount: strongly corroborated by company/investor-side publication and multiple directly accessible media articles.
- Joint leads supported: 亦庄国投屹唐盛和基金、启明创投、朝晖资本.
- Keep the following categories separate: named participating institutions; industry investors; existing-shareholder follow-ons 顺禧基金、水木投资集团、九智资本.
- The article also refers to a prior A+ round in June involving 啟赋资本、百度风投 and other parties. Those historical claims must not be merged into the November B-round list. An investor such as 朝晖资本 that also has explicit B-round support must not be dropped solely because it appears in the historical paragraph.
- Event date: no exact closing date established by the inspected pages. The cited publication dates include 2026-11-04, 2026-11-05, and 2026-11-09.
- Legal entity/fund-level resolution for investor labels remains pending; the displayed labels should not be treated as fully resolved legal entities.

## 3. 芯联动力 — C轮，近20亿元人民币

### Directly inspected evidence

1. [浙江省创新投资集团 / 浙江省产业基金, 2026-11-04](https://www.zjfh.cn/newsDetail_6_1410): investor-side official disclosure. It states that 芯联动力科技（绍兴）有限公司 completed a near-20亿元 C round, led by 中国移动链长基金, with 浪潮信息、元璟资本、中石化氢能基金、北方华创诺华资本、江丰电子、建信股权、中信金石 participating.
2. [中国证券报·中证网, 2026-11-02](https://www.cs.com.cn/ssgs/01/2026/11/02/detail_2026110210049164.html): reports that 芯联动力, described as a company controlled by 芯联集成, released the financing news on November 2. It describes a near-20亿元 C round led by 中国移动链长基金 and lists 浪潮信息、元璟资本、中石化氢能基金、北方华创诺华资本、江丰电子、建信股权、中信金石、中信证券、银河源汇.
3. [新浪财经 / 新浪科技, 2026-11-02](https://finance.sina.com.cn/tech/2026-11-02/doc-inixiuey2879252.shtml): reports the same event and lead investor. Its longer list additionally includes 常州星宇、凯辉基金、普超资本, alongside names also present in the other reports.
4. [投资界, 2026-11-02](https://news.pedaily.cn/202611/571179.shtml): reports the same near-20亿元 C round and a 20亿美元 valuation; its investor list is broadly consistent with the longer Sina list, including 常州星宇、凯辉基金、普超资本.
5. [长江产业投资集团, 2026-11-09](https://www.cjtouzi.com/xwzx/jtyw/202611/t20261109_35878.shtml): an official publication by a historical investor's group confirms the round and amount. Its longer list also includes 常州星宇、凯辉基金、普超资本、中信证券、银河源汇 and preserves 北方华创诺华资本 as one displayed label. It says 长江创投 invested in 2024; publication of this update does not establish a new C-round subscription by 长江创投 or 长江车百基金.

### Investor-list reconciliation

- Lead investor consistently named: 中国移动链长基金.
- Investor-side official source list: 浪潮信息、元璟资本、中石化氢能基金、北方华创诺华资本、江丰电子、建信股权、中信金石.
- 中证网 adds 中信证券、银河源汇 relative to the Zhejiang official page.
- 新浪 and 投资界 include 常州星宇、凯辉基金、普超资本, as well as the longer list.
- The later 长江产业投资集团 official publication provides additional source-level support for that longer list. It does not identify every subscribing legal vehicle or make source independence automatic.
- The Zhejiang page explicitly describes its 2024 A-round investment. It confirms a historical shareholder relationship, not a new C-round subscription by 浙江省产业基金.
- Shorter source lists use non-exhaustive wording. Omission alone is not a contradiction. Preserve 北方华创诺华资本 as the disclosed composite label rather than inferring two investors.
- Preserve these as source-specific claims. Do not take the union as a verified complete investor roster until the issuer or relevant investors provide primary evidence.
- Valuation of 20亿美元 appears in the 投资界 report; it is not the financing amount and must remain a separate field with source attribution.
- Event date: no exact closing date established; the cited reports' publication dates include 2026-11-02, 2026-11-04, and 2026-11-09.

## Reviewer actions still required

1. Inspect the unavailable 杉数科技 证券之星 and ParkWorld pages, and establish whether either is a republication or independent report.
2. Review the documented historical-round mix-up behind Koocool's 中银国际 and 天任投资 claims. Adopt or reject the proposed target-round exclusion through the normal human review layer; any new D-round evidence must be recorded separately.
3. Confirm the exact legal entities/fund vehicles behind the investor labels for all three events.
4. Record each article's relevance, tracked-company role, exact investor wording/role, source independence, and unresolved conflicts in the human review layer.
5. Keep event dates null unless a source explicitly states a transaction date.

This note is evidence preparation only. No reviewer, review timestamp, decision, canonical event ID, canonical investor ID, or Gold status is assigned here.

## Supplemental research: investment confirmation and label segmentation

- [Sinopec Capital, body dated 2026-11-23](https://capital.sinopec.com/capital/news/qyxw/2026/11/I1574348590204059648.shtml) confirms an investment in 芯联动力科技（绍兴）有限公司 through an unnamed fund under its platform. It does not disclose the round, amount, fund name, or closing date. The CMS footer separately shows 2026-11-26 07:43:33. This is first-party platform-side investment confirmation; the connection to the reported C round and the label 中石化氢能基金 remains unadjudicated.
- [中国基金报, 2026-11-02](https://www.chnfund.com/article/AR667b735b-a819-6546-38d4-3a24ad054aed) lists 北方华创 and 诺华资本 separately. Zhejiang/Changjiang official pages and the inspected Sina/PEDaily articles retain 北方华创诺华资本 as a composite label. Preserve this as `investor_label_segmentation_conflict`; it is a source-level wording difference, not automatically an extractor error. The investor count and actual subscribing vehicles remain unresolved.
- Original 杉数 Stockstar and ParkWorld URLs remained inaccessible in this pass. The separately indexed [Stockstar contributor page](https://x.stockstar.com/detail/20261123183445000039) and [ParkWorld uppercase-path variant](https://www.parkworld.net/Post/8df4a195bd0f092) are research leads, not verified replacements. Search-index overlap with TMTPost does not establish republication provenance.

The complete fixed queue now has a separate [60-source research preparation record](prelisting-source-research-preparation-20261130.md). It preserves all original task IDs and URLs, records accessible and inaccessible sources, and leaves all 63 human decisions and Gold status unchanged.

