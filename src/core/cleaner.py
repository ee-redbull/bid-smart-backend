"""标题清洗 + 关键词提取 — 去掉机构名/地理位置，只留项目类型/设备名。"""
from __future__ import annotations

import re
from typing import Optional

STOP_WORDS = {"项目", "采购", "公告", "中标", "关于", "单位", "结果", "结果公告", "采购项目", "招标", "服务", "本级"}

GENERIC_INSTITUTION_SUFFIX = [
    "人民医院", "中医院", "医院", "附属医院", "中心医院", "第三医院", "第二医院", "第一医院",
    "总医院", "妇保院", "保健院", "卫生院", "医院分", "院区", "分院", "总院",
    "中心", "人民医院总院", "医疗中心", "医院总部", "医疗集团",
    "大学", "学院", "中学", "小学", "学校", "总校", "分校",
    "公司", "集团", "有限公司", "有限责任公司",
    "办公室", "委员会", "管理局", "中心部", "站", "所",
    "医科大学", "医学院", "附属中学", "附中", "附小",
]

GEO_TOKENS = [
    "南昌市", "赣州市", "九江市", "上饶市", "吉安市", "宜春市", "抚州市", "萍乡市",
    "新余市", "鹰潭市", "景德镇市", "省本级", "市级", "区级", "县级",
    "市本级", "省直", "市直",
]


def clean_title_for_match(title: Optional[str], purchaser: Optional[str]) -> str:
    """去掉主体机构词 + 城市，只留项目类型/设备/服务名。"""
    if not title:
        return ""
    text = title

    text = re.sub(r"[\[【][^\]】]*[\]】]", " ", text)

    if purchaser:
        text = text.replace(purchaser, " ")
        for sfx in [
            "附属医院", "人民医院", "中医院", "医院", "总医院", "卫生院",
            "中心医院", "第一医院", "第二医院", "第三医院", "中心",
            "医疗中心", "医疗集团", "医院总院", "院区", "分院", "总院",
            "附属中学", "附中", "大学", "学院", "中学", "小学", "学校",
            "公司", "集团", "委员会", "办公室", "管理局",
        ]:
            text = text.replace(sfx, " ")

    for geo in GEO_TOKENS:
        text = text.replace(geo, " ")

    text = re.sub(r"[一-龥]{2,5}(?:县|区|市|镇|乡|街道|路|街)", " ", text)
    for sfx in GENERIC_INSTITUTION_SUFFIX:
        text = re.sub(r"[一-龥]{2,10}" + sfx, " ", text)

    text = re.sub(r"第[一二三四五六七八九十]+", " ", text)
    text = re.sub(r"[一二三四五六七八九十]+院区?", " ", text)
    text = re.sub(r"[一二三四五六七八九十]+分院", " ", text)

    for kw in [
        "关于", "采购", "项目", "招标", "公告", "中标", "结果", "公示",
        "补遗", "答疑", "澄清", "变更", "终止", "流标", "废标", "单位",
        "合同", "签订", "请投标", "及时下载", "发布", "文件",
    ]:
        text = text.replace(kw, " ")

    text = re.sub(r"[A-Za-z]*\d{3,}[\-\dA-Za-z]*", " ", text)
    text = re.sub(r"\d+", " ", text)
    text = re.sub(r"[()（）【】\[\]]", " ", text)

    return re.sub(r"\s+", " ", text).strip()


def extract_item_keywords(cleaned: str, limit: int = 5) -> list[str]:
    """从清洗后文本提取 n-gram 关键词，优先取长词。"""
    if not cleaned or len(cleaned) < 2:
        return []

    seen: set[str] = set()
    out: list[str] = []

    for n in [6, 5, 4, 3, 2]:
        for i in range(len(cleaned) - n, -1, -1):
            w = cleaned[i : i + n]
            if not re.match(r"^[一-龥]+$", w):
                continue
            if w in seen:
                continue
            skip = False
            for ex in seen:
                if w in ex or ex in w:
                    if len(w) < len(ex):
                        skip = True
                    break
            if skip:
                continue
            seen.add(w)
            out.append(w)
            if len(out) >= limit:
                return out

    return out


def extract_ngram_keywords(title: Optional[str], purchaser: Optional[str], city: Optional[str]) -> list[str]:
    """从原始标题提取 n-gram 关键词（供 CleanStep / 匹配使用）。"""
    if not title:
        return []

    text = title.replace("[", " ").replace("]", " ").replace("（", " ").replace("）", " ")
    if purchaser:
        for suffix in ["", "院", "医院", "中医院", "中心", "总医院", "卫生院", "附属医院"]:
            short = purchaser + suffix
            if short in text:
                text = text.replace(short, " ")
    if city:
        for name in [city, city + "市", city + "本级", city.replace("市", "") + "市本级"]:
            if name in text:
                text = text.replace(name, " ")

    seen: set[str] = set()
    words: list[str] = []
    for n in [4, 3, 2]:
        for i in range(len(text) - n + 1):
            w = text[i : i + n]
            if not re.match(r"^[一-龥]+$", w) or w in seen or w in STOP_WORDS or len(w) < 2:
                continue
            seen.add(w)
            words.append(w)
            if len(words) >= 8:
                break
        if len(words) >= 8:
            break
    return words
