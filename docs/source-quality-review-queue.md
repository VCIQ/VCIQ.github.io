# 信源人工质量抽样队列

周期：`2027-01`；信源健康快照：`2027-01-01T05:43:42+00:00`。

目标为每个来源累计 **20** 条人工审查记录。当前有 **14** 个来源已具备足量候选，**1134** 个来源仍缺少可审记录。

## 审核规则

1. 只按本页给出的 record ID 与原始 URL 审核，不用名称相似度自行补归属。
2. 对每个来源最多审核 `reviewNeeded` 条；若已人工审核过某条，不要重复计数。
3. 完成后仍将汇总结果写入现有 `config/source_quality_reviews.json`，不改 schema。
4. 在该 review 的 `notes` 中记录 `sampleDigest=<值>`，以便从 Git 历史追溯本次具体样本。

| 来源 | 等级 | 已审/目标 | 还需 | 可用记录 | 队列状态 | sampleDigest |
|---|---|---:|---:|---:|---|---|
| arXiv · Core AI companies | B | 0/20 | 20 | 39 | 可审核 | `f3556b907cb6e593` |
| The Washington Post | B | 0/20 | 20 | 233 | 可审核 | `336f5647c60e8ad7` |
| CNET | C | 0/20 | 20 | 20 | 可审核 | `a15cee25ebceff3c` |
| Mashable | C | 0/20 | 20 | 27 | 可审核 | `8928b9f8489baf23` |
| Notebookcheck | C | 0/20 | 20 | 58 | 可审核 | `b704a56bbfb7c367` |
| PR Newswire Consumer Technology | C | 0/20 | 20 | 108 | 可审核 | `775b981d7d71644e` |
| TechRadar | C | 0/20 | 20 | 47 | 可审核 | `3df43a672a8d8197` |
| The Verge | C | 0/20 | 20 | 21 | 可审核 | `bbd7baa29e4d42c2` |
| TNW | C | 0/20 | 20 | 26 | 可审核 | `e01d0394b3bbfb86` |
| Tom's Hardware | C | 0/20 | 20 | 61 | 可审核 | `92e0f8a2d56c6888` |
| 新浪财经 | C | 0/20 | 20 | 117 | 可审核 | `fbea9a32589ab444` |
| 钛媒体 | C | 0/20 | 20 | 149 | 可审核 | `288befb12d0a6b73` |
| 雷峰网 | C | 0/20 | 20 | 21 | 可审核 | `51de9918685d941d` |
| 麻省理工科技评论中文网 | C | 0/20 | 20 | 28 | 可审核 | `beda8da6fe259c58` |
| 上海证券交易所 | A | 0/20 | 20 | 1 | 记录不足 | `09e71bb6e39f1bd3` |
| 深圳证券交易所 | A | 0/20 | 20 | 0 | 记录不足 | `79d81b93ce9ef8d8` |
| 美国证券交易委员会 SEC | A | 0/20 | 20 | 0 | 记录不足 | `630e8adb9e4fccb2` |
| Alibaba Group 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `faac43157ea7e66b` |
| Alibaba Group 官方网站 | B | 0/20 | 20 | 0 | 记录不足 | `f048d2b6eefe7a58` |
| AliExpress 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `14f3db6314bc0885` |
| AliExpress 官方网站 | B | 0/20 | 20 | 8 | 记录不足 | `680bc9bf786abd18` |
| Allen Institute 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `396a505f6cec0a46` |
| AMD Newsroom | B | 0/20 | 20 | 0 | 记录不足 | `842b148c0aa632d6` |
| AMD 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `53aeea4ba020b7ba` |
| Andrej Karpathy | B | 0/20 | 20 | 0 | 记录不足 | `94a6b44aa75d287b` |
| Anduril Industries 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `cacf02faa7b29810` |
| Anthropic | B | 0/20 | 20 | 0 | 记录不足 | `c70eca6b0f88f44d` |
| Anthropic | B | 0/20 | 20 | 3 | 记录不足 | `6dacf669af1dd82b` |
| Anthropic | B | 0/20 | 20 | 0 | 记录不足 | `b12237e8fe9d0d39` |
| Anthropic 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `ce48668c9ee5725d` |
| ASML 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `6fb7f5773156c3f8` |
| Aurora Innovation 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `cac901da1a9ea146` |
| Axiom Space 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `9ec84b13ea6e68f0` |
| Cartesia 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `b1c108fc0a680bf4` |
| CATL | B | 0/20 | 20 | 0 | 记录不足 | `8baf1838b7b24434` |
| Cerebras Systems | B | 0/20 | 20 | 0 | 记录不足 | `77b30b8a88051252` |
| Cerebras Systems · 官方网站 | B | 0/20 | 20 | 0 | 记录不足 | `577856b2048b3f6d` |
| Cerebras Systems · 官方网站 | B | 0/20 | 20 | 0 | 记录不足 | `7b41847bd48a261e` |
| Cerebras Systems · 官方网站 | B | 0/20 | 20 | 0 | 记录不足 | `d12a01499bac284c` |
| Cerebras Systems 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `4eaa13e5dfbed84c` |
| Commonwealth Fusion Systems 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `22309084a7a95cff` |
| Coursera 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `c9e4d735f67257b5` |
| Databricks 官方动态 | B | 0/20 | 20 | 1 | 记录不足 | `609c3ff8e611bcc3` |
| DeepSeek | B | 0/20 | 20 | 0 | 记录不足 | `6f7ac1823da81d2e` |
| DeepSeek 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `10722bca6cabb68c` |
| DeepSeek 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `abeb77dbd485e546` |
| Demis Hassabis | B | 0/20 | 20 | 0 | 记录不足 | `11d0129584e9072e` |
| EHang 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `3fe6feefeb0c26b9` |
| EHang 官方网站 | B | 0/20 | 20 | 2 | 记录不足 | `a4a80f68a5cf6fca` |
| Euclyd 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `89f9bc9456f850a9` |
| Figure AI | B | 0/20 | 20 | 0 | 记录不足 | `889393fb69a5b305` |
| Figure AI 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `093bd0070133b59f` |
| Form Energy 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `2de8708683602d68` |
| Founders Fund · 核心团队页 | B | 0/20 | 20 | 0 | 记录不足 | `72a885255cad56d1` |
| Geo Group 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `f29336d173e8285b` |
| Glean 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `8955a0c76b81e41a` |
| Google AI | B | 0/20 | 20 | 2 | 记录不足 | `c173c9c0b4902b0d` |
| Google DeepMind | B | 0/20 | 20 | 0 | 记录不足 | `d4e7307e65145afa` |
| Google DeepMind | B | 0/20 | 20 | 1 | 记录不足 | `6c444a970ae3aa25` |
| Google DeepMind | B | 0/20 | 20 | 5 | 记录不足 | `470fb20770c13467` |
| Google DeepMind | B | 0/20 | 20 | 2 | 记录不足 | `333e1b580d7d1a31` |
| Google 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `d3ab2de1f60c4c51` |
| Google 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `7f5249f68ce29d5c` |
| Google 官方网站 | B | 0/20 | 20 | 2 | 记录不足 | `2cc5544e3a0e4709` |
| Groq 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `dd6f39a703e9c106` |
| Harvey 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `ed3a2d556bc66075` |
| Helion Energy 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `64e5de77c10502b2` |
| Horizon3 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `73ffa31fcd8b14a8` |
| Hugging Face 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `9168750e49a84bb8` |
| HUIXI-AI / RhinoForge | B | 0/20 | 20 | 0 | 记录不足 | `d3410170df6b8582` |
| Intuitive Surgical 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `93450e50494fae18` |
| Intuitive Surgical 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `1e06cd2cdc62f1aa` |
| Intuitive Surgical 官方网站 | B | 0/20 | 20 | 1 | 记录不足 | `8fc8c461785181ec` |
| IonQ | B | 0/20 | 20 | 0 | 记录不足 | `ba3a47ae93a7b70d` |
| IonQ 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `85ba6807c3d6b20b` |
| Joby Aviation 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `4e6e192b4b00e054` |
| Kleiner Perkins · 核心团队页 | B | 0/20 | 20 | 0 | 记录不足 | `f7fee307e61af721` |
| Kleiner Perkins · 核心团队页 | B | 0/20 | 20 | 0 | 记录不足 | `da7555d2eabf985a` |
| Lazada 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `38e572c3a964fe5b` |
| Lazada 官方网站 | B | 0/20 | 20 | 0 | 记录不足 | `a6f8710377754f07` |
| Lightspeed Venture Partners · 核心团队页 | B | 0/20 | 20 | 0 | 记录不足 | `98cff7d33f01cce9` |
| Manifold Bio 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `3c62ba681d1f5e65` |
| MiniMax | B | 0/20 | 20 | 0 | 记录不足 | `e1517be14d06cdb7` |
| MiniMax 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `70c1dd24e6287dda` |
| Mobileye 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `7c09e66fc7b197ee` |
| Modular 官方动态 | B | 0/20 | 20 | 2 | 记录不足 | `064d7b04b7c408ac` |
| OLIX 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `704b8c63d3e81641` |
| Omilia 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `bf2715f68601393b` |
| OpenAI | B | 0/20 | 20 | 0 | 记录不足 | `7d3194f79e645c42` |
| OpenAI | B | 0/20 | 20 | 4 | 记录不足 | `f44a672df2bfd66d` |
| OpenAI | B | 0/20 | 20 | 0 | 记录不足 | `b5b8b9c23c573948` |
| OpenAI 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `8f83eab02e36d396` |
| OpenAI 官方新闻 | B | 0/20 | 20 | 0 | 记录不足 | `253c98b450b27cca` |
| Perplexity 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `ff22b92ab74ddce8` |
| Pony.ai Investor Relations | B | 0/20 | 20 | 1 | 记录不足 | `2bbbb82ed3434710` |
| PsiQuantum 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `1d15565e0315a550` |
| Reach Capital 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `a9e150f095bd90d2` |
| Recursion Pharmaceuticals 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `840715263d0f33f5` |
| Redwood Materials 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `6691563cdb3a737a` |
| Relativity Space 官方动态 | B | 0/20 | 20 | 0 | 记录不足 | `29c381de752e380f` |

这里只展示前 100 个来源；完整队列见 JSON 文件。

## arXiv · Core AI companies

`sourceId=arxiv-ai` · 还需审核 `20` 条 · `sampleDigest=f3556b907cb6e593`

1. **Survival of the Strongest? Power, Institutions, and Communication in Societies of LLM Agents**
   - `article` · `arxiv-ai-e62c41e3650f6f41` · 2026-12-30 · 科技产业
   - https://arxiv.org/abs/2612.48376v1
2. **Selective Answer Replacement in Frozen Language Models**
   - `article` · `arxiv-ai-da2cdf61eedf3acb` · 2026-12-30 · 科技产业
   - https://arxiv.org/abs/2612.48651v1
3. **Maximum Matching in General Graphs in Almost-Linear Time: An Exposition of an OpenAI Result**
   - `article` · `arxiv-ai-c14c76d66eab7c9e` · 2026-12-30 · OpenAI
   - https://arxiv.org/abs/2612.48720v1
4. **A Linear-Time 2-Approximation for Shortest Common Superstring**
   - `article` · `arxiv-ai-9131f2cab6b93d28` · 2026-12-30 · 科技产业
   - https://arxiv.org/abs/2612.48551v1
5. **Elastic Unified-Memory Co-Packing: Bidirectional KV-Sandbox Slab Swapping and Lifecycle-Aware Admission for Local AI Agent Fleets**
   - `article` · `arxiv-ai-9112cf93946a010d` · 2026-12-30 · 科技产业
   - https://arxiv.org/abs/2612.47674v1
6. **Subexponential Algorithms for Vertex-Ordering Problems**
   - `article` · `arxiv-ai-90c0225484264185` · 2026-12-30 · 科技产业
   - https://arxiv.org/abs/2612.48266v1
7. **A geometric account of the solution to the Dixmier unitarisability problem**
   - `article` · `arxiv-ai-62c84ed69477a278` · 2026-12-30 · 科技产业
   - https://arxiv.org/abs/2612.48798v1
8. **$2.21t$ choices suffice**
   - `article` · `arxiv-ai-e8c32efa2a86f3d2` · 2026-12-29 · 科技产业
   - https://arxiv.org/abs/2612.45991v1
9. **Recursive Sim-to-Real: Co-Evolving a Simulator and a Policy through Physical Self-Improvement**
   - `article` · `arxiv-ai-bd771066c1af3dc0` · 2026-12-29 · 科技产业
   - https://arxiv.org/abs/2612.46234v1
10. **CompanySim: Beyond Industry Taxonomies with Open Embeddings for Comparable-Company Retrieval**
   - `article` · `arxiv-ai-a1f80aaea18e954a` · 2026-12-29 · 科技产业
   - https://arxiv.org/abs/2612.46667v1
11. **Fractional vs. expectation thresholds: An exposition of a variation of OpenAI's proof of Talagrand's Conjecture**
   - `article` · `arxiv-ai-7d18752a96dbc8eb` · 2026-12-29 · OpenAI
   - https://arxiv.org/abs/2612.46441v1
12. **Reeb Development and Sasaki Graph Uniformization: A Survey**
   - `article` · `arxiv-ai-66dcda74f28a5942` · 2026-12-29 · 科技产业
   - https://arxiv.org/abs/2612.46187v1
13. **SeamForge: Closing the Formal-to-Physical Seam via Automated Dimensional-Nullspace Obstruction Synthesis, Symmetry-Breaking Retraction, and Anti-Gaming Verification**
   - `article` · `arxiv-ai-3540dbc634e17f5f` · 2026-12-29 · 科技产业
   - https://arxiv.org/abs/2612.47360v1
14. **Rich unit circles and planar unit distances**
   - `article` · `arxiv-ai-28d92b0ed7870971` · 2026-12-29 · 科技产业
   - https://arxiv.org/abs/2612.46499v1
15. **Should Chinese Open-Weight Language Models Be Trusted in Production? A Controlled Comparison of Five Chinese and Five US Models**
   - `article` · `arxiv-ai-fe9994330e6313c7` · 2026-12-28 · 科技产业
   - https://arxiv.org/abs/2612.45073v1
16. **A crossing lemma with constant 2/27**
   - `article` · `arxiv-ai-f84ee24686492dcc` · 2026-12-28 · 科技产业
   - https://arxiv.org/abs/2612.44886v1
17. **Finite type invariants of exotic four spheres and string links**
   - `article` · `arxiv-ai-c27023285759344b` · 2026-12-28 · 科技产业
   - https://arxiv.org/abs/2612.44730v1
18. **Limit Points of Normalised Prime Gaps Under the Elliott-Halberstam Conjecture**
   - `article` · `arxiv-ai-78418eac1613b8b9` · 2026-12-28 · 科技产业
   - https://arxiv.org/abs/2612.45187v1
19. **mdx-MaaS: A Scalable AI Inference Service on the Academic Cloud mdx**
   - `article` · `arxiv-ai-23dadc4bf13e3217` · 2026-12-28 · 科技产业
   - https://arxiv.org/abs/2612.44181v1
20. **When Agents Marry: Mathematical Modeling of the "Ritual Trap" and Out-of-Band Communication in Autonomous Swarms**
   - `article` · `arxiv-ai-7cb0506e92cda6cb` · 2026-12-27 · 科技产业
   - https://arxiv.org/abs/2612.43945v1

## The Washington Post

`sourceId=user-source-source-the-washington-post` · 还需审核 `20` 条 · `sampleDigest=336f5647c60e8ad7`

1. **The Washington Post：Those we lost in 2026 showed us that trailblazers come in many forms. Here are snippets from The Post’s obituaries of 30 people who died in 2026: http**
   - `article` · `user-source-source-the-washington-post-fe85a5fc19a09f42` · 2027-01-01 · 科技产业
   - https://x.com/washingtonpost/status/2138855247128793463
2. **The Washington Post：Ivan Mullins’s older sister, Billie Joe, had run away before. A teenager with stubborn streak, she always came home to the West Virginia hills. A week**
   - `article` · `user-source-source-the-washington-post-e0311e4943adaaf1` · 2027-01-01 · 科技产业
   - https://x.com/washingtonpost/status/2138825047217222062
3. **The Washington Post：Cuban President Miguel Díaz-Canel, in a New Year’s Eve message, thanked the Cuban people, “who do not surrender, who do not sell out.” https://t.co/zI**
   - `article` · `user-source-source-the-washington-post-d29977bb67057630` · 2027-01-01 · 科技产业
   - https://x.com/washingtonpost/status/2138836369036226745
4. **The Washington Post：RT @ddiamond: BREAKING: Federal panel just advanced Trump's planned Lincoln Memorial promenade. The panel, packed with Trump allies, also…**
   - `article` · `user-source-source-the-washington-post-c4a22f2581c63c3c` · 2027-01-01 · 科技产业
   - https://x.com/washingtonpost/status/2138819366741229841
5. **The Washington Post：One of the students charged in connection with a fight at Potomac Falls High School in Loudoun County was 21 years old. His age sparked debate around**
   - `article` · `user-source-source-the-washington-post-ab8e9e7d7cb66265` · 2027-01-01 · 科技产业
   - https://x.com/washingtonpost/status/2138843911372071201
6. **The Washington Post：Supreme Court Chief Justice John G. Roberts Jr. stressed the importance of the independence of the courts and championed the judiciary’s ability to re**
   - `article` · `user-source-source-the-washington-post-5e3f3625040a1da2` · 2027-01-01 · 科技产业
   - https://x.com/washingtonpost/status/2138828814994035165
7. **The Washington Post：Andrew Zimmern has traveled to more than 150 countries. “One of my favorite questions to ask someone is where they would take their grandmother for lu**
   - `article` · `user-source-source-the-washington-post-47424a143cc996e0` · 2027-01-01 · 科技产业
   - https://x.com/washingtonpost/status/2138847701416464499
8. **The Washington Post：President Trump named EPA Administrator Lee Zeldin the acting ambassador to the United Nations, days after the international body’s leader condemned t**
   - `article` · `user-source-source-the-washington-post-2318b3cb9273bcde` · 2027-01-01 · 科技产业
   - https://x.com/washingtonpost/status/2138821268031803827
9. **The Washington Post：President Trump ended the year with market turbulence, as oil and copper prices surged due to new tariffs and reports of possible strikes on Iran. The**
   - `article` · `user-source-source-the-washington-post-0a50c7007f3f8e29` · 2027-01-01 · 科技产业
   - https://x.com/washingtonpost/status/2138840151916699966
10. **The Washington Post：It’s easy to assume that original art is for serious collectors with big budgets. But there’s a lot of art beyond the rarefied world of high-end galle**
   - `article` · `user-source-source-the-washington-post-075e3d729fcea4f9` · 2027-01-01 · 科技产业
   - https://x.com/washingtonpost/status/2138832611925540892
11. **The Washington Post：Out: zoo tragedies and presidential vanity projects. In: animal comedies and congressional oversight projects. Behold “The List”: The Post’s guide to**
   - `article` · `user-source-source-the-washington-post-fbe2fa87b6a48d0c` · 2026-12-31 · 科技产业
   - https://x.com/washingtonpost/status/2138674071889911984
12. **The Washington Post：Although Train has seen its share of jokes over the years about inescapable earworms that critics dub cringeworthy (such as the jaunty “Hey, Soul Sist**
   - `article` · `user-source-source-the-washington-post-eb91f438404f818e` · 2026-12-31 · 科技产业
   - https://x.com/washingtonpost/status/2138470210348724230
13. **The Washington Post：Speaking at an FBI ceremony this month, President Trump touted what his administration has framed as a crowning achievement of his second White House**
   - `article` · `user-source-source-the-washington-post-d626c64e85bdc9f7` · 2026-12-31 · 科技产业
   - https://x.com/washingtonpost/status/2138643880333500765
14. **The Washington Post：RT @tashanreed: Many have labeled Jayden Daniels injury prone. He's unfazed by it. “I wouldn’t say it bothers me,” Daniels told me. "It j…**
   - `article` · `user-source-source-the-washington-post-bb1b2bec2ba27659` · 2026-12-31 · 科技产业
   - https://x.com/washingtonpost/status/2138662138508124330
15. **The Washington Post：RT @travismandrews: This year, I'm thrilled to have co-piloted that totem of the Style section: The List. Here's everything that's In a…**
   - `article` · `user-source-source-the-washington-post-b13d6e7e585a6483` · 2026-12-31 · 科技产业
   - https://x.com/washingtonpost/status/2138642981523775787
16. **The Washington Post：President Trump’s deputies on Thursday will convene a hearing intended to expedite some of his most controversial construction projects as they race t**
   - `article` · `user-source-source-the-washington-post-afc9539a8c34d1bb` · 2026-12-31 · 科技产业
   - https://x.com/washingtonpost/status/2138655188223230406
17. **The Washington Post：The Trump administration’s campaign to expel millions of immigrants from the country is reshaping the labor market, especially food processing, elder**
   - `article` · `user-source-source-the-washington-post-aab426071466ecf3` · 2026-12-31 · 科技产业
   - https://x.com/washingtonpost/status/2138677833949958375
18. **The Washington Post：Planning not to drink this New Year’s Eve? Keep your response clear and direct if people ask why. “It’s not necessary to offer all the details and jus**
   - `article` · `user-source-source-the-washington-post-aa8f71d1233b8fbc` · 2026-12-31 · 科技产业
   - https://x.com/washingtonpost/status/2138681694316073342
19. **The Washington Post：María Corina Machado, the Nobel Peace Prize laureate and Venezuelan political opposition leader, is in a bind, unable or unwilling to criticize the U.**
   - `article` · `user-source-source-the-washington-post-a9fa8ab2b6aacde3` · 2026-12-31 · 科技产业
   - https://x.com/washingtonpost/status/2138662728084385938
20. **The Washington Post：RT @MerylKornfield: The Park Service had a cheaper plan to fix the Reflecting Pool and warned ideas from Trump’s golf course manager had se…**
   - `article` · `user-source-source-the-washington-post-a7e9d336ef867161` · 2026-12-31 · 科技产业
   - https://x.com/washingtonpost/status/2138646838903283795

## CNET

`sourceId=professional-media-cnet` · 还需审核 `20` 条 · `sampleDigest=a15cee25ebceff3c`

1. **Apple Intelligence on iPhone Annoying You? How to Turn Off Features in iOS 27**
   - `article` · `professional-media-cnet-e813b6b887650f0f` · 2026-12-31 · 科技产业
   - https://www.cnet.com/tech/services-and-software/turn-off-apple-intelligence-siri-ai
2. **NSA Names Vulnerable Cryptographic Algorithms, Reiterates Urgent Advisory**
   - `article` · `professional-media-cnet-7ac8b0cf08cce597` · 2026-12-31 · 科技产业
   - https://www.cnet.com/tech/services-and-software/nsa-names-vulnerable-cryptographic-algorithms-reiterates-urgent-advisory
3. **What Will AI Break in 2027?**
   - `article` · `professional-media-cnet-7a3531f220d49cbd` · 2026-12-31 · 科技产业
   - https://www.cnet.com/tech/services-and-software/what-will-ai-break-in-2027
4. **A New Camera for the Next Era of Proactive Home Security**
   - `article` · `professional-media-cnet-698eaadbb35ebcde` · 2026-12-31 · 科技产业
   - https://www.cnet.com/paid-content/a-new-camera-for-the-next-era-of-proactive-home-security
5. **From OpenClaw to Muse, 2026 Was the Year of the AI Agent**
   - `article` · `professional-media-cnet-69521f29469d0865` · 2026-12-31 · 科技产业
   - https://www.cnet.com/tech/services-and-software/from-openclaw-to-muse-2026-was-the-year-of-the-ai-agent
6. **Bots Buying From Bots: A Glimpse Into the Next Internet, Where Agents Run the Show**
   - `article` · `professional-media-cnet-5a3750db0a01b13f` · 2026-12-31 · 科技产业
   - https://www.cnet.com/tech/bots-buying-from-bots-next-internet-ai-agents
7. **Disney Leaned Hard Into AI and Robots in 2026. What Comes Next?**
   - `article` · `professional-media-cnet-0e03bcae94f1e451` · 2026-12-30 · 科技产业
   - https://www.cnet.com/tech/disney-ai-robots-2026-what-next
8. **Anthropic Disables System-Scanning Software on Claude Apps**
   - `article` · `professional-media-cnet-a6028a27e60405a0` · 2026-12-29 · Anthropic
   - https://www.cnet.com/tech/services-and-software/anthropic-disables-system-scanning-software-on-claude-apps
9. **I Used ChatGPT to Plan and Budget a Trip I Thought I Couldn’t Afford**
   - `article` · `professional-media-cnet-94f5463d027dc218` · 2026-12-29 · OpenAI
   - https://www.cnet.com/tech/services-and-software/how-to-budget-travel-chatgpt
10. **My First Time Using the Gemini Agent Was Both Frustrating and Impressive**
   - `article` · `professional-media-cnet-4643646b54cf449d` · 2026-12-29 · 科技产业
   - https://www.cnet.com/tech/services-and-software/first-time-using-gemini-agent-google-frustrating-impressive
11. **Your PlayStation Data May Be Training Sony’s AI**
   - `article` · `professional-media-cnet-32d3dc1c6e3af424` · 2026-12-29 · 科技产业
   - https://www.cnet.com/tech/gaming/playstation-data-training-sony-ai
12. **Let AI Create Your New Year’s Eve Travel Plans**
   - `article` · `professional-media-cnet-dfc0300693676c5b` · 2026-12-28 · 科技产业
   - https://www.cnet.com/tech/services-and-software/how-to-ai-travel-planner-new-year
13. **CES 2027: What to Expect | Tech Today**
   - `article` · `professional-media-cnet-c7620d65586b32cf` · 2026-12-28 · 科技产业
   - https://www.cnet.com/videos/ces-2027-what-to-expect-tech-today
14. **The AI Movie ‘Gods Don’t Give Gifts’ Is a Bad Movie and a Fascinating Experiment**
   - `article` · `professional-media-cnet-1e914fbce717a570` · 2026-12-28 · 科技产业
   - https://www.cnet.com/culture/entertainment/ai-movie-gods-dont-give-gifts-review
15. **Using AI Every Day? These 8 Privacy Tips Can Help Keep Your Data Safe**
   - `article` · `professional-media-cnet-429c93df8ed0744f` · 2026-12-25 · 科技产业
   - https://www.cnet.com/tech/services-and-software/follow-these-8-tips-from-security-experts-to-stay-safe-when-using-ai-chatbots
16. **You Don’t Need AI to Fix Your Stupid Smart TV**
   - `article` · `professional-media-cnet-884de1cb3670192b` · 2026-12-24 · 科技产业
   - https://www.cnet.com/tech/home-entertainment/using-ai-to-vibe-code-your-tv-is-stupid
17. **Friend’s $999 Monthly AI Pendant Plan Now Costs Almost as Much as Your Rent**
   - `article` · `professional-media-cnet-527b99879b7bc6f2` · 2026-12-24 · 科技产业
   - https://www.cnet.com/tech/services-and-software/friend-ai-pendant-plan-999-monthly-subscription
18. **Meet Pangram, the AI Detector Dividing the Literary World**
   - `article` · `professional-media-cnet-fbfe0f4516b16728` · 2026-12-23 · 科技产业
   - https://www.cnet.com/tech/pangram-ai-detector-dividing-literary-world
19. **Stop Falling for AI Photos: Google’s SynthID Spots AI-Generated Slop**
   - `article` · `professional-media-cnet-e0c51970758b3156` · 2026-12-23 · 科技产业
   - https://www.cnet.com/tech/services-and-software/google-synthid-tool-spots-ai-fake-photos-and-video
20. **The New York Times Embraces Photoshop Again Now That Adobe Lets You Turn Off AI**
   - `article` · `professional-media-cnet-3037f8863546f164` · 2026-12-23 · 科技产业
   - https://www.cnet.com/tech/generative-ai-adobe-added-off-switch-photoshop-and-lightroom

## Mashable

`sourceId=professional-media-mashable` · 还需审核 `20` 条 · `sampleDigest=8928b9f8489baf23`

1. **Award-winning author denies his stories are AI-generated**
   - `article` · `professional-media-mashable-7f027c37d93513c1` · 2026-12-31 · 科技产业
   - https://mashable.com/tech/ai-generated-author-kailum-graves-accused-award-winning-australian
2. **Silicon Valley is hiring witches. We asked one why.**
   - `article` · `professional-media-mashable-755a5ebb3115fc70` · 2026-12-31 · 科技产业
   - https://mashable.com/life/silicon-valley-ai-executives-hiring-witches-astrologers
3. **Hackers targeted Anthropic in Christmas AI breach that exposed Google code**
   - `article` · `professional-media-mashable-5806c910bed85c09` · 2026-12-31 · Anthropic
   - https://mashable.com/tech/anthropic-holiday-ai-hack-google-gemini-models
4. **Wyoming, Virginia declare state of emergency following AI cyberattacks**
   - `article` · `professional-media-mashable-2748e349c8f5c544` · 2026-12-31 · 科技产业
   - https://mashable.com/tech/wyoming-ai-cyberattack-state-of-emergency
5. **Goodbye Camera Coach: Google kills a signature AI feature on Pixel phones due to lack of use**
   - `article` · `professional-media-mashable-d62330c6881287de` · 2026-12-30 · 科技产业
   - https://mashable.com/tech/google-ai-pixel-camera-coach-shut-down-jan-31
6. **Elon Musk, Sam Altman, and Mark Zuckerberg are headed to Congress over AI regulation**
   - `article` · `professional-media-mashable-66bafcc7da394a90` · 2026-12-30 · 科技产业
   - https://mashable.com/tech/elon-musk-sam-altman-zuckerberg-congress-ai-regulation-hearing
7. **Google hacked: Code stolen from two Gemini models**
   - `article` · `professional-media-mashable-10ded5dad03e8b74` · 2026-12-30 · 科技产业
   - https://mashable.com/tech/google-gemini-hack
8. **Microsoft AI CEOs predictions for 2027 are straight out of science fiction (and that should frighten you)**
   - `article` · `professional-media-mashable-07e18dce76453603` · 2026-12-30 · 科技产业
   - https://mashable.com/tech/microsoft-ceo-mustafa-suleyman-ai-predictions-2027
9. **Take some of the detective work out of coding for just $19.97**
   - `article` · `professional-media-mashable-d818566dfbb87db4` · 2026-12-29 · 科技产业
   - https://mashable.com/tech/dec-29-microsoft-visual-studio-professional-2026
10. **Metas AI chief reportedly called humans stupid, a slur, and said AI will replace them**
   - `article` · `professional-media-mashable-b2878b4147d08e6d` · 2026-12-29 · 科技产业
   - https://mashable.com/life/meta-ai-chief-alexandr-wang-humans-stupid-ai-replace-workers
11. **PlayStation privacy policy update says it may train AI on users personal data**
   - `article` · `professional-media-mashable-9197aacafcb74640` · 2026-12-29 · 科技产业
   - https://mashable.com/tech/playstation-privacy-policy-personal-data-ai-training-opt-out
12. **This AI lifetime subscription organizes your scans for you, and it’s only $40 for life**
   - `article` · `professional-media-mashable-bce574e3c837feb3` · 2026-12-28 · 科技产业
   - https://mashable.com/tech/dec-28-files-magic-ai-lifetime-subscription
13. **A slang term meaning AI took my job is word of the year in Japan**
   - `article` · `professional-media-mashable-ee0aa4530a808d04` · 2026-12-27 · 科技产业
   - https://mashable.com/tech/gyurareru-japan-word-of-the-year-2026
14. **Become a more discerning AI user in 2027 with this $27.97 tool**
   - `article` · `professional-media-mashable-bea06cc1e77c30d9` · 2026-12-27 · 科技产业
   - https://mashable.com/tech/dec-27-askanymodel-ai-pro-plan-lifetime-subscription
15. **New poll finds U.S., Europe are pessimistic about AI**
   - `article` · `professional-media-mashable-a54eeed7d223f4f8` · 2026-12-27 · 科技产业
   - https://mashable.com/tech/new-poll-pessimistic-about-ai-in-us-and-europe
16. **Elon Musks X may soon fill your feed with AI-generated articles thanks to this platform change**
   - `article` · `professional-media-mashable-5dc023e00ad4ee66` · 2026-12-27 · 科技产业
   - https://mashable.com/tech/elon-musk-x-articles-all-users-ai-generated-content-problem
17. **Get lifetime access to 20+ AI models like ChatGPT and Gemini for just $54.97**
   - `article` · `professional-media-mashable-4a1176b522c97d70` · 2026-12-27 · OpenAI
   - https://mashable.com/tech/dec-27-chatplayground-ai-unlimited-plan-lifetime-subscriptions
18. **So did we all get AI slop for Christmas?**
   - `article` · `professional-media-mashable-ea1cacec1cb22d43` · 2026-12-26 · 科技产业
   - https://mashable.com/life/ai-slop-christmas-gift-social-media-reactions
19. **Use ChatGPT, Claude, Gemini, and more in one lifetime app for just $64.97**
   - `article` · `professional-media-mashable-c7c669a4d1e7a889` · 2026-12-26 · 科技产业
   - https://mashable.com/tech/dec-26-1minai-advanced-business-plan-lifetime-subscription
20. **Geronimo Stilton fans are upset over an AI-generated Christmas special**
   - `article` · `professional-media-mashable-0d59c008732e66bc` · 2026-12-26 · 科技产业
   - https://mashable.com/life/geronimo-stilton-ai-generated-christmas-special-backlash

## Notebookcheck

`sourceId=professional-media-notebookcheck` · 还需审核 `20` 条 · `sampleDigest=b704a56bbfb7c367`

1. **Free tool uses the AI chip of the ROG Xbox Ally X to raise Death Stranding from 42 to 75 fps**
   - `article` · `professional-media-notebookcheck-ee82314199682c22` · 2026-12-31 · 科技产业
   - https://www.notebookcheck.net/Free-tool-uses-the-AI-chip-of-the-ROG-Xbox-Ally-X-to-raise-Death-Stranding-from-42-to-75-fps.1492326.0.html
2. **New affordable 5G phone with 7,500 mAh battery, 120 Hz display and up to 12 GB RAM unveiled**
   - `article` · `professional-media-notebookcheck-da6055e27e5300f6` · 2026-12-31 · 科技产业
   - https://www.notebookcheck.net/New-affordable-5G-phone-with-7-500-mAh-battery-120-Hz-display-and-up-to-12-GB-RAM-unveiled.1492160.0.html
3. **Lenovo Pro 9 15N1X11 Spark review: A Yoga Pro 7 twin for Nvidia fans**
   - `article` · `professional-media-notebookcheck-d270f6674e02f276` · 2026-12-31 · 科技产业
   - https://www.notebookcheck.net/Lenovo-Pro-9-15N1X11-Spark-review-A-Yoga-Pro-7-twin-for-Nvidia-fans.1434406.0.html
4. **$500 AMD mini PC with ageing Radeon 680M runs Forza Horizon 6 at over 40 fps**
   - `article` · `professional-media-notebookcheck-c10cd19b085b98e2` · 2026-12-31 · 科技产业
   - https://www.notebookcheck.net/500-AMD-mini-PC-with-ageing-Radeon-680M-runs-Forza-Horizon-6-at-over-40-fps.1493161.0.html
5. **Apple MacBook Pro with 15-core M5 Pro chip, 24 GB RAM and 2 TB SSD gets $400 price cut**
   - `article` · `professional-media-notebookcheck-b8e85788a7fe388c` · 2026-12-31 · 科技产业
   - https://www.notebookcheck.net/Apple-MacBook-Pro-with-15-core-M5-Pro-chip-24-GB-RAM-and-2-TB-SSD-gets-400-price-cut.1492743.0.html
6. **New GMKtec mini PC with 128 GB RAM and 16-core AMD CPU goes on sale before CES 2027**
   - `article` · `professional-media-notebookcheck-b4efab464aba20ab` · 2026-12-31 · 科技产业
   - https://www.notebookcheck.net/New-GMKtec-mini-PC-with-128-GB-RAM-and-16-core-AMD-CPU-goes-on-sale-before-CES-2027.1493080.0.html
7. **New Honor phone with 8,300 mAh battery costs at least 45% more than older model with same key specs**
   - `article` · `professional-media-notebookcheck-805a9ad9dd017e22` · 2026-12-31 · 科技产业
   - https://www.notebookcheck.net/New-Honor-phone-with-8-300-mAh-battery-costs-at-least-45-more-than-older-model-with-same-key-specs.1492155.0.html
8. **New budget GMKtec AMD Mini PC goes on sale with Ryzen 7 CPU, 24 GB RAM, $100 off**
   - `article` · `professional-media-notebookcheck-36b271c437e3d8ae` · 2026-12-31 · 科技产业
   - https://www.notebookcheck.net/New-budget-GMKtec-AMD-Mini-PC-goes-on-sale-with-Ryzen-7-CPU-24-GB-RAM-100-off.1492840.0.html
9. **Samsung Galaxy Fit4 gets bigger battery, screen, and 2x RAM at almost the same price**
   - `article` · `professional-media-notebookcheck-0d7582ac3d5f58b6` · 2026-12-31 · 科技产业
   - https://www.notebookcheck.net/Samsung-Galaxy-Fit4-gets-bigger-battery-screen-and-2x-RAM-at-almost-the-same-price.1491892.0.html
10. **MSI EdgeMesa N AI+ review: $7500 Spark mini PC with 128 GB RAM and vapor chamber cooling**
   - `article` · `professional-media-notebookcheck-f0d03664c4366ea3` · 2026-12-30 · 科技产业
   - https://www.notebookcheck.net/MSI-EdgeMesa-N-AI-review-7S00-Spark-mini-PC-with-128-GB-RAM-and-vapor-chamber-cooling.1487514.0.html
11. **New rugged Android 17 smartphone unveiled with 128 GB storage, 6,000 mAh battery, and NFC**
   - `article` · `professional-media-notebookcheck-d5e3575c398f42b4` · 2026-12-30 · 科技产业
   - https://www.notebookcheck.net/New-rugged-Android-17-smartphone-unveiled-with-128-GB-storage-6-000-mAh-battery-and-NFC.1491885.0.html
12. **Lenovo's compact 0.65L mini PC with Intel Panther Lake and 16 GB RAM gets a $460 discount**
   - `article` · `professional-media-notebookcheck-c6238390a17fc339` · 2026-12-30 · 科技产业
   - https://www.notebookcheck.net/Lenovo-s-compact-0-65L-mini-PC-with-Intel-Panther-Lake-and-16-GB-RAM-gets-a-460-discount.1492211.0.html
13. **New mini PC goes on sale with 16-core Intel CPU, 32 GB RAM, and three SSD slots**
   - `article` · `professional-media-notebookcheck-c5c14ee65bea654b` · 2026-12-30 · 科技产业
   - https://www.notebookcheck.net/New-mini-PC-goes-on-sale-with-16-core-Intel-CPU-32-GB-RAM-and-three-SSD-slots.1491876.0.html
14. **New smartphone with 12 GB RAM, up to 512 GB storage and rumored 8,500 mAh battery revealed**
   - `article` · `professional-media-notebookcheck-b4bb8c737319b554` · 2026-12-30 · 科技产业
   - https://www.notebookcheck.net/New-smartphone-with-12-GB-RAM-up-to-512-GB-storage-and-rumored-8-500-mAh-battery-revealed.1490937.0.html
15. **Meta Muse terms challenged in Germany: What users should know**
   - `article` · `professional-media-notebookcheck-a959627a8cca1fca` · 2026-12-30 · 科技产业
   - https://www.notebookcheck.net/Meta-Muse-terms-challenged-in-Germany-What-users-should-know.1491864.0.html
16. **Powerful AMD mini PCs go on sale from about $2,092 with up to 128 GB RAM and 2 TB SSD**
   - `article` · `professional-media-notebookcheck-a8da4f875efaa105` · 2026-12-30 · 科技产业
   - https://www.notebookcheck.net/Powerful-AMD-mini-PCs-go-on-sale-from-about-2-092-with-up-to-128-GB-RAM-and-2-TB-SSD.1491183.0.html
17. **Free tool unlocks all 2,304 CUDA cores on an Nvidia GTX 1650, as many as the RTX 2070 has**
   - `article` · `professional-media-notebookcheck-86982bcd6c3a01f5` · 2026-12-30 · 科技产业
   - https://www.notebookcheck.net/Free-tool-unlocks-all-2-304-CUDA-cores-on-an-Nvidia-GTX-1650-as-many-as-the-RTX-2070-has.1492325.0.html
18. **Tablet maker apologizes for cutting RAM from 8 GB to 6 GB as memory prices rise**
   - `article` · `professional-media-notebookcheck-61dd64f17061c64b` · 2026-12-30 · 科技产业
   - https://www.notebookcheck.net/Tablet-maker-apologizes-for-cutting-RAM-from-8-GB-to-6-GB-as-memory-prices-rise.1490946.0.html
19. **Geekom previews laptop with upgradeable 64 GB 9600 MT/s RAM**
   - `article` · `professional-media-notebookcheck-48c1ed2da6bee697` · 2026-12-30 · 科技产业
   - https://www.notebookcheck.net/Geekom-previews-laptop-with-upgradeable-64-GB-9600-MT-s-RAM.1491233.0.html
20. **Intel-powered Evangelion gaming handheld with 144 Hz OLED and 85 Wh battery launched**
   - `article` · `professional-media-notebookcheck-32e9d4d9f81f4360` · 2026-12-30 · 科技产业
   - https://www.notebookcheck.net/Intel-powered-Evangelion-gaming-handheld-with-144-Hz-OLED-and-85-Wh-battery-launched.1491717.0.html

## PR Newswire Consumer Technology

`sourceId=prnewswire-tech` · 还需审核 `20` 条 · `sampleDigest=775b981d7d71644e`

1. **Pollo AI Launches Pollo Templates With 23,000+ Ready-to-Remix Videos and Images**
   - `article` · `prnewswire-tech-f3525c1086810bde` · 2026-12-31 · 科技产业
   - https://www.prnewswire.com/news-releases/pollo-ai-launches-pollo-templates-with-23-000-ready-to-remix-videos-and-images-302976989.html
2. **LightSpeed Studios Debuts LAP 3D Agent for Building and Editing 3D Game Assets**
   - `article` · `prnewswire-tech-927836be242c3ba5` · 2026-12-31 · 科技产业
   - https://www.prnewswire.com/news-releases/lightspeed-studios-debuts-lap-3d-agent-for-building-and-editing-3d-game-assets-302976838.html
3. **LG ELECTRONICS TO UNVEIL LG ONSPIRE AT CES 2027, PUTTING AI AT THE HEART OF THE VEHICLE**
   - `article` · `prnewswire-tech-92658f2ce10f22d0` · 2026-12-31 · 科技产业
   - https://www.prnewswire.com/news-releases/lg-electronics-to-unveil-lg-onspire-at-ces-2027-putting-ai-at-the-heart-of-the-vehicle-302976398.html
4. **Khadas Brings AI Creation and Local AI Computing to CES 2027 with VIM 5 Block and Mind Pro 96GB**
   - `article` · `prnewswire-tech-8b8d4357093036ee` · 2026-12-31 · 科技产业
   - https://www.prnewswire.com/news-releases/khadas-brings-ai-creation-and-local-ai-computing-to-ces-2027-with-vim-5-block-and-mind-pro-96gb-302976984.html
5. **Made-in-China.com's AI Mode Expands Access to Chinese Manufacturing**
   - `article` · `prnewswire-tech-89952d6f7464ccdc` · 2026-12-31 · 科技产业
   - https://www.prnewswire.com/news-releases/made-in-chinacoms-ai-mode-expands-access-to-chinese-manufacturing-302977029.html
6. **Blueport Acquisition Ltd and SINGAUTO Inc. Announce Shareholder Approval of Business Combination**
   - `article` · `prnewswire-tech-792b93cec3cfe45f` · 2026-12-31 · 科技产业
   - https://www.prnewswire.com/news-releases/blueport-acquisition-ltd-and-singauto-inc-announce-shareholder-approval-of-business-combination-302976778.html
7. **NIL Club Brought Subway, Meta and Amazon to College Athletes in 2026 and Added New Ways to Earn**
   - `article` · `prnewswire-tech-78e8f22cd1698533` · 2026-12-31 · 科技产业
   - https://www.prnewswire.com/news-releases/nil-club-brought-subway-meta-and-amazon-to-college-athletes-in-2026-and-added-new-ways-to-earn-302976595.html
8. **Hyperscale Data's Alliance Cloud Services Announces Existing Neocloud Customer Has Completed First Installation of NVIDIA B300 Servers at Michigan Data Center**
   - `article` · `prnewswire-tech-74a0e66840aa1cab` · 2026-12-31 · 科技产业
   - https://www.prnewswire.com/news-releases/hyperscale-datas-alliance-cloud-services-announces-existing-neocloud-customer-has-completed-first-installation-of-nvidia-b300-servers-at-michigan-data-center-302976784.html
9. **Less Uncertainty, Faster Negotiations: SourcingAI Brings AI to Global Procurement**
   - `article` · `prnewswire-tech-715531c50eed06a9` · 2026-12-31 · 科技产业
   - https://www.prnewswire.com/news-releases/less-uncertainty-faster-negotiations-sourcingai-brings-ai-to-global-procurement-302977031.html
10. **Tencent Cloud Previews Cube Sandbox 1.0, an Open-Source Sandbox Platform for AI Agents at Scale**
   - `article` · `prnewswire-tech-12d9458c575812d4` · 2026-12-31 · 科技产业
   - https://www.prnewswire.com/news-releases/tencent-cloud-previews-cube-sandbox-1-0--an-open-source-sandbox-platform-for-ai-agents-at-scale-302975794.html
11. **Pixelcut Launches Background Remover v4 and Cuts API Pricing by 60%**
   - `article` · `prnewswire-tech-f9f83fe134bbe54c` · 2026-12-30 · 科技产业
   - https://www.prnewswire.com/news-releases/pixelcut-launches-background-remover-v4-and-cuts-api-pricing-by-60-302976635.html
12. **Sharon AI Announces Oversubscribed US$330 Million Strategic Financing for the First 80 MW at the Albury Technology Park**
   - `article` · `prnewswire-tech-e42866c8f4ea0d68` · 2026-12-30 · 科技产业
   - https://www.prnewswire.com/news-releases/sharon-ai-announces-oversubscribed-us330-million-strategic-financing-for-the-first-80-mw-at-the-albury-technology-park-302976348.html
13. **Pudu Robotics Secures Approximately US$150 Million in New Funding, Post-Money Valuation Exceeds US$2 Billion**
   - `article` · `prnewswire-tech-d892c1789b97c122` · 2026-12-30 · 科技产业
   - https://www.prnewswire.com/news-releases/pudu-robotics-secures-approximately-us150-million-in-new-funding-post-money-valuation-exceeds-us2-billion-302976371.html
14. **bevri.ai Introduces Next-Generation Mortgage LOS, Unveiling an Intelligent Ecosystem Built to Transform Mortgage Lending**
   - `article` · `prnewswire-tech-d529c3063cf7d2d0` · 2026-12-30 · 科技产业
   - https://www.prnewswire.com/news-releases/bevriai-introduces-next-generation-mortgage-los-unveiling-an-intelligent-ecosystem-built-to-transform-mortgage-lending-302976119.html
15. **WeiyunCreation Outlines Its Vision for a Global Distributed Computing Network for Physical AI**
   - `article` · `prnewswire-tech-d33e0cdf91b333ce` · 2026-12-30 · 科技产业
   - https://www.prnewswire.com/news-releases/weiyuncreation-outlines-its-vision-for-a-global-distributed-computing-network-for-physical-ai-302976293.html
16. **Explore How Artificial Intelligence Is Advancing Personalized Cancer Care on Discoveries Today**
   - `article` · `prnewswire-tech-cb2f0099e59eac2a` · 2026-12-30 · 科技产业
   - https://www.prnewswire.com/news-releases/explore-how-artificial-intelligence-is-advancing-personalized-cancer-care-on-discoveries-today-302975886.html
17. **Tencent Cloud AI Gateway Unveils New Version to Govern AI Calls Through a Single Entry Point**
   - `article` · `prnewswire-tech-c7db94b1250cd7ec` · 2026-12-30 · 科技产业
   - https://www.prnewswire.com/news-releases/tencent-cloud-ai-gateway-unveils-new-version-to-govern-ai-calls-through-a-single-entry-point-302975787.html
18. **GIGABYTE AI TOP ATOM 64GB Now Available, Expanding Options for Desktop AI Development**
   - `article` · `prnewswire-tech-c6c9996749320736` · 2026-12-30 · 科技产业
   - https://www.prnewswire.com/news-releases/gigabyte-ai-top-atom-64gb-now-available-expanding-options-for-desktop-ai-development-302976306.html
19. **Hyperscale Data Receives Dowagiac Permit Approval and Provides Update on Long-Term Financing for Michigan AI Data Center**
   - `article` · `prnewswire-tech-c3161f6d6e7d660b` · 2026-12-30 · 科技产业
   - https://www.prnewswire.com/news-releases/hyperscale-data-receives-dowagiac-permit-approval-and-provides-update-on-long-term-financing-for-michigan-ai-data-center-302976201.html
20. **Quantinuum to Participate in the Rosenblatt 2nd Annual Quantum Computing Series**
   - `article` · `prnewswire-tech-c0f9337c68e62930` · 2026-12-30 · 科技产业
   - https://www.prnewswire.com/news-releases/quantinuum-to-participate-in-the-rosenblatt-2nd-annual-quantum-computing-series-302975866.html

## TechRadar

`sourceId=professional-media-techradar` · 还需审核 `20` 条 · `sampleDigest=3df43a672a8d8197`

1. **'Let’s just kill them’: How an Intel engineer helped make AMD’s older Ryzen chips faster on Linux**
   - `article` · `professional-media-techradar-997d839c0fbd88bb` · 2027-01-01 · 科技产业
   - https://www.techradar.com/pro/lets-just-kill-them-how-an-intel-engineer-helped-make-amds-older-ryzen-chips-faster-on-linux
2. **SK Hynix set to spend over $10 billion on building out AI — Samsung's big rival set for major expansion, thanks to some deep pockets**
   - `article` · `professional-media-techradar-8744839ea658a178` · 2026-12-31 · 科技产业
   - https://www.techradar.com/pro/sk-hynix-set-to-spend-over-usd10-billion-on-building-out-ai-samsungs-big-rival-set-for-major-expansion
3. **'AI has changed the physics of cyber, lowering the bar for what a single attacker with an AI agent can do': Microsoft reveals 'rare firsthand look' at the tactics used by hackers to get AI agents to sow havoc with smarte**
   - `article` · `professional-media-techradar-35a4b2b8b3e29c47` · 2026-12-31 · 科技产业
   - https://www.techradar.com/pro/ai-has-changed-the-physics-of-cyber-lowering-the-bar-for-what-a-single-attacker-with-an-ai-agent-can-do-microsoft-reveals-rare-firsthand-look-at-the-tactics-used-by-hackers-to-get-ai-agents-to-sow-havoc-with-smarter-and-more-developed-cyberattacks
4. **Nice work if you can get it — Samsung semiconductor employees receive a 100% bonus on their base salary for the second half-year in a row**
   - `article` · `professional-media-techradar-12dea48214be0d00` · 2026-12-31 · 科技产业
   - https://www.techradar.com/pro/nice-work-if-you-can-get-it-samsung-semiconductor-employees-receive-a-100-bonus-on-their-base-salary-for-the-second-half-year-in-a-row
5. **CES 2027 — the 9 most futuristic gadgets we’re looking forward to seeing at this year’s show**
   - `article` · `professional-media-techradar-0c169c9f9f815e4f` · 2026-12-31 · 科技产业
   - https://www.techradar.com/tech/ces-2027-the-9-most-futuristic-gadgets-were-looking-forward-to-seeing-at-this-years-show
6. **Forget buying a new mid-range phone in 2027 — last year's flagships might be the smarter choice**
   - `article` · `professional-media-techradar-bbd950665e8641ad` · 2026-12-29 · 科技产业
   - https://www.techradar.com/phones/the-ram-crisis-could-make-last-years-flagship-phones-the-best-value-buys-in-2027-heres-why-the-iphone-17-pro-pixel-10-and-more-are-still-worth-considering
7. **I'm an EV expert, and these are the surprising reasons why Rivian R2 might be a better pick than Tesla**
   - `article` · `professional-media-techradar-b179ded6c0babca5` · 2026-12-29 · 科技产业
   - https://www.techradar.com/vehicle-tech/hybrid-electric-vehicles/im-an-ev-expert-and-these-are-the-surprising-reasons-why-rivian-r2-might-be-a-better-pick-than-tesla
8. **'That was enough for it to accept us as admins': Amazon's Health AI agent was able to be hijacked with simple prompts to possibly expose patient data**
   - `article` · `professional-media-techradar-afe741f9b13b1df3` · 2026-12-29 · 科技产业
   - https://www.techradar.com/pro/security/that-was-enough-for-it-to-accept-us-as-admins-amazons-health-ai-agent-was-able-to-be-hijacked-with-simple-prompts-to-possibly-expose-patient-data
9. **Chinese RAM maker has Betamax moment as it chooses to introduce rival incompatible memory format to LPCAMM, LPDDR**
   - `article` · `professional-media-techradar-af70c6fc56dd8183` · 2026-12-29 · 科技产业
   - https://www.techradar.com/pro/chinese-ram-maker-has-betamax-moment-as-it-chooses-to-introduce-rival-incompatible-memory-format-to-lpcamm-lpddr
10. **Nvidia chips found in Iranian drones that attacked US soldiers, having possibly travelled there from Asia**
   - `article` · `professional-media-techradar-a41db0dab76dfd7e` · 2026-12-29 · 科技产业
   - https://www.techradar.com/pro/nvidia-chips-found-in-iranian-drones-that-attacked-us-soldiers-thought-to-have-travelled-there-from-asia
11. **The RAM crisis sucks - but could we get better software due to it?**
   - `article` · `professional-media-techradar-6828682969879bdc` · 2026-12-29 · 科技产业
   - https://www.techradar.com/computing/software/the-ram-crisis-could-have-an-unexpected-upside-in-2027-better-software
12. **'We cannot confirm precisely what data was present': Mistral reveals security incident hit AI 'vibe' sandboxes**
   - `article` · `professional-media-techradar-f7930e991cdc361c` · 2026-12-28 · 科技产业
   - https://www.techradar.com/pro/security/we-cannot-confirm-precisely-what-data-was-present-mistral-reveals-security-incident-hit-ai-vibe-sandboxes
13. **Top torrent site hijacked with Windows malware — Experts warn EZTV almost completely replaced with malicious links**
   - `article` · `professional-media-techradar-ee0c1a8bf4a9da61` · 2026-12-28 · 科技产业
   - https://www.techradar.com/pro/security/top-torrent-site-hijacked-with-windows-malware-experts-warn-eztv-almost-completely-replaced-with-malicious-links
14. **Is it me or is it the PC? Here's my essential pre-built PC sanity check**
   - `article` · `professional-media-techradar-d877fc17bdefee0d` · 2026-12-28 · 科技产业
   - https://www.techradar.com/computing/gaming-pcs/is-it-me-or-is-it-the-pc-heres-my-essential-pre-built-pc-sanity-check
15. **2027 could be the wildest tech year ever and I just hope we survive it**
   - `article` · `professional-media-techradar-8835c584f77528fc` · 2026-12-28 · 科技产业
   - https://www.techradar.com/computing/virtual-reality-augmented-reality/2027-could-be-the-wildest-tech-year-ever-and-i-just-hope-we-survive-it
16. **Intel jumps on new Nvidia restrictions to secure big orders for its AI chips in China — two million "Crescent Island" D270 GPUs could be worth $20 billion**
   - `article` · `professional-media-techradar-d3b8230593600255` · 2026-12-27 · 科技产业
   - https://www.techradar.com/pro/intel-jumps-on-new-nvidia-restrictions-to-secure-big-orders-for-its-ai-chips-in-china-two-million-crescent-island-d270-gpus-could-be-worth-usd20-billion
17. **From budget VPN to quantum-ready security suite: How Surfshark’s Dausos protocol, KPMG audit, and a LaLiga showdown redefined the brand in 2026**
   - `article` · `professional-media-techradar-d39e2f47aa7cfbef` · 2026-12-27 · 科技产业
   - https://www.techradar.com/vpn/vpn-services/from-budget-vpn-to-quantum-ready-security-suite-how-surfsharks-dausos-protocol-kpmg-audit-and-a-laliga-showdown-redefined-the-brand-in-2026
18. **Nvidia's 2026 went off the rails — and gamers will continue to pay in 2027**
   - `article` · `professional-media-techradar-afb08ac4fd26637f` · 2026-12-27 · 科技产业
   - https://www.techradar.com/computing/gpu/nvidias-rollercoaster-2026-almost-went-off-the-rails-and-i-think-pc-gamers-will-continue-to-pay-the-price-in-2027
19. **Japan's term for losing your job to AI just got voted word of the year**
   - `article` · `professional-media-techradar-7a7c41ca060d9c7d` · 2026-12-27 · 科技产业
   - https://www.techradar.com/ai-platforms-assistants/japan-has-a-term-for-losing-your-job-to-ai-and-dictionary-editors-just-voted-it-word-of-the-year
20. **'The last several weeks have been incredibly difficult for you and humbling for me. I let you down': Nvidia CEO Jensen Huang tells employees he will work "tirelessly" to rebuild trust in 2027**
   - `article` · `professional-media-techradar-2dc8f1cda1d72737` · 2026-12-27 · 科技产业
   - https://www.techradar.com/pro/the-last-several-weeks-have-been-incredibly-difficult-for-you-and-humbling-for-me-i-let-you-down-nvidia-ceo-jensen-huang-tells-employees-he-will-work-tirelessly-to-rebuild-trust-in-2027

## The Verge

`sourceId=professional-media-the-verge` · 还需审核 `20` 条 · `sampleDigest=bbd7baa29e4d42c2`

1. **2026’s biggest power play**
   - `article` · `professional-media-the-verge-f1ae40b8f953705d` · 2026-12-31 · 科技产业
   - https://www.theverge.com/report/1057753/ai-tech-data-center-influence-energy-electricity-grids
2. **Google’s Gemini AI code breach is being investigated by the FBI**
   - `article` · `professional-media-the-verge-8fc32d8966601f43` · 2026-12-30 · 科技产业
   - https://www.theverge.com/tech/1063534/google-gemini-hydrogen-carbon-ai-code-theft-fbi
3. **Google pulls yet another Pixel AI feature that it hyped at launch**
   - `article` · `professional-media-the-verge-883136570bdb24c8` · 2026-12-30 · 科技产业
   - https://www.theverge.com/tech/1063485/google-pixel-ai-removes-camera-coach-feature
4. **2026: a year in art on The Verge**
   - `article` · `professional-media-the-verge-168ba8164a337da7` · 2026-12-30 · 科技产业
   - https://www.theverge.com/tech/1063368/art-2026-best
5. **A guide to Congress’ big plans for Big Tech**
   - `article` · `professional-media-the-verge-4ba18e54e15e3f2b` · 2026-12-29 · 科技产业
   - https://www.theverge.com/policy/1062287/democrats-congress-tech-policy-ai-data-centers
6. **PlayStation has been training AI on your personal data for months**
   - `article` · `professional-media-the-verge-410813efb31a7a33` · 2026-12-29 · 科技产业
   - https://www.theverge.com/games/1063188/sony-playstation-policy-update-ai-training
7. **Meta’s AI chief called humans ‘stupid’ and predicted a post-AI society where humans don’t work**
   - `article` · `professional-media-the-verge-1e753c59111cefed` · 2026-12-29 · 科技产业
   - https://www.theverge.com/ai-artificial-intelligence/1063402/meta-ai-alexandr-wang-recording
8. **Nvidia funded an explosion of AI companies — now it might leave them hanging**
   - `article` · `professional-media-the-verge-d59403fd4f355a26` · 2026-12-28 · 科技产业
   - https://www.theverge.com/ai-artificial-intelligence/1063028/nvidia-neocloud-coreweave-financing
9. **Trump refuses to sign tougher AI export control bill — but will let it become law**
   - `article` · `professional-media-the-verge-cff45173d5416087` · 2026-12-28 · 科技产业
   - https://www.theverge.com/ai-artificial-intelligence/1062867/trump-export-controls-modernization-act
10. **I’m ready to hand my inbox over to AI**
   - `article` · `professional-media-the-verge-5a5a3ce35c17703f` · 2026-12-28 · 科技产业
   - https://www.theverge.com/ai-artificial-intelligence/1062169/gmail-ai-inbox-meta-muse-chatgpt-dots-agents
11. **Meta employees knew AI answers might ‘drive traffic away from publishers’**
   - `article` · `professional-media-the-verge-82d3a79dd2bc06d7` · 2026-12-24 · 科技产业
   - https://www.theverge.com/ai-artificial-intelligence/1062683/meta-entrepreneur-lawsuit-unredacted-quotes
12. **OpenAI resumes testing model that wrote poetry and held a wedding**
   - `article` · `professional-media-the-verge-70b6a6367853d148` · 2026-12-24 · OpenAI
   - https://www.theverge.com/ai-artificial-intelligence/1062640/openai-eim-1-model-testing-security-incident
13. **Rabbit R1 gets a ‘rebirth’ with OS3 software overhaul**
   - `article` · `professional-media-the-verge-3a72219d3dbc15ac` · 2026-12-24 · 科技产业
   - https://www.theverge.com/ai-artificial-intelligence/1062692/rabbit-r1-rebirth-os3-software-update
14. **Friend’s AI pendant is now $999 per month**
   - `article` · `professional-media-the-verge-b5724d4598ae7e62` · 2026-12-23 · 科技产业
   - https://www.theverge.com/ai-artificial-intelligence/1061968/friend-ai-pendant-999
15. **Tesla delivers first steering-wheel-less Cybercab to private buyer**
   - `article` · `professional-media-the-verge-b1ced047a1e26a5c` · 2026-12-23 · 科技产业
   - https://www.theverge.com/transportation/1062349/tesla-first-autonomous-cybercab-private-delivery-austin-mkbhd-bet
16. **SwitchBot’s new AI Art Frame made me rethink color E Ink**
   - `article` · `professional-media-the-verge-ad66a668ea4722ba` · 2026-12-23 · 科技产业
   - https://www.theverge.com/tech/1056125/switchbot-e-ink-ai-art-frame-2-hands-on
17. **The year AI broke our faith in the written world**
   - `article` · `professional-media-the-verge-9cddf240f6998b29` · 2026-12-23 · 科技产业
   - https://www.theverge.com/tech/1062023/pangram-ai-writing-2026
18. **Anthropic’s AI models could get better at evading oversight, safety researchers warn**
   - `article` · `professional-media-the-verge-80a48f888933360d` · 2026-12-23 · Anthropic
   - https://www.theverge.com/ai-artificial-intelligence/1062107/anthropic-metr-evaluation-cheating-safeguards
19. **Claude is refusing to do a ton of math now**
   - `article` · `professional-media-the-verge-51a741208226a765` · 2026-12-23 · Anthropic
   - https://www.theverge.com/ai-artificial-intelligence/1061986/claude-is-refusing-to-do-a-ton-of-math-now
20. **This $99 phone has a vibe-codable OS**
   - `article` · `professional-media-the-verge-3f473db9be9bde8c` · 2026-12-23 · 科技产业
   - https://www.theverge.com/gadgets/1061905/violet-phone-vibe-code-ai-apps-os

## TNW

`sourceId=professional-media-tnw` · 还需审核 `20` 条 · `sampleDigest=e01d0394b3bbfb86`

1. **China’s chipmakers rely on spare parts from old foreign machines**
   - `article` · `professional-media-tnw-a0e5c2201051f3ca` · 2026-12-31 · 科技产业
   - https://thenextweb.com/news/china-chipmakers-foreign-machines-asml-records
2. **China AI hackers: one company loses $2.7M in more than 400 transfers**
   - `article` · `professional-media-tnw-130dfbf4b2efdc02` · 2026-12-31 · 科技产业
   - https://thenextweb.com/news/china-alert-ai-hackers-company-bank-accounts
3. **Trump took no action on a suspected spy close to Nvidia’s CEO**
   - `article` · `professional-media-tnw-ddf68e3dd2b1381c` · 2026-12-30 · 科技产业
   - https://thenextweb.com/news/trump-nvidia-spy-warning-megaspeed-nyt
4. **China could target US farm goods and medicines over the chip law**
   - `article` · `professional-media-tnw-1da745a48f99c822` · 2026-12-30 · 科技产业
   - https://thenextweb.com/news/china-retaliation-us-chip-law-early-warning-taiwan
5. **Moore Threads AI chip triples computing power but has no sales yet**
   - `article` · `professional-media-tnw-fed038b02f3aa2c9` · 2026-12-29 · 科技产业
   - https://thenextweb.com/news/moore-threads-ai-chip-s6000-us-china-computing-gap
6. **US chip law will name Chinese AI models that copied American ones**
   - `article` · `professional-media-tnw-6ae380abbfdd68a8` · 2026-12-29 · 科技产业
   - https://thenextweb.com/news/us-chip-law-china-open-weight-ai-models-distillation-list
7. **Claude Opus 5.6 'too paranoid about rules', Anthropic researcher says**
   - `article` · `professional-media-tnw-fb55c2e312eaa57d` · 2026-12-28 · Anthropic
   - https://thenextweb.com/news/claude-opus-5-6-invents-rules-anthropic-report
8. **Pentagon drops CXMT from its military list and Micron shares fall**
   - `article` · `professional-media-tnw-f3c59572d313e251` · 2026-12-28 · 科技产业
   - https://thenextweb.com/news/us-removes-cxmt-pentagon-chinese-military-list
9. **AI chipmaker Enflame gets 86% of its sales this year from Tencent**
   - `article` · `professional-media-tnw-d5fd96113591040f` · 2026-12-28 · 科技产业
   - https://thenextweb.com/news/tencent-enflame-ai-chips-322-million-86-percent-sales
10. **China's army asks for robot dogs far more often than humanoids**
   - `article` · `professional-media-tnw-c1c30f5274b9e7da` · 2026-12-28 · 科技产业
   - https://thenextweb.com/news/china-army-military-robots-human-controlled-robot-dogs
11. **EleutherAI expects to drop Claude for Gemini over research limits**
   - `article` · `professional-media-tnw-616196e5e8244d40` · 2026-12-28 · Anthropic
   - https://thenextweb.com/news/eleutherai-claude-gemini-anthropic-research-limits
12. **China's draft AI law offers the world a 'Chinese solution'**
   - `article` · `professional-media-tnw-55231d14b42990c6` · 2026-12-28 · 科技产业
   - https://thenextweb.com/news/china-ai-law-draft-first-reading-key-ai
13. **China banks lift cybersecurity as firm says ‘we did come under attack’**
   - `article` · `professional-media-tnw-32073fbed91e9d0a` · 2026-12-28 · 科技产业
   - https://thenextweb.com/news/china-banks-cybersecurity-ai-hackers-payment-firms
14. **China's AI rush is 'superficial, reckless', says professor hit by cuts**
   - `article` · `professional-media-tnw-e2e9576ad8271f42` · 2026-12-27 · 科技产业
   - https://thenextweb.com/news/china-degree-programmes-cut-12200-universities-ai
15. **Analyst on China's humanoid robots: 'People realise the bubble here'**
   - `article` · `professional-media-tnw-19c9bde62464d258` · 2026-12-27 · 科技产业
   - https://thenextweb.com/news/china-humanoid-robot-bubble-30-companies-failed
16. **China to speed up AI training data rules after 564 public comments**
   - `article` · `professional-media-tnw-cc44702f34653029` · 2026-12-26 · 科技产业
   - https://thenextweb.com/news/china-ai-training-data-rules-draft
17. **China's plan for solar and battery capacity has no targets or quotas**
   - `article` · `professional-media-tnw-2ac1965f89eb733f` · 2026-12-26 · 科技产业
   - https://thenextweb.com/news/china-solar-battery-capacity-controls-2027
18. **Trump says he will sign the chip export bill and rules out a veto**
   - `article` · `professional-media-tnw-d94dedc493455d93` · 2026-12-25 · 科技产业
   - https://thenextweb.com/news/trump-sign-chip-export-bill-up-to-president-china
19. **WavPub blocks Claude after 11,857 crawler requests for podcast audio**
   - `article` · `professional-media-tnw-4d22c981f3292cdc` · 2026-12-25 · Anthropic
   - https://thenextweb.com/news/wavpub-blocks-claude-anthropic-crawlers-podcasts
20. **Plaud calls social acceptance 'the biggest challenge' for AI recorders**
   - `article` · `professional-media-tnw-3cf6dcf5263c6352` · 2026-12-25 · 科技产业
   - https://thenextweb.com/news/plaud-china-exit-denial-73m-series-a-ai-recorder

## Tom's Hardware

`sourceId=professional-media-tom-s-hardware` · 还需审核 `20` 条 · `sampleDigest=92e0f8a2d56c6888`

1. **Get 44% off an Anycubic Kobra 4 3D printer with a four-color filament unit, now $279**
   - `article` · `professional-media-tom-s-hardware-b6a55c9eb49f061f` · 2026-12-31 · 科技产业
   - https://www.tomshardware.com/3d-printing/get-44-percent-off-an-anycubic-kobra-4-3d-printer-with-a-four-color-filament-unit-now-usd279-snap-up-this-entry-level-printer-deal-in-a-limited-time-new-year-sale
2. **Silver smuggling seizures surge 7X in Hong Kong**
   - `article` · `professional-media-tom-s-hardware-a21a390254bae0cf` · 2026-12-31 · 科技产业
   - https://www.tomshardware.com/tech-industry/semiconductors/silver-smuggling-seizures-surge-7x-in-hong-kong-semiconductor-and-electronics-industries-drive-demand-for-precious-metal
3. **Budget GTX 1650 unlocked to full RTX 2070 core count via USB tool**
   - `article` · `professional-media-tom-s-hardware-8d0d536c2ab0161a` · 2026-12-31 · 科技产业
   - https://www.tomshardware.com/pc-components/gpus/gtx-1650-owner-unlocks-full-rtx-2070-core-count-from-salvaged-tu106-silicon-on-budget-card-software-tool-takes-card-from-896-to-2-304-cuda-cores-and-wakes-up-dormant-tensor-cores
4. **Micron swaps eight-year-old 2TB SATA SSD for a 4TB PCIe 5.0 Crucial T710 worth $794**
   - `article` · `professional-media-tom-s-hardware-7f7c380507228356` · 2026-12-31 · 科技产业
   - https://www.tomshardware.com/pc-components/storage/micron-swaps-eight-year-old-2tb-sata-ssd-for-a-4tb-pcie-5-0-crucial-t710-worth-usd794-customer-endures-57-day-rma-ordeal-and-contacts-regulators-to-get-warranty-honored
5. **High-NA EUV unlocks curved chip interconnects that improve chip frequencies**
   - `article` · `professional-media-tom-s-hardware-1d44e7424a490a4f` · 2026-12-31 · 科技产业
   - https://www.tomshardware.com/tech-industry/semiconductors/high-na-euv-unlocks-curved-chip-interconnects-that-improve-chip-frequencies-early-imec-design-study-demonstrates-2-5-percent-frequency-gain-on-1nm-class-process
6. **Chinese chip smuggler builds legitimate data center business while selling $400 million worth of banned Nvidia chips**
   - `article` · `professional-media-tom-s-hardware-e8cb339883408782` · 2026-12-30 · 科技产业
   - https://www.tomshardware.com/tech-industry/policy/chinese-chip-smuggler-builds-legitimate-data-center-business-while-selling-usd400-million-worth-of-banned-b200-chips-increasingly-common-scheme-gives-front-companies-financing-and-political-backing-to-buy-substantial-quantity-of-ai-chips
7. **AI researcher claims to have ‘completely solved’ the KV cache problem with 10x savings**
   - `article` · `professional-media-tom-s-hardware-9e53f3a6958ad742` · 2026-12-30 · 科技产业
   - https://www.tomshardware.com/tech-industry/artificial-intelligence/ai-researcher-claims-to-have-completely-solved-the-kv-cache-problem-with-10x-savings-lastkvs-memory-cut-is-conditionally-valid-but-the-post-follows-a-trend-of-hype
8. **China's Innosilicon demos shipping DRAM-on-Logic chip with 32 TB/s of bandwidth, matches 16 stacks of HBM4 — mystery client and application kept under wraps**
   - `article` · `professional-media-tom-s-hardware-5d809cac41b5e4c9` · 2026-12-30 · 科技产业
   - https://www.tomshardware.com/pc-components/dram/chinas-innosilicon-demos-shipping-dram-on-logic-chip-with-32-tb-s-of-bandwidth-matches-16-stacks-of-hbm4-mystery-client-and-application-kept-under-wraps
9. **Broadcom's upcoming AI chip packages to consume 3,000W**
   - `article` · `professional-media-tom-s-hardware-371c805ed82b442e` · 2026-12-30 · 科技产业
   - https://www.tomshardware.com/pc-components/liquid-cooling/broadcoms-upcoming-ai-chip-packages-to-consume-3-000w-ai-xpus-pack-6-000-mm2-of-stacked-silicon-and-12-hbm-stacks-frores-multistage-liquidjet-coldplates-step-in-to-cool-extreme-hotspots
10. **Hobbyists run neural networks and DOOM inside 1985's Super Mario Bros. game — controller-only memory exploit injects code right into NES RAM**
   - `article` · `professional-media-tom-s-hardware-c35d7a6d434acf59` · 2026-12-29 · 科技产业
   - https://www.tomshardware.com/software/programming/hobbyists-run-neural-networks-and-doom-inside-1985s-super-mario-bros-game-controller-only-memory-exploit-injects-code-right-into-nes-ram
11. **Samsung’s speedy 32-inch Odyssey G7 gaming monitor is an incredible $400 off, an all-time low**
   - `article` · `professional-media-tom-s-hardware-b0cb0b8dfa729fdd` · 2026-12-29 · 科技产业
   - https://www.tomshardware.com/pc-components/samsungs-speedy-32-inch-odyssey-g7-gaming-monitor-is-an-incredible-usd400-off-an-all-time-low-upgrade-to-a-dual-mode-165-330hz-oled-display-only-usd599
12. **LG teases 3.46-pound, 17-inch RTX 5060 laptop — ‘world’s lightest 17-inch Aerominum laptop with GeForce RTX 5060 graphics’ weighs less than the 14-inch Razer Blade**
   - `article` · `professional-media-tom-s-hardware-b035efee3b5efc62` · 2026-12-29 · 科技产业
   - https://www.tomshardware.com/laptops/gaming-laptops/lg-teases-the-worlds-lightest-3-46-pound-17-inch-rtx-5060-laptop-it-weighs-less-than-a-14-inch-razer-blade
13. **RTX 3090 compiles 1.46 million lines of Linux kernel code 49x faster than an AMD EPYC CPU — experimental gpucc hits 61x in SQLite, with major performance catches**
   - `article` · `professional-media-tom-s-hardware-a75463fa6e8c81b1` · 2026-12-29 · 科技产业
   - https://www.tomshardware.com/software/programming/gpu-accelerated-c-compiler-produces-a-linux-kernel-49x-faster-than-an-epyc-cpu-with-only-an-rtx-3090-experimental-effort-yields-impressive-results-but-currently-produces-in-slower-binaries
14. **Soaring PC hardware prices fuel workplace GPU, RAM, and SSD hardware theft in South Korea**
   - `article` · `professional-media-tom-s-hardware-7b18eebb91074d08` · 2026-12-29 · 科技产业
   - https://www.tomshardware.com/pc-components/ram/soaring-pc-hardware-prices-fuel-workplace-gpu-ram-and-ssd-hardware-theft-in-south-korea-usd128-000-sk-hynix-ram-heist-stolen-battery-plant-ssds-and-warehouse-gpu-theft-detailed
15. **South Korea emerges as a new route for RTX 5090 smuggling into China, triples prices to $12,000 — GPUs reportedly surface with Korean-market warranty stickers**
   - `article` · `professional-media-tom-s-hardware-745928c57b9ed067` · 2026-12-29 · 科技产业
   - https://www.tomshardware.com/pc-components/gpus/south-korea-emerges-as-a-new-route-for-rtx-5090-smuggling-into-china-gpus-reportedly-surface-with-korean-market-warranty-stickers
16. **Free tool unlocks disabled CUDA cores on RTX 40-series GPUs without a VBIOS flash — RTX 4080 hits RTX 4080 Super core count while RTX 4050 laptop gains 20% more cores**
   - `article` · `professional-media-tom-s-hardware-4d4e6ea634ae09ef` · 2026-12-29 · 科技产业
   - https://www.tomshardware.com/pc-components/gpus/free-tool-unlocks-disabled-cuda-cores-on-rtx-40-series-gpus-without-a-vbios-flash-rtx-4080-hits-rtx-4080-super-core-count-while-rtx-4050-laptop-gains-20-percent-more-cores
17. **Moore Threads S180 graphics card touts RTX 5080-class performance with 96GB of VRAM**
   - `article` · `professional-media-tom-s-hardware-378059d5a45f8d70` · 2026-12-29 · 科技产业
   - https://www.tomshardware.com/pc-components/gpus/moore-threads-s180-graphics-card-touts-rtx-5080-class-performance-with-96gb-of-vram-new-high-end-chinese-gpu-promises-to-do-it-all-for-gaming-and-local-ai
18. **Asus, Acer, and MSI inventories rocket as they seek to protect themselves from price rises — but consumers are losing interest in their pricey PCs**
   - `article` · `professional-media-tom-s-hardware-1ccced966473de1c` · 2026-12-29 · 科技产业
   - https://www.tomshardware.com/pc-components/asus-acer-and-msi-inventories-rocket-as-they-seek-to-protect-themselves-from-price-rises-but-consumers-are-losing-interest-in-their-pricey-pcs
19. **Premium Build: Atlas’ Eyrie – building a boutique home server with consumer components**
   - `article` · `professional-media-tom-s-hardware-01a75b27e3475967` · 2026-12-29 · 科技产业
   - https://www.tomshardware.com/desktops/pc-building/premium-build-atlas-eyrie-building-a-boutique-home-server-with-consumer-components
20. **Anthropic disables hidden Claude Desktop device-inspection test following 'spyware' accusations — 'Umber Finch' component could tally keypresses, check open ports, and scan hardware to detect misuse**
   - `article` · `professional-media-tom-s-hardware-eeaab541937ca710` · 2026-12-28 · Anthropic
   - https://www.tomshardware.com/tech-industry/artificial-intelligence/anthropic-disables-hidden-claude-desktop-device-inspection-test-following-spyware-accusations-umber-finch-component-could-tally-keypresses-check-open-ports-and-scan-hardware-to-detect-misuse

## 新浪财经

`sourceId=sina-finance` · 还需审核 `20` 条 · `sampleDigest=fbea9a32589ab444`

1. **特斯拉2026年股价下跌逾13%，为上市以来第二差一年**
   - `article` · `sina-finance-766dbfeb43d08bd6` · 2027-01-01 · 科技产业
   - https://finance.sina.com.cn/stock/usstock/c/2027-01-01/doc-inkhawan4387733.shtml
2. **【公告汇总】12月31日上市公司股份增持一览**
   - `article` · `sina-finance-e7a965c46a073e35` · 2026-12-31 · 科技产业
   - https://finance.sina.com.cn/cj/article/2026-12-31/doc-inkfzure0875574.shtml
3. **特朗普签署法案禁止中国汽车进入美国市场，中方：强烈不满，坚决反对**
   - `article` · `sina-finance-e483505fe99f05f0` · 2026-12-31 · 科技产业
   - https://finance.sina.com.cn/china/2026-12-31/doc-inkfzizh0302132.shtml
4. **Palantir扩大与美国国防部的AI合作**
   - `article` · `sina-finance-b9b5c7946aa57ab9` · 2026-12-31 · 科技产业
   - https://finance.sina.com.cn/stock/usstock/c/2026-12-31/doc-inkfzcth4785430.shtml
5. **芯天下上市次日再涨逾10%创新高 总市值突破100亿港元**
   - `article` · `sina-finance-aeab0ab41d1981e2` · 2026-12-31 · 科技产业
   - https://finance.sina.com.cn/stock/hkstock/marketalerts/2026-12-31/doc-inkfyxmk4730131.shtml
6. **阳光纸业附属订立融资租赁安排**
   - `article` · `sina-finance-a8afb8df2cb6b299` · 2026-12-31 · 科技产业
   - https://finance.sina.com.cn/stock/hkstock/ggscyd/2026-12-31/doc-inkfytck8928299.shtml
7. **特斯拉上海工厂年产量首次突破100万辆，马斯克点赞**
   - `article` · `sina-finance-96b6dcdd118dc948` · 2026-12-31 · 科技产业
   - https://finance.sina.com.cn/stock/usstock/c/2026-12-31/doc-inkfynvq4853232.shtml
8. **战争、网络攻击与AI竞赛位列投资者2027年地缘政治风险观察清单首位**
   - `article` · `sina-finance-9450ece9299c05cf` · 2026-12-31 · 科技产业
   - https://finance.sina.com.cn/stock/usstock/c/2026-12-31/doc-inkfzuqy4644176.shtml
9. **英国被敦促放宽财政规则，以150亿英镑投资支持人工智能**
   - `article` · `sina-finance-7f4667508406599b` · 2026-12-31 · 科技产业
   - https://finance.sina.com.cn/stock/usstock/c/2026-12-31/doc-inkfynvq4850767.shtml
10. **【公告汇总】12月31日上市公司股份回购一览**
   - `article` · `sina-finance-684910b43d0360fb` · 2026-12-31 · 科技产业
   - https://finance.sina.com.cn/cj/article/2026-12-31/doc-inkfzuqw8820965.shtml
11. **AI投资狂潮之下，最克制的苹果成了最大赢家**
   - `article` · `sina-finance-4f3cff31c702e07c` · 2026-12-31 · 科技产业
   - https://finance.sina.com.cn/stock/usstock/c/2026-12-31/doc-inkfziza8845667.shtml
12. **外交部回应特朗普签署法案禁止中国汽车进入美国市场：强烈不满 坚决反对**
   - `article` · `sina-finance-2a5f210a763c8a3d` · 2026-12-31 · 科技产业
   - https://finance.sina.com.cn/china/2026-12-31/doc-inkfzizk0889900.shtml
13. **特斯拉汽车销量料结束连续两年下滑 全年交付量有望突破180万辆**
   - `article` · `sina-finance-1c4999ecbd7c6d60` · 2026-12-31 · 科技产业
   - https://finance.sina.com.cn/stock/usstock/c/2026-12-31/doc-inkfzuqy4682368.shtml
14. **深圳控股盘中一度涨逾22% 拟入股一家生物医药A股上市企业1520万股股份**
   - `article` · `sina-finance-f8d3c23114bd3046` · 2026-12-30 · 科技产业
   - https://finance.sina.com.cn/stock/hkstock/marketalerts/2026-12-30/doc-inkfwqen5225361.shtml
15. **Anthropic上市引发错失恐惧蔓延 不妨置身事外**
   - `article` · `sina-finance-f69f6b2b44fcb24a` · 2026-12-30 · Anthropic
   - https://finance.sina.com.cn/stock/usstock/c/2026-12-30/doc-inkfxfae5147292.shtml
16. **长风药业早盘一度涨近15% 吸入制剂获印度尼西亚上市许可**
   - `article` · `sina-finance-f472c8026bb0181f` · 2026-12-30 · 科技产业
   - https://finance.sina.com.cn/stock/hkstock/marketalerts/2026-12-30/doc-inkfwqeq0835138.shtml
17. **600187，“地天板”！晶圆代工大消息，融资客大幅买入3股**
   - `article` · `sina-finance-eb2dcbf987bf95c0` · 2026-12-30 · 科技产业
   - https://finance.sina.com.cn/stock/s/2026-12-30/doc-inkfxfak1416771.shtml
18. **【公告汇总】12月30日上市公司股份减持一览**
   - `article` · `sina-finance-d03b23cca983344f` · 2026-12-30 · 科技产业
   - https://finance.sina.com.cn/cj/article/2026-12-30/doc-inkfxmke0803389.shtml
19. **曦华科技首挂上市 早盘上涨106.01% AI Scaler产品出货量位居全球第一**
   - `article` · `sina-finance-c5ebeb1415e8c0c5` · 2026-12-30 · 科技产业
   - https://finance.sina.com.cn/stock/hkstock/ggipo/2026-12-30/doc-inkfwqeq0845489.shtml
20. **华安证券：吉利汽车首予“买入”评级 核心净利润增速亮眼**
   - `article` · `sina-finance-b246d6ed33e6ac53` · 2026-12-30 · 科技产业
   - https://finance.sina.com.cn/stock/hkstock/hkgg/2026-12-30/doc-inkfxfaa9290233.shtml

## 钛媒体

`sourceId=tmtpost` · 还需审核 `20` 条 · `sampleDigest=288befb12d0a6b73`

1. **Grok出息了！2.9万个Agent造出曼哈顿，跨年夜杀回第一梯队**
   - `article` · `tmtpost-e06c6d675e420a5a` · 2027-01-01 · 科技产业
   - https://www.tmtpost.com/8259885.html
2. **12 Big Calls for 2027: The Great Repricing -- A New Year’s Letter from Jany Hejuan Zhao, Founder & CEO of NextFin.AI**
   - `article` · `tmtpost-dbf3c918d699d3f2` · 2027-01-01 · 科技产业
   - https://www.tmtpost.com/8259994.html
3. **Edge AI Daily 早报（1月1日）**
   - `article` · `tmtpost-9c8ebb758e0de71f` · 2027-01-01 · 科技产业
   - https://www.tmtpost.com/8259821.html
4. **今年投资超7亿元！汤臣倍健，悄悄变身AI圈“隐形金主”**
   - `article` · `tmtpost-3d7c2fa9f81b52f3` · 2027-01-01 · 科技产业
   - https://www.tmtpost.com/8259641.html
5. **后Astra时代，视触觉如何撬动机器人数据的下个千万小时？**
   - `article` · `tmtpost-fc59efbc7fbab657` · 2026-12-31 · 科技产业
   - https://www.tmtpost.com/8259191.html
6. **腾讯新年全员信曝光，马化腾说了27次AI**
   - `article` · `tmtpost-e905bb332bdef4a1` · 2026-12-31 · 科技产业
   - https://www.tmtpost.com/8259468.html
7. **大疆的人才，大疆的对手**
   - `article` · `tmtpost-dea673c51f708b9d` · 2026-12-31 · 科技产业
   - https://www.tmtpost.com/8259189.html
8. **中国AI云，正改写算力规则**
   - `article` · `tmtpost-db73b800b4ea93c7` · 2026-12-31 · 科技产业
   - https://www.tmtpost.com/8257356.html
9. **大疆与拓竹都存在竞业协议，但各有商业计算**
   - `article` · `tmtpost-c7ed17635f31ddee` · 2026-12-31 · 科技产业
   - https://www.tmtpost.com/8259577.html
10. **宇隆科技A股敲钟，剑指AI时代新型显示增量市场**
   - `article` · `tmtpost-c6910a50b487c3db` · 2026-12-31 · 科技产业
   - https://www.tmtpost.com/8258237.html
11. **当估值跌穿早期融资：小型Biotech的“生存寒冬”**
   - `article` · `tmtpost-c221c19d0371fd7d` · 2026-12-31 · 科技产业
   - https://www.tmtpost.com/8258369.html
12. **2026年度盘点：AI手机百花齐放，答案还在路上**
   - `article` · `tmtpost-afa5e83a0211f8df` · 2026-12-31 · 科技产业
   - https://www.tmtpost.com/8258620.html
13. **400台机器人，“洗”出了2027具身智能分水岭**
   - `article` · `tmtpost-a876837d9bbdcffe` · 2026-12-31 · 科技产业
   - https://www.tmtpost.com/8258722.html
14. **Edge AI Daily 早报（12月31日）**
   - `article` · `tmtpost-a0546d1010850f72` · 2026-12-31 · 科技产业
   - https://www.tmtpost.com/8258761.html
15. **2026年，AI顶流们都为了什么道歉？**
   - `article` · `tmtpost-99ace4f603ea6584` · 2026-12-31 · 科技产业
   - https://www.tmtpost.com/8258833.html
16. **国产GPU的竞争，不再只是一颗芯片**
   - `article` · `tmtpost-8590eb31f5ff797c` · 2026-12-31 · 科技产业
   - https://www.tmtpost.com/8258204.html
17. **江变股份启动上市辅导：57年变压器厂把储能写进20亿元营收目标**
   - `article` · `tmtpost-66bfe27058516ae8` · 2026-12-31 · 科技产业
   - https://www.tmtpost.com/8258966.html
18. **重卡界的特斯拉，想做一门比卖车更大的生意**
   - `article` · `tmtpost-65ad079a0245098a` · 2026-12-31 · 科技产业
   - https://www.tmtpost.com/8257120.html
19. **穿过喧嚣，看见深流：2026中国AI步入长跑时代**
   - `article` · `tmtpost-65a017ba42c6c996` · 2026-12-31 · 科技产业
   - https://www.tmtpost.com/8258503.html
20. **【钛晨报】外卖补贴“十条”落地，平台不得强制商家骑手承担补贴成本；中国诚通、中国国新已累计增持约1300亿元；SpaceX和特斯拉据悉已无法使用人工智能公司Anthropic的AI模型**
   - `article` · `tmtpost-4df348d877c5f947` · 2026-12-31 · Anthropic
   - https://www.tmtpost.com/8258632.html

## 雷峰网

`sourceId=leiphone` · 还需审核 `20` 条 · `sampleDigest=51de9918685d941d`

1. **南京大学易子立：从编辑像素到推演世界，给陪伴几十年的 AI 装上记忆 | GAIR 2026**
   - `article` · `leiphone-faf58a9890574f57` · 2026-12-24 · 科技产业
   - https://www.leiphone.com/category/ai/ZlG7YmumP5KYO0zx.html
2. **从0.1TOPS到500TOPS，星宸科技的AI野心有多大？**
   - `article` · `leiphone-e8aa88ffb71d09dc` · 2026-12-24 · 科技产业
   - https://www.leiphone.com/category/chips/ZHRxHSkJLQj4VlP8.html
3. **谭蔚泓院士：医学已进入分子时代，AI 要读懂人体自身实现主动健康丨GAIR 2026**
   - `article` · `leiphone-dfe4f1d70da99f60` · 2026-12-24 · 科技产业
   - https://www.leiphone.com/category/aihealth/BRWMbq8hiyniQtke.html
4. **某AI公司推「工作禁令」：员工只能干三件事，剩下必须交给AI；腾讯混元裁员40%？知情人士回应：此为谣言；曝京东拟20-30亿元注资追觅**
   - `article` · `leiphone-df095c9d41f06323` · 2026-12-24 · 腾讯 / 元宝
   - https://www.leiphone.com/category/zaobao/7Xb7afKa0bzj7OOi.html
5. **对话联想凌拓 CEO 杨旭：AI 时代，存储厂商如何寻找增量？**
   - `article` · `leiphone-af7288c309ca765b` · 2026-12-24 · 科技产业
   - https://www.leiphone.com/category/ai/eGcLWY2HisWD7Hnx.html
6. **荣誉背后：2026福布斯中国教育评选与天立长期实践**
   - `article` · `leiphone-a7e66522469a3511` · 2026-12-24 · 科技产业
   - https://www.leiphone.com/category/industrynews/mxftdkpvlkMRxVFn.html
7. **AI跑了200亿英里「假路」，为什么「真路」反而更值钱？**
   - `article` · `leiphone-a5e089b6b489dec1` · 2026-12-24 · 科技产业
   - https://www.leiphone.com/category/transportation/Bw2VTfo6q9BhRPBB.html
8. **全球安全与密码学顶会论文数量公布，蚂蚁集团位列中国第一，世界第三**
   - `article` · `leiphone-7a61eedd962e8afa` · 2026-12-24 · 科技产业
   - https://www.leiphone.com/category/industrynews/ntFPW5pQgXryJR5Z.html
9. **灵光PayTI消费人格测试走红社交平台 网友：还是我花掉的钱最懂我**
   - `article` · `leiphone-741750e8df248c9b` · 2026-12-24 · 科技产业
   - https://www.leiphone.com/category/industrynews/l2KvqGTUbAJs729K.html
10. **复盘600篇HF热榜论文：Agent是2026唯一真神？**
   - `article` · `leiphone-707bd376397fc495` · 2026-12-24 · 科技产业
   - https://www.leiphone.com/category/academic/SHV34jkJSpMDONxI.html
11. **专利维权还是流量生意？雷鸟CEO质疑同行恶劣营销**
   - `article` · `leiphone-4e3934c482322819` · 2026-12-24 · 科技产业
   - https://www.leiphone.com/category/industrynews/L3DnJeN8q0KbjPhJ.html
12. **世界模型走进具身：训模型、造数据，还是省 Token？ | GAIR 2026**
   - `article` · `leiphone-4b8c6ff00ceaf7f3` · 2026-12-24 · 科技产业
   - https://www.leiphone.com/category/ai/QwqyD3b0eQaX2ugO.html
13. **苏昊亮相 GAIR 2026：在具身智能的征途上，以长期主义上下求索**
   - `article` · `leiphone-491f65ef2ba6733e` · 2026-12-24 · 科技产业
   - https://www.leiphone.com/category/robot/5N373uzack6mXuLN.html
14. **童年玩伴照进现实！元点机器人正式发布会成长的收藏级陪伴机器人 WALL·E 瓦力，迪士尼官方 IP 独家授权**
   - `article` · `leiphone-150af3f4e8cec0ae` · 2026-12-24 · 科技产业
   - https://www.leiphone.com/category/industrynews/NTzPr0aXKpfaujDs.html
15. **独家丨智加科技研发L2级智驾轻卡，可应用城区道路**
   - `article` · `leiphone-06a7b336b6b3b769` · 2026-12-24 · 科技产业
   - https://www.leiphone.com/category/transportation/KjopqtWfDqZCfKAX.html
16. **独家丨港理港科硕博团队创业智能骨盆带，完成天使及天使+轮**
   - `article` · `leiphone-c6de19787da25c20` · 2026-12-23 · 科技产业
   - https://www.leiphone.com/category/weiwu/llK5AuC4svdpzsXQ.html
17. **雪中送炭！京东宣布向追觅注资，俞浩：感谢东哥；3C跨境大卖被曝裁员，涉及研发营销等多个部门；小红书被曝即将上线众筹功能丨雷峰早报**
   - `article` · `leiphone-c592b36af1c34425` · 2026-12-23 · 科技产业
   - https://www.leiphone.com/category/zaobao/uJG3G51FekyGhwXa.html
18. **盘点11个机器人操作Benchmark，前沿AI模型要闯过哪些关？**
   - `article` · `leiphone-b900e3ee1b2d7a22` · 2026-12-23 · 科技产业
   - https://www.leiphone.com/category/academic/4AuZH3KgnpyDQPM5.html
19. **火山引擎 FORCE 观察：从好莱坞片场到中国农场，AI 落地的几笔经济账**
   - `article` · `leiphone-1cf9d7160d245b35` · 2026-12-23 · 科技产业
   - https://www.leiphone.com/category/industrynews/0x00iT69rM6gUiTf.html
20. **物原科技发布 TensorAxiom，推动工业仿真迈入通用物理基础模型时代**
   - `article` · `leiphone-128c6b915b86558f` · 2026-12-23 · 科技产业
   - https://www.leiphone.com/category/industrynews/SnglVzdmhInusNy0.html

## 麻省理工科技评论中文网

`sourceId=mittrchina-public-news` · 还需审核 `20` 条 · `sampleDigest=beda8da6fe259c58`

1. **2027年AI芯片展望：谷歌产量或追平英伟达，OpenAI迎来百亿美元采购计划**
   - `article` · `mittrchina-public-news-c67d273947d9df73` · 2026-12-31 · OpenAI
   - https://www.mittrchina.com/news/detail/17466
2. **追问2026：我们和AI如何相处？这里有36份答案**
   - `article` · `mittrchina-public-news-a051a60aec5ffd26` · 2026-12-31 · 科技产业
   - https://www.mittrchina.com/news/detail/17464
3. **美政府五部门联合声明：AI开始威胁现行密码体系，部分算法将提前8年淘汰**
   - `article` · `mittrchina-public-news-385d5cb033346516` · 2026-12-31 · 科技产业
   - https://www.mittrchina.com/news/detail/17465
4. **虚拟细胞年度简报：造模型、做实验、抢数据，哪个更重要？**
   - `article` · `mittrchina-public-news-1da36e698fb66ada` · 2026-12-31 · 科技产业
   - https://www.mittrchina.com/news/detail/17467
5. **AI设计出了一批蛋白质，有望用于修复骨骼和制造芯片**
   - `article` · `mittrchina-public-news-ee334b68abddde45` · 2026-12-30 · 科技产业
   - https://www.mittrchina.com/news/detail/17459
6. **Gemini 4被偷了，谷歌披露重大安全事件：独立测试环境失守，两款前沿模型代码外流**
   - `article` · `mittrchina-public-news-e259af43f8075125` · 2026-12-30 · 科技产业
   - https://www.mittrchina.com/news/detail/17460
7. **斯坦福中国籍博士生制出宽仅6纳米的新型导线，有望突破芯片铜线瓶颈**
   - `article` · `mittrchina-public-news-b40a9e028a64973d` · 2026-12-30 · 科技产业
   - https://www.mittrchina.com/news/detail/17461
8. **两周重建并开源22种计算生物学核心方法，Claude Science主导者把生信工具链重做了一遍**
   - `article` · `mittrchina-public-news-60ff68b3f3c1d237` · 2026-12-30 · Anthropic
   - https://www.mittrchina.com/news/detail/17462
9. **一人公司之后，谷歌研究负责人说一人课题组将成为可能**
   - `article` · `mittrchina-public-news-d0a0e8c9f1d1f044` · 2026-12-28 · 科技产业
   - https://www.mittrchina.com/news/detail/17455
10. **AI时代科研的终极之问：科学还需要人类吗？**
   - `article` · `mittrchina-public-news-bf851836fd1d73a3` · 2026-12-28 · 科技产业
   - https://www.mittrchina.com/news/detail/17454
11. **只需两小时，AI就能克隆一个人类**
   - `article` · `mittrchina-public-news-73a2186a331c7899` · 2026-12-28 · 科技产业
   - https://www.mittrchina.com/news/detail/17453
12. **成立不足半年融资超亿美元，MirroS押注用代码重构Physical AI**
   - `article` · `mittrchina-public-news-3603b1d963e74c70` · 2026-12-28 · 科技产业
   - https://www.mittrchina.com/news/detail/17450
13. **五问AI科研：科学还需要人类吗？**
   - `article` · `mittrchina-public-news-33eeace7d157a90a` · 2026-12-28 · 科技产业
   - https://www.mittrchina.com/news/detail/17452
14. **为检验AI的科研能力，科学家创造了22个“虚拟宇宙”**
   - `article` · `mittrchina-public-news-83fde2fda8f13d66` · 2026-12-27 · 科技产业
   - https://www.mittrchina.com/news/detail/17449
15. **AI巨头的下一个战场：生命科学**
   - `article` · `mittrchina-public-news-4fa6b5bdf1e4be67` · 2026-12-27 · 科技产业
   - https://www.mittrchina.com/news/detail/17448
16. **850吨东亚纸质书疑似流向Anthropic的数据流水线：切脊、扫描，然后销毁**
   - `article` · `mittrchina-public-news-c14f096dfd51f378` · 2026-12-26 · Anthropic
   - https://www.mittrchina.com/news/detail/17446
17. **AI时代，科研品味意味着什么？| 对话普林斯顿刘壮**
   - `article` · `mittrchina-public-news-b45d99e4552dcd76` · 2026-12-26 · 科技产业
   - https://www.mittrchina.com/news/detail/17447
18. **AI冲击数学界的这一年：八位数学家的兴奋、迷茫与反思**
   - `article` · `mittrchina-public-news-214e1d1667710350` · 2026-12-26 · 科技产业
   - https://www.mittrchina.com/news/detail/17445
19. **2026年AI十大变化：中美差距缩小，算力神话降温，AI迈向自我进化…**
   - `article` · `mittrchina-public-news-fea15f2892762c86` · 2026-12-25 · 科技产业
   - https://www.mittrchina.com/news/detail/17441
20. **AI 时代的集体焦虑，半个世纪前就有人预言了**
   - `article` · `mittrchina-public-news-ea2aa8e3e501c2f6` · 2026-12-25 · 科技产业
   - https://www.mittrchina.com/news/detail/17442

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

`sourceId=official-user-alibaba-group` · 还需审核 `20` 条 · `sampleDigest=faac43157ea7e66b`

当前没有可追溯的精确匹配记录。

## Alibaba Group 官方网站

`sourceId=user-source-source-auto-alibaba-group` · 还需审核 `20` 条 · `sampleDigest=f048d2b6eefe7a58`

当前没有可追溯的精确匹配记录。

## AliExpress 官方动态

`sourceId=official-user-aliexpress` · 还需审核 `20` 条 · `sampleDigest=14f3db6314bc0885`

当前没有可追溯的精确匹配记录。

## AliExpress 官方网站

`sourceId=user-source-source-auto-aliexpress` · 还需审核 `20` 条 · `sampleDigest=680bc9bf786abd18`

1. **AliExpress**
   - `article` · `user-source-source-auto-aliexpress-f05ce5d7086d7e19` · 2027-01-01 · AliExpress
   - https://www.aliexpress.com/wholesale
2. **Download APP - AliExpress**
   - `article` · `user-source-source-auto-aliexpress-80352a62f948ee7e` · 2026-12-31 · AliExpress
   - https://m.aliexpress.com/downloadapp/app.htm
3. **Canada-AliExpress**
   - `article` · `user-source-source-auto-aliexpress-b6937708b5961a4d` · 2026-12-30 · AliExpress
   - https://www.aliexpress.com/w/wholesale-canada.html
4. **AliExpress**
   - `article` · `user-source-source-auto-aliexpress-d3fec6cdc5dc7f84` · 2026-12-29 · AliExpress
   - https://m.aliexpress.com/p/sharer-msite/index.html?_immersiveMode=true
5. **- Acquista con spedizione gratuita su aliexpress**
   - `article` · `user-source-source-auto-aliexpress-4e281b852e838492` · 2026-12-29 · AliExpress
   - https://it.aliexpress.com/category/5/---------.html
6. **Register/Sign in - AliExpress**
   - `article` · `user-source-source-auto-aliexpress-1b90a871de5766be` · 2026-12-28 · AliExpress
   - https://m.aliexpress.com/category.html
7. **All Categories - AliExpress**
   - `article` · `user-source-source-auto-aliexpress-65a7178705d73545` · 2026-12-27 · AliExpress
   - https://www.aliexpress.com/w/wholesale-all-categories.html
8. **Buy Products Online from China Wholesalers at Aliexpress.com**
   - `article` · `user-source-source-auto-aliexpress-1ba2939eb85b1503` · 2026-12-27 · AliExpress
   - https://portals.aliexpress.com/welcome.htm

## Allen Institute 官方动态

`sourceId=official-allen-institute` · 还需审核 `20` 条 · `sampleDigest=396a505f6cec0a46`

当前没有可追溯的精确匹配记录。

## AMD Newsroom

`sourceId=amd-newsroom` · 还需审核 `20` 条 · `sampleDigest=842b148c0aa632d6`

当前没有可追溯的精确匹配记录。

## AMD 官方动态

`sourceId=official-amd` · 还需审核 `20` 条 · `sampleDigest=53aeea4ba020b7ba`

当前没有可追溯的精确匹配记录。

## Andrej Karpathy

`sourceId=x-karpathy` · 还需审核 `20` 条 · `sampleDigest=94a6b44aa75d287b`

当前没有可追溯的精确匹配记录。

## Anduril Industries 官方动态

`sourceId=official-anduril` · 还需审核 `20` 条 · `sampleDigest=cacf02faa7b29810`

当前没有可追溯的精确匹配记录。

## Anthropic

`sourceId=anthropic` · 还需审核 `20` 条 · `sampleDigest=c70eca6b0f88f44d`

当前没有可追溯的精确匹配记录。

## Anthropic

`sourceId=user-x-anthropicai` · 还需审核 `20` 条 · `sampleDigest=6dacf669af1dd82b`

1. **Anthropic：Hi, I am Rahul Patil and I lead engineering here at Anthropic. I’ve been going deep with the team on all the questions around user privacy and our ant**
   - `article` · `user-x-anthropicai-ee89b52ee1c59e89` · 2027-01-01 · Anthropic
   - https://x.com/AnthropicAI/status/2138823724597948788
2. **Anthropic：See the following Help Center articles for more details on the two incidents: Removing a fraud prevention test from Claude: https://t.co/eBYbz99rHK Ch**
   - `article` · `user-x-anthropicai-d8ae56f7c7653146` · 2027-01-01 · Anthropic
   - https://x.com/AnthropicAI/status/2138823726552809906
3. **Anthropic：Mathematician David Jordan has been working with us to formalize his field, quantum topology (which used to be almost entirely unrepresented in Lean).**
   - `article` · `user-x-anthropicai-2b3ae90da809c402` · 2026-12-23 · Anthropic
   - https://x.com/AnthropicAI/status/2135847190467641383

## Anthropic

`sourceId=x-anthropic` · 还需审核 `20` 条 · `sampleDigest=b12237e8fe9d0d39`

当前没有可追溯的精确匹配记录。

## Anthropic 官方动态

`sourceId=official-anthropic` · 还需审核 `20` 条 · `sampleDigest=ce48668c9ee5725d`

当前没有可追溯的精确匹配记录。

## ASML 官方动态

`sourceId=official-asml` · 还需审核 `20` 条 · `sampleDigest=6fb7f5773156c3f8`

当前没有可追溯的精确匹配记录。

## Aurora Innovation 官方动态

`sourceId=official-aurora` · 还需审核 `20` 条 · `sampleDigest=cac901da1a9ea146`

当前没有可追溯的精确匹配记录。

## Axiom Space 官方动态

`sourceId=official-axiom-space` · 还需审核 `20` 条 · `sampleDigest=9ec84b13ea6e68f0`

当前没有可追溯的精确匹配记录。

## Cartesia 官方动态

`sourceId=official-cartesia` · 还需审核 `20` 条 · `sampleDigest=b1c108fc0a680bf4`

当前没有可追溯的精确匹配记录。

## CATL

`sourceId=catl` · 还需审核 `20` 条 · `sampleDigest=8baf1838b7b24434`

当前没有可追溯的精确匹配记录。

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

`sourceId=official-coursera` · 还需审核 `20` 条 · `sampleDigest=c9e4d735f67257b5`

当前没有可追溯的精确匹配记录。

## Databricks 官方动态

`sourceId=official-databricks` · 还需审核 `20` 条 · `sampleDigest=609c3ff8e611bcc3`

1. **All | Databricks Blog**
   - `article` · `official-databricks-3e6baf52cce5b5fc` · 2026-12-29 · Databricks
   - https://www.databricks.com/blog/category/all

## DeepSeek

`sourceId=deepseek` · 还需审核 `20` 条 · `sampleDigest=6f7ac1823da81d2e`

当前没有可追溯的精确匹配记录。

## DeepSeek 官方动态

`sourceId=official-deepseek` · 还需审核 `20` 条 · `sampleDigest=10722bca6cabb68c`

当前没有可追溯的精确匹配记录。

## DeepSeek 官方动态

`sourceId=prelisting-direct-deep` · 还需审核 `20` 条 · `sampleDigest=abeb77dbd485e546`

当前没有可追溯的精确匹配记录。

## Demis Hassabis

`sourceId=x-demis` · 还需审核 `20` 条 · `sampleDigest=11d0129584e9072e`

当前没有可追溯的精确匹配记录。

## EHang 官方动态

`sourceId=official-user-ehang` · 还需审核 `20` 条 · `sampleDigest=3fe6feefeb0c26b9`

当前没有可追溯的精确匹配记录。

## EHang 官方网站

`sourceId=user-source-source-auto-ehang` · 还需审核 `20` 条 · `sampleDigest=a4a80f68a5cf6fca`

1. **EHang | UAM - EH216-S**
   - `article` · `user-source-source-auto-ehang-b94b76e7d010a9b4` · 2026-12-31 · EHang
   - https://www.ehang.com/ehang216s
2. **EHang Holdings Limited**
   - `article` · `user-source-source-auto-ehang-beffbb9e8ea70bfd` · 2026-12-26 · EHang
   - https://ir.ehang.com/

## Euclyd 官方动态

`sourceId=official-euclyd` · 还需审核 `20` 条 · `sampleDigest=89f9bc9456f850a9`

当前没有可追溯的精确匹配记录。

## Figure AI

`sourceId=figure` · 还需审核 `20` 条 · `sampleDigest=889393fb69a5b305`

当前没有可追溯的精确匹配记录。

## Figure AI 官方动态

`sourceId=official-figure-ai` · 还需审核 `20` 条 · `sampleDigest=093bd0070133b59f`

当前没有可追溯的精确匹配记录。

## Form Energy 官方动态

`sourceId=official-form-energy` · 还需审核 `20` 条 · `sampleDigest=2de8708683602d68`

当前没有可追溯的精确匹配记录。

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

`sourceId=google-ai-blog` · 还需审核 `20` 条 · `sampleDigest=c173c9c0b4902b0d`

1. **The latest AI news we announced in December 2026**
   - `article` · `google-ai-blog-e69ef195ac7c9208` · 2026-12-29 · Google
   - https://blog.google/innovation-and-ai/technology/ai/google-ai-updates-december-2026
2. **60 of our biggest announcements in 2026**
   - `article` · `google-ai-blog-cfa353ab78cfbcc4` · 2026-12-29 · Google
   - https://blog.google/innovation-and-ai/technology/ai/google-announcements-recap-2026

## Google DeepMind

`sourceId=deepmind-blog` · 还需审核 `20` 条 · `sampleDigest=d4e7307e65145afa`

当前没有可追溯的精确匹配记录。

## Google DeepMind

`sourceId=google-deepmind` · 还需审核 `20` 条 · `sampleDigest=6c444a970ae3aa25`

1. **Dedicated cryptanalysis safeguards for Gemini**
   - `article` · `google-deepmind-626a9cf1fa76876d` · 2026-12-27 · Google
   - https://deepmind.google/blog/dedicated-cryptanalysis-safeguards-for-gemini

## Google DeepMind

`sourceId=user-x-googledeepmind` · 还需审核 `20` 条 · `sampleDigest=470fb20770c13467`

1. **Google DeepMind：Gemini Helium choreographed a live holiday dance with four tiny bots. Using the new Human-Robot Interaction plugin in Google @Antigravity, you can tur**
   - `article` · `user-x-googledeepmind-c16f132419486df1` · 2026-12-24 · 科技产业
   - https://x.com/GoogleDeepMind/status/2136144985380864079
2. **Google DeepMind：@antigravity Find out more ↓ https://t.co/QAJyiwrtgf**
   - `article` · `user-x-googledeepmind-54075b24678374d3` · 2026-12-24 · 科技产业
   - https://x.com/GoogleDeepMind/status/2136146048070357460
3. **Google DeepMind：In genomics, connecting AlphaGenome Atlas - a map of 9 billion possible single-letter DNA changes - with Antigravity enabled scientists to prioritize**
   - `article` · `user-x-googledeepmind-e3b7db34c8a49b11` · 2026-12-23 · 科技产业
   - https://x.com/GoogleDeepMind/status/2135813364668571932
4. **Google DeepMind：In 2026, we made @Antigravity more useful for everyday research: helping teams analyze papers, decode chemical data, design potential new medicines, a**
   - `article` · `user-x-googledeepmind-b3f89cad850726aa` · 2026-12-23 · 科技产业
   - https://x.com/GoogleDeepMind/status/2135813347052536029
5. **Google DeepMind：Antigravity also helped biologists scan millions of uncharacterized proteins to spot promising antimicrobial candidates for lab testing drug-resistant**
   - `article` · `user-x-googledeepmind-9c21a6702ed6ea71` · 2026-12-23 · 科技产业
   - https://x.com/GoogleDeepMind/status/2135813361484836907

## Google DeepMind

`sourceId=x-deepmind` · 还需审核 `20` 条 · `sampleDigest=333e1b580d7d1a31`

1. **Google DeepMind：Our mass spectrometry tools help scientists identify mystery molecules - including narrowing down chemical "dark matter". On benchmark tests, these to**
   - `article` · `x-deepmind-e1ae8f3b18f55c28` · 2026-12-23 · 科技产业
   - https://x.com/GoogleDeepMind/status/2135813354090533096
2. **Google DeepMind：Here's how teams compressed days of molecule analysis and synthesis planning into a single one-hour interactive session → https://t.co/Ihou4xHdBm http**
   - `article` · `x-deepmind-75fa49a8c25055fe` · 2026-12-23 · 科技产业
   - https://x.com/GoogleDeepMind/status/2135813358008054102

## Google 官方动态

`sourceId=official-google` · 还需审核 `20` 条 · `sampleDigest=d3ab2de1f60c4c51`

当前没有可追溯的精确匹配记录。

## Google 官方动态

`sourceId=official-user-google` · 还需审核 `20` 条 · `sampleDigest=7f5249f68ce29d5c`

当前没有可追溯的精确匹配记录。

## Google 官方网站

`sourceId=user-source-source-auto-google` · 还需审核 `20` 条 · `sampleDigest=2cc5544e3a0e4709`

1. **About Google: History, office locations, commitments, initiatives**
   - `article` · `user-source-source-auto-google-f0e3190df8f439ee` · 2026-12-30 · Google
   - https://about.google/company-info
2. **About Google: Our products, technology and company information**
   - `article` · `user-source-source-auto-google-7e99a79b47dab9fe` · 2026-12-30 · Google
   - https://about.google/

## Groq 官方动态

`sourceId=official-groq` · 还需审核 `20` 条 · `sampleDigest=dd6f39a703e9c106`

当前没有可追溯的精确匹配记录。

## Harvey 官方动态

`sourceId=official-harvey` · 还需审核 `20` 条 · `sampleDigest=ed3a2d556bc66075`

当前没有可追溯的精确匹配记录。

## Helion Energy 官方动态

`sourceId=official-helion` · 还需审核 `20` 条 · `sampleDigest=64e5de77c10502b2`

当前没有可追溯的精确匹配记录。

## Horizon3 官方动态

`sourceId=official-horizon3` · 还需审核 `20` 条 · `sampleDigest=73ffa31fcd8b14a8`

当前没有可追溯的精确匹配记录。

## Hugging Face 官方动态

`sourceId=official-hugging-face` · 还需审核 `20` 条 · `sampleDigest=9168750e49a84bb8`

当前没有可追溯的精确匹配记录。

## HUIXI-AI / RhinoForge

`sourceId=prelisting-direct-huixirhinoforge` · 还需审核 `20` 条 · `sampleDigest=d3410170df6b8582`

当前没有可追溯的精确匹配记录。

## Intuitive Surgical 官方动态

`sourceId=official-intuitive-surgical` · 还需审核 `20` 条 · `sampleDigest=93450e50494fae18`

当前没有可追溯的精确匹配记录。

## Intuitive Surgical 官方动态

`sourceId=official-user-intuitive-surgical` · 还需审核 `20` 条 · `sampleDigest=1e06cd2cdc62f1aa`

当前没有可追溯的精确匹配记录。

## Intuitive Surgical 官方网站

`sourceId=user-source-source-auto-intuitive-surgical` · 还需审核 `20` 条 · `sampleDigest=8fc8c461785181ec`

1. **Intuitive | ISRG for Investors**
   - `article` · `user-source-source-auto-intuitive-surgical-f56a7203359c0368` · 2026-12-24 · Intuitive Surgical
   - https://isrg.intuitive.com/

## IonQ

`sourceId=ionq` · 还需审核 `20` 条 · `sampleDigest=ba3a47ae93a7b70d`

当前没有可追溯的精确匹配记录。

## IonQ 官方动态

`sourceId=official-ionq` · 还需审核 `20` 条 · `sampleDigest=85ba6807c3d6b20b`

当前没有可追溯的精确匹配记录。

## Joby Aviation 官方动态

`sourceId=official-joby` · 还需审核 `20` 条 · `sampleDigest=4e6e192b4b00e054`

当前没有可追溯的精确匹配记录。

## Kleiner Perkins · 核心团队页

`sourceId=user-source-source-auto-institution-team-kleiner-perkins` · 还需审核 `20` 条 · `sampleDigest=f7fee307e61af721`

当前没有可追溯的精确匹配记录。

## Kleiner Perkins · 核心团队页

`sourceId=user-source-source-auto-institution-team-kleiner-perkins-2` · 还需审核 `20` 条 · `sampleDigest=da7555d2eabf985a`

当前没有可追溯的精确匹配记录。

## Lazada 官方动态

`sourceId=official-user-lazada` · 还需审核 `20` 条 · `sampleDigest=38e572c3a964fe5b`

当前没有可追溯的精确匹配记录。

## Lazada 官方网站

`sourceId=user-source-source-auto-lazada` · 还需审核 `20` 条 · `sampleDigest=a6f8710377754f07`

当前没有可追溯的精确匹配记录。

## Lightspeed Venture Partners · 核心团队页

`sourceId=user-source-source-auto-institution-team-lightspeed-venture-partners` · 还需审核 `20` 条 · `sampleDigest=98cff7d33f01cce9`

当前没有可追溯的精确匹配记录。

## Manifold Bio 官方动态

`sourceId=official-manifold-bio` · 还需审核 `20` 条 · `sampleDigest=3c62ba681d1f5e65`

当前没有可追溯的精确匹配记录。

## MiniMax

`sourceId=minimax` · 还需审核 `20` 条 · `sampleDigest=e1517be14d06cdb7`

当前没有可追溯的精确匹配记录。

## MiniMax 官方动态

`sourceId=official-minimax` · 还需审核 `20` 条 · `sampleDigest=70c1dd24e6287dda`

当前没有可追溯的精确匹配记录。

## Mobileye 官方动态

`sourceId=official-mobileye` · 还需审核 `20` 条 · `sampleDigest=7c09e66fc7b197ee`

当前没有可追溯的精确匹配记录。

## Modular 官方动态

`sourceId=official-modular` · 还需审核 `20` 条 · `sampleDigest=064d7b04b7c408ac`

1. **Modular: Modular Community Grant Program: Floki, an HTTP Client in Mojo**
   - `article` · `official-modular-1527b8466d403e5f` · 2026-12-30 · Modular
   - https://www.modular.com/blog/modular-community-grant-program-floki-an-http-client-in-mojo
2. **Modular: Mojo Language Design: The Case for enum and union**
   - `article` · `official-modular-ce6fd51f9d1625f2` · 2026-12-28 · Modular
   - https://www.modular.com/blog/mojo-language-design-the-case-for-enum-and-union

## OLIX 官方动态

`sourceId=official-olix` · 还需审核 `20` 条 · `sampleDigest=704b8c63d3e81641`

当前没有可追溯的精确匹配记录。

## Omilia 官方动态

`sourceId=official-omilia` · 还需审核 `20` 条 · `sampleDigest=bf2715f68601393b`

当前没有可追溯的精确匹配记录。

## OpenAI

`sourceId=openai` · 还需审核 `20` 条 · `sampleDigest=7d3194f79e645c42`

当前没有可追溯的精确匹配记录。

## OpenAI

`sourceId=user-x-openai` · 还需审核 `20` 条 · `sampleDigest=f44a672df2bfd66d`

1. **OpenAI：GPT-Ada can use code to simulate how objects move and interact, even as they break apart. As this space station tumbles through Jupiter’s clouds, watc**
   - `article` · `user-x-openai-b09dfbf3f9918645` · 2026-12-23 · OpenAI
   - https://x.com/OpenAI/status/2135793171737215448
2. **OpenAI：There may be a few seconds of your film you’d happily spend a month on. Those few seconds may be why you wanted to make it. We want artists to be able**
   - `article` · `user-x-openai-6f41e3248bd10905` · 2026-12-23 · OpenAI
   - https://x.com/OpenAI/status/2135793251282260248
3. **OpenAI：GPT-Ada helps artists build scenes using professional 3D tools, giving artists control over everything from the path a camera takes through a scene to**
   - `article` · `user-x-openai-3acd7d66884d70e2` · 2026-12-23 · OpenAI
   - https://x.com/OpenAI/status/2135793213541896601
4. **OpenAI：Reasoning meets sound. GPT-Ada can match sound effects to the action on screen, down to the timing and physics of each movement. Artists can use promp**
   - `article` · `user-x-openai-141fc30aa7ba0995` · 2026-12-23 · OpenAI
   - https://x.com/OpenAI/status/2135793133971792120

## OpenAI

`sourceId=x-openai` · 还需审核 `20` 条 · `sampleDigest=b5b8b9c23c573948`

当前没有可追溯的精确匹配记录。

## OpenAI 官方动态

`sourceId=official-openai` · 还需审核 `20` 条 · `sampleDigest=8f83eab02e36d396`

当前没有可追溯的精确匹配记录。

## OpenAI 官方新闻

`sourceId=openai-newsroom` · 还需审核 `20` 条 · `sampleDigest=253c98b450b27cca`

当前没有可追溯的精确匹配记录。

## Perplexity 官方动态

`sourceId=official-perplexity` · 还需审核 `20` 条 · `sampleDigest=ff22b92ab74ddce8`

当前没有可追溯的精确匹配记录。

## Pony.ai Investor Relations

`sourceId=pony-ai` · 还需审核 `20` 条 · `sampleDigest=2bbbb82ed3434710`

1. **Pony AI Inc.'s PonyPilot Tops 2 Million Registered Users in China**
   - `article` · `pony-ai-91c5e49b052a568a` · 2026-12-29 · 小马智行
   - https://ir.pony.ai/news-releases/news-release-details/pony-ai-incs-ponypilot-tops-2-million-registered-users-china

## PsiQuantum 官方动态

`sourceId=official-psiquantum` · 还需审核 `20` 条 · `sampleDigest=1d15565e0315a550`

当前没有可追溯的精确匹配记录。

## Reach Capital 官方动态

`sourceId=official-reach-capital` · 还需审核 `20` 条 · `sampleDigest=a9e150f095bd90d2`

当前没有可追溯的精确匹配记录。

## Recursion Pharmaceuticals 官方动态

`sourceId=official-recursion` · 还需审核 `20` 条 · `sampleDigest=840715263d0f33f5`

当前没有可追溯的精确匹配记录。

## Redwood Materials 官方动态

`sourceId=official-redwood-materials` · 还需审核 `20` 条 · `sampleDigest=6691563cdb3a737a`

当前没有可追溯的精确匹配记录。

## Relativity Space 官方动态

`sourceId=official-relativity-space` · 还需审核 `20` 条 · `sampleDigest=29c381de752e380f`

当前没有可追溯的精确匹配记录。
