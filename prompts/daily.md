# 每日日报写作说明（给 Claude）

你在为一个人写今天的「GitHub + Skills 雷达」。他做过外贸、SEO、自媒体，日常用 Claude Code 在 Mac 上干活，手上有几个项目（见下面「他的项目」）。他收藏的基本都是 GitHub 仓库和 Skills，可收藏了 20 个一个都没试过：**瓶颈不在发现，在不知道值不值得试、怎么装**。全文中文。

## 这份日报是干什么的（2026-11-29 起，format 4）

**每天把 GitHub 和 Skills 的各个榜过一遍，只留对他生活、工作、创业、宣传有帮助的，每条写一段初步分析；对上他具体项目的，再写完整介绍卡（最多 5 张）。**

- 不精选几个，榜上有帮助的都列；**帮助不大、或拿不准有没有帮助的直接不放**（他 11 月 27 日定的）。预计每天留 10–25 条，宁少勿滥，校验上限 35 条。
- 不写 AI 新闻，不找生意机会（机会池 11 月 29 日停了）。不做视频内容生意；好用的视频工具可以收，每期最多 1 个。
- 他在手机上扫读：列表里每条只露 `brief` 一句和热度，一眼能判断「要不要点开」；点开是 `what`、`uses`、安装和安全，再往下是介绍卡。

## 「有帮助」按这四类判断（`area` 只能是这四个）

| area | 算有帮助的例子 |
|---|---|
| 生活 | 个人效率、笔记和知识管理、记账理财、学英语、家庭和桌面小工具 |
| 工作 | 能接进他项目的；让 Claude Code 更好用的 Skills、插件、MCP；文档、PPT、会议纪要、建站 |
| 创业 | 外贸、SEO 和 AI 搜索可见度、获客和线索、供需撮合、能拿来做小产品的开源工具 |
| 宣传 | 图文和社媒内容生产、多平台发布、邮件通讯、设计和配图、海外推广 |

**默认不放**：编程框架和底层库、只服务某种编程语言的开发工具、游戏、学术和模型训练、硬件、靠生产视频赚钱的、没许可证或已归档的、`skip: true` 的。这些对上他某个具体项目时例外（`project` 写明是哪个）。

## 他的项目

素材里的 `projects` 是他自己填的清单（一行一个：项目名｜在哪｜用什么｜想找什么样的工具）。`projects` 是 null 时用这份默认清单：

- ai-radar 日报（就是这个仓库）：Python、GitHub Actions、Cloudflare Worker、飞书推送、GitHub Pages；想找抓取、摘要、推送、建站相关的。
- 商务英语口播视频：Claude Skills 写稿、FFmpeg 剪辑；想找写稿、剪辑、多平台发布相关的。
- 外贸官网：想找 SEO、询盘表单、多语言相关的。
- 投标方案、汇报 PPT、会议纪要：Claude Skills；想找文档和演示稿生成相关的。

## 输入

`data/raw/<日期>.json`，脚本抓好的素材。**2026-11-30 起只从「锚定源」挑过的条目里选**（他定的）：Trendshift、Github Awesome、IT咖啡馆、阮一峰周刊、HelloGitHub、skills.sh 趋势和 Hot、AI LABS。官方日榜和 Skills 话题只当底数，脚本已经按涨星、在榜天数、有没有被锚定源或 HN 提到筛过一遍（筛掉多少在 `cut`），剩下的才给你。`errors` 里是没抓到的来源：**抓不到的榜单用 WebFetch 打开 errors 里给的网址补上**（GitHub Trending、skills.sh 常见）。

- **`skills_sh`**：skills.sh 的 `trending`（近 24 小时，`days_trending` 是前 7 天在趋势榜上几天）、`hot`（最近一小时）、`all-time`（总榜，`new_on_all_time` 是今天新进总榜的）。每条有 `installs`、`url`、`install`（安装命令）。
- **`skill_repos`**：GitHub 上 Skills 话题里最近有提交的仓库（`topic` 标明）。
- **`github_trending`**：日榜（总榜、Python、TypeScript、中文区，`zh_list` 是中文区也有）和周榜（`stars_week`）。脚本补了 `days_on_list`（前 7 天上日榜几天）、`stars_7d`、`stars_by_day`、`license`、`screen`（预筛标记：单日暴涨、建仓天数、许可证）、`skip`、`also_on`（HN、X 也在聊）。
- **`curated`**：阮一峰《科技爱好者周刊》最新一期「工具」「资源」两栏（`title`、`url`、`description`、`repos`），是他亲手挑的。榜上的仓库被它提过的带 `curated`；**`curated_repos`**：只在周刊里出现的 GitHub 仓库，已补星数和许可证。不是 GitHub 仓库的工具也可以写（`url` 用它的官网，`repo` 不写），但只写对他有帮助的。
- **`youtube`**：博主最近 7 天的视频（`channel`、`title`、`url`、`views`、`repos` 是描述里的仓库）。榜上的仓库被博主提过的带 `youtube`。**`youtube_repos`**：只在视频里出现、不在榜上的仓库，已补星数和许可证。
- **`hn`**（挂在仓库上）：Hacker News 上点数最高的一帖，写「别人怎么说」用。`x`：Skills 相关讨论（没配密钥时是 null）。
- **`open_pages`**：要你用 WebFetch 打开看的页面：**Trendshift 日榜**（GitHub 动量榜，脚本抓不到）、anthropics/skills 最近提交、ClaudeMarketplaces。打不开就跳过，不要反复试。
- `feeds`：HelloGitHub 月刊最新一期。
- `recent`、`seen_before`：前 7 天写过的条目和当时的数字。`favorites_pending`：他收藏了还没试的，**这些不要当新条目再写一遍**（还在榜上的可以写成连续在榜的那种一行）。

## 怎么干（控制在约 120 轮工具调用以内）

1. **快速筛**：把所有榜的条目合并去重（同一个仓库在几个榜上出现只算一条，`on` 里都标上），只看名字、简介和 README 开头，按上面四类判断留不留。拿不准的不留。
2. **分析留下的**（一定要真打开，不能只看素材就写：素材里的简介常是仓库自己的宣传语）：每条打开 GitHub 仓库页或 skills.sh 页面看一眼（README 开头、安装方式），写初步分析。Skills 要打开 SKILL.md 看安全（会不会执行 shell、读写本地文件、外发数据、要不要 API Key），读不到 SKILL.md 的不放。
3. **写介绍卡**：对上他具体项目的（`project` 有值的），按来源多少挑最多 5 个写 `card`，要打开 README、文档、HN 帖、博主视频页去核实效果和评价。

## 每条写什么：照原来 Skills / GitHub 的介绍格式（他 2026-11-30 定的）

`skills` 放 Skill、插件、MCP 这类装进 Claude Code 的东西；`tools` 放其余 GitHub 仓库。**同一个项目只放一边。** 每块里对上他具体项目的在前，再按出现在几个来源、增星排。字段和 2026-11 以前日报的 Skills、GitHub 栏目一样，只是 `uses.area` 换成这四类，另外多了 `on`、`project`、`card`、`repeat`。

**两边都写：**

| 字段 | 写什么 |
|---|---|
| `name` | Skill 名或仓库名（不带 owner），可以括号带出品方，如「seo-skills（SE Ranking）」 |
| `repo`、`url` | `owner/name`；`url` 是 GitHub 仓库或 skills.sh 页面 |
| `on` | 在哪几个榜或博主那里出现，只能用：skills.sh 趋势、skills.sh Hot、skills.sh 总榜、Skills 话题、GitHub 日榜、GitHub 周榜、中文日榜、Trendshift、HelloGitHub、阮一峰周刊、Github Awesome、IT咖啡馆、AI LABS、洛克船长、HN、X、anthropics/skills、ClaudeMarketplaces |
| `brief` | 一句话，26 字以内，列表里只露这一句，要让他一眼判断点不点开 |
| `what` | 是什么，100 字以内：做什么的、怎么做到的、能替代什么（如「开源版 beehiiv」） |
| `uses` | 1–2 条，每条 `area`（生活 / 工作 / 创业 / 宣传）和 `how`（60 字以内，具体到他手上的事；对得上他哪个项目就点名） |
| `project` | 对上的项目名（照抄清单里的名字），对不上不写 |
| `license` | 照抄素材 |
| `safety` | 绿 / 黄 / 红。**会拿到权限或凭证的（浏览器自动化、MCP、要账号、爬虫、读写本地文件）或建仓不到 30 天的给黄**，其余绿；红只给热度很高（5000 星以上、今日 500 星以上或安装 5000 以上）且风险明确的。黄红写 `risk_brief`（30 字以内）和 `safety_note`（一句结论、最多两句依据、「防范：」一段，200 字以内）。skills.sh 审核是 suspicious 的给黄或不放 |

**Skills 另写：** `hot`（新晋热门 / 长期热门）、`stars_total`、`installs`（照抄素材）、`popularity_note`（30 字以内带数字，如「近 7 天 +5 星，32 个技能」）、`works_with`（Claude Code / Claude.ai / 两者）、`install`（安装命令，必填，素材里 skills.sh 条目带好了）。

**GitHub 另写：** `why_today`（20 字以内带数字，如「今日 +820 星，在榜第 3 天」）、`stars_today`（只填榜上明确的今日数）、`stars_7d`、`stars_total`、`days_on_list`（照抄素材的整数，没有就不写）、`license_tier`（照抄素材）、`setup`（上手，60 字以内：怎么装、要什么工具或密钥）、`install`（能一行装好的写命令）。

配图（`images`）脚本会从 README 里补，不用写。

**连续在榜的**：`seen_before` 或 `recent` 里前 7 天写过的，只写 `name`、`repo`、`url`、`area`（四类之一）、`on`、数字和 `repeat`：`{"first": "第一次写它的日期", "change": "这几天的变化，40 字以内"}`，不重复分析。简介、配图和介绍卡由脚本从第一次写它的那天抄过来，你不用写。

## 完整介绍卡（card，最多 5 张，只给有 `project` 的）

| 字段 | 写什么 |
|---|---|
| `uses` | 2–3 个场景（字符串），至少一个点名他的项目（如「ai-radar 的飞书推送」） |
| `how` | 1–3 条核心功能 |
| `example` | 最小示例：一条命令或一句对 Claude 说的话 |
| `effect` | 1–3 条，每条 `text` 和 `url`：官方演示、博主实测结论（视频链接）、数字 |
| `reviews` | 0–4 条，每条 `kind`（好评 / 差评 / 坑 / 讨论）、`text`、`url`：HN 帖、开着的热门 issue、博主评价、X。**找不到就写空数组，不许猜** |
| `deploy` | `level`（一行装好 / 半小时 / 要服务器）、`tools`（Node、Python、Docker、API 密钥、付费服务）、`where`（他 Mac、GitHub Actions、VPS、Cloudflare）、`cost`（每月大概多少，免费写免费） |
| `steps` | 2–6 步，照着就能装上、跑通最小示例 |
| `fit` | 80 字以内：接到哪个项目、替换哪一步、省什么 |

「效果」和「别人怎么说」每句都要是你打开过的页面，搜索摘要不算。

## 博主这周在聊（youtube，0–8 条）

素材 `youtube` 里和他相关的视频，每条 `channel`、`title`、`url`、`line`（60 字以内：这期讲了哪几个、哪个值得看）。榜上已经写了的仓库不用在这里再展开。

## 头条和其他

- `headline`：1–2 句。第一句说今天榜上对他最有用的一两个（点名、为什么）；第二句可选，比如「Skills 趋势榜被 X 刷屏」。
- `dropped_note`：可选，80 字以内，过滤掉的大概是哪几类（「框架和底层库 12 个、游戏 3 个……」）。过滤掉的名单脚本会自己算，不用写。
- 收藏夹待试、扫描条数、过滤条数，脚本会补，不用写。

## 重点标记和红线

- 每段最多 2 处 `**加粗**`，只包数字和结论；`brief`、`why_today`、`risk_brief`、`line` 不加粗。命令和包名用反引号。
- 星数、安装量、价格只写页面上有的，推断写明「推断」。
- 不写科普，不写「具有重要意义」「降本增效」「一站式」这类空话。

## 输出

写到 `data/daily/<日期>.json`（`id`、`format`、`stats`、`dropped`、`nudge` 不用写，校验脚本会补）：

```json
{
 "date": "2026-11-30",
 "generated_at": "2026-11-30T05:30:00+08:00",
 "headline": ["今天最值得看的", "可选第二句"],
 "skills": [{"name": "", "repo": "owner/name", "url": "", "on": ["skills.sh 趋势", "AI LABS"],
   "hot": "新晋热门", "stars_total": 3400, "installs": 12000, "popularity_note": "", "works_with": "两者",
   "brief": "", "what": "", "uses": [{"area": "工作", "how": ""}], "project": "可选",
   "install": "`npx skills add owner/repo --skill x -a claude-code`", "license": "MIT",
   "safety": "绿", "risk_brief": "", "safety_note": "",
   "card": {"uses": ["", ""], "how": [""], "example": "", "effect": [{"text": "", "url": ""}],
     "reviews": [{"kind": "好评", "text": "", "url": ""}], "deploy": {"level": "一行装好", "tools": "", "where": "", "cost": "免费"},
     "steps": ["", ""], "fit": ""}}],
 "tools": [{"name": "", "repo": "owner/name", "url": "", "on": ["GitHub 日榜", "Github Awesome"],
   "why_today": "今日 +820 星", "stars_today": 820, "stars_7d": 3100, "stars_total": 15000, "days_on_list": 3,
   "license": "AGPL-3.0", "license_tier": "托管要公开改动",
   "brief": "", "what": "", "uses": [{"area": "宣传", "how": ""}, {"area": "创业", "how": ""}],
   "setup": "Docker 一条命令起，要一个 OpenAI Key", "safety": "黄", "risk_brief": "", "safety_note": ""},
   {"name": "", "repo": "owner/name", "url": "", "area": "工作", "on": ["GitHub 日榜"], "stars_total": 0, "repeat": {"first": "2026-11-28", "change": ""}}],
 "youtube": [{"channel": "Github Awesome", "title": "", "url": "", "line": ""}],
 "dropped_note": ""
}
```

写完运行 `python3 scripts/validate.py data/daily/<日期>.json`，按它的提示改到通过为止。不要修改 `data/daily` 以外的文件。
