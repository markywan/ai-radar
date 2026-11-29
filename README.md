# AI 机会雷达（GitHub + Skills 雷达）

每天北京时间 7 点前自动出一期日报，发到 GitHub Pages 网站，并推送到飞书。**2026-11-29 起只抓 GitHub 榜单和 Skills 榜单**：把各个榜过一遍，只留对生活、工作、创业、宣传有帮助的，每条一段初步分析；对上你具体项目的，再写完整介绍卡。不写 AI 资讯，不找生意机会（机会池停了）。

| 栏目 | 每天 | 内容 |
|---|---|---|
| Skills 榜 | 全部有帮助的 | skills.sh 近 24 小时趋势和 Hot、新进总榜的、GitHub Skills 话题里的新仓库 |
| GitHub 榜 | 全部有帮助的 | GitHub 日榜（总榜、Python、TypeScript、中文区）、周榜、Trendshift，合并去重 |
| 博主这周在聊 | 0–8 条 | Github Awesome、IT咖啡馆、AI LABS 的新视频，描述里的仓库已经并进上面两个榜 |
| 收藏夹待试 | 1 个 | 最早收藏、还没试的那个，可以点「深挖」补一份介绍卡 |

每条露出一行：是什么、对你（属于生活/工作/创业/宣传哪一类、对上哪个项目）、上手难度、增星或安装量、在哪几个榜出现、安全；点开看能干什么、安装命令、许可证。**完整介绍卡**（每天最多 5 张，只给对上项目的）：用在哪、怎么用、效果（带链接）、别人怎么说（HN、issue、博主，找不到写「还没人评价」）、部署（难度、工具、跑在哪、每月花费）、步骤、跟你的项目。网站可以按生活、工作、创业、宣传筛；过滤掉的条目在页面最下面可以看。预计每天留 10–25 条。

项目清单放在仓库变量 `MY_PROJECTS`（仓库公开，不进仓库），没填时按 `prompts/daily.md` 里的默认清单。每条都能「收藏」「收藏并深挖」，深挖就是补一份完整介绍卡。每周六出一份周报：这周反复上榜的、收藏夹还有哪些待试、下周先试哪个。2026-11-29 以前的日报（机会池版和更早的）照原来的栏目显示。

## 怎么运转

```
每天 01:23 起 ─ daily.yml（Worker 定时器 1:23、3:23、5:23 准点启动，GitHub 定时兜底，7 点推飞书）
   ├ fetch.py 抓素材：GitHub 日榜周榜（补许可证、上榜天数、7 天增星）、Skills 话题、skills.sh 三个榜、YouTube 博主 RSS、HN 讨论
   ├ Claude（Sonnet）按 prompts/daily.md 写日报（Trendshift 由它打开看）
   ├ enrich.py 配图 → validate.py 校验、算过滤名单、挑收藏夹待试 → 提交
   └ publish.yml 发布网站 → 飞书卡片
每天 09:30 ─ watchdog.yml：最新一期是前天或更早的，单独推一张「已经 N 天没有新日报」
每周六 08:00 ─ weekly.yml：Claude 按 prompts/weekly.md 写周报 → 发布 → 飞书

点「收藏 / 收藏并深挖」─ Cloudflare Worker 核对口令 ─ 触发 favorite.yml
   └ favorite.py 存进 data/favorites/；深挖时 Claude（Opus）按 prompts/deepdive.md 写完整介绍卡 data/deepdive/编号.md
```

| 文件 | 作用 |
|---|---|
| `config/sources.json` | 信息源：GitHub 榜单、Skills 话题、skills.sh、YouTube 博主、要 AI 打开的页面、HN、X；停用的来源在 `stopped` 里 |
| `prompts/daily.md` | 日报的写作标准（四类筛选、每条写什么、介绍卡、红线、默认项目清单） |
| `prompts/deepdive.md` | 深挖：给收藏写完整介绍卡 |
| `prompts/weekly.md` | 周六周报 |
| `scripts/` | 抓取、校验、收藏、建站、飞书推送，只用 Python 标准库（机会池的 `pool.py`、`today_pick.py`、`metrics.py` 留着不再用） |
| `web/` | 网站页面（手机优先，深浅色自动切换） |
| `worker/worker.js` | 收藏和深挖按钮的中转服务，部署到 Cloudflare Workers |

## 每月花费

| 项目 | 花费 |
|---|---|
| Claude | 用你的 Claude 订阅额度（Pro / Max），或者 Anthropic API / OpenRouter 按量付费。每天一次写日报（Sonnet）；点「深挖」时才用 Opus 写一份介绍卡 |
| X 抓取（twitterapi.io） | 可选，只搜 Skills 讨论，每天最多 100 条推文，不到 1 美元/月 |
| GitHub Actions、Pages | 公开仓库免费 |
| Cloudflare Workers | 免费额度够用 |
| 飞书机器人 | 免费 |

## 配置

完整步骤见 [`docs/setup.md`](docs/setup.md)。要接手维护、修改或换成别的 AI，先看 [`AGENTS.md`](AGENTS.md)。要填的东西：

**仓库 Settings → Secrets and variables → Actions → Secrets**

| 名字 | 从哪来 |
|---|---|
| `CLAUDE_CODE_OAUTH_TOKEN` | 本机运行 `claude setup-token` 得到（用订阅额度）；或者改填 `ANTHROPIC_API_KEY`，或者 OpenRouter 的 Key 填成 `OPENROUTER_API_KEY`（前两个都没有时才用，按量计费） |
| `TWITTERAPI_IO_KEY` | twitterapi.io 后台的 API Key |
| `ANTHROPIC_API_KEY` | 建议配上当备用：主令牌失效时自动改用它（按量付费），日报不停 |
| `FEISHU_WEBHOOK` | 飞书群 → 设置 → 群机器人 → 自定义机器人 的 Webhook 地址 |
| `FEISHU_SECRET` | 同一个机器人勾选「签名校验」后给的密钥 |
| `ACTION_KEY` | 自己编一串 30 位以上的随机字符，Worker 里填同一串 |

**不是密码的设置写在 `config/site.json`**：网站地址 `site_url`（已填 `https://markywan.github.io/ai-radar/`）和收藏接口地址 `worker_url`（部署好 Worker 后填上）。也可以在同一页的 Variables 里填同名的 `SITE_URL`、`WORKER_URL`，仓库变量优先。可选变量 `DAILY_MODEL`（写日报，默认 `sonnet`）、`DEEPDIVE_MODEL`（收藏后的深挖，默认 `opus`）、`MY_PROJECTS`（项目清单，一行一个「项目名｜在哪｜用什么｜想找什么样的工具」）。`TRUSTMRR_API_KEY`、`SAM_GOV_API_KEY` 2026-11-29 起不用了。`TIKHUB_API_KEY` 2026-11-01 起不用了，可以在 Secrets 里删掉。

**Settings → Pages → Source** 选 GitHub Actions。

**Cloudflare Worker** 只要填两个密钥：`GITHUB_TOKEN`（细粒度令牌，只授权这个仓库，Contents 读写）和 `ACTION_KEY`。仓库名和网站地址在 `worker.js` 里有默认值。

每天运行时第一步会检查配置，结果写在那次运行的摘要页；缺 Claude 令牌会直接停下并说明原因，缺 X 或飞书只跳过对应部分。

## 手动运行

- 立刻出一期：Actions → 每日日报 → Run workflow
- 手动收藏或深挖：Actions → 收藏与深挖 → Run workflow，填编号（如 `2026-11-30-G03`）
- 立刻出周报：Actions → 周六周报 → Run workflow
- 本地预览：`python3 scripts/build_site.py --single preview.html --preview`，用浏览器打开 `preview.html`

## 注意

- 公开仓库的网站和数据所有人都能看到，包括收藏夹。项目清单放仓库变量，不进仓库。收藏和深挖按钮要口令，别人点不了。
- X 抓取的上限在 `config/sources.json` 的 `x.max_tweets`，想更省就调小；不填 `TWITTERAPI_IO_KEY` 时自动跳过 X，其他来源照常。2026-11-29 起只搜 Skills 的讨论。
