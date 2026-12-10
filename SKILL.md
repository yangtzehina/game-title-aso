---
name: game-title-aso
description: 为手游、微信小游戏、抖音小游戏和 TapTap 游戏进行起名选词、ASO/SEO 自然搜索需求初筛、跨平台撞名排查与主副标题量化打分。当用户提到游戏起名、取名、改名、测名、小游戏起名、TapTap/微信/抖音 ASO、关键词选词、搜索流量评估、撞名检测、或“主名+副标题”对比时使用。Use whenever users brainstorm game titles, check TapTap/App Store/Steam name collisions, evaluate Chinese search demand, or score Main+Subtitle combinations.
---

# Game Title ASO (`game-title-aso`)

零第三方依赖（仅 Python 3.11+ 标准库）的国产游戏/小游戏起名 SEO/ASO 初筛与撞名排查工作流。支持对话式自动拆词执行，也可脱离 AI 作为独立命令行运行。

## 执行工作流

### 1. 拆解两列词根与手动备选名
向用户提取（或根据游戏玩法主动提议）三类输入：
- **卖点词根 (`--selling`)**：题材/奇观/爽点/泛搜词（如 `反重力/失重/摩天/高空/开放世界/超跑`，或修仙题材的 `御剑/凡人/挂机/摸鱼`）。
- **品类词根 (`--genres`)**：玩家主动搜索的核心尾词（如 `飞车/赛车/飙车/竞速/狂飙` 或 `割草/塔防/合成/肉鸽`）。
- **手动备选与副标题 (`--extra` / `--subtitles`)**：用户已有备选名（含英文名）及拟搭配的动作奇观/SEO长尾副标题。

> 平台字符与流量规则详见 [references/platform-rules.md](references/platform-rules.md)。

### 2. 调用内置 CLI 采集真实公开数据
在 skill 目录或用户工作区执行 `scripts/aso_screen.py`：

```bash
python3 scripts/aso_screen.py \
  --selling "<卖点词1/卖点词2/...>" \
  --genres "<品类词1/品类词2/...>" \
  --extra "<手动备选1,手动备选2>" \
  --subtitles "<副标题1/副标题2/...>" \
  --output-dir ./output \
  --top 15
```

- 仅测特定预设时可直接传 `--preset presets/flying_car_traffic.json`。
- 极速模式（跳过 360/Bing 网页检索，仅查联想词+商店）加 `--skip-web`。
- 需要忽略 24 小时本地缓存时加 `--no-cache`。

### 3. 解读结果并给出可落地定名建议
读取 `./output/latest_report.md`（必要时查看 `latest_report.csv` / `latest_subtitles.csv`）后，向用户重点汇报：
1. **已有备选名体检**：先点评用户手头原有的名字，指出是缺少品类大词、被非游戏大 IP 遮蔽，还是存在 TapTap/App Store/小游戏站精确撞名。
2. **风险等级与 Top 蓝海主名**：
   - `CLEAR`：无精准撞名、无强干扰，优先推荐作主名。
   - `CAUTION`：无同名，但含同词根大作、跨品类同前缀或纯英文中文搜门槛高。
   - `RISKY` / `TAKEN`：已存在同名/高相似竞品或大热影视剧遮蔽，建议避开或仅作副标题词位。
3. **主名 + 副标题互补策略**：
   - **主名**选 `CLEAR` 蓝海且含高频品类词的 4–6 字中文名，保证回搜精准与品类入场券；
   - **副标题**负责补齐主名未覆盖的高搜热词（如 `开放世界`、`超跑`、`特技`）与 0.5 秒动作奇观，避免主副标题重复用词浪费索引。

### 4. 引导用户回灌「微信指数 / 巨量算数」实测权重
本工具遵循安全规范，**不硬爬需要登录或验证码的微信指数、巨量算数与百度网页搜索**。
引导用户打开生成的 `./output/latest_index_template.csv`，填入选定词根在微信小程序「微信指数」和网页端「巨量算数」查到的真实数值与近 30 天涨幅后，执行以下命令复用缓存秒级重算：

```bash
python3 scripts/aso_screen.py \
  --selling "..." --genres "..." \
  --index-file ./output/latest_index_template.csv \
  --output-dir ./output
```
