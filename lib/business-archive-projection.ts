import type { LiveIntelligenceEvent } from "./use-articles";
import { REVIEWED_BUSINESS_ARCHIVE_ARTICLES } from "./business-reviewed-index";
import { homepageMaterialUrl } from "./homepage-event-identity";

// Bounded cross-channel pilot on explicitly reviewed published archive rows. The
// independent publisher's announcement verifies the planned billing change:
// https://www.microsoft.com/en-us/licensing/news/d365agents-copilot-credits
// Announcement 2026-12-03, reporting 2026-12-10, future rollout 2027-01/02.
// This is a recent analysis, not a newly completed operating event.
const REVIEWS = Object.freeze([{
  label: "计费模式分析（计划）",
  evidence: ["tying Copilot Credit consumption to task complexity"],
  id: "professional-media-computerworld-6a1f5c3a804c7a85",
  sourceId: "professional-media-computerworld",
  sourceName: "Computerworld",
  url: "https://www.computerworld.com/article/4259212/ai-agents-are-breaking-the-software-pricing-model-microsoft-is-adjusting-its-meter-2.html",
  title: "AI agents are breaking the software pricing model; Microsoft is adjusting its meter",
  day: "2026-12-10",
},
{
  // Written testimony published by Punchbowl, corroborated by Axios. The
  // official House calendar verifies the December 10 hearing, not its full
  // contents. This is a proposal for certain regional cloud providers.
  // https://docs.house.gov/Committee/Calendar/ByEvent.aspx?EventID=119632
  // https://punchbowl.news/wp-content/uploads/2026.12.10-Statement-of-Jensen-Huang.pdf
  label: "资产运营模式分析（计划）",
  evidence: ["stop selling advanced AI systems outright", "to certain customers"],
  id: "professional-media-wired-4466085ff41904d3",
  sourceId: "professional-media-wired",
  sourceName: "WIRED",
  url: "https://www.wired.com/story/the-nvidia-scandal-is-reshaping-the-chipmakers-business-model",
  title: "The Nvidia Scandal Is Reshaping the Chipmaker’s Business Model",
  day: "2026-12-10",
},
{
  // December 12 publisher analysis; conference December 9, independently
  // reported by Red Star News and 21st Century Business Herald.
  // https://static.cdsb.com/micropub/Articles/202612/8774ceb9d8eb1a7ed313c8a38c4fd455.html
  // https://m.21jingji.com/article/20261211/herald/f81e403492e194e32c20d81ec379d897.html
  // Reports describe procurement and adoption practices, not audited ROI.
  label: "企业AI采购与运营研究",
  author: "张嘉敏",
  editorialNote: "研究切入点：企业办公智能体如何改变软件采购、交付与收费方式；关注知识沉淀、流程整合和真实经营成效，尚不能据此断定投资回报。",
  evidence: ["面向组织级场景的AI办公智能体WPS Comate", "采购方式、付费逻辑和服务模式也在发生变化"],
  id: "leiphone-7aee1044440c7dc8",
  sourceId: "leiphone",
  sourceName: "雷峰网",
  url: "https://www.leiphone.com/category/industrynews/J5rGIiYgmY53kRig.html",
  title: "AI办公进企业，WPS Comate的To B生意怎么做？",
  day: "2026-12-12",
},
{
  // Publisher original, Dec 12; company Dec 10 announcement corroborates
  // the integration, not realized profitability, hospital demand or clinical benefit.
  // https://www.unisound.com/en/news/193
  // https://ir.unisound.com/
  label: "医疗AI商业化研究",
  author: "第四波 · 白岩",
  editorialNote: "研究切入点：医疗AI供应方尝试按使用量收费，医院能否从低成本试点走向持续采购；关注交付成本、预算与续费，不将尝试视为已验证的盈利模式。",
  evidence: ["医疗场景用户可直接调用云知声模型，按需付费"],
  id: "tmtpost-1283d2a061daeef6",
  sourceId: "tmtpost",
  sourceName: "钛媒体",
  url: "https://www.tmtpost.com/8237743.html",
  title: "从卖系统到按需付费，AI大厂能跑通医院生意吗？",
  day: "2026-12-12",
},
// CMSWire permits syndicated headlines with a direct link to each original.
// https://www.cmswire.com/about-us/ · https://feeds.feedburner.com/CMSWire
// Publisher RSS pubDate (UTC), verified 2026-12-15. No Google timestamps.
{
  // RSS GUID cab51cf7-f575-4576-b6d2-69d764846261
  id: "professional-media-cmswire-6780dcf34fb42412",
  sourceId: "professional-media-cmswire",
  sourceName: "CMSWire",
  title: "Can CX Leaders Stop Departmental Bots From Breaking Customer Journeys?",
  url: "https://www.cmswire.com/customer-experience/can-cx-leaders-stop-departmental-bots-from-breaking-customer-journeys",
  day: "2026-12-14",
  publisherTime: "2026-12-14T15:46:52Z",
  author: "Scott Clark",
  label: "跨部门决策权",
  editorialNote: "研究切入点：如果挽留助手为了收集退订原因，让客户反复回答问题，谁有权简化流程？怎样把一次解决率和重复求助次数纳入跨部门考核？",
  evidence: ["Marketing, service and retention agents", "frustrate customers together"],
},
{
  // RSS GUID f818b816-57b6-43cc-a844-f0fb421c819d
  id: "professional-media-cmswire-20dba5bc7c8d4da6",
  sourceId: "professional-media-cmswire",
  sourceName: "CMSWire",
  title: "How ChatGPT Turned Marketing Teams From Producers Into Reviewers",
  url: "https://www.cmswire.com/digital-marketing/how-chatgpt-turned-marketing-teams-from-producers-into-reviewers",
  day: "2026-12-14",
  publisherTime: "2026-12-14T16:43:18Z",
  author: "Pierre DeBois",
  label: "营销团队分工",
  editorialNote: "研究切入点：AI 接手初稿后，谁来审核事实、批准发布并承担责任？当新人少了动笔的机会，团队怎样通过审稿训练他们的判断力？",
  evidence: ["Marketing budgets are flat", "processes aren"],
},
{
  // RSS GUID f2859559-4a80-4edd-bc21-c3d5a2367dc1
  id: "professional-media-cmswire-54c9c6968502a59b",
  sourceId: "professional-media-cmswire",
  sourceName: "CMSWire",
  title: "Why Your Contact Center Taxonomy Is Lying to You",
  url: "https://www.cmswire.com/customer-experience/why-your-contact-center-taxonomy-is-lying-to-you",
  day: "2026-12-14",
  publisherTime: "2026-12-14T23:31:49Z",
  author: "Behnam Behzadyfar",
  label: "绩效考核与数据质量",
  editorialNote: "研究切入点：只考核通话时长，会不会让客服为节省时间选错来电分类？管理者如何抽查录音，避免自动化团队把资源投向错误的问题？",
  evidence: ["Agents under handle-time pressure", "field audit"],
},
{
  // RSS GUID 07702ffb-b6b1-41a2-bacc-ac53c956a80f
  id: "professional-media-cmswire-7741220bd9dfae5a",
  sourceId: "professional-media-cmswire",
  sourceName: "CMSWire",
  title: "Why Does Customer Context Disappear in the Last Mile of CX?",
  url: "https://www.cmswire.com/customer-experience/why-does-customer-context-disappear-in-the-last-mile-of-cx",
  day: "2026-12-10",
  publisherTime: "2026-12-10T21:27:55Z",
  author: "Marcy Riordan",
  label: "人机交接与管理责任",
  editorialNote: "研究切入点：客服转人工后，客户为什么还得再报一次订单号？谁负责交接，怎样用重复询问率验证改进？作者任职于文中调查机构 TTEC Digital。",
  evidence: ["Your chatbot collected", "Your agent asked"],
},
// TMTPost time_published on each public article, not its edit time or crawl time.
// Existing archive headline and direct link only, with independent questions.
{
  // 1797238733. FF's shared-platform savings were projections in the 2021 filing.
  // https://www.sec.gov/Archives/edgar/data/1805521/000121390021033654/fs42021a3_property.htm
  id: "tmtpost-11d861f611eb4e5f",
  sourceId: "tmtpost",
  sourceName: "钛媒体",
  title: "造车12年，贾跃亭错过了中国汽车工业的黄金十年",
  url: "https://www.tmtpost.com/8239646.html",
  day: "2026-12-14",
  publisherTime: "2026-12-14T08:58:53Z",
  author: "汽车财报",
  label: "汽车供应链与采购成本",
  editorialNote: "研究切入点：车企让多款车型共用零部件，供应商为多家车企供货。哪种办法更能在销量不及预期时控制单件成本？关键要看谁承担模具费和闲置产能成本。FF 的降本测算是当时的预期。",
  evidence: ["中国汽车供应链", "量产方案打包出口"],
},
{
  // 1797069309. A five-person interview feature, not a representative spend survey.
  id: "tmtpost-5b03f36bcf4ac626",
  sourceId: "tmtpost",
  sourceName: "钛媒体",
  title: "2026年，打工人给AI烧了多少钱？",
  url: "https://www.tmtpost.com/8238085.html",
  day: "2026-12-12",
  publisherTime: "2026-12-12T09:55:09Z",
  author: "定焦One · 金玙璠、王汉星、雷晶、王璐、陈丹",
  label: "AI 工具采购与成本",
  editorialNote: "研究切入点：员工自费订阅的 AI 工具，什么时候值得由团队统一采购？以一条验收合格的视频为例，节省的工时能否抵消订阅费和返工成本？五位受访者的账单不能代表行业平均水平。",
  evidence: ["AI付费正在从个人消费变成生产成本"],
},
{
  // TechNode datePublished. October registration, new December reporting on the
  // local supply-chain role. Count the Reuters syndication as one corroboration:
  // https://www.supplychainbrain.com/technology/artificial-intelligence/article/16581178/openai-sets-up-first-mainland-china-subsidiary
  id: "professional-media-technode-2fbf7c462b207f8d",
  sourceId: "professional-media-technode",
  sourceName: "TechNode",
  title: "OpenAI establishes first China subsidiary in Shanghai for supply chain and hardware business",
  url: "https://technode.com/2026/12/11/openai-establishes-first-china-subsidiary-in-shanghai-for-supply-chain-and-hardware-business",
  day: "2026-12-11",
  publisherTime: "2026-12-11T08:58:44Z",
  author: "TechNode Feed",
  label: "供应链本地分工",
  editorialNote: "研究切入点：上海公司于 10 月登记，12 月媒体披露其供应链职能。如果让本地团队直接协调供应商，哪些样品变更可以就地决定？可以对比确认样品所需的天数和返工率。登记信息不能证明已签采购合同。",
  evidence: ["supply chain management", "was incorporated on October 12"],
},
{
  // See also the Foundation's own cost estimate and purchasing options.
  // https://diff.wikimedia.org/2026/12/11/skyrocketing-hardware-costs-what-this-means-for-the-wikimedia-communities-in-2027-and-beyond/
  id: "professional-media-tom-s-hardware-e22ab36691e1f55c",
  sourceId: "professional-media-tom-s-hardware",
  sourceName: "Tom's Hardware",
  title: "Wikipedia owner says hardware costs have tripled in one year, pushing $13 million",
  url: "https://www.tomshardware.com/pc-components/wikipedia-owner-says-hardware-costs-have-tripled-in-one-year-pushing-usd13-million-ai-bots-and-scrapers-are-putting-a-big-strain-on-its-servers",
  day: "2026-12-14",
  publisherTime: "2026-12-14T14:47:31Z",
  author: "Mark Tyson",
  label: "硬件采购与断供风险",
  editorialNote: "研究切入点：内存涨价时，提前锁价还是改用替代零件更划算？把资金占用、兼容性测试和交货延误的成本一起算。维基媒体基金会预计本财年硬件支出为 1,300 万美元。",
  evidence: ["Wikimedia", "estimates it will need to spend $13M on hardware this fiscal year"],
},
{
  // Keep the author's comparison of revenue measures separate from actual receipts.
  id: "tmtpost-8f1c4bb152b01d50",
  sourceId: "tmtpost",
  sourceName: "钛媒体",
  title: "AI办公的全面竞争已经开启",
  url: "https://www.tmtpost.com/8240290.html",
  day: "2026-12-15",
  publisherTime: "2026-12-15T02:27:07Z",
  author: "巨潮WAVE · 谢泽锋",
  label: "办公软件收入与续费",
  editorialNote: "研究切入点：把收入最高的七天折算成全年，能和办公套件联合销售的收入直接比较吗？可以分开看单独购买 AI 的客户数、优惠到期后的续费率和每户服务成本。年化估算不能代表全年实收。",
  evidence: ["企业转向B端付费", "争夺真实工作流"],
},
{
  // CMSWire byline and day on the original page. No exact time verified.
  // Apply the existing conservative all-timezones window for a date-only item.
  id: "professional-media-cmswire-97c67b33b1f6eb12",
  sourceId: "professional-media-cmswire",
  sourceName: "CMSWire",
  title: "2027 Customer Experience Predictions: Your Next Caller May Be an AI Agent",
  url: "https://www.cmswire.com/customer-experience/2027-customer-experience-predictions-your-next-caller-may-be-an-ai-agent",
  day: "2026-12-14",
  author: "Adrian Swinscoe",
  label: "客户授权与客服分工",
  editorialNote: "研究切入点：顾客让 AI 代办退货或申诉扣费时，客服团队怎样确认授权？哪些情况要转交人工复核？可按申请类型比较误退率和每件申诉的处理成本。文中讨论的是行业预测。",
  evidence: ["Personal AI agents will dispute charges", "book returns and test your verification"],
},
{
  // TMTPost time_published 1797228260. Pricing analysis, no revenue estimates.
  id: "tmtpost-a64ce7ce62731bbd",
  sourceId: "tmtpost",
  sourceName: "钛媒体",
  title: "智驾收费困局：AI犯错，谁来买单？",
  url: "https://www.tmtpost.com/8239379.html",
  day: "2026-12-14",
  publisherTime: "2026-12-14T06:04:20Z",
  author: "智械岛 · 曾弋",
  label: "智驾订阅与服务成本",
  editorialNote: "研究切入点：智驾功能按月订阅和一次买断，哪种方式更能覆盖后续服务成本？可对同一车型、同月购车的两组车主，比较首年实收、退款和售后支出。",
  evidence: ["智驾收费", "给AI犯错定价"],
},
{
  // Leiphone original byline and matching feed pubDate, 18:45 +0800. No profitability claim.
  id: "leiphone-a50774b8c9b695eb",
  sourceId: "leiphone",
  sourceName: "雷峰网",
  title: "智驾重卡盈利模式尚未跑通，为何新一轮入局潮又开始？",
  url: "https://www.leiphone.com/category/transportation/aRNv1d2S97IV0C9N.html",
  day: "2026-12-15",
  author: "田哲",
  label: "重卡智驾的运营成本",
  publisherTime: "2026-12-15T10:45:00Z",
  evidence: ["干线运营", "乘用车智驾企业"],
  editorialNote: "研究切入点｜车队每跑一公里，节省的油费能覆盖智驾系统的成本吗？把同一路线、相同载重的车辆配成对，连同设备折旧、保险和停运损失一起算。",
},
{
  // TMTPost time_published 1797298383, original byline. Compare production approaches, no savings assumed.
  id: "tmtpost-2276b7f0f760a00d",
  sourceId: "tmtpost",
  sourceName: "钛媒体",
  title: "影视行业的AI新战事：谁在重仓，谁在借力，谁在观望？",
  url: "https://www.tmtpost.com/8240014.html",
  day: "2026-12-15",
  author: "深响 · 吕玥",
  label: "影视制作的团队分工",
  publisherTime: "2026-12-15T01:33:03Z",
  evidence: ["影视公司", "AI路线分化"],
  editorialNote: "研究切入点｜一家影视公司一年要拍多少部戏，才值得自建 AI 制作团队？选取难度相近的镜头，比较自建与外部合作的交付成本，把返工和项目间的空闲时间也算进去。",
},
{
  // Publisher byline and date only. Use the conservative window. This concerns market research, not clinical advice.
  id: "professional-media-mit-technology-review-295fb28d665ddc08",
  sourceId: "professional-media-mit-technology-review",
  sourceName: "MIT Technology Review",
  title: "Doctors are getting paid $500 an hour to create AI clones of themselves",
  url: "https://www.technologyreview.com/2026/12/14/1152751/doctors-are-getting-paid-500-an-hour-to-create-ai-clones-of-themselves",
  day: "2026-12-14",
  author: "James O'Donnell",
  label: "AI 市场调研的样本偏差",
  evidence: ["digital replicas", "market research"],
  editorialNote: "研究切入点｜药企用医生的数字分身做市场调研，能省下哪些访谈费用？让真人和数字分身回答同一组新问题，按专科比较答案偏差，再估算需要多少次真人复核。",
},
{
  // Publisher article and byline dated December 23; the exact time is unavailable.
  // CMSWire permits direct-linked headlines: https://www.cmswire.com/about-us/
  id: "professional-media-cmswire-4dceef7e17d4b9b4",
  sourceId: "professional-media-cmswire",
  sourceName: "CMSWire",
  title: "Companies Keep Buying Martech Tools Their Operating Models Can't Support",
  url: "https://www.cmswire.com/digital-marketing/companies-keep-buying-tools-their-operating-models-cant-support",
  day: "2026-12-23",
  author: "Dom Nicastro",
  label: "营销团队的流程责任",
  evidence: ["Brian Riback", "broken handoffs"],
  editorialNote: "研究切入点｜在采购新的 AI 营销工具前，先选一条经常返工的跨部门流程，指定交接负责人。试点时对照处理时长和返工率，再判断应调整流程还是添置工具。",
},
{
  // CMSWire allows headlines with a direct link to the original article.
  id: "professional-media-cmswire-9c66afb38623a42b",
  sourceId: "professional-media-cmswire",
  sourceName: "CMSWire",
  title: "Why CX Leaders Should Prepare Their People Before Scaling AI Agents",
  url: "https://www.cmswire.com/customer-experience/why-cx-leaders-should-prepare-their-people-before-scaling-ai-agents",
  day: "2026-12-28",
  publisherTime: "2026-12-28T11:01:41Z",
  author: "Dom Nicastro",
  label: "供应商议价代理的人工复核",
  evidence: ["Ricardo Saltz Gulko", "train their people and tune processes"],
  editorialNote: "研究切入点｜采购团队如何决定哪些议价请求可以交给 AI？在供应商试点中设定报价上下限与人工接管条件，按订单类型比较越界报价率、接管率和成交时间，再决定哪些权限可以放开。",
}]);
const HOUR = 3600000;

// A label is display-only; it neither admits an article nor changes its score.
export function businessArchiveLabel(id: string): string | undefined {
  return REVIEWS.find(review => review.id === id)?.label;
}

// Editorial notes are separately written research questions, not publisher
// excerpts. Apply only to the exact projected business-channel rows; do not
// change the archive object or ranking inputs. Existing earlier rows unchanged.
export function businessArchivePresentation(
  item: LiveIntelligenceEvent,
  businessArchiveIds: ReadonlySet<string>,
): { item: LiveIntelligenceEvent; author?: string } {
  if (!businessArchiveIds.has(item.id)) return { item };
  const review = REVIEWS.find(candidate => candidate.id === item.id);
  if (!review || !("editorialNote" in review) || !review.editorialNote) return { item };
  return { item: { ...item, summary: review.editorialNote }, author: review.author };
}

// Input must be the existing admitted, active archive projection; never a
// raw discovery result or a new feed. Keep the same object, source, date,
// primary sector and importance. No synthetic metadata, scoring or RSS item.
export function projectBusinessArchive(
  admittedArchive: readonly LiveIntelligenceEvent[],
  enabledTracks: readonly string[],
  now: number,
): LiveIntelligenceEvent[] {
  if (!enabledTracks.includes("商业模式创新") || !Number.isFinite(now)) return [];
  return REVIEWS.flatMap(review => {
    if ("publisherTime" in review) {
      // Only reviewed exact times from the publisher. The archive date stays unchanged.
      const stamp = review.publisherTime;
      if (!stamp || !stamp.startsWith(review.day + "T") || !stamp.endsWith("Z")) return [];
      const published = Date.parse(stamp);
      if (!Number.isFinite(published) || published > now) return [];
    } else {
      // Unknown publisher timezone: every possible time on this date must be in the past.
      const dayStart = Date.parse(review.day + "T00:00:00Z");
      if (!Number.isFinite(dayStart) || dayStart + 36 * HOUR > now) return [];
    }
    const matches = admittedArchive.filter(item =>
      item.id === review.id && item.sourceId === review.sourceId &&
      item.source?.name === review.sourceName && item.source?.url === review.url &&
      item.source.level === "媒体报道" && item.publishedAt === review.day &&
      item.title === review.title && item.qualityStatus !== "低可信" &&
      review.evidence.every(fragment => item.summary.includes(fragment)) &&
      !("reviewedRss" in item && item.reviewedRss),
    );
    return matches.length === 1 ? matches : [];
  });
}

// Keep an exact reviewed row available when the rolling 1,200-article archive
// evicts it, without an age-based expiry. Any current row with the
// same id or URL wins the collision check: changed or duplicate live identities
// therefore fail closed instead of being hidden by the fallback index.
export function projectBusinessArchiveWithRetention(
  admittedArchive: readonly LiveIntelligenceEvent[],
  enabledTracks: readonly string[],
  now: number,
  sourceArchive: readonly LiveIntelligenceEvent[] = admittedArchive,
): LiveIntelligenceEvent[] {
  // Check the source rows before homepage admission. Rejected current rows
  // must still prevent an older retained copy from resurfacing.
  const current = [...sourceArchive, ...admittedArchive];
  const occupiedIds = new Set(current.map(item => item.id));
  const occupiedUrls = new Set(
    current.map(item => homepageMaterialUrl(item.source?.url ?? "")).filter(Boolean),
  );
  const fallbacks = REVIEWED_BUSINESS_ARCHIVE_ARTICLES.filter(item =>
    !occupiedIds.has(item.id) && !occupiedUrls.has(homepageMaterialUrl(item.source.url))
  );
  return projectBusinessArchive([...admittedArchive, ...fallbacks], enabledTracks, now);
}

// The same article can appear elsewhere without its Business byline and note.
// Only supplement ordinary search for IDs in the current, deduplicated projection.
export function matchesBusinessArchiveText(
  id: string,
  businessArchiveIds: ReadonlySet<string>,
  normalizedQuery: string,
): boolean {
  if (!normalizedQuery || !businessArchiveIds.has(id)) return false;
  const review = REVIEWS.find(entry => entry.id === id);
  if (!review) return false;
  const fields = "editorialNote" in review
    ? [review.label, review.author, review.editorialNote]
    : [review.label];
  return fields.some(field => field?.toLowerCase().includes(normalizedQuery));
}
