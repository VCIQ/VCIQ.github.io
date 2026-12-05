# 泉智博官网新闻路线验证

验证日期为 2026-12-05 UTC。此说明记录路线接入依据，不替代每次生产抓取的原始回执和最终留存账本。

## 接口与范围

`tools.audit_prelisting_direct_observation` 提供 `SITES["qzb"]`、`scoped_url(kind, href)`、`discover(kind, html, as_of)` 和 `verify(kind, row, html, as_of)`。适配器使用独立 `observation` family，生产注册表将 `prelisting-direct-qzb` 明确绑定到观察组公司“泉智博”及“机器人”行业。注册表共 16 条路线，包含 15 条新闻路线及单独计数的 DeepSeek 更新日志。模块本身不联网，也不读取历史 HTML 文件。

- 索引仅使用 <https://www.motorevo.cn/news/> 的第一页，不代表全站历史档案扫描。
- 详情仅允许同一 HTTPS 主机下 `/news/YYYY-MM-DD-N.html`，拒绝查询参数、片段和其他站点。
- 索引卡片、详情可见日期、JSON-LD `datePublished` 必须提供一致、有效的完整年月日。URL 日期只用于冲突检查，不能填补缺失日期；月精度、正文事件日期和抓取时间均不能转换成发布日期。
- 详情标题、页面标题、正文公司名称、`og:url`、JSON-LD 标题、页面标识、publisher 与可见作者须一致。正文从唯一的 `.detail-content` 读取，不计导航、相关推荐和隐藏内容。
- 仅选择不晚于 `as_of` 且相差不超过 45 日的候选，每次最多请求 2 个详情。返回 `eligibleForDetail` 与 `omittedByLimit`，不可将限额后的请求数充当发现数。
- 历史详情也须完成正文和元数据验证，再返回 `outside_window`。模块不产生融资事实裁定或 Gold 入库资格。

## 本次真实抓取结果

只请求 1 个索引和 2 个已知历史详情，均为 HTTP 200。索引解析出 10 个唯一详情链接，10 个均超过 45 日窗口；`indexConflicts=0`、`eligibleForDetail=0`、`omittedByLimit=0`。这两个历史详情只用于验证路线，不能计入本轮新闻发现、解析候选或最终留存。

| 页面 | 可见发布日期 | 正文字符数 | 完整解析结果 | 原始响应 SHA-256 |
| --- | --- | ---: | --- | --- |
| [新闻索引](https://www.motorevo.cn/news/) | 卡片各自标注 | — | 10 个窗口外链接 | `e06da54e97e2514ab62ff26c2fc9676c1a22d6439e0b33d4b0c835ab4181bbc1` |
| [机器人大会新闻](https://www.motorevo.cn/news/2026-06-15-2.html) | 2026-06-15 | 120 | `outside_window` | `80694d56f011a576b4317b55cd1427e798a9250363a9989f0c560fe35d2fc6d1` |
| [PA 系列新闻](https://www.motorevo.cn/news/2026-05-20-3.html) | 2026-05-20 | 123 | `outside_window` | `251b5c18129e273d315924c9e489da8e7392bf0b4ff55f692db7d4461f737853` |

发布日期仅为日精度，不宣称文章具体发布时间或时区。正文字符数是解析后文本长度，不是下载字节数。

## 企业与域名身份依据及证据时效

以下证据共同用于评估来源身份；同一网站中的自称和元数据一致性不是独立的域名归属证明。

1. [世界机器人大会官方展商页](https://www.worldrobotconference.com/expo/company/887.html) 明确对应“无锡泉智博科技有限公司”与“Motorevo（泉智博）”。本次于 2026-12-05 09:51 UTC 直接获取 HTTP 200，响应 5,977 字节，SHA-256 为 `baed0c0e828285773625435ec55f076f747e238bdada49ff56edc82e439493f2`。该原始页面验证品牌与法定名称，但没有直接给出 `motorevo.cn` 域名归属。
2. [港交所披露公告，2025-11-07](https://www.hkexnews.hk/listedco/listconews/sehk/2025/1107/2025110700135.pdf) 将 `MOTOREVO Robotics CO., LTD.` 与“無錫泉智博科技有限公司”对应。这是历史主体身份材料，不是本轮新闻。
3. [猎鹰投资的投资企业页](https://www.falconvc.com.cn/tzqy) 的公开搜索索引在泉智博企业条目下列出“企业官方链接：motorevo.cn”。此处为本次可观察的搜索缓存，缓存生成时间未知。本次直接 HTTP 200 仅返回 672 字节前端壳，没有在原始 HTML 中复现该链接，因此不能标为本次实时验证。其响应 SHA-256 为 `e5ca9b8b6f9aa2ce1d3eef4cd4e15fb8ca64e3fea840f0d118201a7e452ab102`。
4. [Motorevo 的 LinkedIn 公司公开资料](https://www.linkedin.com/company/motorevo) 的搜索索引亦列出 `motorevo.cn` 和同域联系邮箱；[Crunchbase 公司资料](https://www.crunchbase.com/organization/motorevo) 同时列出域名、泉智博别名及法定名称。前者是公司自述渠道，后者是第三方汇编，仅作交叉支持，不代替独立实时归属证明。
5. 本次该域名索引与两篇详情的页面标题、可见正文、JSON-LD publisher/author、发布日期和 canonical 标识一致。没有以 ICP 号码存在、域名词形或网页中文标题单独认定官方身份。

域名关联因此具有可审查的交叉证据，但投资机构的直接域名链接仍有缓存时效限制；后续维护不应抹去这一限制。

## 未接入的其他实查来源

聚时科技首页、欣旺达动力 SEVB 首页本次均返回 HTTP 403，已立即停止，未尝试备用环境或新入口。沐创的新闻索引与两个详情均为 HTTP 200，但详情出版字段仅提供 `2026-12` / `2026-11` 月精度，未推断日，未新增新闻生产路线。以上状态均不等于“已成功采集到 0 篇文章”。

## 回归验证

`python3 -m unittest tests.test_prelisting_direct_observation -v`：10 项测试通过，覆盖完整日期与 45 日边界、限额、历史隔离、跨域与 URL 约束、重复冲突、隐藏/旁栏内容、月精度拒绝及结构化发布者/作者/日期一致性。与生产 adapter、企业归属及共绩 canonical 相关测试一同运行时，共 35 项通过；包含 QZB 注册表、原始账本归属及历史索引零详情请求验证。两份本次保存的真实历史详情也通过同一解析器验证，结果均为 `outside_window`。原始 HTML 与私有抓取回执不提交到代码仓库。
