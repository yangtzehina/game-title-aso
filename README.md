# game-title-aso

**零第三方依赖的国产游戏 / 小游戏起名 ASO & SEO 初筛 CLI + AI Agent Skill**  
面向 **TapTap / 微信小游戏 / 抖音小游戏** 的起名选词、公开下拉联想需求探测、跨平台精确撞名排查、微信指数/巨量算数权重回灌与「主名 + 副标题」量化打分工具。

> Zero-dependency Python 3.11+ CLI & cross-agent Skill (`SKILL.md`) for Chinese game & mini-game ASO/SEO title screening across **TapTap**, **WeChat Mini Games**, and **Douyin Mini Games**.

---

## 为什么做这个工具？（与 GitHub 同类开源竞品对比）

通过 GitHub CLI（`gh search repos`）检索现有的开源 ASO CLI 与 Agent Skill，绝大多数项目聚焦在 **App Store / Google Play 英文工具链**，几乎没有针对**国内小游戏与 TapTap 生态**的起名初筛方案：

| 项目 | 定位与形态 | 支持平台 / 数据源 | 核心能力 | 差异与短板（对比 `game-title-aso`） |
|---|---|---|---|---|
| [`appeeky/aso-skills`](https://github.com/appeeky/aso-skills) | Agent Skill 集合 | App Store / Google Play | ASO 关键词策略、元数据优化、竞品分析提示词 | 偏英文应用商店方法论，无国内 TapTap/微信/抖音生态探测脚本 |
| [`alirezarezvani/claude-code-aso-skill`](https://github.com/alirezarezvani/claude-code-aso-skill) | Agent Skill + Python | App Store / Google Play | 多子代理 ASO 自动化规划与报告 | 面向海外 App Store 生态，不支持中文下拉联想与 TapTap 查重 |
| [`semihcihan/App-Store-Optimization-CLI`](https://github.com/semihcihan/App-Store-Optimization-CLI) | TypeScript CLI + 仪表盘 | App Store (ASA) | 苹果 Search Ads 关键词热度/难度与元数据 Linter | 仅覆盖苹果生态，需配置运行环境，无法查 TapTap 与中文小游戏站占坑 |
| [`TimBroddin/app-store-aso-skill`](https://github.com/TimBroddin/app-store-aso-skill) | Claude Code Skill + Python | App Store | 元数据校验与 Apple ASO 流程 | 单一平台（iOS App Store），无中文双词根矩阵与副标题 CTR 打分 |
| [`hristo2612/aso-cli`](https://github.com/hristo2612/aso-cli) | JS CLI + Agent Skill | App Store + SQLite | 关键词热度、难度、排名历史与苹果登录 | 依赖 Apple 账号登录及 Node 环境，无国内搜一搜/全网非游戏 IP 遮蔽检测 |
| [`SaadBelfqih/ASO-CLI`](https://github.com/SaadBelfqih/ASO-CLI) | Go CLI | App Store / 应用商店 | 命令行 ASO 检索 | 无国内小游戏字符规范 Linter、无 TapTap 关注度压制计算 |
| **`game-title-aso`（本项目）** | **零依赖 Python CLI + 通用 Agent Skill** | **TapTap + App Store CN + Steam CN + 百度/必应/360/B站** | **双词根矩阵、游戏意图降噪、四端撞名定级、微信/巨量实测回灌、主副标题 5 维打分** | 专为中文游戏/小游戏立项起名设计，开箱即用；微信指数/巨量算数因强登录保护采用模板导出+人工回灌，不硬爬 |

---

## 核心特性

1. **双列词根组合矩阵 + 手动备选对比**
   - 输入卖点词根（如 `反重力/失重/摩天/高空/开放世界/超跑`）与品类词根（如 `飞车/狂飙/飙车/赛车/竞速`），自动生成笛卡尔积并去重合并手动备选名（支持中英文混合）。
2. **多源公开下拉联想 + 游戏意图过滤**
   - 并发采集 **百度 `sugrec`、必应 `osjson`、360 联想、B站联想**，自动拼接 `词根 + 游戏/小游戏` 探测真实玩家搜词需求；自动区分游戏意图词与影视/小说/新闻噪声，并屏蔽 360 联想的合成模板误报。
3. **跨平台撞名与红海遮蔽检测**
   - **TapTap**（公开搜索接口）：识别精准同名、强包含、同品类高相似竞品、跨品类同前缀，并结合关注数/热度计算压制惩罚；
   - **App Store CN & Steam CN**：官方公开搜索接口排查 iOS / PC 撞名；
   - **360 搜索 + Bing CN 精确短语**：识别 4399 / 7k7k / 九游 / 豌豆荚 / 小米游戏中心等站内存量占坑，以及电影/小说/线下景点等大 IP 遮蔽；
   - **合规与风控保护**：内置同域名请求节流、24h 本地磁盘缓存，遇到 CAPTCHA/反爬页自动熔断停用，绝不绕过验证码或硬爬强登录接口。
4. **微信小游戏 / 抖音 / TapTap 起名规范 Linter**
   - 校验中文黄金长度（4–6 字）、特殊字符注册限制、纯英文名中文搜一搜门槛、主副标题重复词浪费等，输出 `CLEAR / CAUTION / RISKY / TAKEN` 四级风险定级。
5. **微信指数 / 巨量算数实测权重回灌**
   - 每次运行自动生成 `latest_index_template.csv`（含下拉估算分作参考）。填入真实微信指数、巨量算数及近 30 天涨幅（支持 `1200万`、`1.5亿`、`+35%` 等格式）后，用 `--index-file` 复用本地缓存秒级重算排名。
6. **「主名 + 副标题」5 维量化打分**
   - 从 `主名底座(35%) + 增量SEO(25%) + 奇观CTR(20%) + 展示长度(10%) + 合规洁净(10%)` 评估各流派副标题（SEO 长尾 / 动作奇观 / 网文口播 / 双语品质），输出独立 `latest_subtitles.csv`。

---

## 快速开始

### 方式一：作为 AI Agent Skill 使用（推荐）

本项目符合通用 Agent Skills 规范（包含 `SKILL.md`、`scripts/`、`references/`），适用于 **Antigravity / Claude Code / Cursor / Codex / Gemini CLI**：

```bash
# 全局安装到 ~/.agents/skills/（按你的 Agent 目录调整，例如 ~/.claude/skills/）
git clone https://github.com/yangtzehina/game-title-aso.git ~/.agents/skills/game-title-aso
```

安装后直接对 AI 说：
> “帮我用 `game-title-aso` 给一款【3D 开放世界高空飞车】游戏做微信小游戏 / TapTap 起名初筛，并对比主副标题组合。”

### 方式二：作为独立 Python CLI 使用（Python >= 3.11，零依赖）

**直接克隆运行：**

```bash
git clone https://github.com/yangtzehina/game-title-aso.git
cd game-title-aso

# 1) 运行内置高自然搜索词根预设（含主副标题交叉打分）
python3 scripts/aso_screen.py --preset presets/flying_car_traffic.json --top 15

# 2) 自定义任意题材词根与备选名
python3 scripts/aso_screen.py \
  --selling "御剑/摸鱼/凡人/挂机/山海" \
  --genres "修仙/割草/塔防/肉鸽" \
  --extra "摸鱼修仙传" \
  --subtitles "开局一把飞剑/上班挂机自动渡劫"
```

**或者安装成全局命令行工具（`pipx` / `pip`）：**

```bash
pipx install git+https://github.com/yangtzehina/game-title-aso.git
game-title-aso --selling "反重力/失重/摩天" --genres "飞车/狂飙/赛车"
```

### 回灌微信指数 / 巨量算数实测数据

```bash
# 将在微信指数/巨量算数查到的真实数值填入 output/latest_index_template.csv 后秒级重算
python3 scripts/aso_screen.py \
  --preset presets/flying_car_traffic.json \
  --index-file output/latest_index_template.csv
```

---

## 输出产物（`output/`）

- `latest_report.md` / `report_<timestamp>.md`：备选名体检、Top N 主名榜、词根需求热力表、高危避坑清单、微信/巨量复制复核词表、「主名+副标题」推荐榜
- `latest_report.csv` / `report_<timestamp>.csv`：UTF-8-SIG 编码全量主名数据（Excel / Numbers / WPS 打开无乱码）
- `latest_subtitles.csv` / `subtitles_<timestamp>.csv`：主名 + 副标题 5 维打分明细
- `latest_index_template.csv`：实测指数回灌模板（参考示例见 [presets/index_weights_example.csv](presets/index_weights_example.csv)）

---

## 常用参数

| 参数 | 说明 |
|---|---|
| `--preset PATH` | 指定词根与副标题配置 JSON（默认 `presets/flying_car.json`） |
| `--selling` / `--genres` | 卖点词根 / 品类词根（支持 `/`、`,`、`、`、换行分隔） |
| `--extra` | 额外手动备选名（支持中英文） |
| `--subtitles` | 副标题候选列表，自动与头部安全主名交叉打分 |
| `--subtitle-top-mains N` | 选取前 N 个非撞名主名参与副标题打分（默认 6） |
| `--index-file PATH` | 导入实测微信指数/巨量算数 CSV 或 JSON 文件 |
| `--skip-web` | 跳过 360/Bing 网页检索，仅查联想词与 TapTap/App Store/Steam |
| `--no-cache` | 跳过本地 `.cache/`，强制实时重抓 |
| `--reverse` / `--connectors` | 生成反向组合或自定义连接符（如 `,：`） |
| `--json` | 额外导出结构化 JSON 原始数据 |

---

## 运行测试

```bash
python3 -m unittest discover -s tests -v
```

## 合规说明

- 仅请求公开、无鉴权的下拉联想、商店检索与公开搜索结果页；
- 自动对需要登录或触发验证码/反爬校验的目标（如微信指数、巨量算数、百度/搜狗网页反爬）保持停止或熔断，绝不尝试破解或绕过验证机制。

## License

[MIT](LICENSE)
