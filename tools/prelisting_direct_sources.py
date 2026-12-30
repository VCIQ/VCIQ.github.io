"""Production adapter for freshly fetched, reviewed prelisting source routes.

The audit modules supply strict, pure DOM/date/entity parsers. Their historical
reports are never imported. Only a new successful HTTPS request can create an
ordinary article candidate, which still passes the shared publication gates.
The DeepSeek changelog is counted separately from independently dated articles.
"""
from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools import audit_prelisting_direct_shadow as legacy
from tools import audit_prelisting_direct_expanded as expanded
from tools import audit_prelisting_direct_cohort3 as third
from tools import audit_prelisting_direct_cohort4 as fourth
from tools import audit_prelisting_direct_cohort5 as fifth
from tools import audit_prelisting_direct_observation as observation
from tools.crawl_articles import article_id, infer_event_type, normalize_url

REGISTRY = ROOT / "config/prelisting_direct_sources.json"
TRACKING = ROOT / "config/user_tracking.json"
PREFIX = "prelisting-direct-"
TRACKS = ("track-jq5v2n", "track-6l9y0y")
MAX_WORKERS = 2


# Exact documents, not general publisher-domain authority or permanent RSS
# feeds. Keep the original article date, source identity, and evidence scope.
REVIEWED_DOCUMENTS = {
    "houmoandes": {
        "company": "后摩智能", "sector": "半导体",
        "url": "https://www.andestech.com/cn/2026/11/18/%E5%90%8E%E6%91%A9%E6%99%BA%E8%83%BD%E4%B8%8Eandes%E6%99%B6%E5%BF%83%E7%A7%91%E6%8A%80%E8%BE%BE%E6%88%90%E6%88%98%E7%95%A5%E5%90%88%E4%BD%9C%EF%BC%8C%E6%90%BA%E6%89%8B%E6%8E%A8%E8%BF%9B%E4%B8%8B/",
        "parser": "andes-houmo", "publishedAt": "2026-11-18",
        "name": "Andes晶心科技", "platform": "合作方官网", "level": "原始材料",
        "relation": "research_partner_report", "origin": "Andes晶心科技",
        "trackSlug": "track-jq5v2n", "eventType": "公司动态",
        "requiredBodyMarkers": ("后摩智能", "正式达成战略合作", "AX46MPV", "170余项"),
        "scopeNote": "晶心科技11月18日公告双方将围绕下一代端边AI芯片开展研发协作，结合存算一体架构与AX46MPV向量处理器IP。公告不确认新订单、交付、量产或融资。",
    },
    "nuodingmcu": {
        "company": "诺顶智能", "sector": "半导体",
        "url": "https://www.top-leading.com/newsinfo-296.html",
        "parser": "top-leading", "publishedAt": "2026-12-11",
        "name": "诺顶智能官网", "platform": "企业官网", "level": "原始材料",
        "relation": "issuer_technical_article", "origin": "广州诺顶智能科技有限公司",
        "trackSlug": "track-6l9y0y", "eventType": "公司动态",
        "scopeNote": "文中介绍了 MCU 分选设备的定位、上下料和测试协同，并指出具体测试项目和测量能力取决于配套测试系统与测试方案。",
    },
    "liangjingstcsm": {
        "company": "量晶科技", "sector": "新材料",
        "url": "https://stcsm.sh.gov.cn/zwgk/tzgs/gsgg/bsgsgg/kjjhxmjggb/20261112/c1436dbbce1e44bca38402d8a88de4d7.html",
        "parser": "stcsm-project", "publishedAt": "2026-11-12",
        "name": "上海市科学技术委员会", "platform": "政务公告",
        "relation": "project_notice", "origin": "上海市科学技术委员会",
        "trackSlug": "track-6l9y0y", "eventType": "公司动态", "level": "原始材料",
        "scopeNote": "上海市科委公布的超导项目立项清单第2项列明，量晶科技（上海量晶万维科技有限公司）承担高性能铁基超导带材制备关键技术及产业化研究，编号26DZ3008200。通知仅披露十个项目的资助总额，未说明该项目的资助金额。",
    },
    "huixirhinoforge": {
        "company": "辉羲智能", "sector": "半导体",
        "url": "https://github.com/HUIXI-AI/RhinoForge/releases/tag/v1.3.0",
        "parser": "rhinoforge-release", "publishedAt": "2026-12-13",
        "name": "HUIXI-AI / RhinoForge", "platform": "GitHub Releases",
        "relation": "release_note", "origin": "HUIXI-AI",
        "requiredBodyMarkers": ("本版本只提供源码", "RhinoForge-runtime-v1.2.0", "business@rhino.auto",
                     "6b2400b733a230d16361395707357ea78b4952f2", "增加完整 Conda 环境包的制作、校验与部署工具"),
        "eventType": "公司动态", "level": "原始材料",
        "scopeNote": "辉羲智能 RhinoForge 1.3.0 新增 Conda 环境打包、校验和部署工具。本版仅提供源码，运行时资产沿用 1.2.0，需另行获取。",
    },
    "sunwodahevsina": {
        "company": "欣旺达动力", "sector": "新能源",
        "url": "https://finance.sina.cn/2026-12-14/detail-inkczzwq4095238.d.html?vt=4",
        "parser": "sina-mobile", "publishedAt": "2026-12-14",
        "name": "新浪财经", "platform": "专业媒体",
        "relation": "repost", "origin": "南京日报",
        "trackSlug": "track-6l9y0y",
        "requiredBodyMarkers": ("南报网讯",
                                "12月11日，欣旺达动力第三亿颗HEV（油电混合动力）电芯在南京下线",
                                "南京市欣旺达新能源有限公司（欣旺达动力南京基地）",
                                "欣旺达动力副总裁王华文"),
        "eventType": "公司动态",
        "scopeNote": "据南京日报，欣旺达动力于12月11日在南京迎来第3亿颗混动电芯下线。该数字为累计下线数量，不能据此推算当年销量。",
    },
    "qujingncsti": {
        "company": "趋境科技", "sector": "人工智能",
        "url": "https://www.ncsti.gov.cn/kjdt/xwjj/202611/t20261124_265297.html",
        "parser": "ncsti-reprint", "publishedAt": "2026-11-24",
        "name": "北京国际科技创新中心", "platform": "政务转载",
        "relation": "repost", "origin": "北京日报",
        "trackSlug": "track-jq5v2n", "eventType": "公司动态",
        "requiredBodyMarkers": ("趋境科技副总裁郑环环说",
                                "根据输入、输出词元的数量计费",
                                "该公司的词元工厂平台连接着北京多区",
                                "河北、内蒙古等地的数十个算力中心"),
        "scopeNote": "《北京日报》采访了趋境科技副总裁郑环环。报道介绍了公司如何调度多地算力中心，并按模型输入和输出的词元数量向客户计费。",
    },
    "qzbsinareg": {
        "company": "泉智博", "sector": "机器人",
        "url": "https://cj.sina.com.cn/articles/view/7317133861/1b4229a2502001j4jk",
        "parser": "sina-finance-registry", "publishedAt": "2026-11-11",
        "name": "新浪财经", "platform": "专业媒体",
        "relation": "repost", "origin": "雷达财经",
        "trackSlug": "track-6l9y0y", "eventType": "公司动态",
        "requiredBodyMarkers": ("雷达财经讯，天眼查App显示",
                                "无锡泉智博科技有限公司发生工商变更",
                                "智元创新（上海）科技股份有限公司",
                                "广东东方精工科技股份有限公司等为股东",
                                "注册资本由约1107.92万人民币增至约1250.35万人民币"),
        "scopeNote": "雷达财经援引天眼查数据称，无锡泉智博新增智元创新等股东，注册资本增至约1250.35万元。登记金额不能用来判断实际到账资金。",
    },
    "bangxinsh": {
        "company": "邦芯半导体", "sector": "半导体",
        "url": "https://www.sheitc.sh.gov.cn/gg/20261211/f1889f69ec7c4a5d894d83079ebabc6f.html",
        "parser": "sh-manufacturing", "publishedAt": "2026-12-11",
        "name": "上海市经济和信息化委员会", "platform": "政务公示",
        "relation": "public_notice", "origin": "上海市经济和信息化委员会",
        "trackSlug": "track-6l9y0y", "eventType": "公司动态", "level": "原始材料",
        "requiredBodyMarkers": ("现将2026年上海市制造业单项冠军企业名单予以公示",
                                "公示时间:2026年12月11日至12月17日",
                                "74上海邦芯半导体科技有限公司宽禁带半导体刻蚀设备75"),
        "scopeNote": "上海市经信委公布的名单第74项列出上海邦芯半导体及其宽禁带半导体刻蚀设备。公示期为12月11日至17日，最终认定结果待查。",
    },
    "mucseit": {
        "company": "沐创集成电路", "sector": "半导体",
        "url": "https://www.itsdw.cn/news/61152.html",
        "parser": "itsdw", "publishedAt": "2026-12-14",
        "name": "IT时代网", "platform": "专业媒体",
        "relation": "publisher_report", "origin": "IT时代网",
        "trackSlug": "track-6l9y0y", "eventType": "公司动态",
        "requiredBodyMarkers": ("IT时代网12月14日消息",
                                "沐创方面消息",
                                "2026年国家级专精特新小巨人企业认定结果",
                                "无锡沐创集成电路设计有限公司入选",
                                "密码安全芯片和智能网络控制器芯片"),
        "scopeNote": "IT时代网援引沐创消息称，公司入选2026年国家级专精特新“小巨人”企业。公司主要研发密码安全芯片和智能网络控制器芯片。",
    },
    "ruiqisuzhou": {
        "company": "瑞启深空", "sector": "商业航天",
        "url": "https://www.subaonet.com/2026/szsh/1129/ZE8ok8VsK6r.html",
        "parser": "subaonet", "publishedAt": "2026-11-29",
        "name": "苏州新闻网", "platform": "新闻媒体",
        "relation": "repost", "origin": "苏州日报",
        "trackSlug": "track-6l9y0y", "eventType": "公司动态",
        "requiredBodyMarkers": ("首席记者刘晓平",
                                "中国国际高新技术成果交易会",
                                "瑞启深空科技（苏州）有限公司",
                                "首发“瑞启全时空大图模型”",
                                "时空GraphRAG",
                                "并保留人工复核入口"),
        "scopeNote": "据《苏州日报》报道，瑞启深空在深圳高交会发布全时空大图模型。该模型把遥感影像和业务规则联系起来，支持用户回查判断依据并进行人工复核。",
    },
    "zhuoerjrtzb": {
        "company": "中科卓尔", "sector": "半导体",
        "url": "https://stocknews.scol.com.cn/shtml/jrtzb/20261107/1093849.html",
        "parser": "jrtzb", "publishedAt": "2026-11-07",
        "name": "金融投资报", "platform": "新闻媒体",
        "relation": "publisher_report", "origin": "金融投资报",
        "trackSlug": "track-6l9y0y", "eventType": "商业进展",
        "requiredBodyMarkers": ("金融投资报记者苏竹青",
                                "“芯屏共振”显示驱动芯片产业生态活动",
                                "成都中科卓尔智能科技集团有限公司、成都太科光电技术有限责任公司等6家川内重点产业链企业现场集中签约",
                                "中科卓尔品牌公关副总监杨贵挺"),
        "scopeNote": "《金融投资报》报道，成都中科卓尔参加了成都世界显示产业大会配套活动的集中签约。报道披露的是六家企业的合计金额，未单列中科卓尔的合同额。",
    },
    "renshinetw": {
        "company": "仁烁光能", "sector": "新能源",
        "url": "https://www.tongwei.com/news/detail/172018.html",
        "parser": "tongwei-conference", "publishedAt": "2026-12-14",
        "name": "通威集团", "platform": "峰会主办方报道",
        "relation": "organizer_report", "origin": "通威集团",
        "trackSlug": "track-6l9y0y", "eventType": "公司动态", "level": "原始材料",
        "requiredBodyMarkers": ("第二届光伏CTO峰会暨技术创新大会",
                                "仁烁光能CTO罗昕在《钙钛矿单结及叠层技术产业化进展》中介绍",
                                "钙钛矿专属IEC61215-1-6可靠性标准",
                                "BIPV建筑光伏标准与太空光伏标准三大方向亟待建立"),
        "scopeNote": "通威集团回顾了11月17日在成都举行的光伏CTO峰会。仁烁光能首席技术官罗昕提出，钙钛矿可靠性、建筑光伏与太空光伏需要相应的技术标准。",
    },
    "plxweaver": {
        "company": "普莱信智能", "sector": "半导体",
        "url": "https://www.weaver.com.cn/subpage/aboutus/news/32594.html",
        "parser": "weaver-plx", "publishedAt": "2026-12-14",
        "name": "泛微", "platform": "供应商报道",
        "relation": "supplier_report", "origin": "泛微",
        "trackSlug": "track-6l9y0y", "eventType": "公司动态",
        "requiredBodyMarkers": ("数智化运营平台与东莞普莱信智能技术有限公司成功合作", "半导体设备"),
        "scopeNote": "泛微称，东莞普莱信智能技术有限公司将使用其平台开展内部管理协作。原文未披露合同金额、实施进度或验收结果。",
    },
    "lindingjiangsu": {
        "company": "霖鼎光学", "sector": "智能制造",
        "url": "https://jsggzy.jszwfw.gov.cn/jyxx/003013/003013002/20261210/689458ddaf744e52869240c77aa8f729.html",
        "parser": "jiangsu-land", "publishedAt": "2026-12-10",
        "name": "江苏省公共资源交易网", "platform": "政务公示",
        "relation": "repost", "origin": "江苏省国土",
        "trackSlug": "track-6l9y0y",
        "requiredBodyMarkers": ("地块编号：R2026058",
                                "竞得单位：霖鼎光学（江苏）有限公司",
                                "成交时间：2026/12/9",
                                "规划用途：工业",
                                "出让面积(平方米)：13303"),
        "eventType": "公司动态",
        "scopeNote": "据如皋市自然资源和规划局公示，霖鼎光学（江苏）有限公司于12月9日竞得如皋市R2026058工业用地，出让面积13303平方米。公示未确认交地或开工。",
    },
    "forcepedaily": {
        "company": "原力无限", "sector": "机器人",
        "url": "https://news.pedaily.cn/202611/572086.shtml",
        "parser": "pedaily", "publishedAt": "2026-11-19",
        "name": "投资界", "platform": "专业媒体",
        "relation": "publisher_report", "origin": "投资界",
        "trackSlug": "track-6l9y0y",
        "requiredBodyMarkers": ("原力无限", "数千万元", "Pre-B轮融资", "杭州资本", "AtomBrain"),
        "scopeNote": "仅指媒体报道的Pre-B轮融资，不推定交割日期或累计融资。",
    },
    "houmopedaily": {
        "company": "后摩智能", "sector": "半导体",
        "url": "https://news.pedaily.cn/202611/571313.shtml",
        "parser": "pedaily", "publishedAt": "2026-11-04",
        "name": "投资界", "platform": "专业媒体",
        "relation": "publisher_report", "origin": "投资界",
        "trackSlug": "track-jq5v2n",
        "requiredBodyMarkers": ("后摩智能", "数十亿元人民币", "B轮融资", "M50"),
    },
    "oschinachinaventure": {
        "company": "开源中国", "sector": "人工智能",
        "url": "https://m.chinaventure.com.cn/news/113-20261207-394355.html",
        "parser": "chinaventure", "publishedAt": "2026-12-07",
        "name": "投中网", "platform": "专业媒体",
        "relation": "publisher_report", "origin": "投中网",
        "trackSlug": "track-6l9y0y",
        "requiredBodyMarkers": ("开源中国", "D轮融资", "学大教育", "广投资本"),
    },
    "xinfengsina": {
        "company": "芯峰光电", "sector": "半导体",
        "url": "https://finance.sina.cn/2026-11-10/detail-iniyfzhy9287908.d.html",
        "parser": "sina-mobile", "publishedAt": "2026-11-10",
        "name": "新浪财经", "platform": "专业媒体",
        "relation": "repost", "origin": "证券时报e公司",
        "trackSlug": "track-6l9y0y",
        "requiredBodyMarkers": ("芯峰光电技术（深圳）有限公司", "ST三木", "芯峰光电”）作为牵头投资人",
                                "芯峰光电指定主体福州芯峰光泓投资合伙企业（有限合伙）",
                                "芯峰光泓”）签署《福建三木集团股份有限公司重整投资协议》"),
        "eventType": "产业投资",
        "scopeNote": "据证券时报e公司，芯峰光电牵头的联合体参与ST三木重整，签约主体为芯峰光泓。签约不代表重整或股权交割完成。",
    },
    "sunwodasina": {
        "company": "欣旺达动力", "sector": "新能源",
        "url": "https://finance.sina.cn/7x24/2026-11-30/detail-inkapirf3211787.d.html",
        "parser": "sina-mobile", "publishedAt": "2026-11-30",
        "name": "新浪财经", "platform": "专业媒体",
        "relation": "publisher_report", "origin": "新浪财经",
        "trackSlug": "track-6l9y0y",
        "requiredBodyMarkers": ("企查查APP显示", "欣旺达动力科技股份有限公司", "注册资本由159.15亿元增至168.13亿元"),
        "eventType": "公司动态",
        "scopeNote": "报道援引企查查工商信息，欣旺达动力注册资本由159.15亿元变更为168.13亿元。注册资本变动不等于新增融资额。",
    },
    "zhixingsina": {
        "company": "知行机器人", "sector": "机器人",
        "url": "https://finance.sina.cn/2026-11-24/detail-inizvuzc2173423.d.html?vt=4",
        "parser": "sina-mobile", "publishedAt": "2026-11-24",
        "name": "新浪财经", "platform": "专业媒体",
        "relation": "publisher_report", "origin": "新浪财经",
        "trackSlug": "track-6l9y0y",
        "requiredBodyMarkers": ("柯力传感", "知行机器人", "800万元", "1.1976%"),
        "eventType": "产业投资",
        "scopeNote": "报道涉及柯力传感自身投资金额及持股比例，具体交易日期尚未明确。该金额并非整轮融资总额。",
    },
    "novahuacontrol": {
        "company": "诺瓦聚变", "sector": "新能源",
        "url": "https://www.thcapital.com.cn/article/371.html",
        "parser": "huacontrol", "publishedAt": "2026-11-04",
        "name": "华控基金", "platform": "投资机构报道",
        "relation": "investor_visit_report", "origin": "华控基金",
        "trackSlug": "track-jq5v2n",
        "requiredBodyMarkers": ("诺瓦聚变", "累计融资24亿元", "此后多轮投资"),
        "eventType": "公司动态",
        "scopeNote": "该报道记录投资方调研及历史累计融资背景，不是新一轮融资公告。",
    },
    "jushichinaventure": {
        "company": "聚时科技", "sector": "半导体",
        "url": "https://m.chinaventure.com.cn/news/114-20261105-393927.html",
        "parser": "chinaventure", "publishedAt": "2026-11-05",
        "name": "投中网", "platform": "专业媒体",
        "relation": "publisher_report", "origin": "投中网",
        "trackSlug": "track-6l9y0y",
    },
    "beichendeheheng": {
        "company": "北辰航天", "sector": "商业航天",
        "url": "https://deheheng.com/zhCN/dynamic/news/2124702525044858881",
        "parser": "deheheng", "publishedAt": "2026-11-21",
        "name": "北京德和衡律师事务所", "platform": "交易顾问报道",
        "relation": "transaction_adviser_report", "origin": "北京德和衡律师事务所",
        "trackSlug": "track-6l9y0y",
    },
    "landianpedaily": {
        "company": "蓝点触控", "sector": "机器人",
        "url": "https://news.pedaily.cn/202611/571956.shtml",
        "parser": "pedaily", "publishedAt": "2026-11-17",
        "name": "投资界", "platform": "专业媒体",
        "relation": "publisher_report", "origin": "投资界",
        "trackSlug": "track-jq5v2n",
    },
    "tianlianpedaily": {
        "company": "天链测控", "sector": "商业航天",
        "url": "https://news.pedaily.cn/202611/571210.shtml",
        "parser": "pedaily", "publishedAt": "2026-11-02",
        "name": "投资界", "platform": "专业媒体",
        "relation": "publisher_report", "origin": "投资界",
        "trackSlug": "track-6l9y0y",
    },
    "moxinpedaily": {
        "company": "墨芯人工智能", "sector": "半导体",
        "url": "https://news.pedaily.cn/202611/571246.shtml",
        "parser": "pedaily", "publishedAt": "2026-11-03",
        "name": "投资界", "platform": "专业媒体",
        "relation": "publisher_report", "origin": "投资界",
        "trackSlug": "track-jq5v2n",
    },
    "qinghepku": {
        "company": "青禾晶元", "sector": "半导体",
        "url": "https://www.phy.pku.edu.cn/info/1031/18292.htm",
        "parser": "pku-physics", "publishedAt": "2026-11-27",
        "name": "北京大学物理学院", "platform": "高校报道",
        "relation": "university_participant_report", "origin": "北京大学物理学院",
        "trackSlug": "track-jq5v2n", "requiredBodyMarkers": ("青禾晶元半导体科技（集团）股份有限公司母凤文团队", "应变倒置",
                     "53 μm", "2026年11月20日", "10.1002/adma.75772"),
        "eventType": "公司动态",
        "scopeNote": "北京大学物理学院报道了53 μm无应力GaN异质外延厚膜研究，并致谢青禾晶元母凤文团队的支持。论文于11月20日发表。",
    },
    "hanxupku": {
        "company": "寒序科技", "sector": "半导体",
        "url": "https://sie.pku.edu.cn/xwgg/xwdt/7d17d691fcb44a4caf32edbe2b73c775.htm",
        "parser": "pku", "publishedAt": "2026-11-13",
        "name": "北京大学创新创业学院", "platform": "高校报道",
        "relation": "university_participant_report", "origin": "北京大学创新创业学院",
        "trackSlug": "track-6l9y0y",
    },
    "yizhucjrb": {
        "company": "亿铸科技", "sector": "半导体",
        "url": "https://cjrb.cjn.cn/html/2026-11/21/content_151731_4034988.htm",
        "parser": "cjrb", "publishedAt": "2026-11-21",
        "name": "长江日报", "platform": "新闻媒体",
        "relation": "publisher_report", "origin": "长江日报",
        "trackSlug": "track-jq5v2n",
        "requiredBodyMarkers": ("长江日报记者陈智王双双",
                                "11月20日下午，2026存算一体产业创新发展大会上",
                                "光谷与大普微、君正股份、华大九天、亿铸科技、微珩启元、梦忆科技、澜昆微、轲越智能8家企业集中签约",
                                "苏州亿铸智能科技有限公司董事长熊大鹏"),
        "eventType": "商业进展",
        "scopeNote": "据长江日报陈智、王双双报道，亿铸科技是11月20日与武汉光谷集中签约的八家企业之一。报道未披露亿铸科技的合同金额或投产时间。",
    },
    "jiutianeda": {
        "company": "九天睿芯", "sector": "半导体",
        "url": "https://p.eda.cn/a-1442030304792412160",
        "parser": "eda-community", "publishedAt": "2026-11-23",
        "name": "华秋开源硬件社区", "platform": "行业社区",
        "relation": "community_report", "origin": "晶芯观察",
        "trackSlug": "track-jq5v2n",
        "requiredBodyMarkers": ("11月12日，由华秋智联",
                                "《芯灵硬见》",
                                "九天睿芯黄楚彬",
                                "SRAM存算+HBF异构分层新路线",
                                "HBF承载FFN与MoE专家池"),
        "eventType": "公司动态",
        "scopeNote": "据晶芯观察报道，九天睿芯的黄楚彬在11月12日的技术交流中介绍了混合专家模型推理的分层存储方案。此次分享涉及架构设计，未披露量产或交付情况。",
    },
    "yi01sina": {
        "company": "零一万物", "sector": "人工智能",
        "url": "https://finance.sina.cn/2026-11-29/detail-inkakyke8564870.d.html?vt=4",
        "parser": "sina-mobile", "publishedAt": "2026-11-29",
        "name": "新浪财经", "platform": "专业媒体",
        "relation": "repost", "origin": "21世纪经济报道",
        "trackSlug": "track-jq5v2n",
        "requiredBodyMarkers": ("21世纪经济报道",
                                "11月25日，大模型公司零一万物与四川内江高新区共建的数智产业基地正式启用",
                                "双方合作项目整体规模超过1.5亿元",
                                "内江基地由零一万物在当地的子公司运营"),
        "eventType": "公司动态",
        "scopeNote": "据21世纪经济报道，零一万物与内江高新区共建的数智产业基地于11月25日启用，由当地子公司运营。报道所引金额为合作项目整体规模，不能据此推算到账资金或营收。",
    },
    "lingchuanbda": {
        "company": "凌川科技", "sector": "半导体",
        "url": "https://kfqgw.beijing.gov.cn/cxyzkfq/yzal/202611/t20261109_4938448.html",
        "parser": "bda-reprint", "publishedAt": "2026-11-09",
        "name": "北京经济技术开发区门户（亦城时报）", "platform": "专业媒体",
        "relation": "repost", "origin": "亦城时报",
    },
    "xinlianzjfh": {
        "company": "芯联动力", "sector": "新能源",
        "url": "https://www.zjfh.cn/newsDetail_6_1410",
        "parser": "zjfh", "publishedAt": "2026-11-04",
        "name": "浙江省创新投资集团", "platform": "投资机构报道",
        "relation": "participant_report", "origin": "浙江省创新投资集团",
    },
}


def _document_policy(spec):
    policy = REVIEWED_DOCUMENTS.get(spec.get("kind"))
    if (policy is None or spec.get("family") != "reviewed-document"
            or spec.get("id") != PREFIX + spec["kind"]
            or spec.get("indexUrl") != policy["url"]
            or any(spec.get(k) != policy[k] for k in ("company", "sector"))
            or spec.get("trackSlug") != policy.get("trackSlug", "track-jq5v2n")):
        raise ValueError("unreviewed-document-identity")
    return policy


def _reviewed_document_robots_attempt(url):
    parts = urlsplit(url)
    robots_url = f"https://{parts.netloc}/robots.txt"
    receipt = {"allowed": False, "reason": "transport-unverified", "http": None, "curlExit": None}
    try:
        proc = subprocess.run(
            ["curl", "--silent", "--show-error", "--proto", "=https",
             "--connect-timeout", "5", "--max-time", "10", "--max-filesize", "262144",
             "--write-out", "\n%{http_code}\t%{content_type}", robots_url],
            capture_output=True, check=False, timeout=12)
        body, separator, tail = proc.stdout.rpartition(b"\n")
        status, tab, content_type = tail.partition(b"\t")
        receipt["curlExit"] = proc.returncode
        if separator and tab and re.fullmatch(rb"[0-9]{3}", status):
            receipt["http"] = status.decode("ascii")
        if proc.returncode:
            return receipt
        if not receipt["http"] or len(body) > 262144:
            return {**receipt, "reason": "response-unverified"}
        if status in {b"404", b"410"}:
            return {**receipt, "allowed": True, "reason": "robots-not-found"}
        if status != b"200":
            return {**receipt, "reason": "http-not-eligible"}
        if not content_type.lower().startswith(b"text/plain"):
            return {**receipt, "reason": "content-type-unverified"}
        parser = RobotFileParser()
        parser.parse(body.decode("utf-8", errors="strict").splitlines())
        allowed = parser.can_fetch("curl", url) and parser.can_fetch("*", url)
        return {**receipt, "allowed": allowed, "reason": "robots-allowed" if allowed else "robots-disallowed"}
    except subprocess.TimeoutExpired:
        return {**receipt, "reason": "subprocess-timeout"}
    except (UnicodeError, ValueError):
        return {**receipt, "reason": "response-unverified"}
    except OSError:
        return receipt


def reviewed_document_robots_check(url, *, sleep=time.sleep):
    """Exact reviewed URLs only; one bounded retry of pre-response network errors."""
    from tools.audit_prelisting_direct_evidence import STCSM_LIST
    if url != STCSM_LIST and url not in {p["url"] for p in REVIEWED_DOCUMENTS.values()}:
        return {"allowed": False, "reason": "unreviewed-url", "attempts": []}
    first = _reviewed_document_robots_attempt(url)
    attempts = [first]
    # Never retry an HTTP response, a TLS verification error, or a disallow.
    if (first["http"] == "000" and first["curlExit"] in {6, 7, 28, 52, 56}
            and first["reason"] == "transport-unverified"):
        sleep(1)
        attempts.append(_reviewed_document_robots_attempt(url))
    last = attempts[-1]
    return {"allowed": last["allowed"], "reason": last["reason"], "attempts": attempts}


def reviewed_document_robots_allowed(url):
    """Compatibility boolean; uncertainty still prevents document access."""
    return reviewed_document_robots_check(url)["allowed"] is True


def _stcsm_schedule_digest(robots):
    """Only read the fixed municipal schedule. Do not follow redirects or parse PDFs."""
    from tools.audit_prelisting_direct_evidence import STCSM_LIST, STCSM_DIGEST
    permission = robots(STCSM_LIST)
    if isinstance(permission, dict):
        permission = permission.get("allowed")
    if permission is not True:
        return None
    try:
        proc = subprocess.run(
            ["curl", "--silent", "--show-error", "--proto", "=https",
             "--connect-timeout", "5", "--max-time", "18", "--max-filesize", "120070",
             "--write-out", "\n%{http_code}\t%{content_type}", STCSM_LIST],
            capture_output=True, check=False, timeout=20)
    except (subprocess.TimeoutExpired, OSError):
        return None
    payload, separator, trailer = proc.stdout.rpartition(b"\n")
    if (proc.returncode or not separator or trailer.split(b";")[0].lower() != b"200\tapplication/pdf"
            or len(payload) != 120070 or not payload.startswith(b"%PDF-")):
        return None
    digest = hashlib.sha256(payload).hexdigest()
    return digest if digest == STCSM_DIGEST else None


def verify_reviewed_document(spec, html, day, *, attachment_sha256=None):
    """Reuse the reviewed source parser and check the exact scoped body."""
    from tools import audit_prelisting_direct_evidence as evidence
    policy = _document_policy(spec)
    reviewed = [row for row in evidence.EVIDENCE if row["url"] == policy["url"]]
    if (len(reviewed) != 1 or reviewed[0].get("company") != policy["company"]
            or reviewed[0].get("parser") != policy["parser"]
            or reviewed[0].get("expectedDate") != policy["publishedAt"]):
        return {"status": "held", "reason": "reviewed_document_spec_drift"}
    entry = reviewed[0]
    sanitized = re.sub(r"(?is)<(script|style|noscript)\b[^>]*>.*?</\1\s*>", " ", html)
    # Selected documents require inert metadata to verify their publication dates.
    # The common hash checks below must still match script-stripped fields.
    checked = evidence.extract_evidence(
        entry, html if policy["parser"] in {"deheheng", "jrtzb", "weaver-plx", "andes-houmo"} else sanitized,
        attachment_sha256=attachment_sha256)
    if checked.get("status") == "attachment-unverified":
        return {"status": "held", "reason": "reviewed_document_attachment_unverified"}
    if checked.get("status") != "source-evidence-observed":
        return {"status": "held", "reason": "reviewed_document_evidence_unverified"}
    if policy["parser"] in evidence.REPORT_LAYOUTS:
        title, stamp, body = evidence.report_fields(policy["parser"], html)
    elif policy["parser"] in {"bda-reprint", "ncsti-reprint"}:
        title, stamp, body, failure = evidence.government_reprint_fields(entry, sanitized)
        if failure:
            return {"status": "held", "reason": "reviewed_document_repost_unverified"}
    elif policy["parser"] == "rhinoforge-release":
        title, stamp, body = evidence.rhinoforge_fields(sanitized)
    elif policy["parser"] == "jiangsu-land":
        title, stamp, body = evidence.jiangsu_land_fields(sanitized)
    elif policy["parser"] == "pedaily":
        title, stamp, body = evidence.pedaily_fields(sanitized)
    elif policy["parser"] == "deheheng":
        raw_title, stamp, _ = evidence.adviser_fields(html)
        title = evidence.scoped_text(sanitized, "print-sub-title")
        body = evidence.scoped_text(sanitized, "print-body")
        if (raw_title != title or not all(evidence.compact(marker) in evidence.compact(body)
                                         for marker in entry["markers"])):
            return {"status": "held", "reason": "reviewed_document_scope_unverified"}
    elif policy["parser"] in {"sina-mobile", "top-leading"}:
        title, stamp, body = evidence.final_cohort_fields(policy["parser"], sanitized)
        if policy["parser"] == "top-leading" and (
                (title,) != entry["markers"] or policy["origin"] not in body):
            return {"status": "held", "reason": "reviewed_document_scope_unverified"}
    elif policy["parser"] in evidence.SEMICONDUCTOR_REPORTS:
        title, stamp, body = evidence.semiconductor_report_fields(policy["parser"], sanitized)
    elif policy["parser"] == "chinaventure":
        title, stamp, body, _ = evidence.additional_publisher_fields("chinaventure", sanitized)
    elif policy["parser"] == "pku-physics":
        title, stamp, body = evidence.pku_physics_fields(sanitized)
    elif policy["parser"] == "pku":
        title, stamp, body, metadata = evidence.additional_publisher_fields("pku", sanitized)
        if stamp != metadata:
            return {"status": "held", "reason": "reviewed_document_scope_unverified"}
    else:
        title, stamp, body = evidence.participant_fields(policy["parser"], sanitized)
    if (stamp != policy["publishedAt"] or checked.get("sourceDate") != stamp
            or not isinstance(title, str) or not 1 <= len(title) <= 220
            or not isinstance(body, str) or len(body) < 80
            or hashlib.sha256(title.encode()).hexdigest() != checked.get("titleSha256")
            or hashlib.sha256(body.encode()).hexdigest() != checked.get("scopedBodySha256")
            or not all(evidence.compact(marker) in evidence.compact(body)
                       for marker in policy.get("requiredBodyMarkers", ()))):
        return {"status": "held", "reason": "reviewed_document_scope_unverified"}
    if not 0 <= (day - date.fromisoformat(stamp)).days <= 45:
        return {"status": "outside_window", "reason": "detail_date_outside_window"}
    return {"status": "review_candidate", "url": policy["url"], "title": title,
            "publishedAt": stamp, "dateEvidence": "detail_only",
            "bodySha256": hashlib.sha256(body.encode()).hexdigest(), "bodyLength": len(body),
            "htmlSha256": hashlib.sha256(html.encode()).hexdigest()}


def _reviewed_grade(policy):
    if policy["parser"] not in {"stcsm-project", "rhinoforge-release", "sh-manufacturing",
                                "tongwei-conference", "top-leading"}:
        return "C"
    from tools.source_evidence import classify_source_evidence
    return classify_source_evidence(level=policy["level"], platform=policy["platform"],
                                    url=policy["url"], source_name=policy["name"])


def _make_reviewed_document_article(spec, checked, observed_at):
    policy = _document_policy(spec)
    if (checked.get("status") != "review_candidate"
            or checked.get("url") != policy["url"]
            or checked.get("publishedAt") != policy["publishedAt"]):
        raise ValueError("unverified-reviewed-document")
    url = normalize_url(policy["url"])
    if policy["parser"] == "andes-houmo":
        from tools.audit_prelisting_direct_evidence import ANDES_HOUMO_TITLE, ANDES_HOUMO_BODY_SHA256, ANDES_HOUMO_HTML_SHA256
        if (checked.get("title") != ANDES_HOUMO_TITLE
                or checked.get("bodySha256") != ANDES_HOUMO_BODY_SHA256
                or checked.get("htmlSha256") != ANDES_HOUMO_HTML_SHA256):
            raise ValueError("unverified-andes-houmo-document")
    if policy["parser"] == "stcsm-project":
        from tools.audit_prelisting_direct_evidence import STCSM_DIGEST
        if checked.get("attachmentSha256") != STCSM_DIGEST:
            raise ValueError("unverified-project-attachment")
    relation_label = {
        "supplier_report": "该页面为管理软件供应商的合作报道，",
        "research_partner_report": "该页面为研发合作方公告，",
        "project_notice": "该页面为立项通知，",
        "public_notice": "该页面为主管部门公示，",
        "organizer_report": "该页面为峰会回顾，",
        "release_note": "该页面为项目版本说明，",
        "repost": "该页面为转载，",
        "participant_report": "该页面为投资参与方报道，",
        "community_report": "该页面为行业社区活动报道，",
        "publisher_report": "该页面为专业媒体报道，",
        "university_participant_report": "该页面为高校参与方报道，",
        "transaction_adviser_report": "该页面为交易法律顾问报道，",
        "investor_visit_report": "该页面为投资方调研报道，",
        "issuer_technical_article": "刊发技术文章。",
    }[policy["relation"]]
    if policy["relation"] == "issuer_technical_article":
        summary = policy["name"] + relation_label
    else:
        summary = (f"{policy['name']}发布与{spec['company']}有关的公开报道。"
                   + relation_label
                   + "保留原刊发日期及来源，不构成独立融资事件确认，详情见原文。")
    if policy.get("scopeNote"):
        summary += policy["scopeNote"]
    event_type, importance = infer_event_type(checked["title"], summary,
                                            forced_type=policy.get("eventType"))
    return {
        "id": article_id(spec["id"], url), "sourceId": spec["id"],
        "title": checked["title"], "summary": summary, "type": event_type,
        "region": "中国", "sector": spec["sector"], "company": spec["company"],
        "publishedAt": policy["publishedAt"], "importance": max(75, importance),
        "source": {"name": policy["name"], "url": url, "level": policy.get("level", "媒体报道"),
                   "platform": policy["platform"], "sourceRole": "corroboration",
                   "evidenceGrade": _reviewed_grade(policy)},
        "sourceRole": "corroboration", "trackSlugs": [spec["trackSlug"]],
        "publicationDateEvidence": {"method": "detail_only", "publishedAt": policy["publishedAt"],
                                    "sourceUrl": url},
        "collectionEvidence": {"adapter": "prelisting-direct-v1", "observedAt": observed_at,
                               "bodySha256": checked["bodySha256"], "bodyLength": checked["bodyLength"],
                               "htmlSha256": checked["htmlSha256"],
                               **({"attachmentSha256": checked["attachmentSha256"]}
                                  if policy["parser"] == "stcsm-project" else {}),
                               "originIndependence": "unverified", "contentRelation": policy["relation"],
                               "originHint": policy["origin"]},
    }


def collect_reviewed_document(spec, day, *, ledger, get, robots):
    policy = _document_policy(spec)
    status = {"id": spec["id"], "name": policy["name"], "company": policy["company"],
              "adapter": "prelisting-direct-v1", "platform": policy["platform"],
              "coverage": "attempted", "documentUrl": policy["url"], "windowDays": 45,
              "scanScope": "exact-reviewed-document", "scanned": 0, "discovered": 0,
              "detailAttempted": 0, "detailFetchSucceeded": 0, "detailParsedAccepted": 0,
              "accepted": 0, "failed": 0, "rejectedByReason": {}, "discoveryComplete": False}
    def finish(articles, **updates):
        status.update(**updates, lastAttemptAt=utc_now())
        return articles, status
    if not 0 <= (day - date.fromisoformat(policy["publishedAt"])).days <= 45:
        return finish([], status="skipped", reviewedDocumentWindowEnded=True, discoveryComplete=True)
    status["discovered"] = 1
    permission = robots(policy["url"])
    if isinstance(permission, dict):
        status["robotsCheck"] = permission
        permission = permission.get("allowed")
    if permission is not True:
        return finish([], status="error", failed=1, error="reviewed-document-robots-unverified-or-disallowed")
    status.update(robotsAllowed=True, scanned=1, detailAttempted=1)
    html, receipt = get(policy["url"])
    status["documentFetch"] = receipt
    if (html is None or receipt.get("status") != "ok"
            or receipt.get("http") != "200" or receipt.get("curlExit") != 0):
        _raw(ledger, spec, 1, {"url": policy["url"]}, "reviewed-document-fetch-error", fetched=False)
        return finish([], status="error", failed=1, error="reviewed-document-fetch-error")
    status["detailFetchSucceeded"] = 1
    checked = verify_reviewed_document(spec, html, day)
    if checked.get("reason") == "reviewed_document_attachment_unverified":
        digest = _stcsm_schedule_digest(robots)
        if digest:
            checked = verify_reviewed_document(spec, html, day, attachment_sha256=digest)
            checked["attachmentSha256"] = digest
    if checked["status"] != "review_candidate":
        reason = checked["reason"]
        _raw(ledger, spec, 1, {"url": policy["url"]}, reason, fetched=True)
        return finish([], status="empty" if checked["status"] == "outside_window" else "partial",
                      rejectedByReason={reason: 1}, discoveryComplete=True)
    article = _make_reviewed_document_article(spec, checked, utc_now())
    _raw(ledger, spec, 1, checked, "accepted", article, fetched=True)
    return finish([article], status="ok", accepted=1, detailParsedAccepted=1, discoveryComplete=True)


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def is_evergreen_company_profile(title: Any) -> bool:
    return isinstance(title, str) and re.fullmatch(
        r"(?:.{0,100}(?:公司简介|企业简介|公司介绍|企业介绍|公司概况)|关于我们)", title.strip()
    ) is not None


def route(kind: str, family: str) -> tuple[str, str]:
    if family == "reviewed-document" and kind in REVIEWED_DOCUMENTS:
        policy = REVIEWED_DOCUMENTS[kind]
        return policy["company"], policy["url"]
    if family == "legacy":
        return next((name, url) for name, url, key in legacy.SITES if key == kind)
    if family == "expanded":
        return expanded.SITES[kind][:2]
    if family == "cohort3":
        return third.SITES[kind]
    if family == "cohort4":
        return fourth.SITES[kind]
    if (family, kind) == ("cohort5", "gong"):
        return "共绩科技", "https://suanli.cn/blog/"
    if family == "observation":
        return observation.SITES[kind]
    if (family, kind) == ("changelog", "deep"):
        return "DeepSeek", fourth.DEEP
    raise ValueError("unknown reviewed route")


def load_registry(path: Path = REGISTRY, tracking_path: Path = TRACKING) -> list[dict[str, Any]]:
    config = json.loads(path.read_text(encoding="utf-8"))
    tracking = json.loads(tracking_path.read_text(encoding="utf-8"))
    track_rows = tracking.get("tracks", [])
    company_tracks = {
        company: row["slug"] for row in track_rows if row.get("slug") in TRACKS
        for company in row.get("sampleCompanies", [])
    }
    if len(company_tracks) != 42 or config.get("windowDays") != 45:
        raise ValueError("prelisting registry must bind to the approved 42-company tracks and 45-day window")
    specs, seen = [], set()
    for raw in config["sources"]:
        spec = dict(raw)
        kind, family, company = spec["kind"], spec["family"], spec["company"]
        actual_company, index = route(kind, family)
        if company != actual_company or company not in company_tracks or kind in seen:
            raise ValueError("duplicate or mismatched prelisting route identity")
        seen.add(kind)
        spec.update(id=PREFIX + kind, indexUrl=index, trackSlug=company_tracks[company])
        if family == "reviewed-document":
            _document_policy(spec)
        specs.append(spec)
    if not specs:
        raise ValueError("empty prelisting source registry")
    return specs


def discover(spec: dict[str, Any], html: str, day: date):
    kind, family = spec["kind"], spec["family"]
    if family == "legacy":
        return legacy.discover(kind, spec["indexUrl"], html, day)
    if family == "expanded":
        return expanded.discover(kind, html, day)
    if family == "cohort3":
        rows, stats, _history = third.discover(kind, html, day)
        return rows, stats
    if family == "cohort4":
        rows, stats, _history = fourth.discover(kind, html, day)
        return rows, stats
    if family == "cohort5":
        return fifth.gong_discover(html, day)
    if family == "observation":
        return observation.discover(kind, html, day)
    raise ValueError("changelog sections do not have article detail discovery")


def verify(spec: dict[str, Any], row: dict[str, Any], html: str, day: date):
    kind, family = spec["kind"], spec["family"]
    if family == "legacy":
        return legacy.verify(spec["company"], kind, row, html, day)
    if family == "expanded":
        return expanded.verify(kind, row, html, day)
    if family == "cohort3":
        return third.verify(kind, row, html, day)
    if family == "cohort4":
        return fourth.verify(kind, row, html, day)
    if family == "cohort5":
        return fifth.gong_verify(row, html, day)
    if family == "observation":
        return observation.verify(kind, row, html, day)
    raise ValueError("unknown article parser")


def make_article(spec: dict[str, Any], verified: dict[str, Any], observed_at: str) -> dict[str, Any]:
    """Construct a fresh public candidate, never relabel a historical audit row."""
    if verified.get("status") != "review_candidate" or not verified.get("publishedAt"):
        raise ValueError("article candidate must have a verified explicit publication date")
    title = verified["title"][:220]
    origin = verified.get("originHint")
    summary = (f"{spec['company']}官网收录《{title}》。"
               + (f"页面标注来源为{origin}，属于官网转载。" if origin else "")
               + "发布日期与正文已经本轮读取核对，详情见原文。")
    event_type, importance = infer_event_type(title, summary)
    source_url = normalize_url(verified["url"])
    # These freshly verified issuer notices report awards, not a new
    # technical milestone. Keep the correction tied to the source and exact
    # headlines; other award-containing technical/contract events retain
    # their normal classification. The ordinary publication gates still run.
    if event_type == "技术突破" and (
        (spec["id"], source_url, title) in {
            ("prelisting-direct-mw", "https://www.mw-robot.com/gongsixinwen/181", "劢微机器人荣获2026工业机器人领先奖"),
            ("prelisting-direct-mw", "https://www.mw-robot.com/gongsixinwen/180", "劢微机器人再获英美双奖，智能物流实力获国际认可"),
            ("prelisting-direct-cardopt", "https://www.cardopt.com/news/detail?id=546", "杉数科技荣获钛媒体2026 EDGE AWARDS「最佳AI产业公司」！"),
        }
    ):
        event_type, importance = "公司动态", 76
    source = {
        "name": spec["company"] + " 官方动态",
        "url": source_url,
        "level": "媒体报道" if origin else "官方披露",
        "platform": "官方网站",
        "sourceRole": "corroboration" if origin else "primary",
        "evidenceGrade": "C" if origin else "B",
    }
    result = {
        "id": article_id(spec["id"], source_url), "sourceId": spec["id"],
        "title": title, "summary": summary, "type": event_type,
        "region": "中国", "sector": spec["sector"], "company": spec["company"],
        "publishedAt": verified["publishedAt"], "importance": max(importance, 75),
        "source": source, "trackSlugs": [spec["trackSlug"]],
        "publicationDateEvidence": {"method": verified.get("dateEvidence", "index_and_detail"),
                                    "publishedAt": verified["publishedAt"], "sourceUrl": source_url},
        "collectionEvidence": {"adapter": "prelisting-direct-v1", "observedAt": observed_at,
                               "bodySha256": verified["bodySha256"],
                               "bodyLength": verified["bodyLength"],
                               "htmlSha256": verified["htmlSha256"],
                               "originIndependence": "unverified",
                               "contentRelation": "repost" if origin else "company_publication"},
    }
    if origin:
        result["collectionEvidence"]["originHint"] = origin
    # This article is a company's public statement, not a reviewed finance event.
    # Neither canonicalEventId nor financing-ledger/Gold flags are constructed.
    return result


def verified_company_attribution(article: dict[str, Any]) -> bool:
    """Preserve an exact audited route identity without upgrading its authority.

General media attribution lacks many watchlist companies. An explicitly marked
repost therefore needs this narrow identity check instead of a title-only guess.
This is a source/identity invariant; it does not confirm financing assertions.
"""
    source_id = article.get("sourceId", "")
    if not isinstance(source_id, str) or not source_id.startswith(PREFIX):
        return False
    evidence = article.get("collectionEvidence")
    date_evidence = article.get("publicationDateEvidence")
    source = article.get("source")
    if not all(isinstance(row, dict) for row in (evidence, date_evidence, source)):
        return False
    if (evidence.get("adapter") != "prelisting-direct-v1"
            or type(evidence.get("bodyLength")) is not int or evidence["bodyLength"] < 80
            or any(not isinstance(evidence.get(key), str) or not re.fullmatch(r"[0-9a-f]{64}", evidence[key])
                   for key in ("bodySha256", "htmlSha256"))
            or not evidence.get("observedAt")
            or date_evidence.get("publishedAt") != article.get("publishedAt")
            or date_evidence.get("sourceUrl") != source.get("url")):
        return False
    try:
        observed = datetime.fromisoformat(evidence["observedAt"].replace("Z", "+00:00"))
        published = date.fromisoformat(str(article.get("publishedAt", "")))
        if observed.tzinfo is None or not 0 <= (observed.date() - published).days <= 45:
            return False
        spec = next(s for s in load_registry() if s["id"] == source_id)
        if (article.get("company") != spec["company"] or article.get("companySlug")
                or spec["family"] == "changelog"):
            return False
        url = str(source.get("url") or "")
        kind, family = spec["kind"], spec["family"]
        if family == "reviewed-document":
            policy = _document_policy(spec)
            if (policy["parser"] == "top-leading"
                    and article.get("title") != "MCU分选设备厂家在多应用场景芯片生产中的优势！"):
                return False
            if policy["parser"] == "andes-houmo":
                from tools.audit_prelisting_direct_evidence import ANDES_HOUMO_TITLE, ANDES_HOUMO_BODY_SHA256, ANDES_HOUMO_HTML_SHA256
                if (article.get("title") != ANDES_HOUMO_TITLE
                        or evidence.get("bodySha256") != ANDES_HOUMO_BODY_SHA256
                        or evidence.get("htmlSha256") != ANDES_HOUMO_HTML_SHA256):
                    return False
            if policy["parser"] == "weaver-plx":
                from tools.audit_prelisting_direct_evidence import WEAVER_BODY_SHA256
                if (article.get("title") != "泛微携手东莞普莱信智能技术有限公司"
                        or evidence.get("bodySha256") != WEAVER_BODY_SHA256):
                    return False
            if policy["parser"] == "stcsm-project":
                from tools.audit_prelisting_direct_evidence import STCSM_DIGEST
                if evidence.get("attachmentSha256") != STCSM_DIGEST:
                    return False
            return (url == normalize_url(policy["url"])
                    and article.get("id") == article_id(spec["id"], url)
                    and article.get("publishedAt") == policy["publishedAt"]
                    and article.get("sector") == policy["sector"]
                    and source.get("name") == policy["name"]
                    and source.get("platform") == policy["platform"]
                    and source.get("level") == policy.get("level", "媒体报道")
                    and source.get("evidenceGrade") == _reviewed_grade(policy)
                    and source.get("sourceRole") == "corroboration"
                    and evidence.get("contentRelation") == policy["relation"]
                    and evidence.get("originHint") == policy["origin"]
                    and evidence.get("originIndependence") == "unverified"
                    and (not policy.get("eventType")
                         or article.get("type") == policy["eventType"])
                    and (not policy.get("scopeNote")
                         or policy["scopeNote"] in article.get("summary", "")))
        if family == "legacy":
            scoped = legacy.detail_url(kind, spec["indexUrl"], url)
        elif family == "expanded":
            scoped = expanded.scoped_url(kind, url + "/" if kind == "cqm" and not url.endswith("/") else url)
        elif family == "cohort3":
            # The article normalizer removes trailing slashes; the reviewed
            # WordPress parser requires one. Restore only that known shape.
            scoped = third.scoped_url(kind, url + "/" if kind == "bx" and not url.endswith("/") else url)
        elif family == "cohort4":
            scoped = fourth.scoped_url(kind, url)
        elif family == "cohort5":
            scoped = fifth.gong_url(url + "/" if not url.endswith("/") else url)
        elif family == "observation":
            scoped = observation.scoped_url(kind, url)
        else:
            return False
        return bool(scoped and normalize_url(scoped) == normalize_url(url))
    except (KeyError, ValueError, StopIteration):
        return False


def _raw(ledger, spec, ordinal, row, decision, article=None, fetched=None):
    if ledger is not None:
        ledger.raw(spec["id"], ordinal, str(row.get("title") or row.get("indexTitle") or ""),
                   normalize_url(row["url"]), decision, article,
                   parser="prelisting-direct-v1", detail_fetch_succeeded=fetched,
                   company_matches=[spec["company"]])


def collect_one(spec, day, *, ledger=None, get=expanded.fetch, sleep=time.sleep,
                robots=reviewed_document_robots_check):
    if spec.get("family") == "reviewed-document":
        return collect_reviewed_document(spec, day, ledger=ledger, get=get, robots=robots)
    started_at = utc_now()
    status = {
        "id": spec["id"], "name": spec["company"] + " 官方动态", "company": spec["company"],
        "adapter": "prelisting-direct-v1", "platform": "官方网站", "coverage": "attempted",
        "indexUrl": spec["indexUrl"], "windowDays": 45, "scanScope": "first-index-page-bounded",
        "scanStartedAt": started_at, "scanned": 1, "discovered": 0,
        "detailAttempted": 0, "detailFetchSucceeded": 0, "detailParsedAccepted": 0,
        "accepted": 0, "failed": 0, "rejectedByReason": {},
    }
    html, receipt = get(spec["indexUrl"])
    status["indexFetch"] = receipt
    if html is None:
        status.update(status="error", failed=1, error=receipt["status"],
                      discoveryComplete=False, lastAttemptAt=utc_now())
        return [], status
    if spec["family"] == "changelog":
        sections, stats = fourth.deep_sections(html, day)
        status.update(status="partial" if stats.get("status") == "held" else "ok",
                      articleEligible=False, routeType="official_dated_changelog",
                      datedSectionCount=len(sections), discoveryComplete=stats.get("status") != "held",
                      sectionSummary=stats, lastAttemptAt=utc_now())
        # Dates here are update dates, never article publishedAt values. Anchors
        # are preserved in receipts instead of being collapsed by article URL dedup.
        status["datedSections"] = [{key: row[key] for key in
            ("url", "title", "updateDate", "bodySha256", "htmlSha256", "receiptType")}
            for row in sections]
        return [], status
    rows, stats = discover(spec, html, day)
    discovered = int(stats.get("eligibleForDetail", stats.get("withinWindow", len(rows))))
    status.update(discovered=discovered, discoveryComplete=True, indexSummary=stats)
    # Diagnostics are deliberately separate from accepted/discovered counts:
    # undated index cards may have valid, but historical, detail dates.
    if type(stats.get("indexDateMissing")) is int:
        status["indexDateMissing"] = stats["indexDateMissing"]
    attempts, results = [], []
    consecutive_errors = 0
    for ordinal, row in enumerate(rows, 1):
        if consecutive_errors >= 2:
            attempts.append((ordinal, row, None, None, "not_attempted_circuit_stop"))
            continue
        sleep(1)
        body, detail_receipt = get(row["url"])
        status["scanned"] += 1
        status["detailAttempted"] += 1
        if body is None:
            status["failed"] += 1
            consecutive_errors = 2 if detail_receipt["status"] == "access_limited" else consecutive_errors + 1
            attempts.append((ordinal, row, None, False, detail_receipt["status"]))
            continue
        consecutive_errors = 0
        status["detailFetchSucceeded"] += 1
        checked = verify(spec, row, body, day)
        if checked.get("status") == "review_candidate" and is_evergreen_company_profile(checked.get("title")):
            checked = {**checked, "status": "context_only", "reason": "evergreen_company_profile"}
        attempts.append((ordinal, row, checked, True, checked.get("reason") or checked["status"]))
        results.append(checked)
    if spec["family"] == "cohort5":
        # A known alias whose request failed is still part of its terminal-ID
        # group. Omitting it would bypass the original all-observed-aliases
        # verification contract and publish an incompletely checked identity.
        alias_inputs = [checked if checked is not None else
                        {**row, "status": decision, "reason": decision}
                        for _ordinal, row, checked, _fetched, decision in attempts]
        kept, aliases, held = fifth.reconcile_gong(alias_inputs)
        resolved = {r["url"]: r for r in [*kept, *aliases, *held]}
    else:
        resolved = {r["url"]: r for r in results}
    articles, rejected = [], Counter()
    observed_at = utc_now()
    for ordinal, row, checked, fetched, decision in attempts:
        checked = resolved.get(row["url"], checked)
        if checked is not None:
            decision = checked.get("reason") or checked["status"]
        article = None
        if checked is not None and checked["status"] == "review_candidate":
            article = make_article(spec, checked, observed_at)
            articles.append(article)
            decision = "accepted"
        else:
            rejected[decision] += 1
        _raw(ledger, spec, ordinal, checked or row, decision, article, fetched)
    status.update(accepted=len(articles), detailParsedAccepted=len(articles),
                  rejectedByReason=dict(rejected), lastAttemptAt=observed_at)
    status["detailDateRecoveredFromUndatedIndex"] = sum(
        row.get("indexDate") is None and row.get("dateEvidence") == "detail_only"
        and bool(row.get("publishedAt")) for row in results)
    status["detailOutsideWindowCount"] = sum(
        row.get("status") == "outside_window" for row in results)
    scoped_count = stats.get("scopedDetailUrls", stats.get("datedDetailUrls", 0))
    routine_exclusions = {"detail_date_outside_window", "outside_window", "recruitment_title", "evergreen_company_profile",
                          "excluded_recruitment", "context_only", "duplicate_body_alias"}
    partial = bool(status["failed"] or stats.get("omittedByLimit") or
                   stats.get("indexDateConflict") or stats.get("conflictingIndexDate") or
                   stats.get("indexConflicts") or any(k not in routine_exclusions for k in rejected))
    if not scoped_count:
        status.update(status="partial", error="uncertain_empty_index", discoveryComplete=False)
    else:
        status["status"] = "partial" if partial else "ok" if articles else "empty"
    return articles, status


def crawl_all(*, ledger=None, specs=None, day=None, get=expanded.fetch, sleep=time.sleep):
    specs = load_registry() if specs is None else specs
    day = day or datetime.now(UTC).date()
    articles, statuses, errors = [], [], []
    with ThreadPoolExecutor(max_workers=min(MAX_WORKERS, max(1, len(specs)))) as pool:
        futures = {pool.submit(collect_one, spec, day, ledger=ledger, get=get, sleep=sleep): spec
                   for spec in specs}
        for future in as_completed(futures):
            spec = futures[future]
            try:
                rows, status = future.result()
                articles.extend(rows)
                statuses.append(status)
                if status.get("error"):
                    errors.append(spec["id"] + ": " + status["error"])
            except Exception as exc:
                error = type(exc).__name__ + ": " + str(exc)[:180]
                errors.append(spec["id"] + ": " + error)
                statuses.append({"id": spec["id"], "company": spec["company"],
                    "adapter": "prelisting-direct-v1", "status": "error", "error": error,
                    "discoveryComplete": False, "accepted": 0, "failed": 1,
                    "lastAttemptAt": utc_now(), "platform": "官方网站"})
            log_row = {"source": spec["id"], "status": statuses[-1]["status"],
                       "accepted": statuses[-1]["accepted"]}
            if "robotsCheck" in statuses[-1]:
                log_row["robotsCheck"] = statuses[-1]["robotsCheck"]
            print(json.dumps(log_row, ensure_ascii=False), file=sys.stderr)
    return sorted(articles, key=lambda r: r["id"]), sorted(statuses, key=lambda r: r["id"]), errors
