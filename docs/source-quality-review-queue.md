# 信源人工质量抽样队列

周期：`2026-12`；信源健康快照：`2026-12-01T15:39:59+00:00`。

目标为每个来源累计 **20** 条人工审查记录。当前有 **3** 个来源已具备足量候选，**1048** 个来源仍缺少可审记录。

## 审核规则

1. 只按本页给出的 record ID 与原始 URL 审核，不用名称相似度自行补归属。
2. 对每个来源最多审核 `reviewNeeded` 条；若已人工审核过某条，不要重复计数。
3. 完成后仍将汇总结果写入现有 `config/source_quality_reviews.json`，不改 schema。
4. 在该 review 的 `notes` 中记录 `sampleDigest=<值>`，以便从 Git 历史追溯本次具体样本。

| 来源 | 等级 | 已审/目标 | 还需 | 可用记录 | 队列状态 | sampleDigest |
|---|---|---:|---:|---:|---|---|
| Yahoo奇摩 | C | 0/20 | 20 | 20 | 可审核 | `73695d5c92e4c19b` |
| 媒体报道 · 新浪 · 新浪财经 | C | 0/20 | 20 | 20 | 可审核 | `9a6440080d7d828a` |
| 媒体报道 · 新浪 · 新浪财经 | C | 0/20 | 20 | 20 | 可审核 | `72429465985e86be` |
| 上海证券交易所 | A | 0/20 | 20 | 1 | 记录不足 | `09e71bb6e39f1bd3` |
| 深圳证券交易所 | A | 0/20 | 20 | 0 | 记录不足 | `79d81b93ce9ef8d8` |
| 美国证券交易委员会 SEC | A | 0/20 | 20 | 0 | 记录不足 | `630e8adb9e4fccb2` |
| Alibaba Group 官方动态 | B | 0/20 | 20 | 1 | 记录不足 | `bd31876b402e4a92` |
| Alibaba Group 官方网站 | B | 0/20 | 20 | 0 | 记录不足 | `f048d2b6eefe7a58` |
| AliExpress 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `14f3db6314bc0885` |
| AliExpress 官方网站 | B | 0/20 | 20 | 7 | 记录不足 | `16edd8cbefbf3c61` |
| Allen Institute 官方动态 | B | 0/20 | 20 | 1 | 记录不足 | `0f2644007fbf6c9a` |
| AMD Newsroom | B | 0/20 | 20 | 16 | 记录不足 | `78b9411f17ff835a` |
| AMD 官方动态 | B | 0/20 | 20 | 4 | 记录不足 | `ef557ed2800eacad` |
| Andrej Karpathy | B | 0/20 | 20 | 0 | 记录不足 | `94a6b44aa75d287b` |
| Anduril Industries 官方动态 | B | 0/20 | 20 | 4 | 记录不足 | `3542e8436d20cd61` |
| Anthropic | B | 0/20 | 20 | 6 | 记录不足 | `ec0f7993d3118a7e` |
| Anthropic | B | 0/20 | 20 | 5 | 记录不足 | `515c7e949e1c4bbb` |
| Anthropic 官方动态 | B | 0/20 | 20 | 4 | 记录不足 | `e7fef0d0ff520dec` |
| arXiv · Core AI companies | B | 0/20 | 20 | 8 | 记录不足 | `0ef5c2a271e4fafc` |
| ASML 官方动态 | B | 0/20 | 20 | 4 | 记录不足 | `95fe4ed77593666e` |
| Aurora Innovation 官方动态 | B | 0/20 | 20 | 3 | 记录不足 | `541ebd8b16d16f7a` |
| Axiom Space 官方动态 | B | 0/20 | 20 | 4 | 记录不足 | `121a5231de2cee27` |
| Cartesia 官方动态 | B | 0/20 | 20 | 6 | 记录不足 | `7f08ea2f21f64c21` |
| CATL | B | 0/20 | 20 | 4 | 记录不足 | `33f09cd2e69774c9` |
| Cerebras Systems | B | 0/20 | 20 | 0 | 记录不足 | `77b30b8a88051252` |
| Cerebras Systems · 官方网站 | B | 0/20 | 20 | 0 | 记录不足 | `577856b2048b3f6d` |
| Cerebras Systems · 官方网站 | B | 0/20 | 20 | 0 | 记录不足 | `7b41847bd48a261e` |
| Cerebras Systems · 官方网站 | B | 0/20 | 20 | 0 | 记录不足 | `d12a01499bac284c` |
| Cerebras Systems 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `4eaa13e5dfbed84c` |
| Commonwealth Fusion Systems 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `22309084a7a95cff` |
| Coursera 官方动态 | B | 0/20 | 20 | 2 | 记录不足 | `77ecda990ee3a78b` |
| Databricks 官方动态 | B | 0/20 | 20 | 1 | 记录不足 | `609c3ff8e611bcc3` |
| DeepSeek | B | 0/20 | 20 | 0 | 记录不足 | `6f7ac1823da81d2e` |
| DeepSeek 官方动态 | B | 0/20 | 20 | 4 | 记录不足 | `803bf3d356a488ee` |
| Demis Hassabis | B | 0/20 | 20 | 1 | 记录不足 | `4d2e31334ad43067` |
| EHang 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `3fe6feefeb0c26b9` |
| EHang 官方网站 | B | 0/20 | 20 | 1 | 记录不足 | `a72808719518162f` |
| Figure AI | B | 0/20 | 20 | 0 | 记录不足 | `889393fb69a5b305` |
| Figure AI 官方动态 | B | 0/20 | 20 | 4 | 记录不足 | `b4e1609ddf650d93` |
| Form Energy 官方动态 | B | 0/20 | 20 | 4 | 记录不足 | `3ab717f3d8655282` |
| Founders Fund · 核心团队页 | B | 0/20 | 20 | 0 | 记录不足 | `72a885255cad56d1` |
| Geo Group 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `f29336d173e8285b` |
| Glean 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `8955a0c76b81e41a` |
| Google AI | B | 0/20 | 20 | 9 | 记录不足 | `9bb133742065d54d` |
| Google DeepMind | B | 0/20 | 20 | 10 | 记录不足 | `4131bcd9f8e9eab8` |
| Google DeepMind | B | 0/20 | 20 | 1 | 记录不足 | `7777ea81af000d2a` |
| Google DeepMind | B | 0/20 | 20 | 5 | 记录不足 | `a555281f4d6a48cd` |
| Google 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `d3ab2de1f60c4c51` |
| Google 官方动态 | B | 0/20 | 20 | 5 | 记录不足 | `322abb8550ce640f` |
| Google 官方网站 | B | 0/20 | 20 | 2 | 记录不足 | `2cc5544e3a0e4709` |
| Groq 官方动态 | B | 0/20 | 20 | 4 | 记录不足 | `cba6fb32c971d9cb` |
| Harvey 官方动态 | B | 0/20 | 20 | 4 | 记录不足 | `ac38960a7997afa5` |
| Helion Energy 官方动态 | B | 0/20 | 20 | 4 | 记录不足 | `0b63326de6cb5811` |
| Horizon3 官方动态 | B | 0/20 | 20 | 5 | 记录不足 | `83754975e3ab2191` |
| Intuitive Surgical 官方动态 | B | 0/20 | 20 | 3 | 记录不足 | `0abca96755e4810f` |
| Intuitive Surgical 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `1e06cd2cdc62f1aa` |
| Intuitive Surgical 官方网站 | B | 0/20 | 20 | 1 | 记录不足 | `8fc8c461785181ec` |
| IonQ | B | 0/20 | 20 | 6 | 记录不足 | `85c62de8ac4546ab` |
| IonQ 官方动态 | B | 0/20 | 20 | 4 | 记录不足 | `da8991d1b950d9c1` |
| Joby Aviation 官方动态 | B | 0/20 | 20 | 4 | 记录不足 | `2549be01b58b2c74` |
| Kleiner Perkins · 核心团队页 | B | 0/20 | 20 | 0 | 记录不足 | `f7fee307e61af721` |
| Lazada 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `38e572c3a964fe5b` |
| Lazada 官方网站 | B | 0/20 | 20 | 1 | 记录不足 | `1a04dbf8f639caa6` |
| Lightspeed Venture Partners · 核心团队页 | B | 0/20 | 20 | 0 | 记录不足 | `98cff7d33f01cce9` |
| Manifold Bio 官方动态 | B | 0/20 | 20 | 1 | 记录不足 | `966ef5f3a286c540` |
| MiniMax | B | 0/20 | 20 | 0 | 记录不足 | `e1517be14d06cdb7` |
| MiniMax 官方动态 | B | 0/20 | 20 | 4 | 记录不足 | `2c6f1b086ea0ee14` |
| Mobileye 官方动态 | B | 0/20 | 20 | 4 | 记录不足 | `666c7798b92461ac` |
| Modular 官方动态 | B | 0/20 | 20 | 6 | 记录不足 | `65d7d6788608d346` |
| OLIX 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `704b8c63d3e81641` |
| Omilia 官方动态 | B | 0/20 | 20 | 6 | 记录不足 | `a5424a8a907326cf` |
| OpenAI | B | 0/20 | 20 | 4 | 记录不足 | `c1920119b7cdfc54` |
| OpenAI | B | 0/20 | 20 | 5 | 记录不足 | `5b79446628f89c38` |
| OpenAI 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `8f83eab02e36d396` |
| OpenAI 官方新闻 | B | 0/20 | 20 | 16 | 记录不足 | `5afe27ec4b91f224` |
| Perplexity 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `ff22b92ab74ddce8` |
| Pony.ai Investor Relations | B | 0/20 | 20 | 7 | 记录不足 | `dbedf91ebb7f846a` |
| PR Newswire Consumer Technology | B | 0/20 | 20 | 6 | 记录不足 | `130586a184a12d29` |
| PsiQuantum 官方动态 | B | 0/20 | 20 | 4 | 记录不足 | `7b3da8f304a50308` |
| Reach Capital 官方动态 | B | 0/20 | 20 | 6 | 记录不足 | `f66cc7cbebabac03` |
| Recursion Pharmaceuticals 官方动态 | B | 0/20 | 20 | 4 | 记录不足 | `24716ff8c6ee157a` |
| Redwood Materials 官方动态 | B | 0/20 | 20 | 4 | 记录不足 | `99f94b286b25962b` |
| Relativity Space 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `29c381de752e380f` |
| Rigetti Computing 官方动态 | B | 0/20 | 20 | 3 | 记录不足 | `1bb80673d9fe1115` |
| Rocket Lab Investor Relations | B | 0/20 | 20 | 10 | 记录不足 | `41da5b0826d3d798` |
| Rocket Lab 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `77724e934eaa73a4` |
| SambaNova Systems 官方动态 | B | 0/20 | 20 | 4 | 记录不足 | `625cf1bc38c5c508` |
| Scale AI | B | 0/20 | 20 | 0 | 记录不足 | `59c5204e6b81208b` |
| Scale AI 官方动态 | B | 0/20 | 20 | 4 | 记录不足 | `8c779a20b6ea6a27` |
| Shield AI 官方动态 | B | 0/20 | 20 | 4 | 记录不足 | `cb7d1c79ea7a5920` |
| Shopify 官方动态 | B | 0/20 | 20 | 4 | 记录不足 | `f2fdedcdb46f85b5` |
| Shopify 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `c5de1fb0e02dc3a7` |
| Shopify 官方网站 | B | 0/20 | 20 | 0 | 记录不足 | `2ddbee055a110ae8` |
| Sierra 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `d4f3869695b488d4` |
| SpaceX | B | 0/20 | 20 | 0 | 记录不足 | `e78bdebae031095b` |
| SpaceX 官方动态 | B | 0/20 | 20 | 2 | 记录不足 | `2ee599802d278cc1` |
| Tempus AI 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `a6111d51beea3380` |
| The Washington Post | B | 0/20 | 20 | 10 | 记录不足 | `6875eba7ffcf8911` |
| The Washington Post | B | 0/20 | 20 | 0 | 记录不足 | `f7efb455dec04697` |
| Upstage 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `eaf4eef74aaa21d1` |

这里只展示前 100 个来源；完整队列见 JSON 文件。

## Yahoo奇摩

`sourceId=user-source-source-yahoo-2` · 还需审核 `20` 条 · `sampleDigest=73695d5c92e4c19b`

1. **OpenAI 模型失控駭入他廠 AI 自查卻陷信任危機**
   - `article` · `user-source-source-yahoo-2-f3d07f091319c540` · 2026-08-28 · OpenAI
   - https://tw.stock.yahoo.com/news/openai-%E6%A8%A1%E5%9E%8B%E5%A4%B1%E6%8E%A7%E9%A7%AD%E5%85%A5%E4%BB%96%E5%BB%A0-ai-%E8%87%AA%E6%9F%A5%E5%8D%BB%E9%99%B7%E4%BF%A1%E4%BB%BB%E5%8D%B1%E6%A9%9F-020416414.html
2. **派拓網路示警：AI顛覆資安攻防，攻擊者效率驟升十倍**
   - `article` · `user-source-source-yahoo-2-ee746c06c347795e` · 2026-08-28 · 科技产业
   - https://tw.stock.yahoo.com/news/%E6%B4%BE%E6%8B%93%E7%B6%B2%E8%B7%AF%E7%A4%BA%E8%AD%A6-ai%E9%A1%9B%E8%A6%86%E8%B3%87%E5%AE%89%E6%94%BB%E9%98%B2-%E6%94%BB%E6%93%8A%E8%80%85%E6%95%88%E7%8E%87%E9%A9%9F%E5%8D%87%E5%8D%81%E5%80%8D-000636804.html
3. **輝達、Salesforce財報亮眼 AI商機助科技股領漲華爾街**
   - `article` · `user-source-source-yahoo-2-dc58a74cbe3f05d0` · 2026-08-28 · 科技产业
   - https://tw.stock.yahoo.com/news/%E8%BC%9D%E9%81%94-salesforce%E8%B2%A1%E5%A0%B1%E4%BA%AE%E7%9C%BC-ai%E5%95%86%E6%A9%9F%E5%8A%A9%E7%A7%91%E6%8A%80%E8%82%A1%E9%A0%98%E6%BC%B2%E8%8F%AF%E7%88%BE%E8%A1%97-012114559.html
4. **景氣燈號7月續亮紅燈！AI熱潮、電子旺季加持，「連9紅」追平2021年紀錄穩了？**
   - `article` · `user-source-source-yahoo-2-db9ffca4caba7f24` · 2026-08-28 · 科技产业
   - https://tw.news.yahoo.com/%E6%99%AF%E6%B0%A3%E7%87%88%E8%99%9F7%E6%9C%88%E7%BA%8C%E4%BA%AE%E7%B4%85%E7%87%88-ai%E7%86%B1%E6%BD%AE-%E9%9B%BB%E5%AD%90%E6%97%BA%E5%AD%A3%E5%8A%A0%E6%8C%81-%E9%80%A39%E7%B4%85-%E8%BF%BD%E5%B9%B32021%E5%B9%B4%E7%B4%80%E9%8C%84%E7%A9%A9%E4%BA%86-060001564.html
5. **《時代》雜誌公布百大 AI 影響力人士 聚焦基礎建設與倫理挑戰**
   - `article` · `user-source-source-yahoo-2-db8bb82c37f6e1db` · 2026-08-28 · 科技产业
   - https://tw.stock.yahoo.com/news/%E6%99%82%E4%BB%A3-%E9%9B%9C%E8%AA%8C%E5%85%AC%E5%B8%83%E7%99%BE%E5%A4%A7-ai-%E5%BD%B1%E9%9F%BF%E5%8A%9B%E4%BA%BA%E5%A3%AB-%E8%81%9A%E7%84%A6%E5%9F%BA%E7%A4%8E%E5%BB%BA%E8%A8%AD%E8%88%87%E5%80%AB%E7%90%86%E6%8C%91%E6%88%B0-132119267.html
6. **Alphabet市值狂瀉7000億美元 AI戰略受質疑引投資人不安**
   - `article` · `user-source-source-yahoo-2-d89dafdfd6ec6e4a` · 2026-08-28 · 科技产业
   - https://tw.stock.yahoo.com/news/alphabet%E5%B8%82%E5%80%BC%E7%8B%82%E7%80%897000%E5%84%84%E7%BE%8E%E5%85%83-ai%E6%88%B0%E7%95%A5%E5%8F%97%E8%B3%AA%E7%96%91%E5%BC%95%E6%8A%95%E8%B3%87%E4%BA%BA%E4%B8%8D%E5%AE%89-003512633.html
7. **盧秀燕講總統府棄單副手查AI喊「中性名詞」綠議員也找AI反擊**
   - `article` · `user-source-source-yahoo-2-d680e028849d59a9` · 2026-08-28 · 科技产业
   - https://tw.news.yahoo.com/%E7%9B%A7%E7%A7%80%E7%87%95%E8%AC%9B%E7%B8%BD%E7%B5%B1%E5%BA%9C%E6%A3%84%E5%96%AE%E5%89%AF%E6%89%8B%E6%9F%A5ai%E5%96%8A-%E4%B8%AD%E6%80%A7%E5%90%8D%E8%A9%9E-%E7%B6%A0%E8%AD%B0%E5%93%A1%E4%B9%9F%E6%89%BEai%E5%8F%8D%E6%93%8A-055100387.html
8. **三星高層揭AI瓶頸：轉向記憶體運算與先進封裝成關鍵**
   - `article` · `user-source-source-yahoo-2-ccc554eb1ee61669` · 2026-08-28 · 科技产业
   - https://tw.stock.yahoo.com/news/%E4%B8%89%E6%98%9F%E9%AB%98%E5%B1%A4%E6%8F%ADai%E7%93%B6%E9%A0%B8-%E8%BD%89%E5%90%91%E8%A8%98%E6%86%B6%E9%AB%94%E9%81%8B%E7%AE%97%E8%88%87%E5%85%88%E9%80%B2%E5%B0%81%E8%A3%9D%E6%88%90%E9%97%9C%E9%8D%B5-020632215.html
9. **吸25家科技巨頭進駐！亞灣2.0拚出百億產值 AI主題館高雄登場**
   - `article` · `user-source-source-yahoo-2-cb87dc2ca30f879b` · 2026-08-28 · 科技产业
   - https://tw.news.yahoo.com/%E5%90%B825%E5%AE%B6%E7%A7%91%E6%8A%80%E5%B7%A8%E9%A0%AD%E9%80%B2%E9%A7%90-%E4%BA%9E%E7%81%A32-0%E6%8B%9A%E5%87%BA%E7%99%BE%E5%84%84%E7%94%A2%E5%80%BC-ai%E4%B8%BB%E9%A1%8C%E9%A4%A8%E9%AB%98%E9%9B%84%E7%99%BB%E5%A0%B4-145600569.html
10. **宏于電機加速AI能源布局 電力雲導入SaaS訂閱制服務**
   - `article` · `user-source-source-yahoo-2-c6844af61d930cf6` · 2026-08-28 · 科技产业
   - https://tw.stock.yahoo.com/news/%E5%AE%8F%E4%BA%8E%E9%9B%BB%E6%A9%9F%E5%8A%A0%E9%80%9Fai%E8%83%BD%E6%BA%90%E5%B8%83%E5%B1%80-%E9%9B%BB%E5%8A%9B%E9%9B%B2%E5%B0%8E%E5%85%A5saas%E8%A8%82%E9%96%B1%E5%88%B6%E6%9C%8D%E5%8B%99-060223973.html
11. **谷歌升級 Gemini Omni 1.1 Flash AI模型 影片生成更流暢高效**
   - `article` · `user-source-source-yahoo-2-b92e696981d57cec` · 2026-08-28 · 科技产业
   - https://tw.stock.yahoo.com/news/%E8%B0%B7%E6%AD%8C%E5%8D%87%E7%B4%9A-gemini-omni-1-1-015736291.html
12. **馬光攜手友達耘康讓AI學會「看舌頭」**
   - `article` · `user-source-source-yahoo-2-b41882ddd0de327d` · 2026-08-28 · 科技产业
   - https://tw.news.yahoo.com/%E9%A6%AC%E5%85%89%E6%94%9C%E6%89%8B%E5%8F%8B%E9%81%94%E8%80%98%E5%BA%B7%E8%AE%93ai%E5%AD%B8%E6%9C%83-%E7%9C%8B%E8%88%8C%E9%A0%AD-075815713.html
13. **AI無人機蜂群抗電子戰干擾 獲自主偵追鎖定能力**
   - `article` · `user-source-source-yahoo-2-b3adbd3538fcf8d5` · 2026-08-28 · 科技产业
   - https://tw.stock.yahoo.com/news/ai%E7%84%A1%E4%BA%BA%E6%A9%9F%E8%9C%82%E7%BE%A4%E6%8A%97%E9%9B%BB%E5%AD%90%E6%88%B0%E5%B9%B2%E6%93%BE-%E7%8D%B2%E8%87%AA%E4%B8%BB%E5%81%B5%E8%BF%BD%E9%8E%96%E5%AE%9A%E8%83%BD%E5%8A%9B-121850974.html
14. **AI浪潮五階段演進：從聊天機器人邁向實體智慧應用**
   - `article` · `user-source-source-yahoo-2-aa0943c614615e99` · 2026-08-28 · 科技产业
   - https://tw.stock.yahoo.com/news/ai%E6%B5%AA%E6%BD%AE%E4%BA%94%E9%9A%8E%E6%AE%B5%E6%BC%94%E9%80%B2-%E5%BE%9E%E8%81%8A%E5%A4%A9%E6%A9%9F%E5%99%A8%E4%BA%BA%E9%82%81%E5%90%91%E5%AF%A6%E9%AB%94%E6%99%BA%E6%85%A7%E6%87%89%E7%94%A8-131030824.html
15. **蕭敬騰沉迷AI短劇「付費解鎖就棄劇」 Summer驚問：那帳單上是什麼？**
   - `article` · `user-source-source-yahoo-2-a5993804172478d5` · 2026-08-28 · 科技产业
   - https://tw.news.yahoo.com/%E8%95%AD%E6%95%AC%E9%A8%B0%E6%B2%89%E8%BF%B7ai%E7%9F%AD%E5%8A%87%E3%80%8C%E4%BB%98%E8%B2%BB%E8%A7%A3%E9%8E%96%E5%B0%B1%E6%A3%84%E5%8A%87%E3%80%8D-summer%E9%A9%9A%E5%95%8F%EF%BC%9A%E9%82%A3%E5%B8%B3%E5%96%AE%E4%B8%8A%E6%98%AF%E4%BB%80%E9%BA%BC%EF%BC%9F-101357531.html
16. **日本半導體隱形功臣：設備與材料稱霸前、後段製程，穩居AI供應鏈要角**
   - `article` · `user-source-source-yahoo-2-a45d500a44f73df7` · 2026-08-28 · 科技产业
   - https://tw.stock.yahoo.com/news/%E6%97%A5%E6%9C%AC%E5%8D%8A%E5%B0%8E%E9%AB%94%E9%9A%B1%E5%BD%A2%E5%8A%9F%E8%87%A3-%E8%A8%AD%E5%82%99%E8%88%87%E6%9D%90%E6%96%99%E7%A8%B1%E9%9C%B8%E5%89%8D-%E5%BE%8C%E6%AE%B5%E8%A3%BD%E7%A8%8B-%E7%A9%A9%E5%B1%85ai%E4%BE%9B%E6%87%89%E9%8F%88%E8%A6%81%E8%A7%92-102020602.html
17. **16億差點砸出去！孫宇晨曝拒給景甜關鍵 AI「一句話」成翻臉導火線**
   - `article` · `user-source-source-yahoo-2-965fa8d9b1a32a4e` · 2026-08-28 · 科技产业
   - https://tw.news.yahoo.com/16%E5%84%84%E5%B7%AE%E9%BB%9E%E7%A0%B8%E5%87%BA%E5%8E%BB-%E5%AD%AB%E5%AE%87%E6%99%A8%E6%9B%9D%E6%8B%92%E7%B5%A6%E6%99%AF%E7%94%9C%E9%97%9C%E9%8D%B5-ai-%E5%8F%A5%E8%A9%B1-%E6%88%90%E7%BF%BB%E8%87%89%E5%B0%8E%E7%81%AB%E7%B7%9A-053600108.html
18. **AI紅利燒到哪？大摩上修台灣GDP至11.6% 「這檔」年化配息17%吸睛**
   - `article` · `user-source-source-yahoo-2-959cddc66fda19e9` · 2026-08-28 · 科技产业
   - https://tw.stock.yahoo.com/news/ai%E7%B4%85%E5%88%A9%E7%87%92%E5%88%B0%E5%93%AA-%E5%A4%A7%E6%91%A9%E4%B8%8A%E4%BF%AE%E5%8F%B0%E7%81%A3gdp%E8%87%B311-6-%E9%80%99%E6%AA%94-%E5%B9%B4%E5%8C%96%E9%85%8D%E6%81%AF17-040500432.html
19. **經濟部產業技術司31項創新科技大南方登場 AI落地百工百業 科技驅動中南部產業升級**
   - `article` · `user-source-source-yahoo-2-85786ca1fb5bcf35` · 2026-08-28 · 科技产业
   - https://tw.news.yahoo.com/%E7%B6%93%E6%BF%9F%E9%83%A8%E7%94%A2%E6%A5%AD%E6%8A%80%E8%A1%93%E5%8F%B831%E9%A0%85%E5%89%B5%E6%96%B0%E7%A7%91%E6%8A%80%E5%A4%A7%E5%8D%97%E6%96%B9%E7%99%BB%E5%A0%B4-ai%E8%90%BD%E5%9C%B0%E7%99%BE%E5%B7%A5%E7%99%BE%E6%A5%AD-%E7%A7%91%E6%8A%80%E9%A9%85%E5%8B%95%E4%B8%AD%E5%8D%97%E9%83%A8%E7%94%A2%E6%A5%AD%E5%8D%87%E7%B4%9A-112050552.html
20. **大南方新創展登場 產發署30項科技秀亞灣AI落地實力**
   - `article` · `user-source-source-yahoo-2-603b9fda2c3c5adc` · 2026-08-28 · 科技产业
   - https://tw.stock.yahoo.com/news/%E5%A4%A7%E5%8D%97%E6%96%B9%E6%96%B0%E5%89%B5%E5%B1%95%E7%99%BB%E5%A0%B4-%E7%94%A2%E7%99%BC%E7%BD%B230%E9%A0%85%E7%A7%91%E6%8A%80%E7%A7%80%E4%BA%9E%E7%81%A3ai%E8%90%BD%E5%9C%B0%E5%AF%A6%E5%8A%9B-123907783.html

## 媒体报道 · 新浪 · 新浪财经

`sourceId=user-source-source-manual-a65b25bc6a065091` · 还需审核 `20` 条 · `sampleDigest=9a6440080d7d828a`

1. **智能驾驶汽车扎堆上新，买车前这些坑要先想清楚**
   - `article` · `user-source-source-manual-a65b25bc6a065091-f7ef08916c9d4e3b` · 2026-08-28 · 科技产业
   - https://finance.sina.com.cn/consume/xiaofei/2026-08-28/doc-inipvrtz5694076.shtml
2. **渤海汽车：上半年亏损309万元 同比下降101.02%**
   - `article` · `user-source-source-manual-a65b25bc6a065091-bbba88bbf1cacf29` · 2026-08-28 · 科技产业
   - https://finance.sina.com.cn/stock/zqgd/2026-08-28/doc-inipwtfp5825649.shtml
3. **告别“草莽时代”：工信部重拳整治汽车质量，专家：明年新车上市数量将少于今年**
   - `article` · `user-source-source-manual-a65b25bc6a065091-a4e11029ef131e7d` · 2026-08-28 · 科技产业
   - https://finance.sina.com.cn/stock/wbstock/2026-08-28/doc-inipvmnh0322182.shtml
4. **上海丽人丽妆化妆品股份有限公司关于公司为子公司及公司子公司之间8月担保实施进展公告**
   - `article` · `user-source-source-manual-a65b25bc6a065091-9eab12ac40473534` · 2026-08-28 · 科技产业
   - https://finance.sina.com.cn/roll/2026-08-28/doc-inipuywn0487528.shtml
5. **长城汽车半年报：出海不只是一本收入账**
   - `article` · `user-source-source-manual-a65b25bc6a065091-938dcc8d62d8f000` · 2026-08-28 · 科技产业
   - https://finance.sina.com.cn/roll/2026-08-28/doc-inipvvzx5682563.shtml
6. **理想汽车公布新一代MEGA产品细节 9月2日开放定购**
   - `article` · `user-source-source-manual-a65b25bc6a065091-8f5d20921ca4fc2e` · 2026-08-28 · 科技产业
   - https://finance.sina.com.cn/stock/relnews/hk/2026-08-28/doc-inipwnxr5808484.shtml
7. **上海盛剑科技股份有限公司2026年半年度报告摘要**
   - `article` · `user-source-source-manual-a65b25bc6a065091-54366c74b64e51a1` · 2026-08-28 · 科技产业
   - https://finance.sina.com.cn/roll/2026-08-28/doc-inipuywi5806916.shtml
8. **四部门联合开展汽车产品质量专项整治 非理性竞争问题反映多的企业将被重点检查**
   - `article` · `user-source-source-manual-a65b25bc6a065091-41da275cf57d3520` · 2026-08-28 · 科技产业
   - https://finance.sina.com.cn/chanjing/cyxw/2026-08-28/doc-inipvmmz4783124.shtml
9. **零跑汽车上半年成绩单出炉：规模快速扩张 海外市场成核心增量**
   - `article` · `user-source-source-manual-a65b25bc6a065091-3d471579ac032878` · 2026-08-28 · 科技产业
   - https://finance.sina.com.cn/stock/auto/2026-08-28/doc-inipvfec8975310.shtml
10. **长安汽车上半年营收656.34亿元 谭本宏：必须顺应行业变化，主动调整经营节奏**
   - `article` · `user-source-source-manual-a65b25bc6a065091-366bb7baa1258b21` · 2026-08-28 · 科技产业
   - https://finance.sina.com.cn/roll/2026-08-28/doc-inipwtfr9862711.shtml
11. **一场运动会，逼得人形机器人努力"自主"**
   - `article` · `user-source-source-manual-a65b25bc6a065091-1a7af06f7f6ffa74` · 2026-08-28 · 科技产业
   - https://finance.sina.com.cn/wm/2026-08-28/doc-inipvmnc5711147.shtml
12. **说好搬家1300元，结果强要3900元，上海爷叔傻眼！11人强迫交易被抓**
   - `article` · `user-source-source-manual-a65b25bc6a065091-0f34bfcb49b8b23c` · 2026-08-28 · 科技产业
   - https://finance.sina.com.cn/jjxw/2026-08-28/doc-inipvwaa0167003.shtml
13. **上海公布数起虚拟币交易跨境洗钱案：最大涉案金额近200亿元，公安警示三大隐蔽特征**
   - `article` · `user-source-source-manual-a65b25bc6a065091-08ba752f080bc3c0` · 2026-08-28 · 科技产业
   - https://finance.sina.com.cn/roll/2026-08-28/doc-inipvwaa0167939.shtml
14. **半年亏掉40亿！理想汽车又开始过苦日子了**
   - `article` · `user-source-source-manual-a65b25bc6a065091-05339b2c1d0d2b2d` · 2026-08-28 · 科技产业
   - https://finance.sina.com.cn/wm/2026-08-28/doc-inipvvzx5731977.shtml
15. **四类问题突出！工信部曝光一批新能源汽车产品典型案例，多家车企被责令整改**
   - `article` · `user-source-source-manual-20bb24a76db33a43-c88294f4360c737d` · 2026-08-28 · 科技产业
   - https://finance.sina.com.cn/roll/2026-08-28/doc-inipwnxt9959652.shtml
16. **净利大增151%但新能源汽车产销却下滑八成 千里科技“AI+车”战略能走多远?**
   - `article` · `user-source-source-manual-20bb24a76db33a43-83c0dbf66305ba03` · 2026-08-28 · 科技产业
   - https://finance.sina.com.cn/stock/relnews/cn/2026-08-28/doc-inipwnxt9941975.shtml
17. **九成收入依赖海外，产品绑定燃油车！环能涡轮如何闯过新能源汽车浪潮？**
   - `article` · `user-source-source-manual-20bb24a76db33a43-5f059bd833dbdc9d` · 2026-08-28 · 科技产业
   - https://finance.sina.com.cn/roll/2026-08-28/doc-inipwhrr4524677.shtml
18. **5万-10万新能源汽车性价比排名：零跑启源拿下纯电第一**
   - `article` · `user-source-source-manual-20bb24a76db33a43-44f0cf6b617d2e1a` · 2026-08-28 · 科技产业
   - https://finance.sina.com.cn/stock/relnews/hk/2026-08-28/doc-inipwhrt5801002.shtml
19. **最终版！第二届世界人形机器人运动会奖牌榜**
   - `article` · `user-source-source-manual-a65b25bc6a065091-ae9bd11adeece9cc` · 2026-08-27 · 科技产业
   - https://finance.sina.com.cn/roll/2026-08-27/doc-inipthnz9009786.shtml
20. **贾跃亭：FF机器人工厂年内运营 发布两款机器人新品**
   - `article` · `user-source-source-manual-a65b25bc6a065091-8e8905ba6debde66` · 2026-08-27 · 科技产业
   - https://finance.sina.com.cn/tech/shenji/2026-08-27/doc-iniptnux5481164.shtml

## 媒体报道 · 新浪 · 新浪财经

`sourceId=user-source-source-manual-cbdb4c79a612763c` · 还需审核 `20` 条 · `sampleDigest=72429465985e86be`

1. **阿为特(920693)：聚焦液冷服务器快接头和半导体领域双赛道 2026H1营收同比+47%**
   - `article` · `user-source-source-manual-cbdb4c79a612763c-b3fd9ea70a0e265a` · 2026-08-28 · 科技产业
   - http://stock.finance.sina.com.cn/stock/go.php/vReport_Show/kind/lastest/rptid/841226528927/index.phtml
2. **天博智能IPO：全球调温器老三的“守位”与“突围”**
   - `article` · `user-source-source-manual-cbdb4c79a612763c-9efbb7e1574f3c26` · 2026-08-28 · 科技产业
   - https://finance.sina.com.cn/stock/hkstock/hkstocknews/2026-08-28/doc-inipvmnc5677023.shtml
3. **9月风险大集结：美日欧央行决议、Anthropic IPO与欧美债务，谁将引爆下一轮波动？**
   - `article` · `user-source-source-manual-cbdb4c79a612763c-91ef27e59a33aa65` · 2026-08-28 · Anthropic
   - https://finance.sina.com.cn/money/forex/forexroll/2026-08-28/doc-inipwhrr8958707.shtml
4. **机构：第二季度全球纯晶圆代工半导体市场规模同比增长29%**
   - `article` · `user-source-source-manual-cbdb4c79a612763c-8390f3f2002987d7` · 2026-08-28 · 科技产业
   - https://finance.sina.com.cn/stock/usstock/c/2026-08-28/doc-inipwait4586558.shtml
5. **103家上市，餐饮0家！港股IPO的“冰火两重天”**
   - `article` · `user-source-source-manual-cbdb4c79a612763c-723ecf8ac07e2a46` · 2026-08-28 · 科技产业
   - https://finance.sina.com.cn/wm/2026-08-28/doc-inipvmnc5704946.shtml
6. **IPO招股书虚假记载！保荐机构是这家头部券商**
   - `article` · `user-source-source-manual-cbdb4c79a612763c-4f0986f1eafef6a7` · 2026-08-28 · 科技产业
   - https://finance.sina.com.cn/roll/2026-08-28/doc-inipvvzv8986090.shtml
7. **电鳗财经｜深之蓝IPO：研发人员数量“腰斩”产销率超100% 却有库存商品积压？**
   - `article` · `user-source-source-manual-cbdb4c79a612763c-282f0ca05510340a` · 2026-08-28 · 科技产业
   - https://finance.sina.com.cn/stock/stockzmt/2026-08-28/doc-inipvmmz8987365.shtml
8. **SK海力士美国印第安纳州HBM生产基地举行奠基仪式，预计2029年第三季度开始量产**
   - `article` · `user-source-source-manual-cbdb4c79a612763c-0cf262430bdeae2d` · 2026-08-28 · 科技产业
   - https://finance.sina.com.cn/stock/usstock/c/2026-08-28/doc-inipvmnc5666863.shtml
9. **21评论丨自动驾驶入法，中国汽车进入“L3时刻”**
   - `article` · `user-source-source-manual-a65b25bc6a065091-b366c6022ccb17fd` · 2026-08-28 · 科技产业
   - https://finance.sina.com.cn/roll/2026-08-28/doc-inipuuqq0580708.shtml
10. **道交法修订草案迎审议：在自动驾驶激活状态下交通违法拟规定由车企方担责，车险产品如何优化迭代？**
   - `article` · `user-source-source-manual-cbdb4c79a612763c-dec32bb29c70a62b` · 2026-08-27 · 科技产业
   - https://finance.sina.com.cn/roll/2026-08-27/doc-iniptxkt9085698.shtml
11. **贝斯特新材港股IPO是否涉嫌隐瞒关联交易？上市前低价转股疑现瑞声科技吴春媛身影 有无利益输送**
   - `article` · `user-source-source-manual-cbdb4c79a612763c-da21821874ba14dc` · 2026-08-27 · 科技产业
   - https://finance.sina.com.cn/stock/observe/2026-08-27/doc-inipttax5835133.shtml
12. **‌HBM太赚钱，SK海力士正在“抛弃”消费级市场？**
   - `article` · `user-source-source-manual-cbdb4c79a612763c-a9986e280a1ae792` · 2026-08-27 · 科技产业
   - https://finance.sina.com.cn/stock/t/2026-08-27/doc-inipthnz5568828.shtml
13. **功率半导体半年报“冷热不均”，斯达半导净利跌超七成**
   - `article` · `user-source-source-manual-cbdb4c79a612763c-755eb71a7065582f` · 2026-08-27 · 科技产业
   - https://finance.sina.com.cn/roll/2026-08-27/doc-iniptaff5818140.shtml
14. **国家统计局最新发布！集成电路行业，利润同比增长18.5倍**
   - `article` · `user-source-source-manual-cbdb4c79a612763c-593cf13b2c8afaf4` · 2026-08-27 · 科技产业
   - https://finance.sina.com.cn/roll/2026-08-27/doc-iniptnuz5767396.shtml
15. **苏讯新材IPO，值得警惕的“裙带关系”，保代还曾被深交所通报批评**
   - `article` · `user-source-source-manual-cbdb4c79a612763c-3588a131b9706433` · 2026-08-27 · 科技产业
   - https://finance.sina.com.cn/stock/stockzmt/2026-08-27/doc-iniptaew0467718.shtml
16. **有关战略性新兴产业发展，上海最新发文，进一步全面提升集成电路产业能级**
   - `article` · `user-source-source-manual-a65b25bc6a065091-8b6171a184c02068` · 2026-08-27 · 科技产业
   - https://finance.sina.com.cn/roll/2026-08-26/doc-iniprytq2310345.shtml
17. **思索技术IPO：八项违规引监管“全链追责”，从实控人到保代均遭处分，手持理财1.1亿，募资额较前次激增156%**
   - `article` · `user-source-source-manual-cbdb4c79a612763c-f09e80f665d39fe2` · 2026-08-26 · 科技产业
   - https://finance.sina.com.cn/stock/newstock/2026-08-26/doc-inipsmip5868529.shtml
18. **险资“潜伏”硬科技IPO 超30家机构借道PE密集卡位**
   - `article` · `user-source-source-manual-cbdb4c79a612763c-9ef6ff18305646dd` · 2026-08-26 · 科技产业
   - https://finance.sina.com.cn/money/insurance/xzdt/2026-08-26/doc-inipqxfw1164120.shtml
19. **恒翼能IPO三轮问询必答题：大客户依赖症如何化解**
   - `article` · `user-source-source-manual-cbdb4c79a612763c-6fff4604c6908062` · 2026-08-26 · 科技产业
   - https://finance.sina.com.cn/roll/2026-08-26/doc-inipqnsa1307804.shtml
20. **港股IPO“科技”含量足 各路资金“抢筹”基石投资**
   - `article` · `user-source-source-manual-cbdb4c79a612763c-361e98f7c48078d2` · 2026-08-26 · 科技产业
   - https://finance.sina.com.cn/jjxw/2026-08-26/doc-inipqhkm6550642.shtml

## 上海证券交易所

`sourceId=regulatory:sse` · 还需审核 `20` 条 · `sampleDigest=09e71bb6e39f1bd3`

1. **关于中科寒武纪科技股份有限公司人民币普通股股票科创板上市交易的公告**
   - `regulatory-disclosure` · `disclosure-cambricon-sse-listing-20200717` · 2020-07-17 · 寒武纪
   - https://www.sse.com.cn/disclosure/announcement/listing/ipo/c/c_20200717_78749873.shtml

## 深圳证券交易所

`sourceId=regulatory:szse` · 还需审核 `20` 条 · `sampleDigest=79d81b93ce9ef8d8`

当前没有可追溯的精确匹配记录。

## 美国证券交易委员会 SEC

`sourceId=regulatory:sec` · 还需审核 `20` 条 · `sampleDigest=630e8adb9e4fccb2`

当前没有可追溯的精确匹配记录。

## Alibaba Group 官方动态

`sourceId=official-user-alibaba-group` · 还需审核 `20` 条 · `sampleDigest=bd31876b402e4a92`

1. **Sell on Alibaba.com B2B platform today**
   - `article` · `official-user-alibaba-group-5caef2be3fcb37f4` · 2026-11-19 · Alibaba Group
   - https://us.alibaba.com/

## Alibaba Group 官方网站

`sourceId=user-source-source-auto-alibaba-group` · 还需审核 `20` 条 · `sampleDigest=f048d2b6eefe7a58`

当前没有可追溯的精确匹配记录。

## AliExpress 官方动态

`sourceId=official-user-aliexpress` · 还需审核 `20` 条 · `sampleDigest=14f3db6314bc0885`

当前没有可追溯的精确匹配记录。

## AliExpress 官方网站

`sourceId=user-source-source-auto-aliexpress` · 还需审核 `20` 条 · `sampleDigest=16edd8cbefbf3c61`

1. **AliExpress - CAPTCHA Verification**
   - `article` · `user-source-source-auto-aliexpress-62a0355dfdb54327` · 2026-12-01 · AliExpress
   - https://world.aliexpress.com/
2. **AliExpress - Compra online de Electrónica, Moda, Casa y jardín ...**
   - `article` · `user-source-source-auto-aliexpress-35008904cde11cbd` · 2026-12-01 · AliExpress
   - https://mx.aliexpress.com/
3. **sign in to My AliExpress**
   - `article` · `user-source-source-auto-aliexpress-1e3a4b26ec15354c` · 2026-12-01 · AliExpress
   - https://login.aliexpress.com/
4. **AliExpress | Shop All Categories | Clothing, Electronics, Home & More**
   - `article` · `user-source-source-auto-aliexpress-e363642ecf5edc05` · 2026-11-30 · AliExpress
   - https://inbusiness.aliexpress.com/category/en/all/index_1.html
5. **AliExpress**
   - `article` · `user-source-source-auto-aliexpress-d3fec6cdc5dc7f84` · 2026-11-30 · AliExpress
   - https://m.aliexpress.com/p/sharer-msite/index.html?_immersiveMode=true
6. **AliExpress - Online Shopping for Popular Electronics, Fashion, Home ...**
   - `article` · `user-source-source-auto-aliexpress-cb838bcc22ad5f69` · 2026-11-30 · AliExpress
   - https://a.aliexpress.com/
7. **AliExpress - Affordable Chinese Stores & Free Shipping - Online Shopping**
   - `article` · `user-source-source-auto-aliexpress-b4289d596e8a8bd9` · 2026-11-30 · AliExpress
   - https://www.aliexpress.com/

## Allen Institute 官方动态

`sourceId=official-allen-institute` · 还需审核 `20` 条 · `sampleDigest=0f2644007fbf6c9a`

1. **The Battle Within**
   - `article` · `official-allen-institute-057b25204248b725` · 2026-09-18 · Allen Institute
   - https://alleninstitute.org/articles/battle-within

## AMD Newsroom

`sourceId=amd-newsroom` · 还需审核 `20` 条 · `sampleDigest=78b9411f17ff835a`

1. **6th Gen AMD EPYC CPUs Power New Amazon EC2 C9a Instance Preview**
   - `article` · `amd-newsroom-c20914e4e0461062` · 2026-11-30 · AMD
   - https://newsroom.amd.com/news/6th-gen-epyc-power-amazon-ec2-c9a-instance-preview
2. **Microsoft Running Workload Validation with AMD Helios Rackscale Solution**
   - `article` · `amd-newsroom-9c1fd5e74738361b` · 2026-11-23 · AMD
   - https://newsroom.amd.com/news/microsoft-running-workload-validation-amd-helios-rackscale-solution
3. **AMD and Unsloth Bring NPU Support to 100+ Agentic AI Applications**
   - `article` · `amd-newsroom-5fc8d80b479921c1` · 2026-11-19 · AMD
   - https://newsroom.amd.com/news/amd-unsloth-bring-npu-support-agentic-ai-applications
4. **Is Your Enterprise Data Infrastructure Ready for Agentic AI?**
   - `article` · `amd-newsroom-543050d55e7c38b5` · 2026-11-18 · AMD
   - https://newsroom.amd.com/news/is-your-enterprise-data-infrastructure-ready-for-agentic-ai
5. **Neysa Scales AI Infrastructure in India with AMD Instinct MI350X GPUs on Tytan**
   - `article` · `amd-newsroom-8d3dceeec41a8daf` · 2026-11-17 · AMD
   - https://newsroom.amd.com/news/neysa-scales-ai-infrastructure-india
6. **AMD Completes Acquisition of Taalas to Advance AI Inference Innovation**
   - `article` · `amd-newsroom-824b4e2ddf2f256b` · 2026-11-17 · AMD
   - https://newsroom.amd.com/news/amd-completes-acquisition-taalas-advance-ai-inference-innovation
7. **AMD-Powered Lux Supercomputer Opens to Scientific Users at Oak Ridge, Becoming First AI Factory for DOE’s Genesis Mission**
   - `article` · `amd-newsroom-fa5fd15feb7f69e3` · 2026-11-16 · AMD
   - https://newsroom.amd.com/news/amd-powered-lux-supercomputer-opens-scientific-users
8. **AMD Completes Acquisition of World Labs**
   - `article` · `amd-newsroom-36105f2cdc4a670e` · 2026-11-16 · AMD
   - https://newsroom.amd.com/news/amd-completes-acquisition-world-labs
9. **AMD Expands Frontier of Scientific Computing at SC26**
   - `article` · `amd-newsroom-2c1eacd15e2a1a48` · 2026-11-16 · AMD
   - https://newsroom.amd.com/news/sc26-amd-expands-frontier-scientific-computing
10. **AMD Advances the Instinct MI400 Series for AI and Scientific Computing**
   - `article` · `amd-newsroom-23026d3063131bdb` · 2026-11-12 · AMD
   - https://newsroom.amd.com/news/amd-advances-instinct-mi400-series-ai-scientific-computing
11. **AI Is the New Electricity. And the Meter Is Running.**
   - `article` · `amd-newsroom-712029407d6322a3` · 2026-11-11 · AMD
   - https://newsroom.amd.com/news/ai-new-electricity-meter-running
12. **AMD Showcases 6th Gen AMD EPYC Processors to Lead Next Era of AI and Enterprise Computing**
   - `article` · `amd-newsroom-ea2bc9e807b6a340` · 2026-11-10 · AMD
   - https://newsroom.amd.com/news/6th-gen-epyc-lead-ai-enterprise-computing
13. **AMD Launches 6th Gen AMD EPYC Embedded Processors, Extending CPU Leadership**
   - `article` · `amd-newsroom-9ff976c8a427b384` · 2026-11-10 · AMD
   - https://newsroom.amd.com/news/2026-in-depth-embedded-epyc-venice
14. **AMD EPYC Expands Its Leadership at the Foundation of AI**
   - `article` · `amd-newsroom-1fc26f3020148054` · 2026-11-09 · AMD
   - https://newsroom.amd.com/news/amd-epyc-expands-leadership-foundation-ai
15. **AMD Reports Third Quarter 2026 Financial Results**
   - `article` · `amd-newsroom-eda4b45a1acd8b33` · 2026-11-03 · AMD
   - https://newsroom.amd.com/news/amd-reports-third-quarter-2026-earnings
16. **AMD Expands AI and Cloud Infrastructure Collaboration with Oracle**
   - `article` · `amd-newsroom-bcccb402c725dc50` · 2026-10-27 · AMD
   - https://newsroom.amd.com/news/amd-expands-ai-cloud-infrastructure-oracle

## AMD 官方动态

`sourceId=official-amd` · 还需审核 `20` 条 · `sampleDigest=ef557ed2800eacad`

1. **AMD Completes Acquisition of World Labs**
   - `article` · `official-amd-df5bb517e16f336f` · 2026-11-16 · AMD
   - https://ir.amd.com/news-events/press-releases/detail/1306/amd-completes-acquisition-of-world-labs
2. **AMD-Powered Lux Supercomputer Opens to Scientific Users at Oak Ridge, Becoming First AI Factory for DOE’s Genesis Mission**
   - `article` · `official-amd-242544bd95e06fcb` · 2026-11-16 · AMD
   - https://ir.amd.com/news-events/press-releases/detail/1307/amd-powered-lux-supercomputer-opens-to-scientific-users-at-oak-ridge-becoming-first-ai-factory-for-does-genesis-mission
3. **AMD Showcases 6th Gen AMD EPYC Processors to Lead Next Era of AI and Enterprise Computing**
   - `article` · `official-amd-2c177b9d21085eb9` · 2026-11-10 · AMD
   - https://ir.amd.com/news-events/press-releases/detail/1305/amd-showcases-6th-gen-amd-epyc-processors-to-lead-next-era-of-ai-and-enterprise-computing
4. **AMD EPYC Expands Its Leadership at the Foundation of AI**
   - `article` · `official-amd-7d988c0051d271f6` · 2026-11-09 · AMD
   - https://ir.amd.com/news-events/press-releases/detail/1304/amd-epyc-expands-its-leadership-at-the-foundation-of-ai

## Andrej Karpathy

`sourceId=x-karpathy` · 还需审核 `20` 条 · `sampleDigest=94a6b44aa75d287b`

当前没有可追溯的精确匹配记录。

## Anduril Industries 官方动态

`sourceId=official-anduril` · 还需审核 `20` 条 · `sampleDigest=3542e8436d20cd61`

1. **A Smarter, Lighter Command Post for a More Distributed Marine Corps**
   - `article` · `official-anduril-a665b71e45a902e9` · 2026-11-13 · Anduril Industries
   - https://www.anduril.com/news/a-smarter-lighter-command-post-for-a-more-distributed-marine-corps
2. **U.S. Air Force Selects Anduril to Develop Launcher for Counter-Air Missile Program**
   - `article` · `official-anduril-851ce975ca3a7373` · 2026-11-12 · Anduril Industries
   - https://www.anduril.com/news/u-s-air-force-selects-anduril-to-develop-launcher-for-counter-air-missile-program
3. **Veteran Ready: Hiring for Careers of Conviction**
   - `article` · `official-anduril-28ca96a3340a8999` · 2026-11-11 · Anduril Industries
   - https://www.anduril.com/news/veteran-ready-hiring-for-careers-of-conviction
4. **Anduril and Qualcomm Unveil BlueChip to Rebuild American Computer Manufacturing**
   - `article` · `official-anduril-2a5ef707ba02836d` · 2026-10-27 · Anduril Industries
   - https://www.anduril.com/news/anduril-and-qualcomm-unveil-bluechip-to-rebuild-american-computer-manufacturing

## Anthropic

`sourceId=anthropic` · 还需审核 `20` 条 · `sampleDigest=ec0f7993d3118a7e`

1. **Anthropic announces closing of initial public offering, including full exercise of underwriters’ option to purchase additional shares, and closing of concurrent private placement**
   - `article` · `anthropic-fd109fdc361c3cd3` · 2026-11-20 · Anthropic
   - https://www.anthropic.com/news/ipo-close
2. **Anthropic prices initial public offering**
   - `article` · `anthropic-e308a84a77ae00d8` · 2026-11-18 · Anthropic
   - https://www.anthropic.com/news/anthropic-prices-initial-public-offering
3. **Anthropic launches roadshow for proposed initial public offering**
   - `article` · `anthropic-84757a8b6e04ab0d` · 2026-11-10 · Anthropic
   - https://www.anthropic.com/news/roadshow-launch
4. **AI for Science expands to foundations and institutions**
   - `article` · `anthropic-e63c44ee253751eb` · 2026-10-28 · Anthropic
   - https://www.anthropic.com/news/ai-for-science-expands-foundations-research-institutions
5. **Expanding our partnership with GSA to bring Claude to all levels of government**
   - `article` · `anthropic-550f4d88633d4245` · 2026-10-27 · Anthropic
   - https://www.anthropic.com/news/expanding-partnership-gsa
6. **Anthropic files S-1 with the SEC for proposed initial public offering**
   - `article` · `anthropic-9a064d95901e645e` · 2026-10-26 · Anthropic
   - https://www.anthropic.com/news/s1-sec

## Anthropic

`sourceId=x-anthropic` · 还需审核 `20` 条 · `sampleDigest=515c7e949e1c4bbb`

1. **Anthropic：We recently migrated our Messages API from Python to Rust. On our engineering blog, we share how we used the existing service to verify the new one, w**
   - `article` · `x-anthropic-f22c71ad52222767` · 2026-11-25 · Anthropic
   - https://x.com/AnthropicAI/status/2125627317263466739
2. **Anthropic：New Anthropic research: When an AI agent can escape its sandbox, will it choose to? Our new evaluation, Siren, gives Claude routine tasks in intention**
   - `article` · `x-anthropic-bf37df35a021836d` · 2026-11-24 · Anthropic
   - https://x.com/AnthropicAI/status/2125341904644763678
3. **Anthropic：New Anthropic Fellows research: Returning to the neuron basis for interpretability Understanding what’s happening inside an AI model helps to make it**
   - `article` · `x-anthropic-7bbb77d42ed54f0b` · 2026-11-24 · Anthropic
   - https://x.com/AnthropicAI/status/2125365268381929637
4. **Anthropic：Anthropic’s co-founders on the story so far. Told by Dario Amodei, Daniela Amodei, Tom Brown, Jack Clark, Jared Kaplan, Sam McCandlish, and Chris Olah**
   - `article` · `x-anthropic-7e05f18a131f6778` · 2026-11-20 · Anthropic
   - https://x.com/AnthropicAI/status/2123822989154369958
5. **Anthropic：Remarks from Anthropic CEO @DarioAmodei on our initial public offering: My co-founders and I started Anthropic because we believe that the most powerf**
   - `article` · `x-anthropic-ccceee1a5eb3d9d0` · 2026-11-19 · Anthropic
   - https://x.com/AnthropicAI/status/2123461658890686863

## Anthropic 官方动态

`sourceId=official-anthropic` · 还需审核 `20` 条 · `sampleDigest=e7fef0d0ff520dec`

1. **Investing in the public benefit**
   - `article` · `anthropic-a0595c813318ccae` · 2026-10-18 · Anthropic
   - https://www.anthropic.com/news/public-benefit-fund
2. **Anthropic update on independent evaluators**
   - `article` · `official-anthropic-c3f9aa1e97f35f24` · 2026-10-15 · Anthropic
   - https://www.anthropic.com/news/an-update-on-independent-evaluators
3. **Preparing for the 2026 US midterms**
   - `article` · `official-anthropic-ad577cc4d385593c` · 2026-10-14 · Anthropic
   - https://www.anthropic.com/news/2026-us-midterms
4. **2026 Usage Policy update**
   - `article` · `official-anthropic-4e66a7e453a3193b` · 2026-10-08 · Anthropic
   - https://www.anthropic.com/news/2026-usage-policy-update

## arXiv · Core AI companies

`sourceId=arxiv-ai` · 还需审核 `20` 条 · `sampleDigest=0ef5c2a271e4fafc`

1. **An Exposition of OpenAI's Planar Hot Spots Theorem**
   - `article` · `arxiv-ai-ab04e4345b81d514` · 2026-11-30 · OpenAI
   - https://arxiv.org/abs/2611.41068v1
2. **A simple proof of the Slicing Theorem via Gaussian transport**
   - `article` · `arxiv-ai-6ce4b169d3102a81` · 2026-11-30 · 科技产业
   - https://arxiv.org/abs/2611.41211v1
3. **A Simplified Proof of Finite-time Blowup of Navier-Stokes with Smooth Forcing**
   - `article` · `arxiv-ai-657f188285037ca5` · 2026-11-30 · 科技产业
   - https://arxiv.org/abs/2611.41379v1
4. **Implications of Sub-Exponential Counting for Quantum Advantage**
   - `article` · `arxiv-ai-52f19b60130a0fe8` · 2026-11-30 · 科技产业
   - https://arxiv.org/abs/2611.41566v1
5. **Good minimal models and termination with scaling for compact Kähler pairs**
   - `article` · `arxiv-ai-5110a0ad8c12ed12` · 2026-11-30 · 科技产业
   - https://arxiv.org/abs/2611.41013v1
6. **Are AI Watermarks Valid?**
   - `article` · `arxiv-ai-5045378061453c3b` · 2026-11-30 · 科技产业
   - https://arxiv.org/abs/2611.41706v1
7. **Hot Spots on Simply Connected Lipschitz Domains**
   - `article` · `arxiv-ai-4ec880059f5d2226` · 2026-11-30 · 科技产业
   - https://arxiv.org/abs/2611.41035v1
8. **A Kakeya estimate for sticky sets using a planebrush**
   - `article` · `arxiv-ai-352dfcbeabb11f99` · 2026-11-30 · 科技产业
   - https://arxiv.org/abs/2611.41538v1

## ASML 官方动态

`sourceId=official-asml` · 还需审核 `20` 条 · `sampleDigest=95fe4ed77593666e`

1. **ASML reports €11.7 billion total net sales and €5.0 billion net income in Q3 2026 | Wed, 10/14/2026 - 07:00**
   - `article` · `official-asml-9b06d9ff88dc176b` · 2026-10-14 · ASML
   - https://investor.asml.com/news-releases/news-release-details/asml-reports-eu11.7-billion-total-net-sales-and-eu5.0-billion-net-income-q3-2026
2. **Samsung Electronics and ASML expand strategic collaboration for next-generation semiconductor manufacturing | Tue, 09/08/2026 - 08:05**
   - `article` · `official-asml-f76d591696ab4c5d` · 2026-09-21 · ASML
   - https://investor.asml.com/news-releases/news-release-details/samsung-electronics-and-asml-expand-strategic-collaboration-next-generation-semiconductor-manufacturing
3. **Intel Foundry and ASML Collaborate to Accelerate Industry Readiness for High-NA EUV | Tue, 09/08/2026 - 08:10**
   - `article` · `official-asml-bebff9d1108d2c20` · 2026-09-21 · ASML
   - https://investor.asml.com/news-releases/news-release-details/intel-foundry-and-asml-collaborate-accelerate-industry-readiness-high-na-euv
4. **ASML begins construction of new Eindhoven campus, strengthening its presence in the Brainport region | Tue, 09/08/2026 - 13:20**
   - `article` · `official-asml-89e63e816e0925b2` · 2026-09-08 · ASML
   - https://investor.asml.com/news-releases/news-release-details/asml-begins-construction-new-eindhoven-campus-strengthening-its-presence-brainport-region

## Aurora Innovation 官方动态

`sourceId=official-aurora` · 还需审核 `20` 条 · `sampleDigest=541ebd8b16d16f7a`

1. **Aurora Launches Second-Generation Driverless Trucks in U.S. to Meet Customer Demand**
   - `article` · `official-aurora-85ee107adf3abc29` · 2026-07-22 · Aurora Innovation
   - https://ir.aurora.tech/news-events/press-releases/detail/144/aurora-launches-second-generation-driverless-trucks-in-u-s-to-meet-customer-demand
2. **Autonomous Trucking to Put $9 Billion Back in U.S. Consumers’ Pockets Annually by 2035**
   - `article` · `official-aurora-40934f11081060db` · 2026-03-19 · Aurora Innovation
   - https://ir.aurora.tech/news-events/press-releases/detail/134/autonomous-trucking-to-put-9-billion-back-in-u-s-consumers-pockets-annually-by-2035
3. **Aurora Begins Commercial Driverless Trucking in Texas, Ushering in a New Era of Freight**
   - `article` · `official-aurora-9b2fc1b1a5a9a44c` · 2025-05-01 · Aurora Innovation
   - https://ir.aurora.tech/news-events/press-releases/detail/119/aurora-begins-commercial-driverless-trucking-in-texas-ushering-in-a-new-era-of-freight

## Axiom Space 官方动态

`sourceId=official-axiom-space` · 还需审核 `20` 条 · `sampleDigest=121a5231de2cee27`

1. **Axiom Space, National Stem Cell Foundation, Saudi Space Agency Collaborate to Expand Study of Neurodegenerative Disease in Microgravity**
   - `article` · `official-axiom-space-ea0217694b23456b` · 2026-10-14 · Axiom Space
   - https://www.axiomspace.com/news/national-stem-cell-foundation-joins-with-axiom-space-and-the-saudi-space-agency-to-expand-study-of-neurodegenerative-disease-in-microgravity
2. **Axiom Space is Building the Future of Research in Space**
   - `article` · `official-axiom-space-efb45dd1e0a3f5d4` · 2026-10-08 · Axiom Space
   - https://www.axiomspace.com/news/axiom-space-building-the-future-of-research-in-space
3. **Axiom Space, Exobiosphere Sign Memorandum of Understanding to Advance Drug Discovery in Space**
   - `article` · `official-axiom-space-5182ba169736e9e2` · 2026-10-07 · Axiom Space
   - https://www.axiomspace.com/news/mou-exobiosphere
4. **Celebrating National Sewing Month in the Axiom Space Soft Goods Lab**
   - `article` · `official-axiom-space-723c425176fd3189` · 2026-09-28 · Axiom Space
   - https://www.axiomspace.com/news/celebrating-national-sewing-month-in-the-axiom-space-soft-goods-lab

## Cartesia 官方动态

`sourceId=official-cartesia` · 还需审核 `20` 条 · `sampleDigest=7f08ea2f21f64c21`

1. **Introducing Managed Agents**
   - `article` · `official-cartesia-691558dbfed99d57` · 2026-10-29 · Cartesia
   - https://www.cartesia.ai/blog/managed-agents
2. **Raise Financial Services x Cartesia: Voice AI for Financial Access in India**
   - `article` · `official-cartesia-8d1903ec9d7deb39` · 2026-10-12 · Cartesia
   - https://www.cartesia.ai/blog/raise-financial-services
3. **Introducing Ink-2: The #1-ranked STT built for voice agents**
   - `article` · `official-cartesia-41cd37b918341c27` · 2026-07-09 · Cartesia
   - https://www.cartesia.ai/blog/ink-2
4. **Cartesia achieves GDPR compliance**
   - `article` · `official-cartesia-5c2e32d6e3c71c24` · 2025-09-24 · Cartesia
   - https://www.cartesia.ai/blog/gdpr-compliance
5. **Cartesia Python SDK v2.0.0**
   - `article` · `official-cartesia-094bfaac21baf428` · 2025-03-28 · Cartesia
   - https://www.cartesia.ai/blog/python-sdk
6. **Cartesia Named to 7th Annual Enterprise Tech 30 List Presented by Wing Venture Capital**
   - `article` · `official-cartesia-647da94fc3d6c22e` · 2025-03-25 · Cartesia
   - https://www.cartesia.ai/blog/enterprise-tech-30

## CATL

`sourceId=catl` · 还需审核 `20` 条 · `sampleDigest=33f09cd2e69774c9`

1. **Dr. Robin Zeng Receives Benchmark Lifetime Achievement Award**
   - `article` · `catl-9140e24e331eedc3` · 2026-11-10 · 宁德时代
   - https://www.catl.com/en/news/7063.html
2. **CATL and Blue Vector Sign Strategic and Product Cooperation Agreements for SKYLA V30 Aircraft**
   - `article` · `catl-cc2063be5b26dfee` · 2026-11-02 · 宁德时代
   - https://www.catl.com/en/news/7061.html
3. **Innovate for Sustainable Energy, Secure a Shared Future for Humanity**
   - `article` · `catl-ee0bb1c9987b0735` · 2026-10-31 · 宁德时代
   - https://www.catl.com/en/news/7044.html
4. **CATL Delivers the World’s First Eight-Hour Energy Storage System, Advancing GWh-Scale Long-Duration Storage Deployment**
   - `article` · `catl-38a78cd12eba0d70` · 2026-10-28 · 宁德时代
   - https://www.catl.com/en/news/7062.html

## Cerebras Systems

`sourceId=cerebras` · 还需审核 `20` 条 · `sampleDigest=77b30b8a88051252`

当前没有可追溯的精确匹配记录。

## Cerebras Systems · 官方网站

`sourceId=user-source-source-manual-396cc79d699005df` · 还需审核 `20` 条 · `sampleDigest=577856b2048b3f6d`

当前没有可追溯的精确匹配记录。

## Cerebras Systems · 官方网站

`sourceId=user-source-source-manual-7255d48332608fb2` · 还需审核 `20` 条 · `sampleDigest=7b41847bd48a261e`

当前没有可追溯的精确匹配记录。

## Cerebras Systems · 官方网站

`sourceId=user-source-source-manual-7f40bf2400f36f41` · 还需审核 `20` 条 · `sampleDigest=d12a01499bac284c`

当前没有可追溯的精确匹配记录。

## Cerebras Systems 官方动态

`sourceId=official-cerebras` · 还需审核 `20` 条 · `sampleDigest=4eaa13e5dfbed84c`

当前没有可追溯的精确匹配记录。

## Commonwealth Fusion Systems 官方动态

`sourceId=official-commonwealth-fusion` · 还需审核 `20` 条 · `sampleDigest=22309084a7a95cff`

当前没有可追溯的精确匹配记录。

## Coursera 官方动态

`sourceId=official-coursera` · 还需审核 `20` 条 · `sampleDigest=77ecda990ee3a78b`

1. **2025 Micro-Credentials Impact Report**
   - `article` · `official-coursera-68e2d6c0199ff7c1` · 2026-11-03 · Coursera
   - https://www.coursera.org/enterprise/resources/ebooks/micro-credentials-report-2025?_gl=1%2Aj62h6z%2A_gcl_aw%2AR0NMLjE3NDk2NTkyOTQuQ2owS0NRancwcVRDQmhDbUFSSXNBQWo4QzRhMktvZ0xhLXBEU3JJc2ZqRmZsV1VueU9ld25GMi1YUDc4S01EY3JJUVlaVUFaalYwTW9JY2FBdXRaRUFMd193Y0I.%2A_gcl_au%2ANzE3NzUxODMyLjE3NDM3MDM1MzAuNDUxODIxODQ5LjE3NDk0OTM0MDQuMTc0OTQ5MzQ5MA..
2. **Closing the GenAI Gender Gap: Research & Strategies**
   - `article` · `official-coursera-555e9a50ac23e144` · 2026-11-03 · Coursera
   - https://www.coursera.org/enterprise/resources/ebook/genai-gender-gap?_gl=1%2Acveatc%2A_gcl_aw%2AR0NMLjE3NDk2NTkyOTQuQ2owS0NRancwcVRDQmhDbUFSSXNBQWo4QzRhMktvZ0xhLXBEU3JJc2ZqRmZsV1VueU9ld25GMi1YUDc4S01EY3JJUVlaVUFaalYwTW9JY2FBdXRaRUFMd193Y0I.%2A_gcl_au%2ANzE3NzUxODMyLjE3NDM3MDM1MzAuNDUxODIxODQ5LjE3NDk0OTM0MDQuMTc0OTQ5MzQ5MA..

## Databricks 官方动态

`sourceId=official-databricks` · 还需审核 `20` 条 · `sampleDigest=609c3ff8e611bcc3`

1. **All | Databricks Blog**
   - `article` · `official-databricks-3e6baf52cce5b5fc` · 2026-12-01 · Databricks
   - https://www.databricks.com/blog/category/all

## DeepSeek

`sourceId=deepseek` · 还需审核 `20` 条 · `sampleDigest=6f7ac1823da81d2e`

当前没有可追溯的精确匹配记录。

## DeepSeek 官方动态

`sourceId=official-deepseek` · 还需审核 `20` 条 · `sampleDigest=803bf3d356a488ee`

1. **DeepSeek V4.1 Flash：更强、更快、更普惠**
   - `article` · `official-deepseek-ef1a570fe50dec94` · 2026-09-10 · DeepSeek
   - https://www.deepseek.com/news/deepseek-v4-1-flash
2. **DeepSeek-V4 预览版：迈入百万上下文普惠时代**
   - `article` · `official-deepseek-38868295f2c39e0b` · 2026-04-24 · DeepSeek
   - https://www.deepseek.com/news/v4-preview
3. **DeepSeek V3.2 正式版：强化 Agent 能力，融入思考推理**
   - `article` · `official-deepseek-85efd796e6123b81` · 2025-12-01 · DeepSeek
   - https://www.deepseek.com/news/deepseek-v3-2
4. **DeepSeek-V3.1 发布**
   - `article` · `official-deepseek-fef069783bc9474b` · 2025-08-21 · DeepSeek
   - https://www.deepseek.com/news/deepseek-v3-1

## Demis Hassabis

`sourceId=x-demis` · 还需审核 `20` 条 · `sampleDigest=4d2e31334ad43067`

1. **Demis Hassabis：Excited to launch Gemini 4 Neon: frontier-level intelligence, super fast task completion, and available to Pro & Ultra users now!! We think you’ll enj**
   - `article` · `x-demis-b1099e4cc22adabb` · 2026-11-18 · Demis Hassabis
   - https://x.com/demishassabis/status/2123168218743554465

## EHang 官方动态

`sourceId=official-user-ehang` · 还需审核 `20` 条 · `sampleDigest=3fe6feefeb0c26b9`

当前没有可追溯的精确匹配记录。

## EHang 官方网站

`sourceId=user-source-source-auto-ehang` · 还需审核 `20` 条 · `sampleDigest=a72808719518162f`

1. **EHang | UAM - EH216-S**
   - `article` · `user-source-source-auto-ehang-b94b76e7d010a9b4` · 2026-12-01 · EHang
   - https://www.ehang.com/ehang216s

## Figure AI

`sourceId=figure` · 还需审核 `20` 条 · `sampleDigest=889393fb69a5b305`

当前没有可追溯的精确匹配记录。

## Figure AI 官方动态

`sourceId=official-figure-ai` · 还需审核 `20` 条 · `sampleDigest=b4e1609ddf650d93`

1. **F.02 Decommission**
   - `article` · `figure-7535f31f798a108e` · 2026-09-30 · Figure AI
   - https://www.figure.ai/news/f-02-decommission
2. **Helix 2.5: Zero-Shot 30-Home Generalization**
   - `article` · `figure-d12ee081a0882850` · 2026-09-17 · Figure AI
   - https://www.figure.ai/news/helix-2-5-zero-shot-30-home-generalization
3. **Figure and Nscale Sign Strategic Partnership For Up to 100,000 GPUs on the NVIDIA Vera Rubin Platform**
   - `article` · `figure-68ba598f5ceb484c` · 2026-09-03 · Figure AI
   - https://www.figure.ai/news/figure-and-nscale-sign-strategic-partnership
4. **Introducing Figure 03**
   - `article` · `official-figure-ai-524187fe83b05d5f` · 2025-10-09 · Figure AI
   - https://www.figure.ai/news/introducing-figure-03

## Form Energy 官方动态

`sourceId=official-form-energy` · 还需审核 `20` 条 · `sampleDigest=3ab717f3d8655282`

1. **Form Energy Adds Meta and Tesla Veterans Lori Goler and Jon McNeill to Board as It Ramps Production for Commercial Growth**
   - `article` · `official-form-energy-3dd95fec60f43d2a` · 2026-11-13 · Form Energy
   - https://formenergy.com/form-energy-adds-meta-and-tesla-veterans-lori-goler-and-jon-mcneill-to-board
2. **Form Energy Announces Closing of $270M Credit Facility**
   - `article` · `official-form-energy-199103653ab491e0` · 2026-09-21 · Form Energy
   - https://formenergy.com/form-energy-announces-closing-of-270m-credit-facility
3. **Form Energy Launches Technician Hiring Sprint In Weirton, WV**
   - `article` · `official-form-energy-7f5377b6174512b9` · 2026-09-09 · Form Energy
   - https://formenergy.com/form-energy-launches-technician-hiring-sprint-in-weirton-wv
4. **Form Energy Secures $750M in Series G Financing to Scale Iron-Air Battery Manufacturing and Accelerate Commercial Deployments**
   - `article` · `official-form-energy-e4f632a601abe7eb` · 2026-08-12 · Form Energy
   - https://formenergy.com/form-energy-secures-750m-in-series-g-financing

## Founders Fund · 核心团队页

`sourceId=user-source-source-auto-institution-team-founders-fund` · 还需审核 `20` 条 · `sampleDigest=72a885255cad56d1`

当前没有可追溯的精确匹配记录。

## Geo Group 官方动态

`sourceId=official-user-geo-group` · 还需审核 `20` 条 · `sampleDigest=f29336d173e8285b`

当前没有可追溯的精确匹配记录。

## Glean 官方动态

`sourceId=official-glean` · 还需审核 `20` 条 · `sampleDigest=8955a0c76b81e41a`

当前没有可追溯的精确匹配记录。

## Google AI

`sourceId=google-ai-blog` · 还需审核 `20` 条 · `sampleDigest=9bb133742065d54d`

1. **How agents are reshaping software engineering**
   - `article` · `google-ai-blog-af6f245f558be2b2` · 2026-11-30 · Google
   - https://blog.google/innovation-and-ai/technology/developers-tools/google-antigravity-varun-mohan
2. **We're rolling out a new model training control for Search Services History.**
   - `article` · `google-ai-blog-2e598992e77a1b9f` · 2026-11-30 · Google
   - https://blog.google/products-and-platforms/products/search/search-services-history-controls
3. **Walter Isaacson on curiosity and creativity in the AI age.**
   - `article` · `google-ai-blog-63610b904de29506` · 2026-11-19 · Google
   - https://blog.google/innovation-and-ai/technology/ai/dialogues-walter-isaacson
4. **Introducing Tool Retrieval in the Gemini API**
   - `article` · `google-ai-blog-056cf0b58a3dbace` · 2026-11-19 · Google
   - https://blog.google/innovation-and-ai/technology/developers-tools/gemini-api-tool-retrieval
5. **Gemini Decisions API: Fast, calibrated multimodal decisions**
   - `article` · `google-ai-blog-02bfed5e7aa817ea` · 2026-11-11 · Google
   - https://blog.google/innovation-and-ai/technology/developers-tools/gemini-decisions-api
6. **We’re bringing Adobe’s creative and productivity tools closer to your everyday Google apps.**
   - `article` · `google-ai-blog-e192e4f92a704298` · 2026-11-10 · Google
   - https://blog.google/company-news/inside-google/company-announcements/adobe-google-partnership-integration
7. **Gemini Omni 1.2 Flash: Fast and cost-effective with longer clips**
   - `article` · `google-ai-blog-485654c1f98a7cdc` · 2026-11-05 · Google
   - https://blog.google/innovation-and-ai/technology/developers-tools/introducing-gemini-omni-1-2-flash
8. **The latest AI news we announced in October 2026**
   - `article` · `google-ai-blog-996c88dfa31d64c0` · 2026-11-02 · Google
   - https://blog.google/innovation-and-ai/technology/ai/google-ai-updates-october-2026
9. **Our newest AI Quest: Mapping the human brain**
   - `article` · `google-ai-blog-9a15b40232fdbf82` · 2026-10-26 · Google
   - https://blog.google/products-and-platforms/products/education/ai-quests-polar-peaks

## Google DeepMind

`sourceId=deepmind-blog` · 还需审核 `20` 条 · `sampleDigest=4131bcd9f8e9eab8`

1. **Finding faster quantum algorithms with agents and formal verification**
   - `article` · `deepmind-blog-895b540db6a8889e` · 2026-11-23 · Google
   - https://deepmind.google/blog/finding-faster-quantum-algorithms-with-agents-and-formal-verification
2. **Introducing Gemini 4 Neon**
   - `article` · `deepmind-blog-fd9bebbff7e69286` · 2026-11-18 · Google
   - https://deepmind.google/blog/introducing-gemini-4-neon
3. **Introducing Gemini 4 Hydrogen**
   - `article` · `deepmind-blog-5b69826eead48a96` · 2026-11-12 · Google
   - https://deepmind.google/blog/introducing-gemini-4-hydrogen
4. **Introducing AlphaProof Code: a breakthrough in verifying complex software at depth**
   - `article` · `google-deepmind-0e9fb0eb84f13acf` · 2026-11-10 · Google
   - https://deepmind.google/blog/introducing-alphaproof-code
5. **Opening the datasets behind our AI weather models**
   - `article` · `deepmind-blog-1972a6107d7cc016` · 2026-11-10 · Google
   - https://deepmind.google/blog/opening-the-datasets-behind-our-ai-weather-models
6. **Speeding up planning decisions with AI**
   - `article` · `deepmind-blog-59623d61a7aaaf73` · 2026-10-30 · Google
   - https://deepmind.google/blog/speeding-up-planning-decisions-with-ai
7. **Google DeepMind and Singapore Government collaborate to build fine-tuned AI model for scam detection**
   - `article` · `deepmind-blog-b76b11a1199f73b7` · 2026-10-14 · Google
   - https://deepmind.google/blog/on-device-ai-scam-detection-mddi
8. **Introducing SynthID Bio**
   - `article` · `deepmind-blog-08aa8115cb5d9c89` · 2026-09-30 · Google
   - https://deepmind.google/blog/introducing-synthid-bio
9. **Introducing Gemini 3.8 Live with Live Avatar**
   - `article` · `deepmind-blog-6add3dd62456569f` · 2026-09-24 · Google
   - https://deepmind.google/blog/introducing-gemini-38-live-with-live-avatar
10. **Advancing Private AI Compute with secure, server-side memory**
   - `article` · `deepmind-blog-1043d9fe80283e6f` · 2026-09-23 · Google
   - https://deepmind.google/blog/advancing-private-ai-compute-with-secure-server-side-memory

## Google DeepMind

`sourceId=google-deepmind` · 还需审核 `20` 条 · `sampleDigest=7777ea81af000d2a`

1. **Agentic Cheminformatics with Google Antigravity**
   - `article` · `google-deepmind-23c4f130369cb972` · 2026-11-03 · Google
   - https://deepmind.google/blog/agentic-cheminformatics-with-google-antigravity

## Google DeepMind

`sourceId=user-x-googledeepmind` · 还需审核 `20` 条 · `sampleDigest=a555281f4d6a48cd`

1. **Google DeepMind：Gemini 4 Neon coded a Rube Goldberg machine inside a 1980s arcade. Built in @Antigravity with simulated physics and a Lyria 3.5 synth track, it runs t**
   - `article` · `user-x-googledeepmind-1b038a474d08f93d` · 2026-11-25 · 科技产业
   - https://x.com/GoogleDeepMind/status/2125694207197110560
2. **Google DeepMind：Watch → https://t.co/x1JP6sLwWo Spotify → https://t.co/3jogHOmsYq Apple Podcasts → https://t.co/Rbi4PKA5Jn Or listen wherever you get your podcasts! 🎧**
   - `article` · `user-x-googledeepmind-d3eb8019adae2924` · 2026-11-24 · 科技产业
   - https://x.com/GoogleDeepMind/status/2125286872134111495
3. **Google DeepMind：Neuroscience has long inspired artificial intelligence. Now, we're using AI to better understand our brains. In our latest podcast episode, researcher**
   - `article` · `user-x-googledeepmind-c14240280d4397cc` · 2026-11-24 · 科技产业
   - https://x.com/GoogleDeepMind/status/2125286866496671873
4. **Google DeepMind：Gemini 4 Hydrogen built an interactive 3D globe that turns live lightning strikes into ambient music. Try it here → https://t.co/KXrB2BCwi4 https://t.**
   - `article` · `user-x-googledeepmind-a2d5655f0f9ff37b` · 2026-11-24 · 科技产业
   - https://x.com/GoogleDeepMind/status/2125371062880022536
5. **Google DeepMind：RT @sundarpichai: Neon set a new Day-1 usage record on our paid APIs and @Antigravity tokens/day are ⬆️ 82% since Argon launched (only) 6 w…**
   - `article` · `user-x-googledeepmind-27855323b0522eb4` · 2026-11-24 · 科技产业
   - https://x.com/GoogleDeepMind/status/2125328724380049900

## Google 官方动态

`sourceId=official-google` · 还需审核 `20` 条 · `sampleDigest=d3ab2de1f60c4c51`

当前没有可追溯的精确匹配记录。

## Google 官方动态

`sourceId=official-user-google` · 还需审核 `20` 条 · `sampleDigest=322abb8550ce640f`

1. **La collaboration est une priorité pour Google Suisse**
   - `article` · `official-user-google-d20330bce6b3816e` · 2025-03-07 · Google
   - https://about.google/intl/fr_ch/around-the-globe/local-info/stories/antlanger-winter
2. **ADC Zürich: Gemeinsam für inklusive Technologie**
   - `article` · `official-google-d1e2d79dc3b21290` · 2025-03-07 · Google
   - https://about.google/intl/ALL_ch/around-the-globe/local-info/stories/adc-google-schweiz
3. **ADC Zurigo: insieme per una tecnologia inclusiva**
   - `article` · `official-google-82d35e92b5f72c01` · 2025-03-07 · Google
   - https://about.google/intl/it_ch/around-the-globe/local-info/stories/adc-google-schweiz
4. **ADC de Zurich : Ensemble pour une technologie inclusive**
   - `article` · `official-google-7c6c827b5182465b` · 2025-03-04 · Google
   - https://about.google/intl/fr_ch/around-the-globe/local-info/stories/adc-google-schweiz
5. **An update on the News Media Bargaining Code**
   - `article` · `official-google-b2aa843eb29a2ca1` · 2025-02-24 · Google
   - https://about.google/intl/ALL_au/around-the-globe/local-info/stories/an-open-letter

## Google 官方网站

`sourceId=user-source-source-auto-google` · 还需审核 `20` 条 · `sampleDigest=2cc5544e3a0e4709`

1. **About Google: History, office locations, commitments, initiatives**
   - `article` · `user-source-source-auto-google-f0e3190df8f439ee` · 2026-11-30 · Google
   - https://about.google/company-info
2. **About Google: Our products, technology and company information**
   - `article` · `user-source-source-auto-google-7e99a79b47dab9fe` · 2026-11-30 · Google
   - https://about.google/

## Groq 官方动态

`sourceId=official-groq` · 还需审核 `20` 条 · `sampleDigest=cba6fb32c971d9cb`

1. **Meta's Muse Spark open-weight release is now in limited preview on GroqCloud**
   - `article` · `official-groq-28190cbcfc36a505` · 2026-10-15 · Groq
   - https://groq.com/blog/meta-s-muse-spark-open-release-is-now-in-limited-preview-on-groqcloud
2. **Groq among the first to bring NVIDIA Groq 3 LPX and Vera Rubin NVL72 to market**
   - `article` · `official-groq-cac40f498bb1fa5b` · 2026-08-24 · Groq
   - https://groq.com/blog/groq-among-the-first-to-bring-nvidia-groq-3-lpx-and-vera-rubin-nvl72-to-market
3. **Groq closes $350 million Series A, building the world's leading AI inference cloud**
   - `article` · `official-groq-c02f2ac04f9320df` · 2026-08-17 · Groq
   - https://groq.com/newsroom/groq-closes-usd350-million-series-a-building-the-world-s-leading-ai-inference-cloud
4. **Groq becomes an NVIDIA Cloud Partner**
   - `article` · `official-groq-93d89086e538e1ab` · 2026-08-12 · Groq
   - https://groq.com/newsroom/groq-becomes-an-nvidia-cloud-partner

## Harvey 官方动态

`sourceId=official-harvey` · 还需审核 `20` 条 · `sampleDigest=ac38960a7997afa5`

1. **Pushing the US Open-Weight Frontier**
   - `article` · `official-harvey-8e3cded60daf5cec` · 2026-11-24 · Harvey
   - https://www.harvey.ai/blog/applying-the-harvey-tenet-training-recipe-to-us-open-weight-models
2. **How We Built Agentic Retrieval for Patent Research**
   - `article` · `official-harvey-23d3ae4eddc9784b` · 2026-11-19 · Harvey
   - https://www.harvey.ai/blog/how-we-built-agentic-retrieval-for-patent-research
3. **Building Ethical Wall Enforcement Into Harvey**
   - `article` · `official-harvey-426811f4e7d9439f` · 2026-11-13 · Harvey
   - https://www.harvey.ai/blog/building-ethical-wall-enforcement-into-harvey
4. **Product Announcements From Harvey FORUM Chicago**
   - `article` · `official-harvey-67c22774a4fb7c4c` · 2026-11-05 · Harvey
   - https://www.harvey.ai/blog/forum-chicago-product-announcements

## Helion Energy 官方动态

`sourceId=official-helion` · 还需审核 `20` 条 · `sampleDigest=0b63326de6cb5811`

1. **Inside Helion's capacitor manufacturing line**
   - `article` · `official-helion-b84aeea40930fae1` · 2026-10-16 · Helion Energy
   - https://www.helionenergy.com/blog/inside-helions-capacitor-manufacturing-line
2. **Building the foundations for fusion at scale**
   - `article` · `official-helion-0a139255a7eb88ec` · 2026-09-29 · Helion Energy
   - https://www.helionenergy.com/blog/building-the-foundations-for-fusion-at-scale
3. **Does fusion produce radiation?**
   - `article` · `official-helion-df2f06440fad1829` · 2026-09-04 · Helion Energy
   - https://www.helionenergy.com/blog/does-fusion-produce-radiation
4. **From code to compression: How simulation accelerates fusion engineering**
   - `article` · `official-helion-0e1bb23b0449c518` · 2025-06-25 · Helion Energy
   - https://www.helionenergy.com/blog/from-code-to-compression-how-simulation-accelerates-fusion-engineering

## Horizon3 官方动态

`sourceId=official-horizon3` · 还需审核 `20` 条 · `sampleDigest=83754975e3ab2191`

1. **10 Projects That Explain What Comes After ARTEX**
   - `article` · `official-horizon3-81a666f51b74d848` · 2026-11-30 · Horizon3
   - https://horizon3.ai/intelligence/blogs/what-comes-after-artex
2. **The Architecture of Self-Defending Systems**
   - `article` · `official-horizon3-e713982598c06359` · 2026-11-25 · Horizon3
   - https://horizon3.ai/intelligence/blogs/architecture-of-self-defending-systemsm
3. **Black Friday Change Freeze: When a Security Risk Justifies an Exception**
   - `article` · `official-horizon3-411849dcce13039f` · 2026-11-25 · Horizon3
   - https://horizon3.ai/intelligence/blogs/black-friday-change-freeze-security-exception
4. **Horizon3 Announces Regional Expansion Across the UAE and Gulf**
   - `article` · `official-horizon3-2e9b29cd3cf227f9` · 2026-11-19 · Horizon3
   - https://horizon3.ai/news/press-release/horizon3-achieves-cmmc-level-2-certification
5. **Horizon3 Announces Regional Expansion Across the UAE and Gulf**
   - `article` · `official-horizon3-6174eb3aed3c2d5f` · 2026-11-18 · Horizon3
   - https://horizon3.ai/news/press-release/horizon3-brings-autonomous-pentesting-to-defense-customers-through-il4-authorization

## Intuitive Surgical 官方动态

`sourceId=official-intuitive-surgical` · 还需审核 `20` 条 · `sampleDigest=0abca96755e4810f`

1. **Intuitive Appoints Aaron Martin to its Board of Directors**
   - `article` · `official-intuitive-surgical-acc0a16fc02e353d` · 2026-11-02 · Intuitive Surgical
   - https://isrg.intuitive.com/news-releases/news-release-details/intuitive-appoints-aaron-martin-its-board-directors
2. **Intuitive Announces Third Quarter Earnings**
   - `article` · `official-intuitive-surgical-66fb103fb7a49ac8` · 2026-10-20 · Intuitive Surgical
   - https://isrg.intuitive.com/news-releases/news-release-details/intuitive-announces-third-quarter-earnings-6
3. **New meta-analysis shows statistically significant improvements in patient outcomes associated with da Vinci surgery versus laparoscopic and open surgery across 13 common benign conditions**
   - `article` · `official-intuitive-surgical-f98aca3be43d0c7b` · 2026-09-08 · Intuitive Surgical
   - https://isrg.intuitive.com/news-releases/news-release-details/new-meta-analysis-shows-statistically-significant-improvements

## Intuitive Surgical 官方动态

`sourceId=official-user-intuitive-surgical` · 还需审核 `20` 条 · `sampleDigest=1e06cd2cdc62f1aa`

当前没有可追溯的精确匹配记录。

## Intuitive Surgical 官方网站

`sourceId=user-source-source-auto-intuitive-surgical` · 还需审核 `20` 条 · `sampleDigest=8fc8c461785181ec`

1. **Intuitive Surgical**
   - `article` · `user-source-source-auto-intuitive-surgical-f56a7203359c0368` · 2026-12-01 · Intuitive Surgical
   - https://isrg.intuitive.com/

## IonQ

`sourceId=ionq` · 还需审核 `20` 条 · `sampleDigest=85c62de8ac4546ab`

1. **IonQ & Carahsoft Partner to Expand Public Sector Quantum**
   - `article` · `ionq-4ea3dae71e073638` · 2026-11-09 · IonQ
   - https://ionq.com/news/ionq-and-carahsoft-partner-to-bring-quantum-solutions-to-public-sector
2. **IonQ Q3 Revenue, GAAP EPS and Adjusted EPS All Exceed Consensus Estimates**
   - `article` · `ionq-e1e6011595d40634` · 2026-11-05 · IonQ
   - https://ionq.com/news/ionq-announces-record-3q26-revenues-and-raises-fy2026-guidance-to-505---515-million-as-backlog-grows-to-1-2-billion
3. **IonQ Pledges Quantum & Satellite Tech to the Commonwealth**
   - `article` · `ionq-fa71c1bcd9dbd671` · 2026-11-04 · IonQ
   - https://ionq.com/news/ionq-announces-three-commonwealth-wide-commitments-at-chogm-2026-extending-quantum-capabilities-to-developing-member-states
4. **IonQ & QuantumCT Partner to Expand Quantum Computing in CT**
   - `article` · `ionq-56288a8e39afaaa3` · 2026-11-04 · IonQ
   - https://ionq.com/news/ionq-announces-partnership-with-quantumct-to-expand-quantum-computing-access
5. **IonQ Acquires Elisity: Uniting Zero Trust & Quantum Security**
   - `article` · `ionq-519ae224bee2131e` · 2026-11-04 · IonQ
   - https://ionq.com/news/ionq-completes-acquisition-of-elisity-extending-quantum-security-for-enterprises-and-government
6. **IonQ Secures $7.5M AFRL Award for Quantum Network Expansion**
   - `article` · `ionq-8b420aec2ba8afa1` · 2026-10-27 · IonQ
   - https://ionq.com/news/ionq-awarded-7-5-million-follow-on-funding-from-afrl-to-advance-full-stack-quantum-networking

## IonQ 官方动态

`sourceId=official-ionq` · 还需审核 `20` 条 · `sampleDigest=da8991d1b950d9c1`

1. **IonQ | IonQ Introduces Federal Advisory Board**
   - `article` · `ionq-b1cfd88af1bbe2a4` · 2026-11-17 · IonQ
   - https://ionq.com/news/meet-the-ionq-federal-advisory-board
2. **IonQ | IonQ & IDEMIA Validate QKD for Critical Communications**
   - `article` · `ionq-6565d60782180be9` · 2026-11-17 · IonQ
   - https://ionq.com/news/idemia-secure-transactions-and-ionq-validate-quantum-key-distribution-interoperability-for-critical-communications
3. **IonQ | IonQ Names Gary Merrill CFO and Thomas Austin CAO**
   - `article` · `ionq-86fa8920df07dc24` · 2026-11-13 · IonQ
   - https://ionq.com/news/ionq-announces-executive-leadership-evolution
4. **IonQ | IonQ Positioned as Market Shaper in Gartner Quantum Report**
   - `article` · `ionq-cacbbd690daa02de` · 2026-11-10 · IonQ
   - https://ionq.com/news/ionq-positioned-as-a-market-shaper-in-inaugural-gartner-r-emerging-market-quadrant-for-quantum-computing---established-vendors

## Joby Aviation 官方动态

`sourceId=official-joby` · 还需审核 `20` 条 · `sampleDigest=2549be01b58b2c74`

1. **Joby Expands Autonomous Flight Contracts with U.S. Air Force to Nearly $37 Million Following Record Coast-to-Coast Tour**
   - `article` · `official-joby-ca8f1f6b4ca00720` · 2026-11-04 · Joby Aviation
   - https://www.jobyaviation.com/news/joby-expands-autonomous-flight-contracts-with-us-air-force-to-nearly-37-million-following-record-coast-to-coast-tour
2. **Joby Brings Its Vertical Takeoff and Landing Air Taxi to Florida**
   - `article` · `official-joby-44d08b5bb610cf22` · 2026-10-30 · Joby Aviation
   - https://www.jobyaviation.com/news/joby-brings-its-vertical-takeoff-and-landing-air-taxi-to-florida
3. **Joby Aviation to Report Third Quarter 2026 Financial Results**
   - `article` · `official-joby-506250a8381776a5` · 2026-10-15 · Joby Aviation
   - https://www.jobyaviation.com/news/joby-aviation-to-report-third-quarter-2026-financial-results
4. **2025 Impact Report**
   - `article` · `official-joby-763c2609335e97f0` · 2026-07-16 · Joby Aviation
   - https://www.jobyaviation.com/news/2025-impact-report

## Kleiner Perkins · 核心团队页

`sourceId=user-source-source-auto-institution-team-kleiner-perkins` · 还需审核 `20` 条 · `sampleDigest=f7fee307e61af721`

当前没有可追溯的精确匹配记录。

## Lazada 官方动态

`sourceId=official-user-lazada` · 还需审核 `20` 条 · `sampleDigest=38e572c3a964fe5b`

当前没有可追溯的精确匹配记录。

## Lazada 官方网站

`sourceId=user-source-source-auto-lazada` · 还需审核 `20` 条 · `sampleDigest=1a04dbf8f639caa6`

1. **Lazada**
   - `article` · `user-source-source-auto-lazada-59aacdb89e87f12d` · 2026-11-30 · Lazada
   - https://www.lazada.com/

## Lightspeed Venture Partners · 核心团队页

`sourceId=user-source-source-auto-institution-team-lightspeed-venture-partners` · 还需审核 `20` 条 · `sampleDigest=98cff7d33f01cce9`

当前没有可追溯的精确匹配记录。

## Manifold Bio 官方动态

`sourceId=official-manifold-bio` · 还需审核 `20` 条 · `sampleDigest=966ef5f3a286c540`

1. **mBER-2: Scaling AI Protein Design to Learn from Living Systems | Manifold Bio News**
   - `article` · `official-manifold-bio-5d9002509349cf43` · 2026-09-22 · Manifold Bio
   - https://www.manifold.bio/news/mber-2-scaling-ai-protein-design-to-learn-from-living-systems

## MiniMax

`sourceId=minimax` · 还需审核 `20` 条 · `sampleDigest=e1517be14d06cdb7`

当前没有可追溯的精确匹配记录。

## MiniMax 官方动态

`sourceId=official-minimax` · 还需审核 `20` 条 · `sampleDigest=2c6f1b086ea0ee14`

1. **MiniMax H3-Image 开源：让 4K 图像生成进入 10 秒时代 - MiniMax Research**
   - `article` · `official-minimax-d493ddc6fdca063c` · 2026-11-10 · MiniMax
   - https://www.minimax.cn/blog/minimax-h3-image
2. **MiniMax M3.1 Flash：重新定义 Agent 的性能与成本 - MiniMax Research**
   - `article` · `official-minimax-52a6db02c82060ba` · 2026-10-19 · MiniMax
   - https://www.minimax.cn/blog/minimax-m31f
3. **MiniMax H3：打破任务和模态的边界 - MiniMax Research**
   - `article` · `official-minimax-bf3f86e380518ac9` · 2026-07-31 · MiniMax
   - https://www.minimax.cn/blog/minimax-h3
4. **MiniMax Speech 2.8：赋予 AI 语音“人的温度”**
   - `article` · `official-minimax-ce4ac1c477b0fc5b` · 2026-01-23 · MiniMax
   - https://www.minimax.cn/news/minimax-speech-28

## Mobileye 官方动态

`sourceId=official-mobileye` · 还需审核 `20` 条 · `sampleDigest=666c7798b92461ac`

1. **Mobileye named Frost & Sullivan 2026 company of the year in global passenger vehicle ADAS industry | Mobileye News**
   - `article` · `official-mobileye-4f5f026f3eea2500` · 2026-06-01 · Mobileye
   - https://www.mobileye.com/news/mobileye-named-frost-sullivan-2026-company-of-the-year-in-global-passenger-vehicle-adas-industry
2. **Mobileye announces CES 2026 press conference | Mobileye News**
   - `article` · `official-mobileye-f90239bdb4a21272` · 2025-12-18 · Mobileye
   - https://www.mobileye.com/news/mobileye-announces-ces-2026-press-conference
3. **Mobileye ジャパンモビリティショー2025 メディアキット | Mobileye Press Kit**
   - `article` · `official-mobileye-239f8ff7edb57011` · 2025-10-28 · Mobileye
   - https://www.mobileye.com/press-kit/mobileye-at-jms-2025
4. **Mobileye Press Kit Deutschland | Mobileye Press Kit**
   - `article` · `official-mobileye-9656758c97579e3b` · 2025-02-09 · Mobileye
   - https://www.mobileye.com/press-kit/mobileye-de

## Modular 官方动态

`sourceId=official-modular` · 还需审核 `20` 条 · `sampleDigest=65d7d6788608d346`

1. **Modular: Reintroducing MAX’s Module**
   - `article` · `official-modular-269a34576bbe2312` · 2026-11-21 · Modular
   - https://www.modular.com/blog/reintroducing-max-module
2. **Modular: Modular at LLVM Developers' Meeting 2026**
   - `article` · `official-modular-1c7ee8dcc1394d5b` · 2026-11-21 · Modular
   - https://www.modular.com/blog/modular-llvm-dev-meeting-2026
3. **Modular: LLVM Dev Meeting 2026: Durable Infrastructure in the Agentic Era**
   - `article` · `official-modular-38c66d4e1a1dfbc6` · 2026-11-12 · Modular
   - https://www.modular.com/blog/llvm-dev-meeting-2026-durable-infrastructure-in-the-agentic-era
4. **Modular: MAX is now source available and open to everyone**
   - `article` · `official-modular-b723b45de297f4ab` · 2026-10-22 · Modular
   - https://www.modular.com/blog/max-license
5. **Modular: Mojo🔥 is now open source!**
   - `article` · `official-modular-2d0194a0df57864b` · 2026-08-18 · Modular
   - https://modular.com/blog/mojo-open-source
6. **Modular: Modular 26.5: Mojo 1.0 is here!**
   - `article` · `official-modular-d90b2d52a09c655a` · 2026-08-11 · Modular
   - https://www.modular.com/blog/modular-26-5-mojo-1-0-is-here

## OLIX 官方动态

`sourceId=official-olix` · 还需审核 `20` 条 · `sampleDigest=704b8c63d3e81641`

当前没有可追溯的精确匹配记录。

## Omilia 官方动态

`sourceId=official-omilia` · 还需审核 `20` 条 · `sampleDigest=a5424a8a907326cf`

1. **From Know-Your-Customer to Know-Their-Agent**
   - `article` · `official-omilia-c3690b41d4e286da` · 2026-10-15 · Omilia
   - https://omilia.com/resources/blog/from-know-your-customer-to-know-their-agent
2. **IDC MarketScape 2026 | Vendor Assessment Report**
   - `article` · `official-omilia-ee16b1d3c30bc5c2` · 2026-09-25 · Omilia
   - https://omilia.com/resources/analyst-reports/leader-in-idc-marketscape-worldwide-conversational-intelligence-analytics-software-2026
3. **Gartner Recognizes Omilia in 2026 Magic Quadrant Report**
   - `article` · `official-omilia-0070718ece7b48af` · 2026-07-10 · Omilia
   - https://omilia.com/resources/analyst-reports/omilia-visionary-gartner-mq-2026
4. **How Nissan is Driving Smarter, Scalable Self-Service**
   - `article` · `official-omilia-934cc4aba034086a` · 2025-12-10 · Omilia
   - https://omilia.com/resources/customer-presentations/how-nissan-is-driving-smarter-scalable-self-service
5. **2024 Gartner® Peer Insights Voice of the Customer Report**
   - `article` · `official-omilia-bab61c846d891741` · 2024-12-06 · Omilia
   - https://omilia.com/resources/news/2024-gartner-peer-insights-voice-of-the-customer-report-for-enterprise-conversational-ai-platforms
6. **Conversational AI ROI Calculator**
   - `article` · `official-omilia-a6204a9a5981bf31` · 2024-08-21 · Omilia
   - https://omilia.com/roi-calculator

## OpenAI

`sourceId=openai` · 还需审核 `20` 条 · `sampleDigest=c1920119b7cdfc54`

1. **GPT-6 models demonstrate intrinsic protein-design capabilities**
   - `article` · `openai-ac2f786b30f6d457` · 2026-11-24 · OpenAI
   - https://openai.com/index/gpt-6-models-demonstrate-intrinsic-protein-design-capabilities
2. **Searching for distant planets with Astra**
   - `article` · `openai-7758c04a629331bf` · 2026-11-24 · OpenAI
   - https://openai.com/index/searching-for-distant-planets-with-astra
3. **How OpenAI’s Performance Factory keeps ChatGPT fast**
   - `article` · `openai-9342dbf934e428aa` · 2026-11-18 · OpenAI
   - https://openai.com/index/how-openai-performance-factory-keeps-chatgpt-fast
4. **OpenAI and Cisco introduce Shirudo**
   - `article` · `openai-b0689cf87ab570a4` · 2026-11-06 · OpenAI
   - https://openai.com/index/introducing-shirudo

## OpenAI

`sourceId=x-openai` · 还需审核 `20` 条 · `sampleDigest=5b79446628f89c38`

1. **OpenAI：For ordinary days that feel like a movie. Make a Day Do Anything with ChatGPT. https://t.co/YBMlfbNaOb**
   - `article` · `x-openai-a8fb41ffffe430f4` · 2026-11-25 · OpenAI
   - https://x.com/OpenAI/status/2125635627341561995
2. **OpenAI：We tested that control at scales ranging from a single bond between two atoms to a protein’s overall shape. For GPT-6.2, a prompt could identify which**
   - `article` · `x-openai-9d362a4c809d4569` · 2026-11-24 · OpenAI
   - https://x.com/OpenAI/status/2125334389387366627
3. **OpenAI：This is a proof of concept. Next, we want to test whether these proteins do something useful after attaching, tackle harder targets, and extend the wo**
   - `article` · `x-openai-9919984467d55dcd` · 2026-11-24 · OpenAI
   - https://x.com/OpenAI/status/2125334394491801883
4. **OpenAI：With our research partner Onava, we also tested two parts of protein design in the lab. GPT-6.2 designed the protein shapes. Specialized models filled**
   - `article` · `x-openai-81a6f5f97611807f` · 2026-11-24 · OpenAI
   - https://x.com/OpenAI/status/2125334391195070471
5. **OpenAI：In a separate experiment, GPT-6.2 designed new sequences for three shapes it had previously designed. 14 of 107 proteins made with the new sequences s**
   - `article` · `x-openai-5e3e468edcf8b470` · 2026-11-24 · OpenAI
   - https://x.com/OpenAI/status/2125334392814051724

## OpenAI 官方动态

`sourceId=official-openai` · 还需审核 `20` 条 · `sampleDigest=8f83eab02e36d396`

当前没有可追溯的精确匹配记录。

## OpenAI 官方新闻

`sourceId=openai-newsroom` · 还需审核 `20` 条 · `sampleDigest=5afe27ec4b91f224`

1. **People must remain in control of the future**
   - `article` · `openai-ed36a6f663ddfbb0` · 2026-11-30 · OpenAI
   - https://openai.com/index/people-must-remain-in-control-of-the-future
2. **How iFood scales coding agents across 15,000 repositories**
   - `article` · `openai-newsroom-89a905d5eae9fa3e` · 2026-11-24 · OpenAI
   - https://openai.com/business/customer-stories/ifood
3. **Richpanel helps companies automate 50% of support in 30 days**
   - `article` · `openai-newsroom-1259b534687dd8b3` · 2026-11-23 · OpenAI
   - https://openai.com/business/customer-stories/richpanel-ai-customer-support
4. **Connected intelligence for in-house legal**
   - `article` · `openai-newsroom-10878202550bbbf9` · 2026-11-23 · OpenAI
   - https://openai.com/business/learn/connected-intelligence-for-in-house-legal
5. **Perplexity and Intelligence**
   - `article` · `openai-1a10f1676d46fc01` · 2026-11-22 · OpenAI
   - https://openai.com/index/perplexity-and-intelligence
6. **Can AI help scientists identify promising drug candidates?**
   - `article` · `openai-c1a2af93db54bfcf` · 2026-11-20 · OpenAI
   - https://openai.com/index/introducing-medchembench
7. **Managing frontier AI risk: From training to deployment**
   - `article` · `openai-newsroom-99be0c0a7e074380` · 2026-11-18 · OpenAI
   - https://openai.com/index/managing-frontier-ai-risk
8. **Advancing chip design with OpenAI models**
   - `article` · `openai-newsroom-68ddb817fe4001c0` · 2026-11-18 · OpenAI
   - https://openai.com/index/advancing-chip-design-with-our-models
9. **Research acceleration: The jagged frontier**
   - `article` · `openai-58da586369f33999` · 2026-11-18 · OpenAI
   - https://openai.com/index/research-acceleration-jagged-frontier
10. **The Silent Consensus**
   - `article` · `openai-184d931227f2504d` · 2026-11-18 · OpenAI
   - https://openai.com/index/the-silent-consensus
11. **Introducing GPT-6.2 Astra and Sol**
   - `article` · `openai-newsroom-8f6af8c44a4a1bfb` · 2026-11-17 · OpenAI
   - https://openai.com/index/introducing-gpt-6-2-astra-sol
12. **Introducing OpenAI for Chile**
   - `article` · `openai-newsroom-3b3be741a87f5e21` · 2026-11-17 · OpenAI
   - https://openai.com/index/introducing-openai-for-chile
13. **Introducing ChatGPT for Sales**
   - `article` · `openai-newsroom-3047d7657748ea76` · 2026-11-17 · OpenAI
   - https://openai.com/index/introducing-chatgpt-for-sales
14. **Strengthening NATO and allied cyber defenses with AI**
   - `article` · `openai-newsroom-0e7f690aa4ff229b` · 2026-11-17 · OpenAI
   - https://openai.com/index/strengthening-nato-allied-cyber-defences-ai
15. **LVMH’s Media Division announces strategic partnership with OpenAI**
   - `article` · `openai-newsroom-ff7833693fa2a067` · 2026-11-16 · OpenAI
   - https://openai.com/index/lvmh-media-division-partnership
16. **Broadening access to AI for scientists**
   - `article` · `openai-newsroom-2d7a5d6b20fff3cd` · 2026-11-16 · OpenAI
   - https://openai.com/index/expanding-chatgpt-for-academic-researchers

## Perplexity 官方动态

`sourceId=official-perplexity` · 还需审核 `20` 条 · `sampleDigest=ff22b92ab74ddce8`

当前没有可追溯的精确匹配记录。

## Pony.ai Investor Relations

`sourceId=pony-ai` · 还需审核 `20` 条 · `sampleDigest=dbedf91ebb7f846a`

1. **Pony AI Inc. Reports Third Quarter 2026 Financial Results: Total Revenues Up 75.2% YoY to US$44.6 million with Robotaxi Services Revenues Growing by 165.4% YoY**
   - `article` · `pony-ai-ac3688f16cd0244a` · 2026-11-17 · 小马智行
   - https://ir.pony.ai/news-releases/news-release-details/pony-ai-inc-reports-third-quarter-2026-financial-results-total
2. **PONY AI Inc. and Toyota Launch Fully Driverless Commercial Services with Gen-7 bZ4X Robotaxi**
   - `article` · `pony-ai-d84f3366cac4dbd1` · 2026-11-16 · 小马智行
   - https://ir.pony.ai/news-releases/news-release-details/pony-ai-inc-and-toyota-launch-fully-driverless-commercial
3. **PONY AI Inc. and inDrive Announce Collaboration to Explore Autonomous Mobility in Kazakhstan Built on NVIDIA Hyperion**
   - `article` · `pony-ai-d69db3f93cb8863c` · 2026-10-22 · 小马智行
   - https://ir.pony.ai/news-releases/news-release-details/pony-ai-inc-and-indrive-announce-collaboration-explore
4. **PONY AI Inc. to Report Third Quarter 2026 Financial Results on November 18, 2026**
   - `article` · `pony-ai-673cbd0a12560f80` · 2026-10-20 · 小马智行
   - https://ir.pony.ai/news-releases/news-release-details/pony-ai-inc-report-third-quarter-2026-financial-results-november
5. **PONY AI Inc. Unveils New Gen-4 Robotruck in Collaboration with GAC Commercial Vehicle**
   - `article` · `pony-ai-f80f5ffae796c820` · 2026-09-14 · 小马智行
   - https://ir.pony.ai/news-releases/news-release-details/pony-ai-inc-unveils-new-gen-4-robotruck-collaboration-gac
6. **PONY AI Inc. and Verne Kick Off Fully Driverless Robotaxi Test Rides in Zagreb**
   - `article` · `pony-ai-f0c32afdf3619f8c` · 2026-09-10 · 小马智行
   - https://ir.pony.ai/news-releases/news-release-details/pony-ai-inc-and-verne-kick-fully-driverless-robotaxi-test-rides
7. **PONY AI Inc. Highlights Progress of Doha Robotaxi Commercial Operations at AEMOB Forum**
   - `article` · `pony-ai-fff6eb1d708505d6` · 2026-09-08 · 小马智行
   - https://ir.pony.ai/news-releases/news-release-details/pony-ai-inc-highlights-progress-doha-robotaxi-commercial

## PR Newswire Consumer Technology

`sourceId=prnewswire-tech` · 还需审核 `20` 条 · `sampleDigest=130586a184a12d29`

1. **Legal AI Software Market worth $21.43 billion by 2031 - Report by MarketsandMarkets™**
   - `article` · `prnewswire-tech-c3bcd9cf1ea297ff` · 2026-12-01 · 科技产业
   - https://www.prnewswire.com/news-releases/legal-ai-software-market-worth-21-43-billion-by-2031--report-by-marketsandmarkets-302953554.html
2. **"These Walls Can Talk": Strax Networks Unveils Patented AI-Powered Technology at Washington's Iconic Willard Hotel**
   - `article` · `prnewswire-tech-4edf71a0d50b7584` · 2026-12-01 · 科技产业
   - https://www.prnewswire.com/news-releases/these-walls-can-talk-strax-networks-unveils-patented-ai-powered-technology-at-washingtons-iconic-willard-hotel-302953996.html
3. **Health and life sciences in 2027: AI gets to work as accountability sets the pace**
   - `article` · `prnewswire-tech-4aa7c24a10a260bc` · 2026-12-01 · 科技产业
   - https://www.prnewswire.com/news-releases/health-and-life-sciences-in-2027-ai-gets-to-work-as-accountability-sets-the-pace-302952942.html
4. **2027 AFP FP&A Forum to Deliver Hands-On AI Learning for Finance Professionals**
   - `article` · `prnewswire-tech-4a9bc8d24ac8e4fb` · 2026-12-01 · 科技产业
   - https://www.prnewswire.com/news-releases/2027-afp-fpa-forum-to-deliver-hands-on-ai-learning-for-finance-professionals-302949969.html
5. **Jones Walker Unveils 2026 AI and Cybersecurity Survey Highlighting AI Governance Gap in the Construction Industry**
   - `article` · `prnewswire-tech-11856039eb1dc3ba` · 2026-12-01 · 科技产业
   - https://www.prnewswire.com/news-releases/jones-walker-unveils-2026-ai-and-cybersecurity-survey-highlighting-ai-governance-gap-in-the-construction-industry-302954150.html
6. **Automotive AI Market worth $60.43 billion by 2032 - Exclusive Report by MarketsandMarkets™**
   - `article` · `prnewswire-tech-0b785db7837f9fdf` · 2026-12-01 · 科技产业
   - https://www.prnewswire.com/news-releases/automotive-ai-market-worth-60-43-billion-by-2032---exclusive-report-by-marketsandmarkets-302953617.html

## PsiQuantum 官方动态

`sourceId=official-psiquantum` · 还需审核 `20` 条 · `sampleDigest=7b3da8f304a50308`

1. **PsiQuantum and AMD Collaborate to Build the Computing Foundation for Utility-Scale Quantum Computing**
   - `article` · `official-psiquantum-c5a9007449034f8f` · 2026-11-12 · PsiQuantum
   - https://www.psiquantum.com/news-import/psiquantum-amd-partnership-future-of-computing
2. **PsiQuantum Unveils Optical Circuit Switch Technology Built on Advanced, Low-Loss Silicon Photonics Platform**
   - `article` · `official-psiquantum-1858db31aa988490` · 2026-10-28 · PsiQuantum
   - https://www.psiquantum.com/news-import/psiquantum-unveils-optical-circuit-switch-technology-built-on-advanced-low-loss-silicon-photonics-platform
3. **PsiQuantum Receives Conditional $150 Million Loan Commitment from the U.S. Department of War to Advance Domestic Quantum Computing**
   - `article` · `official-psiquantum-5c37624fec866b1d` · 2026-10-08 · PsiQuantum
   - https://www.psiquantum.com/news-import/psiquantum-receives-conditional-150-million-loan-commitment-from-the-us-department-of-war
4. **PsiQuantum at IEEE Quantum Week 2026**
   - `article` · `official-psiquantum-47acda46da768caa` · 2026-09-09 · PsiQuantum
   - https://www.psiquantum.com/news-import/psiquantum-at-ieee-quantum-week-2026

## Reach Capital 官方动态

`sourceId=official-reach-capital` · 还需审核 `20` 条 · `sampleDigest=f66cc7cbebabac03`

1. **The Reach Holiday Gift Guide 2026**
   - `article` · `official-reach-capital-eed38eeb4748e44f` · 2026-11-19 · Reach Capital
   - https://www.reachcapital.com/resources/news/the-reach-holiday-gift-guide-2026
2. **AI Tutoring Benchmarks**
   - `article` · `official-reach-capital-e4009a7d97c04359` · 2026-11-16 · Reach Capital
   - https://www.reachcapital.com/resources/news/ai-tutoring-benchmarks
3. **As AI Reshapes Work, What Happens to Health Benefits?**
   - `article` · `official-reach-capital-17073e96000593f4` · 2026-11-16 · Reach Capital
   - https://www.reachcapital.com/resources/thought-leadership/ai-work-health-care-benefits
4. **AI Tutors Can Teach. Who Will Learn?**
   - `article` · `official-reach-capital-8a4605b863fc7733` · 2026-11-09 · Reach Capital
   - https://www.reachcapital.com/resources/thought-leadership/ai-tutors-benchmarks
5. **School Choice Has a Supply Problem. We Invested in KaiPod to Fix It.**
   - `article` · `official-reach-capital-d08586f99b0adbc6` · 2026-11-02 · Reach Capital
   - https://www.reachcapital.com/resources/news/microschool-kaipod-school-choice
6. **How Reach Invests in Math, Wherever Learning Happens**
   - `article` · `official-reach-capital-7974685bdb34a9df` · 2026-10-30 · Reach Capital
   - https://www.reachcapital.com/resources/thought-leadership/how-reach-invests-in-math-wherever-learning-happens

## Recursion Pharmaceuticals 官方动态

`sourceId=official-recursion` · 还需审核 `20` 条 · `sampleDigest=24716ff8c6ee157a`

1. **ADMET Predictions Get AI Boost, Federated Data Network Unites Pharma**
   - `article` · `official-recursion-d45d876291d478c9` · 2026-02-25 · Recursion Pharmaceuticals
   - https://recursion.com/news/admet-predictions-get-ai-boost-federated-data-network-unites-pharma
2. **2025's Fiercest Women in Life Sciences**
   - `article` · `official-recursion-ed0e5e2b6aaab21c` · 2025-11-17 · Recursion Pharmaceuticals
   - https://recursion.com/news/2025s-fiercest-women-in-life-sciences
3. **Accelerating AI Drug Discovery with Open Source Datasets**
   - `article` · `official-recursion-69ae5ccefe62a81a` · 2025-05-28 · Recursion Pharmaceuticals
   - https://recursion.com/news/accelerating-ai-drug-discovery-with-open-source-datasets
4. **Active Learning on Synthons for Molecular Design (SALSA)**
   - `article` · `official-recursion-861aed14ce78146e` · 2025-04-27 · Recursion Pharmaceuticals
   - https://recursion.com/news/active-learning-on-synthons-for-molecular-design-salsa

## Redwood Materials 官方动态

`sourceId=official-redwood-materials` · 还需审核 `20` 条 · `sampleDigest=99f94b286b25962b`

1. **How we’re using computer vision to recycle batteries at scale**
   - `article` · `official-redwood-materials-d219f2bb95239923` · 2026-11-19 · Redwood Materials
   - https://www.redwoodmaterials.com/news/how-computer-vision-is-recycling-batteries-at-industrial-scale
2. **Inside the Pack Manager: The power electronics behind Redwood's universal battery translator**
   - `article` · `official-redwood-materials-305c7070e6a9d911` · 2026-11-04 · Redwood Materials
   - https://www.redwoodmaterials.com/news/inside-the-pack-manager-the-power-electronics-behind-redwood-s-universal-battery-translator
3. **The Redwood Energy Ecosystem**
   - `article` · `official-redwood-materials-18b125d82cea6c9f` · 2026-10-14 · Redwood Materials
   - https://www.redwoodmaterials.com/news/the-redwood-energy-ecosystem
4. **2025: A defining year for Redwood**
   - `article` · `official-redwood-materials-b7ed5c141929c00c` · 2025-12-29 · Redwood Materials
   - https://www.redwoodmaterials.com/news/2025-a-defining-year-for-redwood

## Relativity Space 官方动态

`sourceId=official-relativity-space` · 还需审核 `20` 条 · `sampleDigest=29c381de752e380f`

当前没有可追溯的精确匹配记录。

## Rigetti Computing 官方动态

`sourceId=official-rigetti` · 还需审核 `20` 条 · `sampleDigest=1bb80673d9fe1115`

1. **Rigetti Computing Reports Third Quarter 2026 Financial Results | Rigetti & Co, LLC**
   - `article` · `official-rigetti-d2edf1dce474cf5d` · 2026-11-10 · Rigetti Computing
   - https://investors.rigetti.com/news-releases/news-release-details/rigetti-computing-reports-third-quarter-2026-financial-results
2. **Rigetti Computing to Report Third Quarter 2026 Financial Results and Host Conference Call on November 10, 2026 | Rigetti & Co, LLC**
   - `article` · `official-rigetti-b3be226bf3cf2b26` · 2026-10-27 · Rigetti Computing
   - https://investors.rigetti.com/news-releases/news-release-details/rigetti-computing-report-third-quarter-2026-financial-results
3. **Rigetti Signs Definitive Agreement for $100M with U.S. Government to Accelerate R&D for Superconducting Quantum Computing | Rigetti & Co, LLC**
   - `article` · `official-rigetti-4c37cef1e84de925` · 2026-09-08 · Rigetti Computing
   - https://investors.rigetti.com/news-releases/news-release-details/rigetti-signs-definitive-agreement-100m-us-government-accelerate

## Rocket Lab Investor Relations

`sourceId=rocket-lab` · 还需审核 `20` 条 · `sampleDigest=41da5b0826d3d798`

1. **MISSION SUCCESS: Rocket Lab Launches 101st Electron Mission**
   - `article` · `rocket-lab-131d96ad44577077` · 2026-11-26 · Rocket Lab
   - https://investors.rocketlabcorp.com/news-releases/news-release-details/mission-success-rocket-lab-launches-101st-electron-mission
2. **Rocket Lab Hits 100 Electron Launches, Fastest Commercial Rocket to Reach the Milestone**
   - `article` · `rocket-lab-6c5c5de1d0e0f2f3` · 2026-11-14 · Rocket Lab
   - https://investors.rocketlabcorp.com/news-releases/news-release-details/rocket-lab-hits-100-electron-launches-fastest-commercial-rocket
3. **Rocket Lab To Launch Milestone 100th Electron Rocket This Week**
   - `article` · `rocket-lab-3eb8926f790885a9` · 2026-11-12 · Rocket Lab
   - https://investors.rocketlabcorp.com/news-releases/news-release-details/rocket-lab-launch-milestone-100th-electron-rocket-week
4. **Twin Satellites Built by Rocket Lab for NASA's ESCAPADE Mission Complete Successful Trans-Mars Injection Burns, Setting Course for the Red Planet**
   - `article` · `rocket-lab-1ee2a6aedf3284da` · 2026-11-10 · Rocket Lab
   - https://investors.rocketlabcorp.com/news-releases/news-release-details/twin-satellites-built-rocket-lab-nasas-escapade-mission-complete
5. **Rocket Lab Announces Third Quarter 2026 Financial Results: Posts Record Revenue, $1.2 Billion or 52% Sequential Quarterly Backlog Growth, Positive GAAP Operating Cash Flow, and Guides to Record Revenue and Gross Margin E**
   - `article` · `rocket-lab-fb59165a40cfab79` · 2026-11-09 · Rocket Lab
   - https://investors.rocketlabcorp.com/news-releases/news-release-details/rocket-lab-announces-third-quarter-2026-financial-results-posts
6. **Rocket Lab Lands Over $515M in Neutron Launch Deals from Constellation Operators in Q3**
   - `article` · `rocket-lab-347e0f0f6966258d` · 2026-11-09 · Rocket Lab
   - https://investors.rocketlabcorp.com/news-releases/news-release-details/rocket-lab-lands-over-515m-neutron-launch-deals-constellation
7. **MISSION SUCCESS: Rocket Lab Launches 99th Electron Mission**
   - `article` · `rocket-lab-7bede82cc47bd46d` · 2026-11-02 · Rocket Lab
   - https://investors.rocketlabcorp.com/news-releases/news-release-details/mission-success-rocket-lab-launches-99th-electron-mission
8. **MISSION SUCCESS: Rocket Lab Launches 98th Electron Mission**
   - `article` · `rocket-lab-a411659bfb385606` · 2026-10-23 · Rocket Lab
   - https://investors.rocketlabcorp.com/news-releases/news-release-details/mission-success-rocket-lab-launches-98th-electron-mission
9. **Rocket Lab Announces Date of Third Quarter 2026 Financial Results**
   - `article` · `rocket-lab-b13532fa750b25ed` · 2026-10-20 · Rocket Lab
   - https://investors.rocketlabcorp.com/news-releases/news-release-details/rocket-lab-announces-date-third-quarter-2026-financial-results
10. **Rocket Lab Provides Update on Neutron Development and Adjusts Target Launch Timing**
   - `article` · `rocket-lab-c2ba859c6a8efc96` · 2026-10-14 · Rocket Lab
   - https://investors.rocketlabcorp.com/news-releases/news-release-details/rocket-lab-provides-update-neutron-development-and-adjusts

## Rocket Lab 官方动态

`sourceId=official-rocket-lab` · 还需审核 `20` 条 · `sampleDigest=77724e934eaa73a4`

当前没有可追溯的精确匹配记录。

## SambaNova Systems 官方动态

`sourceId=official-sambanova` · 还需审核 `20` 条 · `sampleDigest=625cf1bc38c5c508`

1. **The Air-Cooled Token Factory: Intel GPU D-Series + SambaRack SN50**
   - `article` · `official-sambanova-c89dc45838899805` · 2026-11-16 · SambaNova Systems
   - https://sambanova.ai/blog/the-air-cooled-token-factory-intel-gpu-d-series-sambarack-sn50
2. **SambaNova Completes First Close of $1B Financing at $11B Valuation**
   - `article` · `official-sambanova-d25d5c85a408bf76` · 2026-07-08 · SambaNova Systems
   - https://sambanova.ai/press/sambanova-completes-first-close-of-1b-financing-at-11b-valuation
3. **The First Disaggregated Inference Demo for AI Agents Is Live**
   - `article` · `official-sambanova-ccd1ef4e005b7d9f` · 2026-06-03 · SambaNova Systems
   - https://sambanova.ai/blog/first-disaggregated-inference-demo-for-ai-agents-live
4. **SambaNova and TEPCO Systems Partner to Deliver Energy-Efficient AI Infrastructure to Japan’s Power Sector**
   - `article` · `official-sambanova-38ee4d6c68bd6885` · 2026-04-21 · SambaNova Systems
   - https://sambanova.ai/press/sambanova-and-tepco-systems-partner-to-deliver-energy-efficient-ai-infrastructure-to-japans-power-sector

## Scale AI

`sourceId=scale-ai` · 还需审核 `20` 条 · `sampleDigest=59c5204e6b81208b`

当前没有可追溯的精确匹配记录。

## Scale AI 官方动态

`sourceId=official-scale-ai` · 还需审核 `20` 条 · `sampleDigest=8c779a20b6ea6a27`

1. **Scale CFO**
   - `article` · `scale-ai-82662626d9414fd2` · 2026-12-01 · Scale AI
   - https://scale.com/blog/scale-appoints-paul-vogel-as-chief-financial-officer
2. **Scale and NVIDIA Make Open Models Mission-Ready**
   - `article` · `scale-ai-725ce13a120572c7` · 2026-12-01 · Scale AI
   - https://scale.com/blog/scale-at-gtc-dc
3. **Hardening Nemotron at the Model Layer: Safety Post-Training for Four Enterprise Model Risks**
   - `article` · `scale-ai-2291dfe830801717` · 2026-12-01 · Scale AI
   - https://scale.com/blog/hardening-nemotron-at-the-model-layer
4. **The Anatomy of AI Deployment**
   - `article` · `scale-ai-71401b34359320b6` · 2026-11-04 · Scale AI
   - https://scale.com/blog/the-anatomy-of-ai-deployment

## Shield AI 官方动态

`sourceId=official-shield-ai` · 还需审核 `20` 条 · `sampleDigest=cb7d1c79ea7a5920`

1. **Shield opens Bengaluru engineering office to build autonomy in India, for India**
   - `article` · `official-shield-ai-a3937530464ba0a1` · 2026-11-13 · Shield AI
   - https://shield.ai/shield-opens-bengaluru-engineering-office-to-build-autonomy-in-india-for-india
2. **Shield and NIPPI Corporation to establish local maintenance and training support for V-BAT in Japan**
   - `article` · `official-shield-ai-42fccf745b183794` · 2026-11-11 · Shield AI
   - https://shield.ai/shield-and-nippi-corporation-to-establish-local-maintenance-and-training-support-for-v-bat-in-japan
3. **Shield to acquire Echodyne in a transaction valued at $5.3 billion and raise $2.5 billion at a $28.8 billion valuation**
   - `article` · `official-shield-ai-48c3c027a510893f` · 2026-11-05 · Shield AI
   - https://shield.ai/shield-to-acquire-echodyne-in-a-transaction-valued-at-5-3-billion-and-raise-2-5-billion-at-a-28-8-billion-valuation
4. **We Built the First X-BAT Prototype in One Year. Now We Put it to the Test.**
   - `article` · `official-shield-ai-e2b96df8dec874c2` · 2026-11-04 · Shield AI
   - https://shield.ai/we-built-the-first-x-bat-prototype-in-one-year-now-we-put-it-to-the-test

## Shopify 官方动态

`sourceId=official-shopify` · 还需审核 `20` 条 · `sampleDigest=f2fdedcdb46f85b5`

1. **What makes Shopify more than software: Fall '26 Edition**
   - `article` · `official-shopify-709109ffa23517f1` · 2026-10-29 · Shopify
   - https://www.shopify.com/news/fall-26-edition-feature
2. **Exponential: Shopify's Fall '26 Edition**
   - `article` · `official-shopify-5dd8eebbfb3bc639` · 2026-10-28 · Shopify
   - https://www.shopify.com/news/fall-26-edition-merchant
3. **Bringing shopping into the future: The Fall '26 Edition for developers**
   - `article` · `official-shopify-181904615f66410a` · 2026-10-28 · Shopify
   - https://www.shopify.com/news/fall-26-edition-developer
4. **Introducing Canvas: Opening the aperture on online store design**
   - `article` · `official-shopify-a88fdd5e12e85060` · 2026-10-01 · Shopify
   - https://www.shopify.com/news/introducing-canvas

## Shopify 官方动态

`sourceId=official-user-shopify` · 还需审核 `20` 条 · `sampleDigest=c5de1fb0e02dc3a7`

当前没有可追溯的精确匹配记录。

## Shopify 官方网站

`sourceId=user-source-source-auto-shopify` · 还需审核 `20` 条 · `sampleDigest=2ddbee055a110ae8`

当前没有可追溯的精确匹配记录。

## Sierra 官方动态

`sourceId=official-sierra` · 还需审核 `20` 条 · `sampleDigest=d4f3869695b488d4`

当前没有可追溯的精确匹配记录。

## SpaceX

`sourceId=spacex` · 还需审核 `20` 条 · `sampleDigest=e78bdebae031095b`

当前没有可追溯的精确匹配记录。

## SpaceX 官方动态

`sourceId=official-spacex` · 还需审核 `20` 条 · `sampleDigest=2ee599802d278cc1`

1. **SpaceX - Investor Relations**
   - `article` · `official-spacex-f0595d205f836407` · 2026-10-20 · SpaceX
   - https://ir.spacex.com/investors/default.aspx
2. **SpaceX - Stock Information**
   - `article` · `official-spacex-588b60530c989fb8` · 2026-10-20 · SpaceX
   - https://ir.spacex.com/stock-information/default.aspx

## Tempus AI 官方动态

`sourceId=official-tempus-ai` · 还需审核 `20` 条 · `sampleDigest=a6111d51beea3380`

当前没有可追溯的精确匹配记录。

## The Washington Post

`sourceId=user-source-source-the-washington-post` · 还需审核 `20` 条 · `sampleDigest=6875eba7ffcf8911`

1. **The Washington Post：Nvidia’s Jensen Huang will sit for a transcribed interview today with the leaders of the House’s Foreign Affairs and China select committees, two of h**
   - `article` · `user-source-source-the-washington-post-e67781c90fae899f` · 2026-12-01 · 科技产业
   - https://x.com/washingtonpost/status/2127764842828238982
2. **The Washington Post：Haloti Ngata, a dominant defensive tackle and a 2013 Super Bowl champion with the Baltimore Ravens, died Monday. He was 42. The Ravens said the team i**
   - `article` · `user-source-source-the-washington-post-ce7ec248eb6611c3` · 2026-12-01 · 科技产业
   - https://x.com/washingtonpost/status/2127749709649309920
3. **The Washington Post：Analysis: As Senate Democrats decide who should be their leader, they’re also debating what their party can get done in Congress these next two years**
   - `article` · `user-source-source-the-washington-post-c34f27cc9afc08d7` · 2026-12-01 · 科技产业
   - https://x.com/washingtonpost/status/2127734523030802463
4. **The Washington Post：AI company Anthropic released a series of claimed breakthroughs in encryption that could one day force computer scientists to reevaluate how to secure**
   - `article` · `user-source-source-the-washington-post-91990444ff906082` · 2026-12-01 · Anthropic
   - https://x.com/washingtonpost/status/2127674123358810420
5. **The Washington Post：Democrats will hold a closed vote later today on whether to reelect Sen. Chuck Schumer (D-New York) as the party’s leader in the Senate or replace him**
   - `article` · `user-source-source-the-washington-post-8b038a10c0426958` · 2026-12-01 · 科技产业
   - https://x.com/washingtonpost/status/2127757144309039439
6. **The Washington Post：D.C. saw a decline in public school enrollment this fall, with Latino students disproportionately affected amid an increased federal presence that has**
   - `article` · `user-source-source-the-washington-post-835abde620ca15e8` · 2026-12-01 · 科技产业
   - https://x.com/washingtonpost/status/2127704319822635069
7. **The Washington Post：A 2024 study that the long-lasting health consequences of flu eclipse by a large degree the symptoms when you first catch it, said Ziyad Al-Aly, a sen**
   - `article` · `user-source-source-the-washington-post-59e4972235dcfa9f` · 2026-12-01 · 科技产业
   - https://x.com/washingtonpost/status/2127689244067938559
8. **The Washington Post：The National Weather Service issued its most intense warning for flash flooding and excessive rainfall across the entire Los Angeles region today. Thr**
   - `article` · `user-source-source-the-washington-post-5183151d1c2ecb5a` · 2026-12-01 · 科技产业
   - https://x.com/washingtonpost/status/2127768458146279778
9. **The Washington Post：The top Republican and Democrat on the House Intelligence Committee will not attend a closed-door interview with Jensen Huang on Tuesday, the Nvidia C**
   - `article` · `user-source-source-the-washington-post-4fd0b59439744741` · 2026-12-01 · 科技产业
   - https://x.com/washingtonpost/status/2127719421879759300
10. **The Washington Post：Column: As empty nesters, you finally have the time, energy and freedom to do whatever you put on the back burner. But, you might also find that life**
   - `article` · `user-source-source-the-washington-post-1529e7fdf472c4ca` · 2026-12-01 · 科技产业
   - https://x.com/washingtonpost/status/2127658988716093718

## The Washington Post

`sourceId=user-x-washingtonpost` · 还需审核 `20` 条 · `sampleDigest=f7efb455dec04697`

当前没有可追溯的精确匹配记录。

## Upstage 官方动态

`sourceId=official-upstage` · 还需审核 `20` 条 · `sampleDigest=eaf4eef74aaa21d1`

当前没有可追溯的精确匹配记录。
