"""按审校结论改德语列。每条都在注释里写了依据，改错的可以单条回退。"""

from __future__ import annotations

import csv
import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
GLOSSARY = PROJECT_ROOT / "resources" / "cleaned" / "glossary.json"
CHANGELOG = PROJECT_ROOT / "resources" / "cleaned" / "glossary_de_fixes.csv"

# zh-CN -> 新的德语。只收「两家审校模型 + 在线翻译/真实用法」里至少两方支持的那部分。
FIXES = {
    "可调节扣带": "Verstellbare Bänder",          # Riemen 指皮带，不是假发调节带
    "大波浪": "Body Wave",                        # 德语发廊直接用英文款式名
    "发旋区": "Oberkopf- und Wirbelbereich",      # Krone 在德语不是头顶
    "深波浪": "Deep Wave",                        # 同上，Tiefwelle 是海况词
    "碎发定型膏": "Edge-Control-Gel",             # Kantenkontrolle 是边缘质检
    "边缘修饰粉": "Edge-Control-Puder",
    "头发阴影粉": "Haarschattenpuder",            # Haarpuder 是蓬松粉
    "稀疏": "Haarausdünnung",                    # Verdünnung 是兑水稀释
    "耐热纤维": "Hitzebeständige Faser",          # hitzefreundlich 不是德语词
    "倒钩植发": "Hakenknüpfung",                  # Ventilation 是通风，植发是 knüpfen
    "说明 / 指示": "Anweisungen / Hinweise",      # Indikation 是医学适应症
    "维护护理服务": "Pflegetermin",               # Wartungstermin 是设备检修
    "柔黑色": "Off Black",                        # 色号名沿用行业写法
    "重新贴胶": "Klebebandwechsel",               # 特指换胶带
    "重新贴胶服务": "Klebebandwechsel-Service",
    "回发": "Umschlaghaare",                      # Rückhaar 易理解成后脑勺的头发
    "鳞片": "Schuppenschicht",                    # Schuppen 单用是头皮屑
    "扇形边缘": "Bogenkante",                     # Muschelkante 是扇贝边直译
    "缝制的": "Genäht / Vernäht",                 # gestickt 是刺绣
    "光泽感": "Glanz / Schimmer",                 # Lüster 是吊灯
    "返短发过多": "Zu viele kurze Umschlaghaare",
    "单根头发": "Einzelnes Haar",                 # Haarsträhne 是一缕
    "皮肤丝绸底": "Skin-Seidenbasis",
    "发卡固定": "Snap-Clip",
    "弹性卷度": "Federnde Locke",
    "V型环结": "V-Loop-Technik",                  # 与业务文件里 V针 的叫法保持一致
    "手织植发": "Handgeknüpftes Haar",
    "缝发线": "Nähgarn",                          # Webfaden 是织机纬线
    # 第二轮：飞书新并入的 72 条里审出来的
    "平直后脑": "Flach nach hinten gekämmt",       # Flacher Hinterkopf 是头型扁，不是梳向
    "左微分": "Leichter Linksscheitel",            # Bruch 是断裂
    "右微分": "Leichter Rechtsscheitel",
    "扣法": "Knüpfart",                            # Haarknoten 是发髻
    "单蕾丝": "Monofilament-Lace",                 # 单 = Mono，不该再译成 Einfaches
    "反面边": "Unterknüpftes Randhaar",
    "扇形发际线": "Wellenförmiger Haaransatz",      # gezackt 是锯齿，扇形是圆弧
    "勾扣技术": "Knüpftechnik",                    # Ventilation 是通风
    # 第三轮：perplexity/sonar 带联网检索逐条核，证据明确的这些
    "增加发量": "mehr Volumen",                     # 德语原文：um mehr Volumen zu schaffen
    "胶残留": "Kleberückstände",                    # Kleberückstände 是网页原词
    "清洁": "Reinigung",                            # 原先是形容词 Sauber
    "前部": "Vorderkopf",                           # am Vorderkopf 是行业说法
    "全头用量": "Vollkopf",
    "混合发假发": "Mischhaarperücke",                # Mischhaarperücken 是网页原词
    "高级假发制作课程": "Perückenseminar für Fortgeschrittene",
    "全周结构": "Rundumkonstruktion",
    "角蛋白接头开裂": "Riss im Keratin-Bond",
    "上提的发际线": "zurückgezogener Haaransatz",     # 网页用 zurückgezogen，不用 angehoben
    "恢复/修复": "Wiederherstellung",
    "修复 / 重塑": "Reparatur / Aufarbeitung",
    "硅胶内衬环": "Microringe mit Silikon",
    "假发缝制固定": "Perücke einnähen",
    "非永久性假发": "Nicht-permanentes Haarsystem",
    # 这两条把上一轮改反了：德语假发厂的原文用的是 Rückhaare（"umgelegte
    # Haarenden, sogenannte Rückhaare oder Bärte"），比模型判断可靠，改回来。
    "回发": "Rückhaare",
    "返短发过多": "Zu viele kurze Rückhaare",
}


def main() -> None:
    entries = json.loads(GLOSSARY.read_text(encoding="utf-8"))
    changed = []
    for entry in entries:
        zh = (entry.get("zh-CN") or "").strip()
        new = FIXES.get(zh)
        if not new or entry.get("de") == new:
            continue
        if entry.get("de_source") not in {None, "machine", "machine_verified"}:
            continue  # 业务人工给的译法不动
        changed.append(
            {
                "zh": zh,
                "en": entry.get("en", ""),
                "old_de": entry.get("de", ""),
                "new_de": new,
            }
        )
        entry["de"] = new
        entry["de_source"] = "machine_verified"

    GLOSSARY.write_text(json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8")
    with CHANGELOG.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["zh", "en", "old_de", "new_de"])
        writer.writeheader()
        writer.writerows(changed)
    print(json.dumps({"changed": len(changed), "changelog": str(CHANGELOG)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
