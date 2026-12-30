#!/usr/bin/env python3
"""Read-only direct-evidence pilot for reviewed watchlist source URLs.

These are explicitly selected evidence documents, not an automatically
resolved RSS batch, an exhaustive news crawl or verified financing events.
"""
from __future__ import annotations

import argparse
import hashlib
from html import unescape
import json
import re
import ssl
import subprocess
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import URLError
from urllib.parse import unquote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

try:
    from . import crawl_articles as crawler
    from . import crawl_with_tracking as tracking
    from . import audit_institution_news_live as institution
    from . import adaptive_public_sources as transport
    from .article_candidate_ledger import private_ledger_path, write_private_ledger
    from .validate_prelisting_track_routes import TARGETS, validate
except ImportError:
    import crawl_articles as crawler
    import crawl_with_tracking as tracking
    import audit_institution_news_live as institution
    import adaptive_public_sources as transport
    from article_candidate_ledger import private_ledger_path, write_private_ledger
    from validate_prelisting_track_routes import TARGETS, validate


# The entity appears only in row 2 of the reviewed file (26DZ3008200).
STCSM_LIST = "https://stcsm.sh.gov.cn/cmsres/08/08a7845e20ed4040be04b50266249ddf/cff3616623816a430202aee4af36f47d.pdf"
STCSM_DIGEST = "2c823a3ce3d9185337bd2939e8e32b150cfacea4e6de0b2619092efce23ca658"
STCSM_LABEL = "上海市2026年度关键技术研发计划“超导”项目清单.pdf"
WEAVER_URL = "https://www.weaver.com.cn/subpage/aboutus/news/32594.html"
WEAVER_BODY_SHA256 = "aa3babea5795ee55d288290387f2b6e0c016f9b36e88709629f4840b393158cb"


# One previously observed partner announcement; fail closed on any raw or scoped-body drift.
# The exact live source must be revalidated before approval. No publisher-domain expansion.
ANDES_HOUMO_URL = "https://www.andestech.com/cn/2026/11/18/%E5%90%8E%E6%91%A9%E6%99%BA%E8%83%BD%E4%B8%8Eandes%E6%99%B6%E5%BF%83%E7%A7%91%E6%8A%80%E8%BE%BE%E6%88%90%E6%88%98%E7%95%A5%E5%90%88%E4%BD%9C%EF%BC%8C%E6%90%BA%E6%89%8B%E6%8E%A8%E8%BF%9B%E4%B8%8B/"
ANDES_HOUMO_TITLE = "后摩智能与Andes晶心科技达成战略合作，携手推进下一代端边AI芯片创新"
ANDES_HOUMO_HTML_SHA256 = "1e34c3ce6ee89f689c3f8da97a54883088438b4378daab95f45b361c3c9f8e2d"
ANDES_HOUMO_BODY_SHA256 = "3a2e7174c67164186398867ffdbb9f212a9f0c443bc2a2966852a1dec9728045"

EVIDENCE = (
    {"company": "后摩智能", "kind": "research-partner-report", "parser": "andes-houmo",
     "url": ANDES_HOUMO_URL, "expectedDate": "2026-11-18",
     "markers": (ANDES_HOUMO_TITLE,),
     "bodyMarkers": ("后摩智能", "正式达成战略合作", "AX46MPV", "170余项"),
     "scope": "announced-r-and-d-cooperation-not-orders-or-delivery"},
    {"company": "凌川科技", "kind": "publisher-article", "parser": "qiming",
     "url": "https://www.qimingvc.com/en/node/7704",
     "markers": ("凌川科技", "10亿元", "B轮融资", "联合领投")},
    {"company": "仁烁光能", "kind": "university-article", "parser": "nju",
     "url": "https://eng.nju.edu.cn/d5/e5/c4967a841189/page.htm",
     "markers": ("仁烁光能", "钙钛矿", "22%")},
    {"company": "DeepSeek", "kind": "repository-update", "parser": "readme",
     "url": "https://raw.githubusercontent.com/DeepSeek-ai/FlashMLA/main/README.md",
     "markers": ("Update of Ascend Attention Kernels", "98.5%", "Ascend 950")},
    {"company": "北辰航天", "kind": "transaction-adviser-article", "parser": "deheheng",
     "url": "https://deheheng.com/zhCN/dynamic/news/2124702525044858881",
     "markers": ("北辰航天", "数千万元", "天使++轮融资"),
     "expectedDate": "2026-11-21", "scope": "reported-financing-not-closing-date",
     "priorSourceId": "beichen_legal"},
    {"company": "诺瓦聚变", "kind": "investor-visit-article", "parser": "huacontrol",
     "url": "https://www.thcapital.com.cn/article/371.html",
     "markers": ("诺瓦聚变", "华控基金", "深度调研"),
     "bodyMarkers": ("累计融资24亿元", "此后多轮投资"),
     "expectedDate": "2026-11-04", "scope": "historical-portfolio-context-not-new-round",
     "priorSourceId": "remaining-five-nova-huacontrol"},
    {"company": "芯联动力", "kind": "investor-financing-report", "parser": "zjfh",
     "url": "https://www.zjfh.cn/newsDetail_6_1410",
     "markers": ("芯联动力", "近20亿元", "C轮融资"),
     "bodyMarkers": ("芯联动力科技（绍兴）有限公司", "近20亿元", "C轮"),
     "expectedDate": "2026-11-04", "scope": "reported-round-not-new-investor-participation",
     "priorSourceId": "xin_zhejiang"},
    {"company": "蓝点触控", "kind": "professional-media-article", "parser": "pedaily",
     "url": "https://news.pedaily.cn/202611/571956.shtml",
     "markers": ("蓝点触控", "D3轮", "数亿元"),
     "bodyMarkers": ("蓝点触控", "D3轮", "数亿元"),
     "expectedDate": "2026-11-17", "scope": "reported-round-separate-from-cumulative-financing",
     "priorSourceId": "fixed-45"},
    {"company": "趋境科技", "kind": "professional-media-article", "parser": "pedaily",
     "url": "https://news.pedaily.cn/202610/570810.shtml",
     "markers": ("趋境科技", "超13亿", "B轮融资"),
     "bodyMarkers": ("趋境科技", "超13亿", "B轮融资"),
     "expectedDate": "2026-10-26", "scope": "reported-round-separate-from-annual-total",
     "priorSourceId": "fixed-51"},
    {"company": "九天睿芯", "kind": "professional-media-article", "parser": "pedaily",
     "url": "https://news.pedaily.cn/202601/559828.shtml",
     "markers": ("九天睿芯", "B+轮融资"),
     "bodyMarkers": ("九天睿芯", "B+轮融资", "长胜产业协同"),
     "expectedDate": "2026-01-13", "scope": "reported-round-amount-undisclosed",
     "priorSourceId": "fixed-02"},
    {"company": "墨芯人工智能", "kind": "professional-media-article", "parser": "pedaily",
     "url": "https://news.pedaily.cn/202611/571246.shtml",
     "markers": ("墨芯人工智能", "近10亿", "C+轮融资"),
     "bodyMarkers": ("墨芯", "近10亿元人民币C+轮融资", "两轮累计融资近20亿元"),
     "expectedDate": "2026-11-03", "scope": "reported-cplus-not-earlier-c-round-or-cumulative",
     "priorSourceId": "fixed-19"},
    {"company": "墨芯人工智能", "kind": "professional-media-article", "parser": "cls",
     "url": "https://www.cls.cn/detail/2524290",
     "markers": ("墨芯", "C+轮", "近10亿元"),
     "bodyMarkers": ("墨芯人工智能科技（深圳）有限公司", "近10亿元人民币C+轮融资",
                     "两轮累计融资近20亿元", "仁爱资本", "海棠基金"),
     "expectedDate": "2026-11-03", "scope": "reported-cplus-not-earlier-c-round-or-cumulative",
     "evidenceClass": "original-media-report"},
    {"company": "零一万物", "kind": "professional-media-article", "parser": "pedaily",
     "url": "https://news.pedaily.cn/202610/571098.shtml",
     "markers": ("零一万物", "国资"),
     "bodyMarkers": ("零一万物与杭州市、临平区达成合作", "向零一万物投资数亿元"),
     "expectedDate": "2026-10-30", "scope": "reported-investment-cooperation-not-confirmed-closing-or-round",
     "priorSourceId": "fixed-58"},
    {"company": "天链测控", "kind": "professional-media-article", "parser": "pedaily",
     "url": "https://news.pedaily.cn/202611/571210.shtml",
     "markers": ("天链测控", "B+轮融资"),
     "bodyMarkers": ("天链测控", "B+轮融资", "火星人领投", "财通创新", "广科创投"),
     "expectedDate": "2026-11-02", "scope": "reported-round-amount-undisclosed",
     "priorSourceId": "tianlian_bplus"},
    {"company": "泉智博", "kind": "professional-media-article", "parser": "pedaily",
     "url": "https://news.pedaily.cn/202609/568555.shtml",
     "markers": ("泉智博", "数亿元B轮融资"),
     "bodyMarkers": ("泉智博", "数亿元B轮融资", "毅达资本", "国泰海通开元", "西证股权"),
     "expectedDate": "2026-09-05", "scope": "reported-round-not-prior-round-investors",
     "priorSourceId": "fixed-28"},
    {"company": "青禾晶元", "kind": "university-article", "parser": "pku-physics",
     "url": "https://www.phy.pku.edu.cn/info/1031/18292.htm",
     "markers": ("应变倒置策略", "53 μm", "无应力GaN"),
     "bodyMarkers": ("青禾晶元半导体科技（集团）股份有限公司母凤文团队", "应变倒置",
                     "53 μm", "2026年11月20日", "10.1002/adma.75772"),
     "expectedDate": "2026-11-27", "scope": "research-support-not-commercialization",
     "evidenceClass": "university-report"},
    {"company": "寒序科技", "kind": "university-article", "parser": "pku",
     "url": "https://sie.pku.edu.cn/xwgg/xwdt/09fd2cf34e034555949484ebe6a15177.htm",
     "markers": ("寒序科技", "千万级融资"),
     "bodyMarkers": ("寒序科技", "千万级融资", "彼岸时代", "源合资本"),
     "expectedDate": "2026-03-17", "scope": "historical-retelling-possible-event-date-unresolved",
     "priorSourceId": "hanxu_pku_20260317_date_ambiguity"},
    {"company": "寒序科技", "kind": "university-article", "parser": "pku",
     "url": "https://sie.pku.edu.cn/xwgg/xwdt/7d17d691fcb44a4caf32edbe2b73c775.htm",
     "markers": ("寒序科技", "数亿元融资"),
     "bodyMarkers": ("寒序科技", "数亿元融资", "样片验证", "量产准备"),
     "expectedDate": "2026-11-13", "scope": "reported-current-round-exact-closing-date-and-investors-unresolved",
     "evidenceClass": "university-participant-report"},
    {"company": "亿铸科技", "kind": "professional-media-article", "parser": "donews",
     "url": "https://www.donews.com/news/detail/1/6752119.html",
     "markers": ("亿铸科技", "超10亿元融资"),
     "bodyMarkers": ("亿铸科技", "宣布完成超10亿元融资"),
     "expectedDate": "2026-10-23", "scope": "reported-financing-round-and-current-investors-undisclosed",
     "priorSourceId": "fixed-04"},
    {"company": "聚时科技", "kind": "professional-media-article", "parser": "chinaventure",
     "url": "https://m.chinaventure.com.cn/news/114-20261105-393927.html",
     "markers": ("聚时科技", "数亿元人民币股权融资"),
     "bodyMarkers": ("聚时科技完成数亿元C轮融资", "财通资本", "益华资本", "日联科技", "吉力创投"),
     "expectedDate": "2026-11-05", "scope": "reported-c-round-not-prior-b-round-or-closing-date",
     "priorSourceId": "fixed-35"},
    {"company": "瑞启深空", "kind": "professional-media-article", "parser": "36kr",
     "url": "https://www.36kr.com/p/4038309503997065",
     "markers": ("瑞启深空", "超亿元天使+轮融资"),
     "bodyMarkers": ("瑞启深空", "超亿元天使+轮融资", "东吴创新领投"),
     "expectedDate": "2026-10-23", "scope": "reported-angel-plus-not-cumulative-or-prior-angel",
     "priorSourceId": "ruiqi_angelplus"},
    {"company": "开源中国", "kind": "republication", "parser": "cyol",
     "url": "https://news.cyol.com/gb/keji/articles/2026-08/22/content_Q4mM8QfpM0.html",
     "markers": ("开源中国", "战略合作"),
     "bodyMarkers": ("超智算科技", "共绩科技", "开源中国", "战略合作"),
     "expectedDate": "2026-08-22", "scope": "nonfinancing-cooperation-shared-resource",
     "priorSourceId": "fixed-22", "evidenceClass": "republication-context",
     "priorUrl": "http://news.cyol.com/gb/keji/articles/2026-08/22/content_Q4mM8QfpM0.html"},
    {"company": "普莱信智能", "kind": "database-derived-republication", "parser": "qq",
     "url": "https://news.qq.com/rain/a/20240529A0927500",
     "markers": ("普莱信智能", "D轮融资", "复朴投资"),
     "bodyMarkers": ("普莱信智能", "D轮融资", "天眼查APP", "融资额未披露"),
     "expectedDate": "2024-05-29", "scope": "historical-outside-window-database-derived",
     "priorSourceId": "fixed-24", "evidenceClass": "database-derived-context"},
    {"company": "沐创集成电路", "kind": "professional-media-article", "parser": "cls",
     "url": "https://www.cls.cn/detail/2465470",
     "markers": ("沐创集成电路", "数亿元B轮融资"),
     "bodyMarkers": ("沐创集成电路", "数亿元B轮融资", "联想创投", "清控银杏"),
     "expectedDate": "2026-08-26", "scope": "reported-b-round-not-bplus-lead",
     "priorSourceId": "mucse_b_report", "evidenceClass": "media-report"},
    {"company": "芯峰光电", "kind": "media-report-of-disclosure", "parser": "sina-mobile",
     "url": "https://finance.sina.cn/2026-11-10/detail-iniyfzhy9287908.d.html",
     "markers": ("000632，重整投资人敲定！",),
     "bodyMarkers": ("芯峰光电技术（深圳）有限公司", "ST三木", "芯峰光电”）作为牵头投资人",
                                "芯峰光电指定主体福州芯峰光泓投资合伙企业（有限合伙）",
                                "芯峰光泓”）签署《福建三木集团股份有限公司重整投资协议》"),
     "expectedDate": "2026-11-10", "scope": "outbound-restructuring-agreement",
     "expectedAuthor": "证券时报e公司",
     "evidenceClass": "media-report"},
    {"company": "欣旺达动力", "kind": "media-report-of-disclosure", "parser": "sina-mobile",
     "url": "https://finance.sina.cn/7x24/2026-11-30/detail-inkapirf3211787.d.html",
     "markers": ("欣旺达动力注册资本增至约168亿元",),
     "bodyMarkers": ("企查查APP显示", "欣旺达动力科技股份有限公司", "注册资本由159.15亿元增至168.13亿元"),
     "expectedDate": "2026-11-30", "scope": "registered-capital-change",
     "expectedAuthor": "滚动播报",
     "evidenceClass": "media-report"},
    {"company": "知行机器人", "kind": "media-report-of-disclosure", "parser": "sina-mobile",
     "url": "https://finance.sina.cn/2026-11-24/detail-inizvuzc2173423.d.html?vt=4",
     "markers": ("知行机器人", "800万元", "1.1976%"),
     "bodyMarkers": ("知行机器人", "800万元", "1.1976%"),
     "expectedDate": "2026-11-24", "scope": "single-investor-contribution-not-round-total",
     "priorSourceId": "fixed-31", "evidenceClass": "media-report"},
    {"company": "辉羲智能", "kind": "media-report-of-disclosure", "parser": "sina-desktop",
     "url": "https://finance.sina.com.cn/stock/hkstock/ggscyd/2026-10-26/doc-iniwnzec5768814.shtml",
     "markers": ("辉羲智能", "首程控股"),
     "bodyMarkers": ("首程资本", "所管理的基金", "北京辉羲科技股份有限公司"),
     "expectedDate": "2026-10-26", "scope": "managed-fund-not-parent-direct-subscription",
     "priorSourceId": "prior-supplement-13", "evidenceClass": "media-report"},
    {"company": "量晶科技", "kind": "republication", "parser": "sina-desktop",
     "url": "https://finance.sina.com.cn/roll/2026-10-28/doc-iniwuqvs6568319.shtml",
     "markers": ("量晶科技", "数亿元多轮融资"),
     "bodyMarkers": ("上海量晶万维科技有限公司", "天使轮", "天使+轮", "Pre-A轮", "东方嘉富"),
     "expectedDate": "2026-10-28", "scope": "multi-round-cumulative-not-single-round",
     "priorSourceId": "liangjing_ssn", "evidenceClass": "republication-context"},
    {"company": "霖鼎光学", "kind": "database-derived-republication", "parser": "sohu",
     "url": "https://m.sohu.com/a/1096237354_121319643",
     "markers": ("霖鼎光学", "C+轮融资"),
     "bodyMarkers": ("霖鼎光学", "C+轮融资", "天眼查APP", "融资额未披露"),
     "expectedDate": "2026-11-02", "scope": "database-derived-unconfirmed-round",
     "priorSourceId": "linding_cplus_database_derived_story", "evidenceClass": "database-derived-context"},
    {"company": "光梓科技", "kind": "database-derived-weekly-report", "parser": "sohu",
     "url": "https://m.sohu.com/a/1096504219_546816",
     "markers": ("上海融资周报",),
     "bodyMarkers": ("光梓科技完成E轮融资", "张通社Link数据库", "10月27日，光梓科技"),
     "expectedDate": "2026-11-03", "scope": "database-derived-e-vs-dplus-conflict-no-amount",
     "priorSourceId": "guangzi_20261103_zhangtong_weekly_e", "evidenceClass": "database-derived-context"},
    {"company": "诺顶智能", "kind": "issuer-technical-article", "parser": "top-leading",
     "url": "https://www.top-leading.com/newsinfo-284.html",
     "markers": ("SOC分选设备", "封测自动化"),
     "bodyMarkers": ("SOC分选设备", "半导体封装与测试"),
     "expectedDate": "2026-11-20", "scope": "technical-background-not-financing",
     "priorSourceId": "nuoding_official_news_202611_checked", "evidenceClass": "issuer-technical-context",
     "priorUrl": "https://www.top-leading.com/news.html"},
    {"company": "凌川科技", "kind": "government-portal-republication", "parser": "bda-reprint",
     "url": "https://kfqgw.beijing.gov.cn/cxyzkfq/yzal/202611/t20261109_4938448.html",
     "markers": ("凌川科技", "10亿元", "B轮融资"),
     "bodyMarkers": ("凌川科技", "10亿元", "B轮融资"),
     "expectedDate": "2026-11-09", "expectedPublisher": "亦城时报",
     "scope": "same-reported-b-round-not-independent-financing-event",
     "evidenceClass": "republication-context",
     "priorUrl": "https://www.qimingvc.com/en/node/7704"},
    {"company": "趋境科技", "kind": "government-portal-republication", "parser": "ncsti-reprint",
     "url": "https://www.ncsti.gov.cn/kjdt/scyq/zgckxc/zgcdt/202610/t20261028_259486.html",
     "markers": ("趋境科技", "13亿", "B轮融资"),
     "bodyMarkers": ("趋境科技", "13亿元", "B轮融资"),
     "expectedDate": "2026-10-28", "expectedPublisher": "中关村科学城官微",
     "scope": "same-reported-b-round-not-independent-financing-event",
     "evidenceClass": "republication-context",
     "priorUrl": "https://news.pedaily.cn/202610/570810.shtml"},
    {"company": "原力无限", "kind": "professional-media-article", "parser": "pedaily",
     "url": "https://news.pedaily.cn/202611/572086.shtml",
     "markers": ("原力无限", "Pre-B轮融资"),
     "bodyMarkers": ("原力无限", "数千万元", "Pre-B轮融资", "杭州资本", "AtomBrain"),
     "expectedDate": "2026-11-19", "scope": "reported-round-not-cumulative-or-closing-date"},
    {"company": "后摩智能", "kind": "professional-media-article", "parser": "pedaily",
     "url": "https://news.pedaily.cn/202611/571313.shtml",
     "markers": ("后摩智能", "数十亿元B轮融资"),
     "bodyMarkers": ("后摩智能", "数十亿元人民币", "B轮融资", "M50"),
     "expectedDate": "2026-11-04", "scope": "reported-round-not-cumulative-or-closing-date"},
    {"company": "开源中国", "kind": "professional-media-article", "parser": "chinaventure",
     "url": "https://m.chinaventure.com.cn/news/113-20261207-394355.html",
     "markers": ("开源中国", "D轮融资"),
     "bodyMarkers": ("开源中国", "D轮融资", "学大教育", "广投资本"),
     "expectedDate": "2026-12-07", "scope": "reported-round-not-cumulative-or-closing-date"},
    {"company": "欣旺达动力", "kind": "professional-media-republication", "parser": "sina-mobile",
     "url": "https://finance.sina.cn/2026-12-14/detail-inkczzwq4095238.d.html?vt=4",
     "markers": ("欣旺达动力", "第三亿颗HEV电芯", "在宁下线"),
     "bodyMarkers": ("南报网讯",
                     "12月11日，欣旺达动力第三亿颗HEV（油电混合动力）电芯在南京下线",
                     "南京市欣旺达新能源有限公司（欣旺达动力南京基地）",
                     "欣旺达动力副总裁王华文"),
     "expectedDate": "2026-12-14", "scope": "cumulative-hev-cell-production-milestone",
     "expectedAuthor": "南京日报"},
    {"company": "辉羲智能", "kind": "project-release", "parser": "rhinoforge-release",
     "url": "https://github.com/HUIXI-AI/RhinoForge/releases/tag/v1.3.0",
     "markers": ("RhinoForge 1.3.0",),
     "bodyMarkers": ("本版本只提供源码", "RhinoForge-runtime-v1.2.0", "business@rhino.auto",
                     "6b2400b733a230d16361395707357ea78b4952f2", "增加完整 Conda 环境包的制作、校验与部署工具"),
     "expectedDate": "2026-12-13", "scope": "source-update-not-runtime-distribution",
     "evidenceClass": "release-note"},
    {"company": "霖鼎光学", "kind": "government-portal-republication", "parser": "jiangsu-land",
     "url": "https://jsggzy.jszwfw.gov.cn/jyxx/003013/003013002/20261210/689458ddaf744e52869240c77aa8f729.html",
     "markers": ("如皋市自然资源和规划局成交公示(R2026058)",),
     "bodyMarkers": ("地块编号：R2026058",
                     "竞得单位：霖鼎光学（江苏）有限公司",
                     "成交时间：2026/12/9",
                     "规划用途：工业",
                     "出让面积(平方米)：13303"),
     "expectedDate": "2026-12-10", "scope": "industrial-land-award-only"},
    {"company": "亿铸科技", "kind": "newspaper-report", "parser": "cjrb",
     "url": "https://cjrb.cjn.cn/html/2026-11/21/content_151731_4034988.htm",
     "markers": ("他们为何择“谷”而栖",),
     "bodyMarkers": ("长江日报记者陈智王双双",
                     "11月20日下午，2026存算一体产业创新发展大会上",
                     "光谷与大普微、君正股份、华大九天、亿铸科技、微珩启元、梦忆科技、澜昆微、轲越智能8家企业集中签约",
                     "苏州亿铸智能科技有限公司董事长熊大鹏"),
     "expectedDate": "2026-11-21", "scope": "group-signing-in-wuhan"},
    {"company": "九天睿芯", "kind": "community-technical-report", "parser": "eda-community",
     "url": "https://p.eda.cn/a-1442030304792412160",
     "markers": ("SRAM存算一体+HBF+3D DRAM，开辟存储算力新范式",),
     "bodyMarkers": ("11月12日，由华秋智联",
                     "《芯灵硬见》",
                     "九天睿芯黄楚彬",
                     "SRAM存算+HBF异构分层新路线",
                     "HBF承载FFN与MoE专家池"),
     "expectedDate": "2026-11-23", "scope": "technical-presentation-on-inference-memory"},
    {"company": "零一万物", "kind": "professional-media-republication", "parser": "sina-mobile",
     "url": "https://finance.sina.cn/2026-11-29/detail-inkakyke8564870.d.html?vt=4",
     "markers": ("零一万物", "内江基地投运", "李开复"),
     "bodyMarkers": ("21世纪经济报道",
                     "11月25日，大模型公司零一万物与四川内江高新区共建的数智产业基地正式启用",
                     "双方合作项目整体规模超过1.5亿元",
                     "内江基地由零一万物在当地的子公司运营"),
     "expectedDate": "2026-11-29", "expectedAuthor": "21世纪经济报道",
     "scope": "operating-site-opening-project-scale"},
    {"company": "趋境科技", "kind": "government-portal-republication", "parser": "ncsti-reprint",
     "url": "https://www.ncsti.gov.cn/kjdt/xwjj/202611/t20261124_265297.html",
     "markers": ("词元高地 “高”在何处",),
     "bodyMarkers": ("趋境科技副总裁郑环环说",
                     "根据输入、输出词元的数量计费",
                     "该公司的词元工厂平台连接着北京多区",
                     "河北、内蒙古等地的数十个算力中心"),
     "expectedDate": "2026-11-24", "expectedPublisher": "北京日报",
     "evidenceClass": "republication-context"},
    {"company": "泉智博", "kind": "registry-republication", "parser": "sina-finance-registry",
     "url": "https://cj.sina.com.cn/articles/view/7317133861/1b4229a2502001j4jk",
     "markers": ("智元机器人等入股泉智博科技",),
     "bodyMarkers": ("雷达财经讯，天眼查App显示",
                     "无锡泉智博科技有限公司发生工商变更",
                     "智元创新（上海）科技股份有限公司",
                     "广东东方精工科技股份有限公司等为股东",
                     "注册资本由约1107.92万人民币增至约1250.35万人民币"),
     "expectedDate": "2026-11-11"},
    {"company": "邦芯半导体", "kind": "government-notice", "parser": "sh-manufacturing",
     "url": "https://www.sheitc.sh.gov.cn/gg/20261211/f1889f69ec7c4a5d894d83079ebabc6f.html",
     "markers": ("2026年上海市制造业单项冠军企业名单公示",),
     "bodyMarkers": ("现将2026年上海市制造业单项冠军企业名单予以公示",
                     "公示时间:2026年12月11日至12月17日",
                     "74上海邦芯半导体科技有限公司宽禁带半导体刻蚀设备75"),
     "expectedDate": "2026-12-11"},
    {"company": "沐创集成电路", "kind": "company-attributed-report", "parser": "itsdw",
     "url": "https://www.itsdw.cn/news/61152.html",
     "markers": ("沐创入选国家级小巨人 抗量子芯片与网卡芯片双线布局",),
     "bodyMarkers": ("IT时代网12月14日消息",
                     "沐创方面消息",
                     "2026年国家级专精特新小巨人企业认定结果",
                     "无锡沐创集成电路设计有限公司入选",
                     "密码安全芯片和智能网络控制器芯片"),
     "expectedDate": "2026-12-14"},
    {"company": "瑞启深空", "kind": "local-press-report", "parser": "subaonet",
     "url": "https://www.subaonet.com/2026/szsh/1129/ZE8ok8VsK6r.html",
     "markers": ("苏企发布“全时空大图模型”",),
     "bodyMarkers": ("首席记者刘晓平",
                     "中国国际高新技术成果交易会",
                     "瑞启深空科技（苏州）有限公司",
                     "首发“瑞启全时空大图模型”",
                     "时空GraphRAG",
                     "并保留人工复核入口"),
     "expectedDate": "2026-11-29"},
    {"company": "中科卓尔", "kind": "newspaper-report", "parser": "jrtzb",
     "url": "https://stocknews.scol.com.cn/shtml/jrtzb/20261107/1093849.html",
     "markers": ("四川新型显示产业将迎来哪些机遇？",),
     "bodyMarkers": ("金融投资报记者苏竹青",
                     "“芯屏共振”显示驱动芯片产业生态活动",
                     "成都中科卓尔智能科技集团有限公司、成都太科光电技术有限责任公司等6家川内重点产业链企业现场集中签约",
                     "中科卓尔品牌公关副总监杨贵挺"),
     "expectedDate": "2026-11-07"},
    {"company": "仁烁光能", "kind": "conference-report", "parser": "tongwei-conference",
     "url": "https://www.tongwei.com/news/detail/172018.html",
     "markers": ("第二届光伏CTO峰会回顾丨主题演讲聚焦全链条创新，多方专家共绘光伏产业新图景",),
     "bodyMarkers": ("第二届光伏CTO峰会暨技术创新大会",
                     "仁烁光能CTO罗昕在《钙钛矿单结及叠层技术产业化进展》中介绍",
                     "钙钛矿专属IEC61215-1-6可靠性标准",
                     "BIPV建筑光伏标准与太空光伏标准三大方向亟待建立"),
     "expectedDate": "2026-12-14"},
    {"company": "量晶科技", "kind": "government-notice", "parser": "stcsm-project",
     "url": "https://stcsm.sh.gov.cn/zwgk/tzgs/gsgg/bsgsgg/kjjhxmjggb/20261112/c1436dbbce1e44bca38402d8a88de4d7.html",
     "markers": ("关于上海市2026年度关键技术研发计划“超导”项目立项的通知",),
     "bodyMarkers": ("经项目申报、形式审查、专家评审、立项公示等程序", "等10个项目予以立项",
                     "上海市科学技术委员会2026年11月9日", STCSM_LABEL),
     "expectedDate": "2026-11-12", "scope": "project-26DZ3008200-in-reviewed-attachment"},
    {"company": "诺顶智能", "kind": "issuer-technical-article", "parser": "top-leading",
     "url": "https://www.top-leading.com/newsinfo-296.html",
     "markers": ("MCU分选设备厂家在多应用场景芯片生产中的优势！",),
     "bodyMarkers": ("广州诺顶智能科技有限公司专注于半导体高精度设备",
                     "MCU芯片自动化测试分选需求", "具体测试项目与测量能力由配套测试系统及测试方案决定"),
     "expectedDate": "2026-12-11", "scope": "technical-background-not-financing",
     "evidenceClass": "issuer-technical-context", "priorUrl": "https://www.top-leading.com/news.html"},
    {"company": "普莱信智能", "kind": "supplier-report", "parser": "weaver-plx",
     "url": WEAVER_URL, "expectedDate": "2026-12-14",
     "markers": ("泛微携手东莞普莱信智能技术有限公司",),
     "bodyMarkers": ("数智化运营平台与东莞普莱信智能技术有限公司成功合作", "半导体设备"),
     "scope": "supplier-reported-management-software-cooperation"},
)
MAX_BYTES = 2_000_000


def watched_names(config):
    validate(config)
    return {name for track in config["tracks"]
            if track.get("slug") in TARGETS and track.get("enabled", True)
            for name in track["sampleCompanies"]}


def inventory(config, official):
    """Exact registry-name/alias matches are leads, not verified live coverage."""
    names = watched_names(config)
    matches = set()
    for row in official.get("companies", []):
        if not row.get("newsUrls"):
            continue
        aliases = {str(v).strip().casefold() for v in [row.get("name"), *row.get("aliases", [])]}
        matches.update(name for name in names if name.casefold() in aliases)
    seeded = {row["company"] for row in EVIDENCE} & names
    return {"watchlistCompanies": len(names), "selectedDirectEvidenceCompanies": len(seeded),
            "registryExactMatchCompanies": len(matches),
            "registryExactMatchNames": sorted(matches),
            "remainingWithoutSelectedEvidence": len(names - seeded)}


class NjuDateParser(crawler.ArticleHTMLParser):
    DATE_CONTAINER_NAMES = {"arti_update"}


def valid_date(value):
    return value if crawler.normalize_date(value) == value else None


def pku_physics_fields(body):
    """Bind this school's headline, visible posting date and article body."""
    from html import unescape
    clean = re.sub(r"(?is)<(script|style|noscript)\b[^>]*>.*?</\1\s*>|<!--.*?-->", " ", body)
    titles = re.findall(r'<div class="article-tt [^"]*">\s*([^<]+?)\s*</div>', clean)
    meta = re.findall(r'<meta name="pageTitle" content="([^"]+)"', clean)
    dates = re.findall(r'<div class="article-left"[^>]*>\s*发布日期：(\d{4}-\d{2}-\d{2})\s*<span', clean)
    blocks = re.findall(r'(?s)<div id="vsb_content"[^>]*>\s*<div class="v_news_content">(.*?)</div>', clean)
    if len(titles) != 1 or titles != meta or len(dates) != 1 or len(blocks) != 1:
        return "", None, ""
    detail = " ".join(unescape(re.sub(r"<[^>]+>", "", blocks[0])).split())
    return unescape(titles[0]), dates[0], detail


def scoped_text(body, marker, *, required_classes=()):
    """One unique text field from an explicit class token; never page-wide dates."""
    class FieldParser(crawler.ArticleHTMLParser):
        DATE_CONTAINER_NAMES = {marker.casefold()}
        def handle_starttag(self, tag, attrs):
            if required_classes:
                classes = set((dict(attrs).get("class") or "").split())
                if not {marker, *required_classes}.issubset(classes):
                    attrs = [(key, " ".join(token for token in (value or "").split()
                                           if token.casefold() != marker.casefold()))
                             if key in {"class", "id"} else (key, value)
                             for key, value in attrs]
            super().handle_starttag(tag, attrs)
    parser = FieldParser()
    parser.feed(body)
    values = set(parser.date_values)
    return next(iter(values)) if len(values) == 1 else ""


def adviser_fields(body):
    """Read the publisher's Next.js article data without executing JavaScript."""
    scripts = re.findall(
        r'<script\b[^>]*\bid=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script\s*>',
        body, re.S | re.I,
    )
    if len(scripts) != 1:
        return "", None, ""
    try:
        stack = [json.loads(scripts[0])]
    except ValueError:
        return "", None, ""
    found = []
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            if all(isinstance(node.get(k), str) for k in ("articleTitle", "sendTime", "articleBody")):
                found.append(node)
            stack.extend(node.values())
        elif isinstance(node, list):
            stack.extend(node)
    if len(found) != 1:
        return "", None, ""
    row = found[0]
    title = scoped_text(body, "print-sub-title")
    if not title or title != crawler.clean_title(row["articleTitle"]):
        return "", None, ""
    match = re.fullmatch(r"(\d{4}-\d{2}-\d{2}) \d{2}:\d{2}:\d{2}", row["sendTime"])
    date_value = valid_date(match[1]) if match else None
    return title, date_value, scoped_text(body, "print-body")


def participant_fields(parser, body):
    if parser == "deheheng":
        return adviser_fields(body)
    if parser == "huacontrol":
        title = scoped_text(body, "newsDetTit")
        date_text = scoped_text(body, "newsDeTime")
        match = re.fullmatch(r"发布时间\s*[：:]\s*(\d{4}-\d{2}-\d{2})(?:\s*分享\s*[：:])?", date_text)
        return title, valid_date(match[1]) if match else None, scoped_text(body, "newsDeBot")
    title = scoped_text(body, "t1", required_classes=("f_32", "fbd"))
    date_text = scoped_text(body, "tim")
    match = re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_text)
    return title, valid_date(date_text) if match else None, scoped_text(body, "edit")


def pedaily_fields(body):
    """Original publisher metadata and news-content only, never AI summaries."""
    page = crawler.ArticleHTMLParser()
    page.feed(body)
    title = scoped_text(body, "newstitle")
    if not title or title != page.text("h1"):
        return "", None, ""
    # Require the actual publication-time metadata and a valid timezone-aware
    # timestamp, not modified_time, the URL path, or a date in the AI summary.
    try:
        timestamp = datetime.fromisoformat(page.meta.get("article:published_time", ""))
        date_value = valid_date(timestamp.date().isoformat()) if timestamp.tzinfo else None
    except ValueError:
        date_value = None
    return title, date_value, scoped_text(body, "news-content")


def compact(value):
    return re.sub(r"\s+", "", value).casefold()


def explicit_timestamp_date(value):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})?", value):
        return None
    try:
        return valid_date(datetime.fromisoformat(value).date().isoformat())
    except ValueError:
        return None


SEMICONDUCTOR_REPORTS = {"cjrb", "eda-community"}


def semiconductor_report_fields(parser, body):
    """Read a single dated report, excluding related stories and page chrome."""
    body = re.sub(r"(?is)<(script|style|noscript)\b[^>]*>.*?</\1\s*>|<!--.*?-->", " ", body)
    page = crawler.ArticleHTMLParser()
    page.feed(body)
    headings = page.texts("h1")
    if len(headings) != 1:
        return "", None, ""
    title = headings[0]
    if parser == "cjrb":
        # Match the printed masthead and its index date. Do not use asset timestamps.
        dates = re.findall(r'(?is)<div\s+style=["\x27]float:\s*right;\s*line-height:\s*70px;["\x27]>'
                           r'\s*长江日报\s+(\d{4}年\d{1,2}月\d{1,2}日\s+星期[一二三四五六日])\s*</div>', body)
        detail = scoped_text(body, "articleContent")
        if (len(dates) != 1 or compact(dates[0]) != compact(scoped_text(body, "paperSearch"))
                or title != scoped_text(body, "articleTitle") or page.texts("title") != ("长江日报-" + title,)
                or scoped_text(body, "articlePretitle") != "8家集成电路企业签约落地武汉"
                or not detail or detail != scoped_text(body, "ozoom")):
            return "", None, ""
        try:
            day = datetime.strptime(dates[0].split()[0], "%Y年%m月%d日").date()
        except ValueError:
            return "", None, ""
        if dates[0][-1] != "一二三四五六日"[day.weekday()]:
            return "", None, ""
        return title, day.isoformat(), detail

    if parser == "eda-community":
        if (page.texts("title") != (title + " - 华秋开源硬件社区",)
                or scoped_text(body, "article-author") != "晶芯观察"):
            return "", None, ""
        return title, explicit_timestamp_date(scoped_text(body, "article-time")), scoped_text(body, "article-detail")
    raise ValueError("unreviewed semiconductor report parser")


def final_cohort_fields(parser, body):
    """Use only the observed publisher's headline, publication field and body."""
    page = crawler.ArticleHTMLParser()
    page.feed(body)
    if parser == "cyol":
        shown = scoped_text(body, "NewsArticlePubDay")
        meta = page.meta.get("publishdate", "")
        return page.text("h1"), valid_date(meta) if meta and meta == shown else None, scoped_text(body, "art_geshi")
    if parser == "cls":
        class DateFields(crawler.ArticleHTMLParser):
            DATE_CONTAINER_NAMES = {"m-r-10"}
        dates = DateFields()
        dates.feed(body)
        values = set()
        for value in dates.date_values:
            match = re.fullmatch(r"(\d{4}-\d{2}-\d{2}) \d{2}:\d{2} 星期[一二三四五六日天]", value)
            if match:
                values.add(valid_date(match[1]))
        return scoped_text(body, "article-title"), next(iter(values)) if len(values) == 1 else None, scoped_text(body, "detail-content")
    if parser == "top-leading":
        stamp = scoped_text(body, "newsDate")
        return scoped_text(body, "newsTit"), valid_date(stamp) if stamp else None, scoped_text(body, "newsTextBox")
    title_field, body_field, metadata = {
        "qq": ("article-title", "article-content", "article:published_time"),
        "sina-mobile": ("art_tit_h1", "art_content", "article:published_time"),
        "sina-desktop": ("main-title", "artibody", "article:published_time"),
        "sohu": ("title-info", "articleContent", "og:release_date"),
    }[parser]
    title = scoped_text(body, title_field)
    stamp = explicit_timestamp_date(page.meta.get(metadata, ""))
    # A second explicitly labelled publication date, when present, must agree
    # at day granularity. Modified timestamps are deliberately not used.
    if parser.startswith("sina"):
        alternate = page.meta.get("og:published_time" if parser == "sina-mobile" else "bytedance:published_time")
        if alternate and explicit_timestamp_date(alternate) != stamp:
            stamp = None
    return title if title == page.text("h1") else "", stamp, scoped_text(body, body_field)


def additional_publisher_fields(parser, body):
    """Read explicit publisher fields, keeping conflicting timestamps held."""
    page = crawler.ArticleHTMLParser()
    page.feed(body)
    if parser == "pku":
        title = scoped_text(body, "shareTitle")
        date_text = scoped_text(body, "date")
        visible = re.fullmatch(r"\|\s*日期\s*[：:]\s*(\d{4}-\d{2}-\d{2})", date_text)
        metadata = re.fullmatch(r"(\d{4}-\d{2}-\d{2}) \d{2}:\d{2}:\d{2}", page.meta.get("pubdate", ""))
        if not title or title != page.meta.get("articletitle") or not visible or not metadata:
            return "", None, "", None
        return title, valid_date(visible[1]), scoped_text(body, "articleDiv"), valid_date(metadata[1])
    if parser == "donews":
        date_text = scoped_text(body, "general-info-left")
        match = re.fullmatch(r"[^\d]+\s+(\d{4}-\d{2}-\d{2}) \d{2}:\d{2}:\d{2}", date_text)
        return scoped_text(body, "general-content-title"), valid_date(match[1]) if match else None, scoped_text(body, "general-article"), None
    if parser == "chinaventure":
        date_text = scoped_text(body, "article_resource")
        match = re.fullmatch(r"(\d{4}-\d{2}-\d{2}) \d{2}:\d{2}:\d{2}\s+分钟\s+\d+\s+阅读需\s+\d+\s+字数", date_text)
        return page.text("h1"), valid_date(match[1]) if match else None, scoped_text(body, "article_container"), None
    if parser == "36kr":
        title = scoped_text(body, "article-title")
        if title != page.text("h1"):
            return "", None, "", None
        visible = re.fullmatch(r"·\s*(\d{4})年(\d{2})月(\d{2})日 \d{2}:\d{2}", scoped_text(body, "item-time"))
        date_value = valid_date("-".join(visible.groups())) if visible else None
        try:
            stamp = datetime.fromisoformat(page.meta.get("article:published_time", ""))
            metadata_date = valid_date(stamp.date().isoformat()) if stamp.tzinfo else None
        except ValueError:
            metadata_date = None
        return title, date_value, scoped_text(body, "articleDetailContent"), metadata_date
    raise ValueError("unsupported additional publisher")


class GovernmentMetadata(crawler.ArticleHTMLParser):
    """Require unique explicit metadata rather than last-value-wins."""
    def __init__(self):
        super().__init__()
        self.observed_meta = {}

    def handle_starttag(self, tag, attrs):
        if tag == "meta":
            values = dict(attrs)
            key = (values.get("property") or values.get("name") or "").casefold()
            value = crawler.clean_text(values.get("content") or "")
            if key and value:
                self.observed_meta.setdefault(key, set()).add(value)
        super().handle_starttag(tag, attrs)

    def unique_meta(self, name):
        values = self.observed_meta.get(name, set())
        return next(iter(values)) if len(values) == 1 else ""


def government_reprint_fields(spec, body):
    """Fixed, reviewed repost layouts; never infer the original event date."""
    # Ignore non-visible scripts and styles, including any fake event markers.
    body = re.sub(r"(?is)<(script|style|noscript)\b[^>]*>.*?</\1\s*>", " ", body)
    page = GovernmentMetadata()
    page.feed(body)
    publisher = spec["expectedPublisher"]
    parser = spec["parser"]
    headings = set(page.texts("h2" if parser == "bda-reprint" else "h1"))
    title = page.unique_meta("articletitle")
    if not title or headings != {title}:
        return "", None, "", "headline-unverified"
    if page.unique_meta("contentsource") != publisher:
        return "", None, "", "republication-source-unverified"
    stamp = re.fullmatch(r"(\d{4}-\d{2}-\d{2}) \d{2}:\d{2}(?::\d{2})?", page.unique_meta("pubdate"))
    metadata_date = valid_date(stamp[1]) if stamp else None
    if parser == "bda-reprint":
        info = scoped_text(body, "article-info")
        visible = re.match(r"^来源\s*[：:]\s*" + re.escape(publisher) +
                           r"\s+时间\s*[：:]\s*(\d{4})年(\d{2})月(\d{2})日\s+\d{2}:\d{2}(?:\s|$)", info)
        visible_date = valid_date("-".join(visible.groups())) if visible else None
        detail = scoped_text(body, "div_zhengwen")
    else:
        info = scoped_text(body, "dydetail1", required_classes=("mobileNone",))
        visible = re.match(r"^发布时间\s*[：:]\s*(\d{4}-\d{2}-\d{2})\s+信息来源\s*[：:]\s*" +
                           re.escape(publisher) + r"(?:\s|$)", info)
        visible_date = valid_date(visible[1]) if visible else None
        if (page.unique_meta("publishdate") != visible_date or
                scoped_text(body, "NewsArticlePubDay") != visible_date):
            visible_date = None
        detail = scoped_text(body, "trs_editor_view")
    if not metadata_date or not visible_date or metadata_date != visible_date:
        return title, None, "", "date-unverified"
    if not detail or not all(compact(marker) in compact(detail) for marker in spec["bodyMarkers"]):
        return title, metadata_date, "", "detail-body-unverified"
    return title, metadata_date, detail, None


REPORT_LAYOUTS = {"stcsm-project", "sh-manufacturing", "itsdw", "subaonet", "sina-finance-registry",
                  "jrtzb", "tongwei-conference", "weaver-plx", "andes-houmo"}


def weaver_plx_fields(html):
    """Bind the single supplier story. Exclude the dynamic hit count and related links."""
    empty = ("", None, "")
    schema = re.findall(r'<script id="news-schema" type="application/ld\+json">(.*?)</script>', html, re.S)
    if len(schema) != 1 or html.count('id="news-schema"') != 1:
        return empty

    def unique(items):
        if len(dict(items)) != len(items):
            raise ValueError("duplicate-key")
        return dict(items)

    try:
        graph = json.loads(schema[0], object_pairs_hook=unique)["@graph"]
        article, = [node for node in graph if node["@type"] == "NewsArticle"]
        publisher, = [node for node in graph if node["@type"] == "Organization"]
    except (KeyError, TypeError, ValueError, RecursionError):
        return empty
    organization = "https://www.weaver.com.cn/#organization"
    body = re.sub(r"(?is)<(script|style|noscript)\b[^>]*>.*?</\1\s*>", " ", html)
    page = GovernmentMetadata()
    page.feed(body)
    canonical = re.findall(r'<link rel="canonical" href="([^"]+)"\s*/?>', body)
    if (canonical != [WEAVER_URL] or page.unique_meta("og:url") != WEAVER_URL
            or article.get("url") != WEAVER_URL
            or article.get("mainEntityOfPage") != {"@type": "WebPage", "@id": WEAVER_URL}
            or article.get("publisher") != {"@id": organization}
            or article.get("author") != {"@id": organization}
            or publisher.get("@id") != organization or publisher.get("name") != "泛微网络科技股份有限公司"
            or body.count('id="newsDetail"') != 1 or body.count('class="content_text"') != 1):
        return empty
    # The site header also has an h1, and the sidebar has unrelated dates.
    region = body.partition('<div id="newsDetail">')[2]
    region, end, _ = region.partition('<div class="plist">')
    match = re.fullmatch(
        r'.*?<div class="titleBox"><h1 class="title">([^<]+)</h1>'
        r'<div class="date">发布时间：(\d{4}-\d{2}-\d{2})</div>.*?'
        r'<div class="content_text">(.*?)</div>\s*', region, re.S)
    if not end or not match or region.count('<h1') != 1 or region.count('class="date"') != 1:
        return empty
    title, stamp, raw = match.groups()
    detail = re.sub(r"\s+", "", unescape(re.sub(r"<[^>]+>", "", raw)))
    # The supplier added a fixed site-title suffix and a midnight +08:00 timestamp.
    # Keep the exact visible title/date, identity, URL, publisher and approved body digest.
    if (page.texts("title") not in ((title,), (title + "_泛微官网",))
            or page.unique_meta("og:title") != title or article.get("headline") != title
            or article.get("datePublished") not in (stamp, stamp + "T00:00:00+08:00")
            or hashlib.sha256(detail.encode()).hexdigest() != WEAVER_BODY_SHA256):
        return empty
    return title, valid_date(stamp), detail


def andes_houmo_fields(html):
    """Verify the exact observed partner document; no broad WordPress parser."""
    empty = ("", None, "")
    # The prior isolated read bound canonical, OG and JSON-LD publisher/date.
    # Require those exact document bytes again rather than guessing mutable fields.
    if hashlib.sha256(html.encode()).hexdigest() != ANDES_HOUMO_HTML_SHA256:
        return empty
    body = re.sub(r"(?is)<(script|style|noscript)\b[^>]*>.*?</\1\s*>|<!--.*?-->", " ", html)
    page = GovernmentMetadata()
    page.feed(body)
    links = []
    for tag in re.findall(r"(?is)<link\b[^>]*>", body):
        if re.search(r"""(?i)\brel\s*=\s*["']canonical["']""", tag):
            href = re.search(r"""(?i)\bhref\s*=\s*["']([^"']+)["']""", tag)
            if not href:
                return empty
            links.append(unquote(unescape(href[1])))
    if (links != [unquote(ANDES_HOUMO_URL)]
            or unquote(page.unique_meta("og:url")) != unquote(ANDES_HOUMO_URL)
            or page.unique_meta("article:published_time") != "2026-11-18T02:00:00+00:00"):
        return empty
    mains = re.findall(r"""(?is)<main\b(?=[^>]*\bid\s*=\s*["']main["'])[^>]*>(.*?)</main\s*>""", body)
    if len(mains) != 1:
        return empty
    scoped = crawler.ArticleHTMLParser()
    scoped.feed(mains[0])
    detail = scoped_text(mains[0], "elementor-widget-theme-post-content")
    if (scoped.texts("h1") != (ANDES_HOUMO_TITLE,)
            or hashlib.sha256(detail.encode()).hexdigest() != ANDES_HOUMO_BODY_SHA256):
        return empty
    return ANDES_HOUMO_TITLE, "2026-11-18", detail


def report_fields(parser, html):
    """Return one bound headline, publisher date and article body, or fail closed."""
    empty = ("", None, "")
    if parser == "andes-houmo":
        return andes_houmo_fields(html)
    html = re.sub(r"(?s)<!--.*?-->", " ", html)
    if parser == "weaver-plx":
        return weaver_plx_fields(html)
    # This newspaper prints the issue day through one literal in its masthead.
    # Read the literal only. Never evaluate code or accept script content as text.
    if parser == "jrtzb":
        dates = re.findall(r'<p>数字版&emsp;&emsp;<script>showdate\("(\d{4})年(\d{2})月(\d{2})日"\)</script></p>', html)
        if len(dates) != 1:
            return empty
    body = re.sub(r"(?is)<(script|style|noscript)\b[^>]*>.*?</\1\s*>", " ", html)
    page = GovernmentMetadata()
    page.feed(body)
    titles = page.texts("title")
    if len(titles) != 1:
        return empty
    title = titles[0]

    if parser == "stcsm-project":
        heading = scoped_text(body, "ivs_title")
        stamp = explicit_timestamp_date(page.unique_meta("pubdate").replace("∶", ":"))
        detail = scoped_text(body, "ivs_content")
        # Bind the displayed link to the approved schedule, never the notice PDF.
        anchors = re.findall(r'<a\s+href="([^"]+)">\s*' + re.escape(STCSM_LABEL) + r'\s*</a>', body)
        if (not heading or title != heading + "_科技计划项目结果公布_上海市科学技术委员会"
                or page.unique_meta("articletitle") != heading or not stamp
                or scoped_text(body, "ivs_date") != "发布日期：" + stamp
                or compact(scoped_text(body, "xxgk_content_time"))
                != "发布日期：" + stamp + "文号：沪科〔2026〕324号"
                or body.count(STCSM_LABEL) != 1 or detail.count(STCSM_LABEL) != 1
                or anchors != [urlsplit(STCSM_LIST).path]):
            return empty
        return heading, stamp, detail

    if parser == "sh-manufacturing":
        # A table entry is a proposal, even when the notice period has ended.
        header = scoped_text(body, "text-tit")
        shown = scoped_text(body, "ivs_date")
        date_text = page.unique_meta("pubdate").replace("∶", ":")
        stamp = explicit_timestamp_date(date_text)
        if (not stamp or shown != "发布日期：" + stamp or shown not in header
                or not header.startswith(title + " ") or page.unique_meta("articletitle") != title):
            return empty
        return title, stamp, scoped_text(body, "ivs_content")

    if parser == "tongwei-conference":
        suffix = " - 通威集团有限公司"
        name = title.removesuffix(suffix)
        header = scoped_text(body, "article-detail")
        info = re.findall(r'<pre class="info"[^>]*>([^<]+)</pre>', body)
        if (not title.endswith(suffix) or len(info) != 2
                or compact(info[1]) != "作者：倪玉玲安振旺"
                or not compact(header).startswith(compact(name + info[0] + info[1]))):
            return empty
        return name, valid_date(info[0]), scoped_text(body, "rich-text", required_classes=("detail-video-center",))

    if parser == "subaonet":
        name = scoped_text(body, "title-text")
        info = scoped_text(body, "arc-info-text")
        shown = re.fullmatch(r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}) 来源：苏州日报(?: 责任编辑：.*)?", info)
        if not name or title != name + "_苏州新闻网" or not shown:
            return empty
        return name, explicit_timestamp_date(shown[1]), scoped_text(body, "arcBodyText")

    headings = page.texts("h1")
    if len(headings) != 1:
        return empty
    name = headings[0]
    if parser == "jrtzb":
        stamp = valid_date("-".join(dates[0]))
        issue = "".join(dates[0])
        if (title != name + "---金融投资报电子版"
                or f'href="/shtml/jrtzb/{issue}/1093849.html"' not in body):
            return empty
        return name, stamp, scoped_text(body, "page_a")

    timestamp = page.unique_meta("article:published_time")
    stamp = explicit_timestamp_date(timestamp)
    if not stamp or not timestamp.endswith("+08:00"):
        return empty
    if parser == "itsdw":
        info = scoped_text(body, "post-info-warp")
        if (title != name + " - IT时代网" or scoped_text(body, "post-title") != name
                or not info.startswith("IT时代网 " + timestamp[:19].replace("T", " ") + " ")):
            return empty
        return name, stamp, scoped_text(body, "post-copy-content")
    if parser == "sina-finance-registry":
        shown = datetime.fromisoformat(timestamp).strftime("%Y年%m月%d日 %H:%M")
        if (title != name + "_新浪财经" or page.unique_meta("og:title") != name
                or scoped_text(body, "source") != "雷达财经" or scoped_text(body, "date") != shown):
            return empty
        return name, stamp, scoped_text(body, "artibody")
    raise ValueError("unreviewed report layout")


def rhinoforge_fields(body):
    """Only the reviewed repository, tag, release timestamp and source revision."""
    from html import unescape
    clean = re.sub(r"(?is)<(script|style|noscript)\b[^>]*>.*?</\1\s*>|<!--.*?-->", " ", body)
    fields = (
        (r'<meta\b[^>]*name="octolytics-dimension-repository_nwo"[^>]*content="([^"]+)"', "HUIXI-AI/RhinoForge"),
        (r'<a\b[^>]*aria-current="page"[^>]*href="(/HUIXI-AI/RhinoForge/releases/tag/[^"]+)"', "/HUIXI-AI/RhinoForge/releases/tag/v1.3.0"),
        (r'<relative-time\b[^>]*datetime="([^"]+)"', "2026-12-13T05:30:36Z"),
        (r'<h1\b[^>]*>\s*(RhinoForge [^<]+)</h1>', "RhinoForge 1.3.0"),
    )
    if any(re.findall(pattern, clean) != [value] for pattern, value in fields):
        return "", None, ""
    blocks = re.findall(r'(?s)<div\b[^>]*data-test-selector="body-content"[^>]*>(.*?)</div>', clean)
    if len(blocks) != 1:
        return "", None, ""
    detail = " ".join(unescape(re.sub(r"<[^>]+>", " ", blocks[0])).split())
    if re.findall(r"发布日期：(\d{4}-\d{2}-\d{2})", detail) != ["2026-12-13"]:
        return "", None, ""
    return "RhinoForge 1.3.0", "2026-12-13", detail


def jiangsu_land_fields(body):
    """One reviewed transaction table. The two clocks can differ within the same day."""
    body = re.sub(r"(?is)<(script|style|noscript)\b[^>]*>.*?</\1\s*>|<!--.*?-->", " ", body)
    page = GovernmentMetadata()
    page.feed(body)
    title = scoped_text(body, "ewb-trade-h")
    info = scoped_text(body, "ewb-trade-info")
    stamp = explicit_timestamp_date(page.unique_meta("pubdate"))
    visible = re.match(r"信息发布时间：(\d{4}-\d{2}-\d{2}) \d{2}:\d{2}:\d{2}\s*来源：江苏省国土(?:\s|$)", info)
    if (not title or page.texts("h2") != (title,) or not stamp or not visible
            or visible[1] != stamp or info.count("信息发布时间") != 1):
        return "", None, ""
    # Compare adjacent labels and values from one table, never page-wide keywords.
    tables = re.findall(r"(?is)<table\b[^>]*>(.*?)</table\s*>", body)
    if len(tables) != 1:
        return "", None, ""
    pairs = {}
    for row in re.findall(r"(?is)<tr\b[^>]*>(.*?)</tr\s*>", tables[0]):
        cells = [crawler.clean_text(c) for c in re.findall(r"(?is)<td\b[^>]*>([^<>]*)</td\s*>", row)]
        if not cells or len(cells) % 2:
            return "", None, ""
        for key, value in zip(cells[::2], cells[1::2]):
            if not key.endswith("：") or key in pairs:
                return "", None, ""
            pairs[key] = value
    detail = " ".join(key + value for key, value in pairs.items())
    if compact(detail) != compact(scoped_text(body, "ewb-trade-right")):
        return "", None, ""
    return title, stamp, detail


def extract_evidence(spec, body, *, attachment_sha256=None):
    """Require explicit source-specific date and marker evidence; fail closed."""
    parser = spec["parser"]
    date_value = None
    text = ""
    title = ""
    detail = ""
    if parser in {"qiming", "nju"}:
        page = NjuDateParser() if parser == "nju" else crawler.ArticleHTMLParser()
        page.feed(body)
        title = page.text("h1") or page.text("h2")
        if parser == "qiming":
            date_value = institution.qiming_date(spec["url"], body)
        else:
            dates = set()
            for value in page.date_values:
                match = re.fullmatch(r"发布时间\s*[：:]\s*(\d{4}-\d{2}-\d{2})", value)
                if not match or not valid_date(match[1]):
                    return {"status": "date-unverified"}
                dates.add(match[1])
            date_value = next(iter(dates)) if len(dates) == 1 else None
        # The selected cases carry their entity and event in the actual
        # article heading, not just a site-wide sidebar or keyword footer.
        text = title
        date_kind = "publisher-publication-date"
    elif parser == "readme":
        # Check a single dated update block in the authoritative README.
        # Do not use repository metadata, crawl time or an unrelated release.
        match = re.search(
            r"(?m)^\s*[-*]\s+\*\*(2026\.11\.26) Update of Ascend Attention Kernels\*\*[^\n]*",
            body,
        )
        if match:
            date_value = valid_date(match[1].replace(".", "-"))
            text = match.group(0)
        date_kind = "repository-update-date"
    elif parser in {"deheheng", "huacontrol", "zjfh"}:
        title, date_value, detail = participant_fields(parser, body)
        text = title
        date_kind = "publisher-publication-date"
        if not detail or not all(marker.casefold() in detail.casefold()
                                 for marker in spec.get("bodyMarkers", (spec["company"],))):
            return {"status": "detail-body-unverified"}
    elif parser in REPORT_LAYOUTS:
        title, date_value, detail = report_fields(parser, body)
        text = title
        date_kind = "publisher-publication-date"
        folded = compact(detail)
        if not detail or (title,) != spec["markers"] or not all(
                compact(marker) in folded for marker in spec["bodyMarkers"]):
            return {"status": "detail-body-unverified"}
    elif parser in SEMICONDUCTOR_REPORTS:
        title, date_value, detail = semiconductor_report_fields(parser, body)
        text = title
        date_kind = "publisher-publication-date"
        folded = compact(detail)
        if not detail or (title,) != spec["markers"] or not all(
                compact(marker) in folded for marker in spec["bodyMarkers"]):
            return {"status": "detail-body-unverified"}
    elif parser == "pedaily":
        title, date_value, detail = pedaily_fields(body)
        text = title
        date_kind = "publisher-publication-date"
        if not detail or not all(compact(marker) in compact(detail)
                                 for marker in spec["bodyMarkers"]):
            return {"status": "detail-body-unverified"}
    elif parser in {"cyol", "qq", "cls", "sina-mobile", "sina-desktop", "sohu", "top-leading"}:
        if spec.get("expectedAuthor"):
            page = GovernmentMetadata()
            page.feed(body)
            if any(page.unique_meta(key) != spec["expectedAuthor"] for key in ("author", "og:author")):
                return {"status": "author-unverified"}
        title, date_value, detail = final_cohort_fields(parser, body)
        text = title
        date_kind = "publisher-publication-date"
        if not detail or not all(compact(marker) in compact(detail) for marker in spec["bodyMarkers"]):
            return {"status": "detail-body-unverified"}
    elif parser == "rhinoforge-release":
        title, date_value, detail = rhinoforge_fields(body)
        text = title
        date_kind = "publisher-publication-date"
        if not detail or not all(compact(m) in compact(detail) for m in spec["bodyMarkers"]):
            return {"status": "detail-body-unverified"}
    elif parser == "pku-physics":
        title, date_value, detail = pku_physics_fields(body)
        text = title
        date_kind = "publisher-publication-date"
        if not detail or not all(compact(m) in compact(detail) for m in spec["bodyMarkers"]):
            return {"status": "detail-body-unverified"}
    elif parser == "jiangsu-land":
        title, date_value, detail = jiangsu_land_fields(body)
        text = title
        date_kind = "publisher-publication-date"
        if (not detail or title != spec["markers"][0]
                or not set(spec["bodyMarkers"]).issubset(detail.split())):
            return {"status": "detail-body-unverified"}
    elif parser in {"bda-reprint", "ncsti-reprint"}:
        title, date_value, detail, failure = government_reprint_fields(spec, body)
        if failure:
            return {"status": failure}
        text = title
        date_kind = "publisher-publication-date"
    elif parser in {"pku", "donews", "chinaventure", "36kr"}:
        title, date_value, detail, metadata_date = additional_publisher_fields(parser, body)
        text = title
        date_kind = "publisher-publication-date"
        if not detail or not all(compact(marker) in compact(detail)
                                 for marker in spec["bodyMarkers"]):
            return {"status": "detail-body-unverified"}
        if parser in {"pku", "36kr"} and date_value != metadata_date:
            return {"status": "date-metadata-conflict-needs-review",
                    "displayedPublicationDate": date_value,
                    "metadataPublicationDate": metadata_date,
                    "expectedPublicationDate": spec.get("expectedDate"),
                    "scopedBodySha256": hashlib.sha256(detail.encode()).hexdigest()}
    else:
        raise ValueError("unsupported direct-evidence parser")
    if not date_value:
        return {"status": "date-unverified"}
    if spec.get("expectedDate") and date_value != spec["expectedDate"]:
        return {"status": "date-changed-needs-review", "sourceDate": date_value,
                "dateKind": date_kind}
    if not all(marker.casefold() in text.casefold() for marker in spec["markers"]):
        return {"status": "entity-or-event-marker-missing", "sourceDate": date_value,
                "dateKind": date_kind}
    if parser == "stcsm-project" and attachment_sha256 != STCSM_DIGEST:
        return {"status": "attachment-unverified", "sourceDate": date_value}
    result = {"status": "source-evidence-observed", "sourceDate": date_value, "dateKind": date_kind,
              "titleSha256": hashlib.sha256(title.encode()).hexdigest() if title else None,
              "matchedMarkers": len(spec["markers"])}
    if detail:
        result["scopedBodySha256"] = hashlib.sha256(detail.encode()).hexdigest()
    return result


class SameDocumentRedirect(HTTPRedirectHandler):
    def __init__(self, original):
        self.original = urlsplit(original)

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if (target.scheme, target.netloc.casefold(), target.path, target.query, target.fragment) != (
            "https", self.original.netloc.casefold(), self.original.path, self.original.query, ""
        ):
            raise ValueError("unexpected evidence-document redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_document(url):
    # Only the exact reviewed public documents may be fetched by this CLI.
    if url not in {row["url"] for row in EVIDENCE}:
        raise ValueError("unreviewed evidence URL")
    opener = build_opener(SameDocumentRedirect(url))
    request = Request(url, headers={"User-Agent": transport.BROWSER_USER_AGENT})
    try:
        with opener.open(request, timeout=8) as response:
            payload = response.read(MAX_BYTES + 1)
            if len(payload) > MAX_BYTES:
                raise ValueError("evidence response exceeds byte budget")
            return transport.decode_public_bytes(payload, url, response.headers.get_content_charset())
    except URLError as exc:
        # Mac Python may lack the system certificate roots; system curl still
        # validates TLS. Do not retry HTTP, proxy, DNS or other failures.
        if not isinstance(exc.reason, ssl.SSLCertVerificationError):
            raise
        return fetch_document_with_system_tls(url)


def fetch_document_with_system_tls(url):
    """Read exact reviewed documents with verified HTTPS, without redirects."""
    if url not in {row["url"] for row in EVIDENCE}:
        raise ValueError("unreviewed evidence URL")
    try:
        result = subprocess.run(
            ["curl", "--silent", "--show-error", "--compressed",
             "--proto", "=https", "--connect-timeout", "5", "--max-time", "12",
             "--max-filesize", str(MAX_BYTES), "--user-agent", transport.BROWSER_USER_AGENT,
             "--write-out", "\n%{http_code}\t%{content_type}", url],
            capture_output=True, check=False, timeout=15)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ConnectionError("verified system TLS evidence transport unavailable") from exc
    body, delim, trailer = result.stdout.rpartition(b"\n")
    http_status, tab, mime = trailer.partition(b"\t")
    accepted_types = (b"text/html", b"application/xhtml+xml", b"text/plain", b"text/markdown")
    # The reviewed CLS document serves an HTML page without a Content-Type.
    # Only this exact allowlisted publisher URL may pass on a visible HTML
    # signature; source-specific title, date and body gates remain mandatory.
    explicitly_reviewed_cls = any(
        spec["url"] == url and spec["parser"] == "cls" for spec in EVIDENCE)
    html_prefix = body[:512].lstrip().lower()
    cls_html_without_mime = (mime == b"" and explicitly_reviewed_cls
                             and html_prefix.startswith(b"<!doctype html>")
                             and b"<html" in html_prefix)
    valid_mime = (any(mime.lower().startswith(value) for value in accepted_types)
                  or cls_html_without_mime)
    if (result.returncode or not delim or not tab or http_status != b"200"
            or not valid_mime
            or not body or len(body) > MAX_BYTES):
        raise ConnectionError("verified system TLS evidence response rejected")
    match = re.search(rb"charset\s*=\s*['\"]?([A-Za-z0-9_.-]+)", mime, re.IGNORECASE)
    header_charset = match.group(1).decode("ascii") if match else None
    return transport.decode_public_bytes(body, url, header_charset)


def observe(spec, fetch):
    row = {key: spec[key] for key in ("company", "kind", "parser", "url")}
    for key in ("scope", "priorSourceId", "evidenceClass", "priorUrl"):
        if key in spec:
            row[key] = spec[key]
    try:
        body = fetch(spec["url"])
    except Exception as exc:
        row.update(status="fetch-error", errorType=type(exc).__name__)
        return row
    row["bodySha256"] = hashlib.sha256(body.encode()).hexdigest()
    row.update(extract_evidence(spec, body))
    return row


def select_evidence(companies):
    """Explicit bounded sub-batches avoid repeated fetches of verified cases."""
    wanted = set(companies)
    selected = [spec for spec in EVIDENCE if not wanted or spec["company"] in wanted]
    if wanted - {spec["company"] for spec in selected}:
        raise ValueError("requested company is not in the reviewed direct-evidence pilot")
    return selected


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    output = parser.add_mutually_exclusive_group(required=True)
    output.add_argument("--report", type=Path)
    output.add_argument("--stdout-only", action="store_true",
                        help="Read-only diagnostic; no report is persisted")
    parser.add_argument("--company", action="append", default=[],
                        help="Select a reviewed company (repeat for a bounded batch)")
    args = parser.parse_args()
    target = private_ledger_path(args.report) if args.report else None
    if target is not None and target.exists():
        parser.error("use a new diagnostic report filename")
    try:
        selected = select_evidence(args.company)
    except ValueError as exc:
        parser.error(str(exc))
    config = tracking.load_tracking()
    official = json.loads((crawler.ROOT / "config/official_company_sources.json").read_text())
    coverage = inventory(config, official)
    names = watched_names(config)
    if not all(row["company"] in names for row in selected):
        raise ValueError("selected evidence outside current watchlist")
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(lambda spec: observe(spec, fetch_document), selected))
    report = {"kind": "direct-evidence-shadow-pilot", "observedAt": datetime.now(UTC).isoformat(),
              "coverage": coverage, "observations": rows, "snapshotPublished": False,
              "attemptedEvidence": len(selected), "reportPersisted": target is not None,
              "observedEvidence": sum(r["status"] == "source-evidence-observed" for r in rows),
              "note": "Direct evidence observations, not automated RSS resolution, event truth verification or published articles."}
    if target is not None:
        write_private_ledger(target, report)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return int(report["observedEvidence"] != len(selected))


if __name__ == "__main__":
    raise SystemExit(main())
