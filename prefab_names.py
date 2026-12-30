NAMES = {
    "divingsuithelmet": "标准潜水头盔",
    "combatdivingsuithelmet": "战斗潜水头盔",
    "abyssdivingsuithelmet": "深渊潜水头盔",
    "anechoicdivingsuithelmet": "吸音潜水头盔",
    "clowndivingsuithelmet": "小丑潜水头盔",
    "respawndivingsuithelmet": "一次性潜水头盔",
    "respawndivingsuithelmetpermanent": "橙色潜水头盔",
    "slipsuithelmet": "带鳍潜水头盔",
    "pucsdivingsuithelmet": "PUCS 潜水头盔",
    "hazmatsuithelmet": "防化头盔",
    "suitseal": "潜水服密封圈",
    "suitvalveswitch": "潜水服压力阀开关（SVS）",
    "exosuit_husk": "画皮教徒外骨骼",
    "ruined_exosuit": "破损外骨骼",
    "healthscannerwearable": "健康扫描目镜（HUD）",
    "mcfe_zealot_medic": "狂热者药剂师制服",
    "mcfe_colt_2118": "柯尔特 2118 手枪",
    "uex": "UEX 炸药",
    "op_hatsu": "Hatsu 挂画",
    "op_templars": "圣殿骑士徽记",
    "he-bloodmilkglass": "玻璃杯（“草莓牛奶”）",
    "he-smoothbrainjuiceglass": "玻璃杯（无褶脑汁）",
    "musicitem_shinymall": "音乐《Shiny Mall》",
    "cd_album_grip": "《GRIP》原声 CD",
    "captainscap4": "舰长船形帽",
    "ccape1": "舰长披风 2",
    "ccape2": "舰长披风 1",
    "ccape3": "舰长披风 3",
    "medicalbandolier": "医疗用品背带",
    "maidheadband": "女仆发箍",
    "bdsmsuit": "束缚装（BDSM）",
    "bunnyears": "兔耳发箍",
    "bunnysuit": "兔女郎装",
    "devilmask": "恶魔先生面具",
    "devilcostume": "恶魔先生套装",
    "weeaboo": "武士刀",
    "athame": "仪式匕首",
    "miiafigure": "拉米亚手办",
    "monstergirlbooklocked": "魔物娘图鉴（MGE）",
    "mb_musicplayer_1": "《Alice 2》播放器",
    "mbstatuealice1": "MGQ 爱丽丝雕像",
    "mbstatuealice1des": "MGQ 爱丽丝雕像（已损毁）",
    "mbstatuealice2": "MGQ 小爱丽丝雕像",
    "aks74ucostume": "卡莉娜套装",
    "mp7costume": "MP7 套装",
    "enterable_doora": "可通行门",
    "enterable_doorb": "可通行牢门",
    "enterable_doorc": "可通行洞穴入口",
    "enterable_vent": "通风口",
    "bartenderchair": "调酒师座椅",
    "patrolspawner": "巡逻队生成点",
    "dischargingdock": "电池放电座",
    "ekdockyard_customenvironmenthazard_pump1": "环境水源与排水器",
    "caveplatform": "洞穴平台",
    "de-coldcavernsbackwall": "寒冷洞穴背景墙",
    "de-coldcavernswallhorizontalstraight": "寒冷洞穴横墙",
    "de-coldcavernswallverticalstraight": "寒冷洞穴竖墙",
    "de-crystalcavebackwall": "水晶洞穴背景墙",
    "de-europanridgebackwall": "木卫二海脊背景墙",
    "de-rockcavebackwall": "岩洞背景墙",
    "de-rockcavewallhorizontalstraight": "岩洞横墙",
    "de-rockcavewallverticalstraight": "岩洞竖墙",
    "effect_trigger_shortcircuit": "触发效果 · 短路",
}

for model in ("HK416", "M200", "M45", "RO635", "UMP9", "VSK94"):
    NAMES[f"{model.lower()}ucostume"] = f"{model} 套装"

for index, model in enumerate((4000, 5700, 6600), 1):
    NAMES[f"clowndivingsuit{index}"] = f"小丑潜水服（{model}）"

for index in range(1, 5):
    NAMES[f"christmashat_green{index}"] = f"绿色圣诞帽 {index}"
    NAMES[f"christmashat_red{index}"] = f"红色圣诞帽 {index}"

for size, label in (("small", "小范围"), ("medium", "中范围")):
    NAMES[f"ekdockyard_customenvironmentsounds_rain2{size}"] = f"环境音效 · 小雨 2（{label}）"
    NAMES[f"ekdockyard_customenvironmentsounds_rain3{size}"] = f"环境音效 · 大雨 3（{label}）"

for angle in (5, 15, 25, 35, 55, 70, 80):
    NAMES[f"de-rockcavewallwall{angle}degrees"] = f"岩洞斜墙（{angle}°）"

for key, name, count in (
    ("bioluminescentcaveboulder", "发光洞穴巨石", 5),
    ("bioluminescentcavechunk", "发光洞穴岩块", 4),
    ("bioluminescentplant", "发光植物", 5),
    ("rockcaveboulder", "岩洞巨石", 5),
    ("rockcavechunk", "岩洞石块", 4),
    ("rockcavestalactite", "岩洞钟乳石", 3),
    ("rockcavevent", "岩洞喷口", 2),
    ("crystal", "水晶", 8),
    ("crystalcaveboulder", "水晶洞穴巨石", 5),
    ("crystalcavechunk", "水晶洞穴岩块", 4),
    ("europanridgeboulder", "木卫二海脊巨石", 3),
    ("europanridgechunk", "木卫二海脊岩块", 6),
    ("europanridgeimpsclaw", "木卫二海脊小鬼爪", 2),
    ("europanridgereef", "木卫二海脊礁石", 8),
    ("europanridgetanglebush", "木卫二海脊缠绕灌木", 2),
):
    for index in range(1, count + 1):
        NAMES[f"de-{key}{index}"] = f"{name} {index}"

for effect, name in (("lava", "熔岩"), ("leak_water_large", "大量漏水"), ("leak_water_small", "少量漏水")):
    NAMES[f"effect_{effect}"] = f"持续效果 · {name}"
    NAMES[f"effect_trigger_{effect}"] = f"触发效果 · {name}"

for level, label in (("low", "低"), ("medium", "中"), ("high", "高")):
    NAMES[f"effect_trigger_radiation_{level}"] = f"触发效果 · {label}强度辐射（10 米）"

for key, name in (
    ("bartender", "调酒师"),
    ("crawlers", "爬行者"),
    ("husk", "画皮"),
    ("mudraptors", "泥偶迅猛龙"),
    ("multiwreck", "多艇残骸"),
    ("random", "随机事件"),
):
    NAMES[f"eventtrigger_{key}"] = f"事件触发器 · {name}"

for key, name in (
    ("caver", "穴居者"),
    ("charybdis", "卡律布狄斯"),
    ("chelicerate", "螯肢兽"),
    ("coelanth", "腔棘鱼"),
    ("cthulhu", "克苏鲁"),
    ("deathgill", "死神鳃"),
    ("eel", "鳗鱼"),
    ("epicentrum", "「震源之中」"),
    ("europantrout", "欧罗巴鳟鱼"),
    ("guppy", "孔雀鱼"),
    ("hullfish", "霍尔鱼"),
    ("latcher", "捕钩兽"),
    ("lurker", "潜伏者"),
    ("magmaworm", "熔岩蠕虫"),
    ("muddragon", "泥龙"),
    ("psilotoad", "迷幻蟾"),
    ("riftworm", "裂隙蠕虫"),
    ("rockworm", "岩石蠕虫"),
    ("seaurchin", "海胆"),
    ("shark", "鲨鱼"),
    ("thrasher", "斯拉舍"),
    ("trapper", "捕手蜘蛛"),
    ("trichordate", "三尖虫"),
    ("void", "虚空生物"),
    ("wanderer", "流浪者"),
    ("whale", "鲸"),
):
    NAMES[f"luhe-{key}meatchunk"] = name + "肉块"
    NAMES[f"luhe-raw{key}meat"] = name + "生肉"

NAMES["luhe-crustaceanmeatchunk"] = "甲壳类肉块"
NAMES["luhe-rawcrustaceanmeat"] = "生蟹肉"
