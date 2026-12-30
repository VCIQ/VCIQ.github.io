import type { ContactSource } from "./venture-contacts";

// Each sector comes from a named person's profile or explicit investment
// mandate. Do not infer individual interests from a portfolio or a fund.
export const expandedContacts: ContactSource[] = [
  {
    firm: "金沙江创投", name: "陈斓杰", role: "主管合伙人",
    sectors: ["互联网", "人工智能", "金融科技", "企业服务"],
    url: "https://gsrventureschina.com/details/jefferson-chen", workEmail: "jefferson@gsrventures.com",
  },
  {
    firm: "金沙江创投", name: "丁健", role: "主管合伙人",
    sectors: ["人工智能", "大数据", "数字医疗", "VR/AR", "新媒体"],
    url: "https://gsrventureschina.com/details/james-ding", workEmail: "James@gsrventures.com",
  },
  {
    firm: "金沙江创投", name: "林仁俊", role: "主管合伙人、董事总经理",
    sectors: ["人工智能", "移动互联网", "云计算", "医疗健康"],
    url: "https://gsrventureschina.com/details/richard-lim", workEmail: "richard@gsrventures.com",
  },
  {
    firm: "金沙江创投", name: "朱啸虎", role: "主管合伙人",
    sectors: ["互联网", "无线", "新媒体"],
    project: { evidence: "lead", name: "AhaCreator", relation: "联想创投披露其多轮加注",
      url: "https://cj.sina.com.cn/articles/view/5229323498/137b124ea0190170m0" },
    url: "https://gsrventureschina.com/details/allen-zhu", workEmail: "allen@gsrventures.com",
  },
  {
    firm: "金沙江创投", name: "张金铭", role: "合伙人",
    sectors: ["AI 应用", "具身智能", "智能硬件"],
    url: "https://gsrventureschina.com/details/jim", workEmail: "jim@gsrventures.com",
  },
  {
    firm: "金沙江创投", name: "周雨桐", role: "合伙人",
    sectors: ["人工智能", "消费"],
    url: "https://gsrventureschina.com/details/yutong-zhou", workEmail: "michellezhou@gsrventures.com",
  },
  {
    firm: "金沙江创投", name: "蒋艺", role: "合伙人",
    sectors: ["金融科技", "区块链", "人工智能"],
    url: "https://gsrventureschina.com/details/miranda", workEmail: "mirandajiang@gsrventures.com",
  },
  {
    firm: "金沙江创投", name: "江澜", role: "合伙人",
    sectors: ["移动互联网"],
    url: "https://gsrventureschina.com/details/daisy-jiang", workEmail: "daisyjiang@gsrventures.com",
  },
  {
    firm: "金沙江创投", name: "刘佳", role: "合伙人",
    sectors: ["移动互联网"],
    url: "https://gsrventureschina.com/details/jia-liu", workEmail: "liujia@gsrventures.com",
  },
  {
    firm: "线性资本", name: "王淮", role: "创始人兼 CEO",
    sectors: ["AI 驱动的前沿科技"],
    url: "https://www.linear.vc/team-cn",
  },
  {
    firm: "线性资本", name: "曾颖哲", role: "合伙人",
    sectors: ["交叉学科产业应用"],
    url: "https://www.linear.vc/team-cn",
  },
  {
    firm: "线性资本", name: "杨骏", role: "合伙人",
    sectors: [],
    url: "https://www.linear.vc/team-cn",
  },
  {
    firm: "线性资本", name: "董敦敏", role: "投资团队资深总监",
    sectors: ["消费科技", "AI 硬件", "出海"],
    url: "https://www.linear.vc/team-cn",
  },
  {
    firm: "线性资本", name: "周天意", role: "投资团队总监",
    sectors: ["化学", "材料", "生物"],
    url: "https://www.linear.vc/team-cn",
  },
  {
    firm: "线性资本", name: "张靖超", role: "投资团队总监",
    sectors: ["人工智能", "模型创新", "AI 应用"],
    url: "https://www.linear.vc/team-cn",
  },
  {
    firm: "线性资本", name: "章师诚", role: "投资团队总监",
    sectors: ["半导体", "人工智能", "消费电子"],
    url: "https://www.linear.vc/team-cn",
  },
  {
    firm: "明势创投", name: "焦腾", role: "合伙人",
    sectors: ["人工智能", "高端制造", "电子信息", "新材料"],
    url: "https://www.mingshivc.com/index/team",
  },
  {
    firm: "明势创投", name: "夏令", role: "合伙人",
    sectors: ["前沿科技", "企业服务"],
    url: "https://www.mingshivc.com/index/team",
  },
  {
    firm: "明势创投", name: "徐之浩", role: "合伙人",
    sectors: ["AI", "基础设施", "消费科技"],
    url: "https://www.mingshivc.com/index/team",
  },
  {
    firm: "明势创投", name: "黄明明", role: "创始合伙人",
    sectors: [],
    url: "https://www.mingshivc.com/index/team",
  },
  {
    firm: "创新工场", name: "申文超", role: "合伙人",
    sectors: ["人工智能", "硬科技"],
    url: "https://www.chuangxin.com/portfolio/items/shen-wenchao",
  },
  {
    firm: "创新工场", name: "熊昊", role: "合伙人、华南区总经理",
    sectors: ["科技", "高端制造", "物流", "供应链"],
    url: "https://www.chuangxin.com/portfolio/items/xiong-hao2",
  },
  {
    firm: "创新工场", name: "张鹰", role: "合伙人",
    sectors: ["新能源", "可持续发展", "高端制造", "现代物流与供应链", "科技生活"],
    url: "https://www.chuangxin.com/portfolio/items/zhang-ying",
  },
  {
    firm: "创新工场", name: "郎春晖", role: "合伙人",
    sectors: ["消费互联网"],
    url: "https://www.chuangxin.com/portfolio/items/lang-chunhui",
  },
  {
    firm: "创新工场", name: "张丽君", role: "合伙人",
    sectors: ["农业食品科技"],
    url: "https://www.chuangxin.com/portfolio/items/zhang-lijun",
  },
  {
    firm: "创新工场", name: "任博冰", role: "执行董事、前沿科技基金总经理",
    sectors: ["前沿科技"],
    url: "https://www.chuangxin.com/portfolio/items/ren-bobing",
  },
  {
    firm: "创新工场", name: "汪华", role: "管理合伙人",
    sectors: [],
    url: "https://www.chuangxin.com/portfolio/items/wang-hua",
  },
  {
    firm: "创新工场", name: "杨小龙", role: "管理合伙人",
    sectors: [],
    url: "https://www.chuangxin.com/portfolio/items/yang-xiaolong",
  },
  {
    firm: "险峰", name: "陈科屹", role: "创始合伙人",
    sectors: [],
    url: "https://k2vc.com/cn/angel",
  },
  {
    firm: "险峰", name: "赵阳", role: "险峰长青管理合伙人",
    sectors: [],
    url: "https://k2vc.com/cn/angel",
  },
  {
    firm: "真格基金", name: "戴雨森", role: "管理合伙人",
    sectors: ["人工智能"],
    url: "https://www.zhenfund.com/zh/team?category=investment",
  },
  {
    firm: "真格基金", name: "姚方舟", role: "董事总经理",
    sectors: ["前沿科技"],
    url: "https://www.zhenfund.com/zh/team?category=investment",
  },
  {
    firm: "真格基金", name: "秦天一", role: "董事总经理",
    sectors: ["前沿科技", "出海"],
    url: "https://www.zhenfund.com/zh/team?category=investment",
  },
  {
    firm: "真格基金", name: "匡薇", role: "投资总监",
    sectors: ["前沿科技", "应用层创新"],
    url: "https://www.zhenfund.com/zh/team?category=investment",
  },
  {
    firm: "真格基金", name: "王艺妮", role: "投资副总裁",
    sectors: ["半导体", "新能源", "人工智能"],
    url: "https://www.zhenfund.com/zh/team?category=investment",
  },
  {
    firm: "真格基金", name: "何智亮", role: "投资副总裁",
    sectors: ["AI 软件", "AI 硬件"],
    url: "https://www.zhenfund.com/zh/team?category=investment",
  },
  {
    firm: "真格基金", name: "张佳奇", role: "投资经理",
    sectors: ["人工智能", "机器人"],
    url: "https://www.zhenfund.com/zh/team?category=investment",
  },
  {
    firm: "真格基金", name: "方爱之", role: "创始合伙人",
    sectors: [],
    url: "https://www.zhenfund.com/zh/team?category=investment",
  },
  {
    firm: "真格基金", name: "刘元", role: "管理合伙人",
    sectors: [],
    url: "https://www.zhenfund.com/zh/team?category=investment",
  },
  {
    firm: "真格基金", name: "尹乐", role: "合伙人",
    sectors: [],
    url: "https://www.zhenfund.com/zh/team?category=investment",
  },
  {
    firm: "源码资本", name: "常凯斯", role: "投资人（职级未披露）",
    sectors: ["消费", "科技"],
    url: "https://sourcecodecap.com/changkaisi/",
    workEmail: "ks@sourcecodecap.com",
  },
  {
    firm: "源码资本", name: "韩光", role: "投资人（职级未披露）",
    sectors: ["消费"],
    url: "https://sourcecodecap.com/hanguang/",
    workEmail: "hg@sourcecodecap.com",
  },
  {
    firm: "源码资本", name: "王菂", role: "投资人（职级未披露）",
    sectors: ["智能制造", "清洁能源", "科技"],
    url: "https://sourcecodecap.com/wang/",
    workEmail: "wangdi@sourcecodecap.com",
  },
  {
    firm: "源码资本", name: "王星石", role: "投资人（职级未披露）",
    sectors: ["汽车出行", "房产", "电商"],
    url: "https://sourcecodecap.com/wangxingshi/",
    workEmail: "xs@sourcecodecap.com",
  },
  {
    firm: "源码资本", name: "张洵", role: "投资人（职级未披露）",
    sectors: ["先进制造", "芯片", "半导体"],
    url: "https://sourcecodecap.com/zhangxun/",
    workEmail: "zhangxun@sourcecodecap.com",
  },
  {
    firm: "源码资本", name: "曹毅", role: "创始合伙人",
    sectors: [],
    url: "https://sourcecodecap.com/caoyi/",
    workEmail: "cy@sourcecodecap.com",
  },
  {
    firm: "源码资本", name: "张宏江", role: "投资合伙人",
    sectors: [],
    url: "https://sourcecodecap.com/zhanghongjiang/",
  },
  {
    firm: "耀途资本", name: "温廷灿", role: "投资总监",
    sectors: ["人工智能"],
    url: "https://www.glory-ventures.com/team/257.html",
  },
  {
    firm: "耀途资本", name: "于光", role: "董事总经理",
    sectors: ["半导体", "前沿科技"],
    url: "https://www.glory-ventures.com/team/56.html",
  },
  {
    firm: "耀途资本", name: "白宗义", role: "创始合伙人",
    sectors: [],
    url: "https://www.glory-ventures.com/team/40.html",
  },
  {
    firm: "耀途资本", name: "杨光", role: "创始合伙人",
    sectors: [],
    url: "https://www.glory-ventures.com/team/55.html",
  },
  {
    firm: "五源资本", name: "刘芹", role: "创始合伙人",
    sectors: [],
    url: "https://www.5ycap.com/team",
  },
  {
    firm: "五源资本", name: "石建明", role: "创始合伙人",
    sectors: [],
    url: "https://www.5ycap.com/team",
  },
  {
    firm: "五源资本", name: "张斐", role: "合伙人",
    sectors: [],
    url: "https://www.5ycap.com/team",
  },
  {
    firm: "五源资本", name: "袁野", role: "合伙人",
    sectors: [],
    url: "https://www.5ycap.com/team",
  },
  {
    firm: "五源资本", name: "刘凯", role: "合伙人",
    sectors: ["企业服务", "产业升级", "云服务", "大数据", "人工智能"],
    focusSource: "https://www.pedaily.cn/2026investor/4787.shtml",
    url: "https://www.5ycap.com/team",
  },
  {
    firm: "五源资本", name: "孟醒", role: "合伙人",
    sectors: [],
    url: "https://www.5ycap.com/team",
  },
  {
    firm: "五源资本", name: "井绪天", role: "合伙人",
    sectors: [],
    url: "https://www.5ycap.com/team",
  },
  {
    firm: "五源资本", name: "金姜赟", role: "合伙人",
    sectors: [],
    url: "https://www.5ycap.com/team",
  },
  {
    firm: "祥峰投资", name: "郑俊聪", role: "创始人、管理合伙人",
    sectors: [],
    url: "https://www.vertexventures.cn/",
  },
  {
    firm: "祥峰投资", name: "夏志进", role: "管理合伙人",
    sectors: [],
    url: "https://www.vertexventures.cn/",
  },
  {
    firm: "祥峰投资", name: "李伟", role: "执行合伙人",
    sectors: [],
    url: "https://www.vertexventures.cn/",
  },
  {
    firm: "祥峰投资", name: "刘天然", role: "执行合伙人",
    sectors: [],
    url: "https://www.vertexventures.cn/",
  },
  {
    firm: "祥峰投资", name: "袁建伟", role: "投资合伙人",
    sectors: [],
    url: "https://www.vertexventures.cn/",
  },
  {
    firm: "祥峰投资", name: "徐颖", role: "投资合伙人",
    sectors: [],
    url: "https://www.vertexventures.cn/",
  },
  {
    firm: "靖亚资本", name: "何沛", role: "创始合伙人",
    sectors: ["垂直行业 SaaS", "B2B 产业互联网"],
    url: "https://www.emventures.cn/",
  },
  {
    firm: "靖亚资本", name: "骆银银", role: "合伙人",
    sectors: ["软件出海", "跨境电商", "产业数字化", "企业金融科技"],
    url: "https://www.emventures.cn/",
  },
  {
    firm: "靖亚资本", name: "戴成君", role: "董事总经理",
    sectors: ["企业软件", "人力资源", "财税", "远程协作工具"],
    url: "https://www.emventures.cn/",
  },
  {
    firm: "靖亚资本", name: "刘云阶", role: "投资副总裁",
    sectors: ["人工智能", "具身智能", "出海软件", "海外华人创业", "全球电商软件", "跨境金融科技"],
    url: "https://www.emventures.cn/",
  },
  {
    firm: "靖亚资本", name: "胡江月", role: "投资总监",
    sectors: ["AI 智能硬件", "具身智能", "AI 科研", "AI 金融科技", "AI 社交与陪伴"],
    url: "https://www.emventures.cn/",
  },
  {
    firm: "靖亚资本", name: "郑靖伟", role: "创始管理合伙人",
    sectors: [],
    project: { evidence: "comment", name: "物自体科技（Noumena）", relation: "作为早期投资方代表，说明靖亚追加投资的理由",
      url: "https://media.qimingpian.cn/2026/01/15/5a254db535c33069485c282017dd3a2b.html" },
    url: "https://www.emventures.cn/",
  },
  {
    firm: "毅达资本", name: "黄韬", role: "创始合伙人",
    sectors: ["新一代信息技术", "半导体", "集成电路", "电子", "通信", "软件", "互联网", "人工智能", "低空经济", "传媒科技"],
    url: "https://addorcapital.com/team/detail/?id=21",
  },
  {
    firm: "毅达资本", name: "樊利平", role: "创始合伙人",
    sectors: ["智能制造", "新材料", "现代农业"],
    url: "https://addorcapital.com/team/detail/?id=22",
  },
  {
    firm: "毅达资本", name: "史云中", role: "创始合伙人",
    sectors: [],
    url: "https://addorcapital.com/team/detail/?id=20",
  },
  {
    firm: "毅达资本", name: "周春芳", role: "创始合伙人",
    sectors: ["文化产业", "现代服务业", "数字经济"],
    url: "https://www.addorcapital.com/team/detail/?id=19",
  },
  {
    firm: "毅达资本", name: "尤劲柏", role: "董事长、总裁、创始合伙人",
    sectors: [],
    url: "https://www.addorcapital.com/team/detail/?id=17",
  },
];
