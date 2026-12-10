# game-title-aso

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-zero%20(stdlib%20only)-brightgreen.svg)](#)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)
[![Agent Skill](https://img.shields.io/badge/Agent%20Skill-Antigravity%20%7C%20Claude%20%7C%20Cursor%20%7C%20Codex-purple.svg)](SKILL.md)

**零第三方依赖的国产游戏 / 小游戏起名 ASO & SEO 初筛 CLI + AI Agent Skill**  
面向 **TapTap / 微信小游戏 / 抖音小游戏** 的起名选词、公开下拉联想需求探测、跨平台精确撞名排查、微信指数/巨量算数权重回灌与「主名 + 副标题」量化打分工具。

> Zero-dependency Python 3.11+ CLI & cross-agent Skill (`SKILL.md`) for Chinese game & mini-game ASO/SEO title screening across **TapTap**, **WeChat Mini Games**, and **Douyin Mini Games**.

---

## 1. 30 秒看懂产出效果

输入两列词根（例如「卖点词根」×「品类词根」），一条命令即可输出**主名推荐榜 + 避坑清单 + 副标题打分榜 + 微信指数回灌模板**：

```text
=== 游戏起名 ASO/SEO 初筛结果 (共评估 71 个候选名，展示 Top 5) ===
排名   候选名           来源          综合    需求    避撞    规范  风险       主要碰撞/诊断
--------------------------------------------------------------------------------------------------------
1    失重赛车         矩阵组合  97.7  93.5 100.0 100.0  CLEAR    TapTap/应用商店/全网精确检索均未见明显撞名
2    反重力飞车       矩阵组合  97.4  95.7  97.6 100.0  CLEAR    TapTap/应用商店/全网精确检索均未见明显撞名
3    凌空飙车         矩阵组合  96.7  90.5 100.0 100.0  CLEAR    TapTap/应用商店/全网精确检索均未见明显撞名
4    凌空赛车         矩阵组合  96.7  90.5 100.0 100.0  CLEAR    TapTap/应用商店/全网精确检索均未见明显撞名
5    失重飞车         矩阵组合  95.3  93.5  94.6 100.0  CLEAR    TapTap含同词根大作: 失重 (root_match, 关注18, 热度5)

=== 「主名 + 副标题」量化推荐 Top 5 (共评估 91 组) ===
排名   完整游戏名                       风格          综合    底座    增量    奇观    长    净  增量覆盖热词
------------------------------------------------------------------------------------------------------------
1    失重赛车：都市超跑自由驾驶       SEO长尾   96.0  97.7  88.9  98.0  100  100  自由驾驶/超跑/都市
2    反重力飞车：都市超跑自由驾驶     SEO长尾   95.9  97.4  88.9  98.0  100  100  自由驾驶/超跑/都市
3    失重赛车：高空大回环飞跃         动作奇观  95.9  97.7  88.5  98.0  100  100  大回环/飞跃/高空
4    反重力飞车：高空大回环飞跃       动作奇观  95.8  97.4  88.5  98.0  100  100  大回环/飞跃/高空
5    失重赛车：开放世界超跑特技       SEO长尾   95.6  97.7  95.2  88.0  100  100  开放世界/超跑/特技
```

### 工作流架构

```mermaid
flowchart LR
    A["输入：卖点词 × 品类词 + 手动备选 + 副标题"] --> B["公开联想采集（百度/必应/360/B站）"]
    A --> C["跨平台撞名排查（TapTap/AppStore/Steam/360/Bing）"]
    D["可选：微信指数/巨量算数实测 CSV (--index-file)"] --> E["量化评分与平台规范 Linter"]
    B --> E
    C --> E
    E --> F["产出：Markdown 报告 + UTF-8-SIG CSV + 副标题榜 + 回灌模板"]
```

---

## 2. 解决什么问题（& 明确能力边界）

立项和改名阶段最容易踩三个坑：**没搜量（起完名玩家搜不到）**、**撞大作/小游戏占坑（被截胡）**、**主副标题堆砌或重复词浪费**。

- **这个工具能帮你自动完成的事**：
  1. **词根组合矩阵**：输入卖点词与品类词自动生成笛卡尔积，并合并你的手动备选名（支持中英文）。
  2. **真实玩家搜词意图探测**：自动给词根拼接 `游戏` / `小游戏` 查百度、必应、360、B站下拉联想，排除电影/小说/新闻干扰，并过滤 360 联想的合成模板词（`官网`/`下载`）避免假阳性。
  3. **跨平台撞名与非游戏 IP 遮蔽排查**：同时查 **TapTap**（精准同名、强包含、同品类相似竞品、跨品类前缀与关注度压制）、**App Store CN**、**Steam CN** 以及 **360 / Bing CN 精确短语**（抓 4399/7k7k/九游/豌豆荚/小米游戏中心占坑与电影热梗遮蔽）。
  4. **小游戏起名规范 Linter + 主副标题 5 维打分**：校验中文 4–6 字黄金长度、特殊字符限制、重复词浪费、IP 黑名单与审核敏感词。
- **能力边界（为什么不硬爬微信指数 / 巨量算数）**：
  - 微信指数与巨量算数受强登录与验证码保护，本工具**绝不硬爬或绕过验证**；
  - 改为通过下拉联想做首轮免费定性估算，同时自动导出填报模板 `latest_index_template.csv`，你花 2 分钟查完真实指数填入后，用 `--index-file` 秒级重算最终排名。

---

## 3. 两种使用方式（分角色快速上手）

### 方式一：作为 AI Agent Skill 使用（推荐给策划 / 运营 / AI 助手用户）

本项目是标准的跨 Agent Skill（包含 [SKILL.md](SKILL.md)、[scripts/aso_screen.py](scripts/aso_screen.py)、[references/platform-rules.md](references/platform-rules.md)），兼容 **Antigravity / Claude Code / Cursor / Codex / Gemini CLI**：

```bash
# 安装到全局 skills 目录（按所用工具选择其一，或同时软链接）
git clone https://github.com/yangtzehina/game-title-aso.git ~/.agents/skills/game-title-aso
```

安装后直接在对话里提问，AI 会自动帮你拆词根、调本地 Python CLI 抓真实数据并给出定名决策：
- > “帮我用 `game-title-aso` 给一款【3D 开放世界高空飞车】游戏做微信小游戏 / TapTap 起名初筛，对比下 `反重力狂飙` 和 `Zero-G Rush`。”
- > “我想做一款【上班摸鱼修仙割草】微信小游戏，帮我拆一组卖点词根和品类词根跑下撞名，再测 5 条副标题。”

---

### 方式二：作为独立 Python CLI 使用（Python >= 3.11，零第三方依赖）

#### 安装

```bash
# 方式 A：克隆仓库直接运行（无需安装任何包）
git clone https://github.com/yangtzehina/game-title-aso.git
cd game-title-aso

# 方式 B：用 pipx 安装成全局命令 game-title-aso / aso-screen
pipx install git+https://github.com/yangtzehina/game-title-aso.git
```

#### 运行示例

**1）运行内置高自然搜索预设（含 14×5 矩阵 + 13 条副标题交叉打分）：**

```bash
python3 scripts/aso_screen.py --preset presets/flying_car_traffic.json --top 15
```

**2）自定义任意题材（例如修仙割草小游戏）：**

```bash
python3 scripts/aso_screen.py \
  --selling "御剑/摸鱼/凡人/挂机/山海" \
  --genres "修仙/割草/塔防/肉鸽" \
  --extra "摸鱼修仙传,Idle Sword" \
  --subtitles "开局一把飞剑/上班挂机自动渡劫/割草爽游不肝不氪" \
  --top 15
```

**3）极速模式（跳过 360/Bing 网页检索，仅查联想词与 TapTap/App Store/Steam）：**

```bash
python3 scripts/aso_screen.py --selling "反重力/失重/摩天" --genres "飞车/狂飙/赛车" --skip-web
```

*(若通过 `pipx` 安装，可将上述 `python3 scripts/aso_screen.py` 直接替换为 `game-title-aso`。)*

---

## 4. 微信指数 / 巨量算数实测权重回灌指南

每次运行都会在 `output/` 下自动生成 **`latest_index_template.csv`**（已按本次词根列好并附带当前下拉估算分）。

1. 打开微信小程序「微信指数」与网页端「巨量算数」，查询核心词根最近 30 天搜索指数与涨幅，填入表格（留空的行会自动保留下拉估算分）：

   | 词根 | 类型 | 当前下拉估算分 | 微信指数 | 巨量算数 | 近30天涨幅% | 备注 |
   |---|---|---:|---|---|---|------|
   | 飞车 | 品类词 | 100.0 | `1200万` | `850万` | `+12%` | 支持中文单位万/亿 |
   | 飙车 | 品类词 | 100.0 | `320万` | `410万` | `+25%` | 涨幅会额外加权 |
   | 开放世界 | 卖点词 | 100.0 | `650万` | `540万` | `+45%` | GTA热度溢出词 |
   | 失重 | 卖点词 | 74.0 | `62万` | `40万` | `+5%` | — |

   > 完整填写范例见 [presets/index_weights_example.csv](presets/index_weights_example.csv)；同时支持 `.json` 格式导入，数值支持 `1200万`、`1.5亿`、`85k`、`12,345` 等写法。

2. 执行回灌命令（自动复用 `.cache/` 24h 本地缓存，约 1 秒完成重算）：

   ```bash
   python3 scripts/aso_screen.py \
     --preset presets/flying_car_traffic.json \
     --index-file output/latest_index_template.csv
   ```

---

## 5. 评分公式与风险定级说明

### 主名评分公式与四级风控

$$\text{主名综合分} = 0.45 \times \text{避撞洁净分} + 0.35 \times \text{词根需求分} + 0.20 \times \text{平台规范分}$$

| 风险等级 | 判定标准 | 分数上限 | 定名建议 |
|---|---|---:|---|
| `CLEAR` | TapTap / App Store / Steam / 全网游戏站均无精准撞名，避撞分 >= 82 | 100.0 | **优先选作主名** |
| `CAUTION` | 无精准同名，但含同词根大作、跨品类同前缀、少量网页重名或纯英文名 | 100.0 | 可选；英文名建议仅作副标题 |
| `RISKY` | 避撞分 < 55，或有高关注相似竞品（>=1万关注）/ 强非游戏大 IP 遮蔽 | 69.9 | 搜出率受压制，慎作主名 |
| `TAKEN` | TapTap / App Store(游戏) / Steam 精准同名，或游戏站标题精准占坑 >=2 条 | 49.9 | **避开主名**，高热词根可改埋副标题 |

### 「主名 + 副标题」5 维打分公式

$$\text{组合综合分} = 0.35 \times \text{主名底座} + 0.25 \times \text{增量SEO} + 0.20 \times \text{奇观CTR} + 0.10 \times \text{展示长度} + 0.10 \times \text{合规洁净}$$

- **增量 SEO**：只奖励主名里**还没有**的高热词；主副标题重复同一词根每项扣 15 分（迫使主副标题错位互补）。
- **奇观 CTR**：检查完整标题是否补全「高空建筑 / 超跑载具 / 奇观物理 / 开放自由」视觉要素与动作动词，并对抖音土味网文词（`暴富/首富/逆袭`）在 TapTap 场景做调性提示。
- **合规洁净**：内置竞品 IP 黑名单（`GTA/地平线/QQ飞车/极品飞车` 等）与审核敏感词（`最强/第一/破解/暴富` 等）拦截。

---

## 6. 参数速查与输出文件

### 常用 CLI 参数

| 参数 | 默认值 | 说明 |
|---|---|---|
| `--preset PATH` | `presets/flying_car.json` | 词根与副标题配置 JSON 路径 |
| `--selling TEXT` | - | 卖点词根列表（支持 `/`、`,`、`、`、换行分隔） |
| `--genres TEXT` | - | 品类词根列表（支持 `/`、`,`、`、`、换行分隔） |
| `--extra TEXT` | - | 额外手动候选名（支持中英文混合） |
| `--subtitles TEXT` | 读预设 `subtitle_candidates` | 副标题候选列表，自动与头部安全主名交叉打分 |
| `--subtitle-top-mains N` | `6` | 选取前 N 个非 `TAKEN` 主名（并自动含中文手动备选）参与副标题打分 |
| `--index-file PATH` | - | 导入微信指数/巨量算数 CSV 或 JSON，替换下拉估算分 |
| `--export-index-template PATH` | `output/latest_index_template.csv` | 额外指定路径导出实测填报 CSV 模板 |
| `--connectors TEXT` | `""` | 词根连接符，可用逗号传多个（如 `",："`） |
| `--reverse` | `false` | 额外生成「品类词 + 卖点词」反向组合 |
| `--top N` | `15` | 终端与 Markdown 重点展示前 N 名 |
| `--skip-web` | `false` | 跳过 360/Bing 网页精确搜索，只查联想词与三大商店（极速模式） |
| `--no-cache` | `false` | 忽略本地 `.cache/`，强制实时重抓 |
| `--cache-ttl HOURS` | `24` | 本地缓存有效时长（小时） |
| `--workers N` | `8` | 并发线程数 |
| `--delay SEC` | `0.20` | 同域名请求最小间隔秒数 |
| `--json` | `false` | 额外导出结构化 JSON 原始结果 |
| `--output-dir PATH` | `./output` | 自定义报告输出目录 |

### 输出文件说明

每次运行会在 `output/` 目录生成：
- `latest_report.md` / `report_<timestamp>.md`：备选名专项体检、Top N 主名榜、词根需求热力表、高危避坑清单、可直接粘贴至微信指数/巨量算数的词根分组表、「主名+副标题」推荐榜
- `latest_report.csv` / `report_<timestamp>.csv`：UTF-8-SIG 编码全量主名指标（Excel / WPS / Numbers 直接打开不乱码）
- `latest_subtitles.csv` / `subtitles_<timestamp>.csv`：主名 + 副标题 5 维打分明细（启用副标题评估时生成）
- `latest_index_template.csv`：带当前下拉估算分参考的微信指数/巨量算数填报模板

### 仓库结构

```text
game-title-aso/
├── SKILL.md                       # 跨平台 AI Agent Skill 入口指引
├── pyproject.toml                 # 零依赖 Python 包配置 (game-title-aso / aso-screen)
├── scripts/
│   └── aso_screen.py              # CLI 可执行入口
├── aso_cli/
│   ├── cli.py                     # 参数解析与并发编排
│   ├── http_client.py             # 限流请求、24h 磁盘缓存、CAPTCHA 自动熔断
│   ├── suggest.py                 # 百度/必应/360/B站联想采集与游戏意图分类
│   ├── collision.py               # TapTap/AppStore/Steam/360/Bing 撞名检测
│   ├── scoring.py                 # 主名评分、平台规范 Linter 与风险定级
│   ├── subtitle.py                # 主名+副标题 5 维量化打分引擎
│   ├── index_weights.py           # 微信指数/巨量算数实测导入与模板生成
│   └── report.py                  # 终端摘要、Markdown、CSV、JSON 报表生成
├── presets/                       # 预设词根与示例实测权重文件
├── references/platform-rules.md   # TapTap / 微信小游戏 / 抖音小游戏起名规范速查
└── tests/                         # 单元测试 (unittest)
```

---

## 7. 与 GitHub 同类开源竞品对比

通过 `gh search repos` 检索现有开源 ASO CLI 与 Agent Skill，绝大多数项目聚焦在 **App Store / Google Play 英文工具链**，缺少针对**国内小游戏与 TapTap 生态**的起名初筛方案：

| 项目 | 定位与形态 | 支持平台 / 数据源 | 核心能力 | 差异与短板（对比 `game-title-aso`） |
|---|---|---|---|---|
| [`appeeky/aso-skills`](https://github.com/appeeky/aso-skills) | Agent Skill 集合 | App Store / Google Play | ASO 关键词策略、元数据优化提示词 | 偏英文商店方法论，无国内 TapTap/微信/抖音探测脚本 |
| [`alirezarezvani/claude-code-aso-skill`](https://github.com/alirezarezvani/claude-code-aso-skill) | Agent Skill + Python | App Store / Google Play | 多代理 ASO 规划与报告 | 面向海外商店，不支持中文下拉联想与 TapTap 查重 |
| [`semihcihan/App-Store-Optimization-CLI`](https://github.com/semihcihan/App-Store-Optimization-CLI) | TypeScript CLI + 仪表盘 | App Store (ASA) | Apple Search Ads 词热/难度与元数据检查 | 仅覆盖苹果生态，无法查 TapTap 与国内小游戏站占坑 |
| [`TimBroddin/app-store-aso-skill`](https://github.com/TimBroddin/app-store-aso-skill) | Claude Code Skill + Python | App Store | iOS 元数据校验与 Apple ASO 流程 | 单一平台，无双词根矩阵、副标题 CTR 打分与微信字符规范 |
| [`SaadBelfqih/ASO-CLI`](https://github.com/SaadBelfqih/ASO-CLI) | Go CLI | App Store / 应用商店 | 命令行 ASO 检索 | 无中文小游戏规范 Linter，无 TapTap 关注度压制计算 |
| [`hristo2612/aso-cli`](https://github.com/hristo2612/aso-cli) | JS CLI + Skill | App Store + SQLite | 关键词历史、排名追踪（需 Apple 登录） | 强依赖 Apple 登录与 Node 环境，无国产搜索下拉与指数回灌 |
| **`game-title-aso`（本项目）** | **零依赖 Python CLI + 通用 Skill** | **TapTap + App Store CN + Steam CN + 百度/必应/360/B站** | **双词根矩阵、游戏意图降噪、四端撞名定级、微信/巨量回灌、主副标题 5 维打分** | **专为中文游戏/小游戏立项起名设计，开箱即用** |

---

## 8. 常见问题 (FAQ)

- **Q：为什么不直接自动抓取微信指数和巨量算数？**  
  A：这两个平台都有强登录态与风控验证，强行爬虫违背平台限制且极易失效。本工具用公开下拉联想完成免费初筛，同时提供 `latest_index_template.csv` + `--index-file` 做 1 秒无痛回灌。
- **Q：我自己已经在 TapTap 上建了一个游戏页（比如叫《某飞车》），现在测原名显示 `TAKEN` 怎么办？**  
  A：这说明工具成功扫到了你自己的页面（确认「精准同名」关注数与你后台一致即可）。此时重点看两个指标：**需求分**（主名有没有带入高频品类词根）与**第六章副标题打分**（是否能通过 `原名：高搜词副标题` 补齐缺失的自然搜索入口）。
- **Q：导出的 CSV 在 Mac/Windows Excel 打开会不会中文乱码？**  
  A：不会。所有 CSV 均使用 `utf-8-sig`（带 BOM 的 UTF-8）编码，Excel、WPS、Apple Numbers 均可直接双击正常显示。
- **Q：如何为自己的新项目保存一套配置？**  
  A：复制 [presets/flying_car_traffic.json](presets/flying_car_traffic.json) 改成新 JSON，填入你的 `selling_roots`、`genre_roots`、`extra_candidates` 和 `subtitle_candidates`，运行 `python3 scripts/aso_screen.py --preset 你的文件.json` 即可。

---

## 9. 运行测试与合规声明

```bash
python3 -m unittest discover -s tests -v
```

- 仅请求公开、无鉴权的下拉联想、商店检索与公开搜索结果页；
- 对需要登录或触发验证码/反爬校验的目标（如微信指数、巨量算数、百度/搜狗网页反爬）自动停止或熔断，绝不尝试破解或绕过任何验证机制。

## License

[MIT](LICENSE)
