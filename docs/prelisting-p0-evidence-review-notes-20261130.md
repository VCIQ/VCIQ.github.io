# P0 Financing Evidence Review Notes — 2026-11-30

Status: research preparation only; not a reviewer decision, canonical event record, or Gold annotation.

Scope: seven unique article-source work items and three cross-media identity tasks for 杉数科技, 凌川科技, and 芯联动力. Repeated observations across crawler runs remain provenance records, not additional independent articles.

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
5. [Koocool event record](https://koocool.cn/event/11649): the supplemental comparison records a conflicting claim naming 中银国际 as lead and 天任投资 as follow investor. The page does not provide a verifiable original disclosure in the captured evidence. Keep both names as conflict candidates; do not add them to the confirmed source-supported set.

### Provisional source-level conclusion

- Event claim: supported by direct article text from 36氪 and a Beijing Business Daily-sourced republication.
- Investor names supported by inspected direct text: 国家绿色发展基金、上海集成电路产业投资基金、普陀资本.
- Investor roles: unspecified in the inspected 36氪 and 中华网正文. Do not assign lead/follow roles.
- Conflicting candidates: 中银国际、天任投资 remain unresolved pending primary or directly attributable evidence.
- Event date: not established; publication dates 2026-11-23 and 2026-11-24 must not be copied into `eventDate`.

## 2. 凌川科技 — B轮，10亿元人民币

### Directly inspected evidence

1. [华尔街见闻, 2026-11-04](https://wallstreetcn.com/articles/3785164): states that 凌川科技 announced a 10亿元 B round. It explicitly identifies 亦庄国投屹唐盛和基金、启明创投、朝晖资本 as joint leads; lists other participating institutions and industry investors; and separately says 顺禧基金、水木投资集团、九智资本 continued follow-on investment.
2. [启明创投 official portfolio news, 2026-11-04](https://www.qimingvc.com/cn/news/%E5%90%AF%E6%98%8E%E6%98%9F-%E5%BF%AB%E6%89%8B%E7%B3%BB%E8%8A%AF%E7%89%87%E5%85%AC%E5%8F%B8%E5%87%8C%E5%B7%9D%E7%A7%91%E6%8A%80%E5%AE%8C%E6%88%9010%E4%BA%BF%E5%85%83b%E8%BD%AE%E8%9E%8D%E8%B5%84%EF%BC%8C%E5%90%AF%E6%98%8E%E5%88%9B%E6%8A%95%E8%81%94%E5%90%88%E9%A2%86%E6%8A%95): confirms the 10亿元 B round and says Qiming was a joint lead. Its detailed investor paragraph names the same three joint leads, participating institutions, industry investors, and three existing-shareholder follow-ons.
3. [36氪硬氪, 2026-11-04](https://www.36kr.com/p/4054776980378758): independently accessible media article with the same event, three joint leads, participating investors, and follow-on shareholders. It also gives a fuller list of participants than some shorter reports.
4. [新京报贝壳财经, 2026-11-05](https://www.bjnews.com.cn/detail/1793864353129735.html): reports the same 10亿元 B round and the same three joint leads, with a broad participant list and three existing shareholders continuing to invest.

### Provisional source-level conclusion

- Event claim and round/amount: strongly corroborated by company/investor-side publication and multiple directly accessible media articles.
- Joint leads supported: 亦庄国投屹唐盛和基金、启明创投、朝晖资本.
- Keep the following categories separate: named participating institutions; industry investors; existing-shareholder follow-ons 顺禧基金、水木投资集团、九智资本.
- The article also refers to a prior A+ round in June involving 啟赋资本 and other parties. Those investors must not be merged into the November B-round list.
- Event date: no exact closing date established by the inspected pages. The publication dates are 2026-11-04 and 2026-11-05.
- Legal entity/fund-level resolution for investor labels remains pending; the displayed labels should not be treated as fully resolved legal entities.

## 3. 芯联动力 — C轮，近20亿元人民币

### Directly inspected evidence

1. [浙江省创新投资集团 / 浙江省产业基金, 2026-11-04](https://www.zjfh.cn/newsDetail_6_1410): investor-side official disclosure. It states that 芯联动力科技（绍兴）有限公司 completed a near-20亿元 C round, led by 中国移动链长基金, with 浪潮信息、元璟资本、中石化氢能基金、北方华创诺华资本、江丰电子、建信股权、中信金石 participating.
2. [中国证券报·中证网, 2026-11-02](https://www.cs.com.cn/ssgs/01/2026/11/02/detail_2026110210049164.html): states that 芯联集成 announced the near-20亿元 C round, led by 中国移动链长基金; its list includes 浪潮信息、元璟资本、中石化氢能基金、北方华创诺华资本、江丰电子、建信股权、中信金石、中信证券、银河源汇.
3. [新浪财经 / 新浪科技, 2026-11-02](https://finance.sina.com.cn/tech/2026-11-02/doc-inixiuey2879252.shtml): reports the same event and lead investor. Its longer list additionally includes 常州星宇、凯辉基金、普超资本, alongside names also present in the other reports.
4. [投资界, 2026-11-02](https://news.pedaily.cn/202611/571179.shtml): reports the same near-20亿元 C round and a 20亿美元 valuation; its investor list is broadly consistent with the longer Sina list, including 常州星宇、凯辉基金、普超资本.

### Investor-list reconciliation

- Lead investor consistently named: 中国移动链长基金.
- Investor-side official source list: 浪潮信息、元璟资本、中石化氢能基金、北方华创诺华资本、江丰电子、建信股权、中信金石.
- 中证网 adds 中信证券、银河源汇 relative to the Zhejiang official page.
- 新浪 and 投资界 include 常州星宇、凯辉基金、普超资本, as well as the longer list.
- Preserve these as source-specific claims. Do not take the union as a verified complete investor roster until the issuer or relevant investors provide primary evidence.
- Valuation of 20亿美元 appears in the 投资界 report; it is not the financing amount and must remain a separate field with source attribution.
- Event date: no exact closing date established; the reports' publication dates are 2026-11-02 and 2026-11-04.

## Reviewer actions still required

1. Inspect the unavailable 杉数科技 证券之星 and ParkWorld pages, and establish whether either is a republication or independent report.
2. Verify the Koocool-only 中银国际 and 天任投资 claims against an issuer, investor, or original media disclosure.
3. Confirm the exact legal entities/fund vehicles behind the investor labels for all three events.
4. Record each article's relevance, tracked-company role, exact investor wording/role, source independence, and unresolved conflicts in the human review layer.
5. Keep event dates null unless a source explicitly states a transaction date.

This note is evidence preparation only. No reviewer, review timestamp, decision, canonical event ID, canonical investor ID, or Gold status is assigned here.
