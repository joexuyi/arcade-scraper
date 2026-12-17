# arcade-scraper：街机游戏中文名与资料刮削数据库（FBNeo）

定时从公开数据源刮削、合并，持续维护一份「FBNeo ROM 代号 → 中文游戏名」数据库，
供 iOS 街机模拟器 App（arcade-ios）在导入游戏后自动显示中文名，并可拉取更新。

本仓库只包含**公开元数据和代码**（游戏名称、年份、厂商等目录信息），
不包含任何 ROM、BIOS 或其他版权素材。

## 产出数据

| 文件 | 内容 |
| --- | --- |
| `data/game_names_zh.json` | `{短名: 中文名}`，如 `{"mslugx": "合金弹头X", "kof97": "拳皇97"}` |
| `data/game_meta.json` | `{短名: {"en": 英文全名, "year": 年份, "maker": 厂商}}`，字段缺失时省略 |

合并规则：

- **知名译名优先**：人工整理的对照表覆盖老列表的同名条目。
- **克隆继承**：FBNeo 清单里标了 `cloneof` 的克隆版本若没有自己的中文名，
  继承母版的中文名（克隆与母版是同一个游戏，只是地区/版本不同）。
- 只保留 FBNeo 官方清单里实际存在的短名。

## 数据来源与许可

1. **FBNeo 官方 ROM 清单**（基准：短名 / 英文全名 / 年份 / 厂商 / 克隆关系）
   - `FinalBurn Neo (ClrMame Pro XML, Arcade only).dat`，出自 FBNeo 官方仓库 dats 目录，
     libretro-database 收录的是同一份清单。
   - https://github.com/libretro/FBNeo/tree/master/dats
2. **NesStation — ArcadeTitleMapper**（中文名，优先来源）
   - 人工整理的街机中文名对照表，采用大陆玩家最熟悉的译名。
   - https://github.com/afeimod/NesStation （MIT License）
3. **NJEMU — zipnamech1 中文名列表**（中文名，补齐来源）
   - WinKawaks 时代流传的简体中文名列表，覆盖 NeoGeo / CPS1 / CPS2。
   - https://github.com/phoe-nix/NJEMU/tree/master/data/zipname

游戏名称、年份、厂商属于事实性目录信息；各来源自身的许可见其仓库。

## 自动更新（GitHub Actions）

仓库配有定时工作流（`.github/workflows/scrape.yml`，经 GitHub 网页端维护）：

- **每周一**自动运行一次 `scraper.py`，数据有变化时自动提交回 `main`，
  并把 `game_names_zh.json`、`game_meta.json` 作为附件发布到 Release（tag `data-latest`）。
- 也可在 Actions 页面**手动触发**（workflow_dispatch）。

## App 如何拉取

- 最新数据（Release 直链，免登录）：
  - `https://github.com/joexuyi/arcade-scraper/releases/latest/download/game_names_zh.json`
  - `https://github.com/joexuyi/arcade-scraper/releases/latest/download/game_meta.json`
- 或直接读仓库 `main` 分支的同名文件：
  - `https://raw.githubusercontent.com/joexuyi/arcade-scraper/main/data/game_names_zh.json`

## 本地运行

```bash
pip install -r requirements.txt   # 可选；没有 requests 时脚本自动降级用 urllib
python3 scraper.py
```

跑完会打印基准总数、中文覆盖数与覆盖率，并覆盖写出 `data/` 下两份 JSON。
脚本是幂等的：上游数据不变时，重复运行产出逐字节一致。
