#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
街机游戏资料刮削器（FBNeo）

从公开数据源合并生成两份数据库，供 iOS 街机模拟器 App 拉取更新：

  data/game_names_zh.json : {ROM 短名: 中文游戏名}
  data/game_meta.json     : {ROM 短名: {"en": 英文全名, "year": 年份, "maker": 厂商}}

数据源（见 SOURCES）：
  1. FBNeo 官方 ROM 清单（ClrMame Pro XML dat，libretro-database 收录同一份）
     —— 提供基准清单：全部短名 + 英文全名 + 年份 + 厂商 + 克隆关系。
  2. NesStation 的 ArcadeTitleMapper（MIT 许可）—— 人工整理的中文名，
     采用大陆玩家最熟悉的译名，优先级最高。
  3. NJEMU 的 zipnamech1 中文名列表（WinKawaks 时代流传的简体中文列表）
     —— 补齐 NeoGeo / CPS1 / CPS2 的覆盖，优先级次之。

合并规则：
  - 知名译名优先：来源 2 覆盖来源 3 的同名条目。
  - 克隆继承：dat 中标了 cloneof 的克隆版本若自己没有中文名，
    继承母版（parent）的中文名（街机克隆与母版是同一个游戏）。
  - 只保留基准清单里存在的短名，保证与 FBNeo 实际可运行的游戏对齐。

脚本幂等：同样的上游数据重复运行产出完全一致（输出按键排序）。
只依赖标准库；若环境装有 requests 则用它下载，否则降级 urllib。
"""

import io
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

SOURCES = {
    # FBNeo 官方 dat（libretro-database 的 README 亦指向此文件，为同一份清单）
    "fbneo_dat": (
        "https://raw.githubusercontent.com/libretro/FBNeo/master/dats/"
        "FinalBurn%20Neo%20(ClrMame%20Pro%20XML%2C%20Arcade%20only).dat"
    ),
    # 中文名来源 A（优先）：NesStation ArcadeTitleMapper.kt（MIT）
    "nesstation_mapper": (
        "https://raw.githubusercontent.com/afeimod/NesStation/master/"
        "app/src/main/java/com/nesstation/app/core/storage/ArcadeTitleMapper.kt"
    ),
    # 中文名来源 B（补齐）：NJEMU zipnamech1.*（简体中文名列表）
    "njemu_zipname": [
        "https://raw.githubusercontent.com/phoe-nix/NJEMU/master/data/zipname/zipnamech1.cps1",
        "https://raw.githubusercontent.com/phoe-nix/NJEMU/master/data/zipname/zipnamech1.cps2",
        "https://raw.githubusercontent.com/phoe-nix/NJEMU/master/data/zipname/zipnamech1.mvs",
    ],
}

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"

UA = {"User-Agent": "arcade-scraper/1.0 (+https://github.com/joexuyi/arcade-scraper)"}


def fetch_bytes(url: str) -> bytes:
    """下载 URL 内容：优先 requests，缺失时降级 urllib。"""
    try:
        import requests  # type: ignore

        resp = requests.get(url, headers=UA, timeout=120)
        resp.raise_for_status()
        return resp.content
    except ImportError:
        from urllib.request import Request, urlopen

        req = Request(url, headers=UA)
        with urlopen(req, timeout=120) as resp:  # noqa: S310 - 固定白名单 URL
            return resp.read()


def decode_text(raw: bytes) -> str:
    """老中文列表多为 GBK 编码：先试 UTF-8，失败回退 GBK。"""
    for enc in ("utf-8-sig", "gb18030"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


# ---------------------------------------------------------------- dat 基准清单

def parse_fbneo_dat(raw: bytes):
    """解析 ClrMame Pro XML dat，返回 (meta, cloneof)：
    meta:    {短名: {"en":..., "year":..., "maker":...}}（空字段省略）
    cloneof: {克隆短名: 母版短名}
    """
    root = ET.fromstring(raw)
    meta, cloneof = {}, {}
    for game in root.iter("game"):
        name = (game.get("name") or "").strip().lower()
        if not name:
            continue
        entry = {}
        desc = game.findtext("description")
        if desc and desc.strip():
            entry["en"] = desc.strip()
        year = game.findtext("year")
        if year and year.strip() and year.strip() != "????":
            entry["year"] = year.strip()
        maker = game.findtext("manufacturer")
        if maker and maker.strip():
            entry["maker"] = maker.strip()
        meta[name] = entry
        parent = (game.get("cloneof") or "").strip().lower()
        if parent:
            cloneof[name] = parent
    return meta, cloneof


# ---------------------------------------------------------------- 中文名来源

_CJK = re.compile(r"[\u4e00-\u9fff]")
_PAREN = re.compile(r"[\(（][^\(\)（）]*[\)）]")
_ASCII_SUFFIX = re.compile(r"\s+-\s+[ -~]+$")


def clean_zh_name(name: str) -> str:
    """清洗中文名：去掉括号注释（如 (NGM-2500)）、尾部纯英文副标题、多余空白。"""
    name = _PAREN.sub("", name)
    name = name.strip()
    # 形如「恐龙快打 - Cadillacs and Dinosaurs」：尾部是纯 ASCII 且前面含中文时去掉
    m = _ASCII_SUFFIX.search(name)
    if m and _CJK.search(name[: m.start()]):
        name = name[: m.start()].strip()
    name = re.sub(r"\s+", " ", name)
    return name.strip(" -")


def parse_nesstation(raw: bytes):
    """解析 ArcadeTitleMapper.kt 中的 "短名" to "中文名" 条目。"""
    text = raw.decode("utf-8", errors="replace")
    out = {}
    for key, val in re.findall(r'"([a-z0-9_\-]+)"\s+to\s+"([^"]+)"', text):
        key = key.strip().lower()
        val = clean_zh_name(val)
        if key and val and _CJK.search(val):
            out.setdefault(key, val)
    return out


def parse_njemu(raw: bytes):
    """解析 zipnamech1.* : 每行「短名,中文名,标记...」。"""
    text = decode_text(raw)
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or "," not in line:
            continue
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 2:
            continue
        key, val = parts[0].lower(), clean_zh_name(parts[1])
        if key and val and _CJK.search(val):
            out.setdefault(key, val)
    return out


# ---------------------------------------------------------------- 主流程

def main() -> int:
    print("== 下载 FBNeo 官方 dat 清单 ==")
    meta, cloneof = parse_fbneo_dat(fetch_bytes(SOURCES["fbneo_dat"]))
    print(f"基准清单：{len(meta)} 个游戏（含克隆 {len(cloneof)} 个）")

    print("== 下载中文名来源 ==")
    zh_a = parse_nesstation(fetch_bytes(SOURCES["nesstation_mapper"]))
    print(f"NesStation 对照表：{len(zh_a)} 条")
    zh_b = {}
    for url in SOURCES["njemu_zipname"]:
        part = parse_njemu(fetch_bytes(url))
        for k, v in part.items():
            zh_b.setdefault(k, v)
        print(f"NJEMU {url.rsplit('/', 1)[-1]}：{len(part)} 条")
    print(f"NJEMU 合计：{len(zh_b)} 条")

    # 合并：B 先铺底，A（知名译名）覆盖；只保留基准清单里有的短名
    merged = {}
    for src in (zh_b, zh_a):
        for k, v in src.items():
            if k in meta:
                merged[k] = v
    direct = len(merged)

    # 克隆继承母版中文名（母版也可能是克隆，循环到收敛）
    changed = True
    while changed:
        changed = False
        for child, parent in cloneof.items():
            if child not in merged and parent in merged:
                merged[child] = merged[parent]
                changed = True
    inherited = len(merged) - direct

    # 与已有数据合并（只增不减）：仓库里的 game_names_zh.json 可能包含
    # 其他来源（如 FBNeo 官方中文游戏列表，覆盖更广）或人工修订的条目，
    # 本次刮削结果只覆盖同名键、补齐新键，绝不删除既有条目，
    # 防止定时重跑把数据越跑越少（2026-12-17 首版合并 8636 条的教训）。
    names_path = DATA_DIR / "game_names_zh.json"
    if names_path.exists():
        try:
            with io.open(names_path, encoding="utf-8") as f:
                existing = json.load(f)
            kept = 0
            for k, v in existing.items():
                if k not in merged:
                    merged[k] = v
                    kept += 1
            print(f"合并已有数据：保留未覆盖条目 {kept} 条，合并后共 {len(merged)} 条")
        except Exception as e:
            print(f"警告：已有 game_names_zh.json 读取失败（{e}），按本次结果写出")

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    meta_path = DATA_DIR / "game_meta.json"
    with io.open(names_path, "w", encoding="utf-8") as f:
        json.dump(merged, f, ensure_ascii=False, sort_keys=True, indent=1)
        f.write("\n")
    with io.open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, sort_keys=True, indent=1)
        f.write("\n")

    total = len(meta)
    covered = len(merged)
    print("== 完成 ==")
    print(f"基准总数：{total}")
    print(f"中文覆盖：{covered}（直接命中 {direct} + 克隆继承 {inherited}）")
    print(f"覆盖率：{covered / total * 100:.1f}%")
    for probe in ("mslugx", "kof97", "dino"):
        print(f"抽查 {probe} = {merged.get(probe, '（未覆盖）')}")
    print(f"已写入 {names_path}")
    print(f"已写入 {meta_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
