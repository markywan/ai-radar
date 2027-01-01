# 接手说明（给接手的人和 AI）

> **如果你是被每日任务叫来写日报、深挖或周报的，只按 `prompts/daily.md`、`prompts/deepdive.md` 或 `prompts/weekly.md` 做，这份文件不用看。**
> 这份文件给要维护、修改或迁移这个仓库的人和编程代理（Claude Code、Codex、Gemini CLI、Cursor 等）。

这个仓库每天自动出一期「GitHub + Skills 雷达」日报（仓库和网站还叫 ai-radar、「AI 机会雷达」）。2026-12-31 起主线是**按他的方向去 GitHub 上找**（`config/sources.json` 的 `needs`：效率办公生活、生意和互联网两组，每天各轮 3 个），加人工名单（独立开发者名单、开源替代品清单、HelloGitHub 月刊、阮一峰周刊），GitHub 和 Skills 热榜只当补充：凡是跟创业相关、能拿去用或改的都收（2026-12-30 放宽），每条带简单介绍和示意图；对上他具体项目的最多 5 个再写完整介绍卡（用在哪、怎么用、效果、别人怎么说、部署、步骤、跟他的项目）。机会池、今日机会、按星期轮主线、每天的 opus 深挖都停了（文件留着不删）。流程：GitHub Actions 抓素材 → 脚本给每个候选取好 README 和截图 → AI 分批读完、写介绍 → 脚本拼成日报、校验 → 发布到 GitHub Pages → 推送飞书。每周六另出周报。读者是仓库主人一个人。后台要填什么见 `docs/setup.md`。

## 每天怎么跑

| 步骤 | 文件 | 要 AI 吗 | 要什么密钥 |
|---|---|---|---|
| 定时触发：Cloudflare Worker 定时器北京时间 1:23、3:23、5:23 发 `daily_tick`（准点），GitHub 定时 1:23 到 6:23 每小时一次兜底，当天已有日报就跳过 | `worker/wrangler.toml`、`worker/worker.js`、`.github/workflows/daily.yml` | 否 | Worker 的 `GITHUB_TOKEN` |
| 抓素材，写 `data/raw/<日期>.json`（不提交）：今天 6 个方向的 GitHub 搜索（约 110 次，隔 2 秒，4 分钟左右）、独立开发者昨天登记的新网站、补漏队列 `config/backlog.txt`、GitHub 日榜周榜月榜（补许可证、上榜天数、7 天增星、预筛）、Skills 话题仓库、skills.sh 总榜（和前 7 天快照比安装量）、YouTube 博主频道 RSS 和描述里的仓库、HelloGitHub 月刊全文、阮一峰周刊、Trendshift 日榜、HN 讨论、项目清单、收藏夹待试。快照 `data/trending/<日期>.json` 和 `data/trending/skills/<日期>.json` 提交 | `scripts/fetch.py`、`config/sources.json` | 否 | 都可选：X（`TWITTERAPI_IO_KEY`）、项目清单（仓库变量 `MY_PROJECTS`） |
| 列初筛名单 `shortlist.md`：按仓库合并，连续在榜、写过的、以前跳过的、刷星的先分出去，今天每个方向最多 40 个、新网站几十个、榜单周刊视频 160 个，一行一个 | `scripts/material.py --shortlist` | 否 | — |
| **初筛**：只看一句话介绍，每个方向挑 6–8 个、榜单里最多 20 个、新网站 3–6 个，写 `picks.json`。没做成就按脚本的排序取，不影响出日报 | `prompts/pick.md` | **是**（仓库变量 `PICK_MODEL`，默认 `opus`；只读一个文件，用得少） | 同写日报 |
| 整理候选档案：给挑中的 60 个左右取 README（中文优先，后半段提到安装、平台、价格的几行另放 `readme_more`）、SKILL.md、网页文字、截图，同一个方向一批，写到 `data/raw/<日期>/` | `scripts/material.py` | 否 | `GITHUB_TOKEN` |
| **写日报**：逐批读档案，每个候选写介绍或给跳过原因，写到 `data/raw/<日期>/out/`，运行 `merge.py`、`validate.py` | `prompts/daily.md` | **是**，要能读写文件、打开网页、运行这两个脚本 | Claude 令牌（见 `docs/setup.md` 第 3 步） |
| 拼日报：星数、链接、配图、连续在榜由脚本填，漏了候选会报错；AI 写完后工作流再带 `--final` 拼一次兜底 | `scripts/merge.py` | 否 | — |
| 从对得上他项目的里挑最多 3 条写完整介绍卡，合格的放进日报；写不成不影响日报 | `scripts/cards.py`、`prompts/card.md` | 是（默认 sonnet） | 同写日报 |
| 连续在榜的沿用第一次写它时的介绍（brief、what、uses、安装、安全、配图、介绍卡），`repeat.from` 记抄自哪条 | `scripts/carry_over.py` | 否 | — |
| 还没图的从 README 配图（连续在榜的先沿用第一次的图） | `scripts/enrich.py` | 否 | — |
| 查 GitHub 项目怎么试：官网、最新发布里的 Mac 安装包，写进每条的 `try_it`（查不到不影响出日报） | `scripts/try_links.py` | 否 | Actions 自带的 `GITHUB_TOKEN` |
| 校验和编号；从素材算过滤掉的名单（`dropped`）、扫描条数，从收藏夹挑「待试」最早的一个（`nudge`） | `scripts/validate.py` | 否 | — |
| 提交日报和快照到 main | `daily.yml` 的「提交」步 | 否 | — |
| 建站 | `publish.yml`、`scripts/build_site.py`、`web/` | 否 | — |
| 推飞书，定时任务等到 7 点再发：留下的每条一行，有介绍卡的打星 | `scripts/notify_feishu.py` | 否 | `FEISHU_WEBHOOK`、`FEISHU_SECRET` |
| 停更提醒：每天 9:30 查最新一期，前天或更早的就推飞书 | `.github/workflows/watchdog.yml` | 否 | 同上 |
| 周六周报：这周反复上榜的、收藏夹待试、下周先试哪个、各来源出货，AI 写 `data/weekly/<日期>.md` | `weekly.yml`、`prompts/weekly.md` | **是**（`DAILY_MODEL`） | 同写日报 |

收藏和深挖：网站或飞书上的按钮 → Cloudflare Worker（`worker/worker.js`）核对 `ACTION_KEY` → 触发 `favorite.yml` → `favorite.py` 存进 `data/favorites/`；点「深挖」时 AI 按 `prompts/deepdive.md` 给这条写完整介绍卡，存 `data/deepdive/<编号>.md`。网站上当天日报的条目、收藏夹和「收藏夹待试」都能点深挖。池子状态按钮（`op=status`）和 `pool.py` 还在，只是新日报不再用。

**只有「初筛」「写日报」「深挖」和「周报」用 AI，其余全是 Python 标准库脚本，换 AI 不用动。**

## 格式契约

- 同一天重跑日报：当天已经收藏的条目原样留下、编号不变，别的条目不占它的编号（`validate.py` 的 `saved`、`number`），收藏和深挖靠「日期-编号」对条目，乱了就会对错。
- 2026-12-31 起多了 `needs_today`（今天重点找的方向）和每条的 `need`（方向名或「其他」，名单以 `config/sources.json` 为准）；网站看到 `needs_today` 就按方向分组，更早的日报照原样显示。
- 日报 JSON 的结构写在 `prompts/daily.md` 的「输出」一节，`scripts/validate.py` 是最终裁判：必填字段、条数上限、枚举值（`uses.area` 只能是生活/工作/创业/宣传/科技，`hot`、`on`、`safety`、介绍卡的 `reviews.kind`）、链接、`what` 至少 40 字。网站（`web/app.js` 的 `renderTodayV4`）和飞书卡片（`notify_feishu.py` 的 `daily_card_v4`）都按这个结构读。改结构时四处一起改：`prompts/daily.md`、`validate.py`、`web/app.js`、`notify_feishu.py`。
- 2026-11-29 起的日报带 `"format": 4`（`validate.py` 写）。11-26 到 11-28 是 `format: 3`（机会池版：`today`、`opportunities`、`trending_brief`），11-01 到 11-25 有 3–5 个候选和 `actions`，11-01 以前还有 `news`（N）、`trends`（P）、`followups`。老日报照原样显示，不要删，也不再校验；网站顶栏去掉了「池子」，老日报里的「看整个池子」链接还能进。
- 栏目键沿用 `skills`（编号 S）和 `tools`（编号 G，现在放所有非 Skill 的 GitHub 仓库），收藏、深挖、Worker 都靠「日期-编号」找条目，不用改；已发布的日报不要重新编号。编号、`format`、`stats`、`nudge` 由 `validate.py` 补；`dropped`（带跳过原因 `why`）、星数、链接、配图由 `merge.py` 填，AI 不写、也不直接改日报文件。
- 连续在榜的条目 AI 只写 `repeat`（`first` 第一次写它的日期、`change` 这几天的变化），不重复分析，网站和飞书单独放在「连续在榜」。介绍由 `carry_over.py` 从更早日报里同一仓库最近一次的完整条目抄来（2026-12-30 仓库主人：「这里怎么连简单介绍都没了？」，只看名字看不出做什么），`repeat.from` 是抄自的「日期-编号」，网站据此显示那条的深挖；抄来的字不算进当天 9000 字，`validate.py` 也不再查。

## 已定的规则和原因

改这些之前先问仓库主人。

- **装到 Mac 和试用**（2026-12-30 仓库主人：「最好能有一个"一键安装"，直接帮我安装并收藏到本地」「GitHub 这个站，也可以让我一键使用或试用」，取代 11-29 的「一键搭建不用了」）：
  - Skills 条目有「装到 Mac」，GitHub 条目有「试用」，日报和收藏页都有。按钮打开 `ai-radar://skill/<日期-编号>` 或 `ai-radar://try/<日期-编号>`，由他 Mac 上的助手（`mac/`，说明见 `mac/README.md`）处理。手机上点了先收藏，回 Mac 在收藏页再点。
  - 链接里只有编号，仓库地址由助手从自己的日报里查，不要改成把仓库地址或命令放进链接：任何网页都能打开这个链接。
  - 装 Skill 只复制文件、不运行，也不调用 `npx skills add`；先做静态检查，命中就弹窗，默认不装；同名的不覆盖。原因：2026-12 skills.sh 上有大批带木马的假 Skill。
  - 放在 `AI项目/精选skills`（他定的），`~/.claude/skills` 和 `~/.agents/skills` 里只放链接；试用放在 `AI项目/GitHub试用-Trials`。每个文件夹里有一份「说明.txt」，写它是干嘛的、有什么用；点「装到 Mac」或「试用」同时进收藏夹（2026-12-30：「生成一个说明性的文本文件」「点安装的时候，也保存到我的收藏」「非常简单地去做」）。
  - 「搭起来」是打开终端里的 Claude Code 照 `试用任务.md` 做，命令在沙盒里跑，要密钥、花钱、装系统软件时停下来问。启动用 `env -i` 只带几个变量，沙盒挡住整个主目录，默认不放行网页服务（`allowLocalBinding` 在 macOS 上会连带放行本机所有端口，他本机有没设密码的数据库），要用时单独弹窗问。2026-12-30 实测他的终端配置导出了密钥，原来的写法第三方程序读得到。改启动方式或沙盒设置后，先看 `test_launch_drops_secrets` 过不过。
  - 助手不自动更新：改了 `mac/` 要在他 Mac 上重新跑一次 `mac/install.sh`。自测 `python3 mac/test_radar.py`。

- **按方向找，热榜只当补充**（2026-12-30 仓库主人：「全部重新再分析一遍，并主动告诉我应该怎么去抓到我想要的……并且进行调整」）。查 12 月 25 期得出的：
  - 热榜量的是「开发者觉得什么热」，不是「他用得上什么」。进过候选的 973 个项目里，带生意类话题的只有约 3%；同样的方向直接在 GitHub 上搜，有 2459 个 200 星以上、还在更新的，只有 72 个进过候选。外贸、获客这类工具常只有几十上百星，永远上不了热榜。他收藏的 25 条里一半以上是这类。
  - 所以主线换成 `needs`：每个方向配一组 GitHub 话题和中英文关键词（`fetch_needs`）。12-30 mark 又说「不一定非要做生意相关的，提高我自身效率、工作办公……都可以」「包括科技、互联网相关的技能，做网站、抓客户、SEO、GEO，以及相关的效率、工作生活」，所以分成「效率办公生活」7 个和「生意和互联网」9 个两组，每天各轮 3 个，两组都不断档，每个方向交给 AI 8 个没写过的，新的、老牌的、中文的都有。加方向、换词只改配置。
  - 挑哪些由 AI 初筛（`prompts/pick.md`），脚本只负责列名单。试过只按星数和涨速排：追番播放器、邮件开发框架这类会排到前面，几十星的外贸工具排不上。初筛看过没选的记在日报的 `passed` 里，120 天内按方向找时不再给，名额让给没看过的，现有的池子大约两个月看完一遍。
  - 同一个方向放在一批给 AI 横着比，做同一件事的只留最好的一两个（跳过原因「有更好的同类」要点名是哪个）。这是「精」的做法，不靠热度也不靠「他可能用不上」来筛。
  - 人工名单：`1c7/chinese-independent-developer`（每天几十个国内独立开发者的新网站，良莠不齐，初筛挑 3–6 个）；`openalternative`（按用途分类的开源软件清单，只用来给老牌项目加分，不直接收）。
  - Github Awesome 这类视频一期 35 个仓库，12 月 402 个只写了 3%，和热榜放一起初筛，不单独留名额。
  - 12 月被旧标准误删的 54 个放进 `config/backlog.txt`，每天补 8 个。往最上面加一行仓库名就能让日报写它。
  - 刷星的假仓库：60 星以上、几乎没人 fork 的直接去掉（`looks_fake`）。2026-12 有一批冒充商业软件安装包的，几天 480 星、0 fork。
  - 网站按方向分组，最上面「先看这几个」；以前写过、还在榜上的收起来，点开仍有介绍和图。
  - 发布前最后一关用 `validate.py --final`：没写完整的单条拿掉，其余照发，不让一两条的毛病把整期拦下来（12-30 试跑因为少写介绍卡整期没发出去）。

- **范围放宽、每条要能看懂**（2026-12-30 仓库主人：「质量不是很高……别把一些好的、但可能你认为对我没用的给筛掉了……需要精，多也没关系」「给我抓一些简介，还有它的图片示意图」）。查出的原因：AI 每天只用 11–14 步、一分钟左右，没打开过任何项目；2026-12-23 起 skills.sh 的趋势和 Hot 拿到的其实是总榜；HelloGitHub 只抓 RSS 摘要、一个月没出过一条；Trendshift 网页读不出项目名；22 条里 20 条是只有一行数字的连续在榜。改法：
  - 默认放进来，只按固定的几种原因跳过（工作生活都用不上、游戏或纯学术、纯底层库、视频生意、质量差、疑似刷量、重复、今天放不下），原因显示在网站底部。取代下面 11-27、11-29 的「帮助不大或拿不准的不放」「默认不放」和 35 条、9000 字上限。
  - 脚本先取好每个候选的 README、SKILL.md、截图，AI 分批读，每个候选都要有结果（`merge.py` 查）。
  - 每条有 `what`（至少 40 字）和图；README 没图用周刊配图或 GitHub 分享卡片。
  - Trendshift 由脚本读网页里嵌的榜单数据。
  - skills.sh 只抓总榜；2026-12 的假 Skill 潮（LeaderboardCoup）之后，安装量很大而星数很少的自动跳过。
  - 不变的：不写 AI 新闻、不找生意机会、不做视频内容生意。

- **日报只抓 GitHub 榜单和 Skills 榜单**（2026-11-27 仓库主人提出，11-29 定：「机会池停，一键搭建不用了」；规划见 https://claude.ai/artifact/MiSRqyVizgdgWbGQiAj15t ）。原因：他收藏的 23 条里 20 条是 GitHub 和 Skills，而且全停在「待试」，瓶颈不在发现，在不知道值不值得试、怎么装。具体：
  - 不精选几个：榜上对他生活、工作、创业、宣传有帮助的都列，每条初步分析；帮助不大或拿不准的不放（11-27 他嫌 80–120 条太多）。
  - 每条照原来 Skills / GitHub 栏目的介绍格式写和显示（11-30 他定的：「格式按之前的 Skills 和 GitHub 仓库介绍的格式来」）：`brief` 一句、`what`、`uses`（area 换成生活/工作/创业/宣传）、Skills 的 `hot`/`installs`/`popularity_note`/`install`、GitHub 的 `why_today`/增星/`setup`、安全、README 配图；网站用同一个 `itemRow`。校验上限 35 条，预计每天 10–25 条。过滤掉的由脚本列在网站底部。
  - 默认不放：编程框架和底层库、只服务某种语言的开发工具、游戏、学术和模型训练、硬件、视频生意、没许可证或已归档的；对上他具体项目时例外。
  - 对上他项目的每天写最多 3 张完整介绍卡（2026-12-31 起单独一步，和写日报分开），「效果」「别人怎么说」每条带打开过的链接，找不到写「还没人评价」。项目清单放仓库变量 `MY_PROJECTS`（仓库公开，不进仓库），没填时用 `prompts/daily.md` 里的默认清单。
  - 固定来源（11-27 在他 Mac 上核实）：GitHub Trending（总榜、Python、TypeScript、中文区日榜和周榜）、增星历史接口、Trendshift（AI 打开）、HelloGitHub；skills.sh 总榜/趋势/Hot、GitHub Skills 话题、anthropics/skills、ClaudeMarketplaces；YouTube：Github Awesome、IT咖啡馆「Github 一周热点」、AI LABS（洛克船长备选）。评价：HN、GitHub issue、YouTube、skills.sh 审核、X。不用：SkillsMP、ClawHub、Forkcast、GitHub Trending Digest、TikHub。
  - 停了：机会池、今日机会、7 条门槛和 100 分、按星期轮主线、每天的 opus 深挖、Product Hunt、V2EX、TrustMRR、TED、SAM.gov、Apify、issue 需求榜、行业话题搜索、新项目雷达。配置挪到 `config/sources.json` 的 `stopped`，脚本和 `data/opportunities/` 留着不删。
  - 一键搭建（复制给 Claude Code 的指令、Mac 上的 `/try`、云端试装）不做。（2026-12-30 他改了主意，见最上面「装到 Mac 和试用」。）
  - 只从锚定源挑过的条目里选（2026-11-30 他提：「跟踪每天汇总 GitHub Trending 的信息源，不用再全部抓」）。查过：每天的热榜汇总帖（OpenGithubs 日榜、github.hot、掘金热榜日榜）都是照搬官方日榜，不跟；1elel1/githubdailytrending 的 AI 解读 11-18 起停更；GitTrending 订阅源落后网站六周、作者不明。锚定：Trendshift、Github Awesome、IT咖啡馆、阮一峰周刊（新加，读 ruanyf/weekly 仓库的 markdown）、HelloGitHub、skills.sh 趋势和 Hot、AI LABS。官方日榜和 Skills 话题只当底数，`fetch.py` 的 `gate()` 按 `config/sources.json` 的 `github.gate` 过滤（涨星、周榜、在榜天数、被锚定源或 HN 提到），筛掉的个数在 raw 的 `cut`。12-01 第一期发现「在榜 3 天以上」这条把日榜 80 条留下 39 条，去掉了；对上项目的条目没写介绍卡时 `validate.py` 会要求补（每天最多 5 张）。
- 下面到「主令牌失效」之前是 2026-11-26 到 11-28 机会池版的规则，已被上一条取代，留作历史：

- **日报改成「每天把机会池往前推一步」**（2026-11-26 仓库主人在综合策划上选了「四步一起做」，策划见 https://claude.ai/artifact/QkcH5KJYLvEzipkkhLsD6N ）。原因：11-01 到 11-25 每天 3–5 个候选 100% 来自 TrustMRR 上别人做大的 SaaS，6 篇深挖全是「照抄不做、收窄到外贸版」；目标函数奖励的是别人的收入，不是他够不够得着渠道、收不收得到钱、有没有直接需求。具体：
  - 今日机会 0–1 个，先过 7 条硬门槛（MVP ≤14 天、起步 ≤$500、稳定后每周 ≤3 小时、不重销售不定制、有够得着的渠道、大陆个人收得到钱、至少一条直接需求证据），再按 100 分打分（需求和付费证据 25、获客渠道 25、经验匹配 20、自动化 15、7 天首单路径 10、收款合规 5）。75 分以上且池子里没有「验证中」才深挖，60–74 分进池子待研究，不到 60 分不进日报、写进 `leads`。没有合格的就写「今天没有合格的」，不凑数。
  - Show HN、Product Hunt、V2EX、X 只当线索；TrustMRR 每天最多 1 个候选、只算别人的收入基准，都不能单独当直接需求证据（`validate.py` 查证据域名）。
  - 五条主线按星期轮（`config/tracks.json` 的 `rotation`）：周一全球贸易、周二 SEO与GEO、周三供需撮合、周四海外宣传、周五图文自媒体、周六复盘（不出新机会）、周日对标。每条线那天看的页面和抓的数据在 `config/sources.json` 的 `track_sources`。
  - 深挖改成 7 天验证设计（三个窄切口对比、最可能错的假设、第一批 10 个客户、样品和报价、7 天实验和停止条件），保留收款、合规、90 天五道关，末尾「池子卡片」写回池子。
  - 机会池一次只验证 1 个，开始验证新的会把旧的自动改成暂停。收藏是动作，不是状态。仓库公开，池子只存脱敏的状态和数字。
  - GitHub 3–5 个，七成以上来自主线话题或 issue 需求，标 `stage`（工具链哪一环）和 `pairs_with`（和收藏里哪个搭）；没有 issue 需求或同类收入证据不许写「做托管版」。Skills 2–4 个，第一个是「本周装这个」。正文 1500 字左右，超过 3000 字校验不过。
- **主令牌失效时自动用备用密钥**（2026-11-26）：11-08 到 11-25 订阅令牌被吊销，日报停了 18 天。现在主令牌失败、配了 `ANTHROPIC_API_KEY` 就用它重写一次（按量付费），飞书卡片最上面提醒换令牌；另有 `watchdog.yml` 每天 9:30 查，两天没日报单独推一条。

- **7 点前做好、7 点推送**：他早上起来看。GitHub 定时任务常晚到很久（2026-10-31 到 11-02 每次都晚近 3 小时），加上每天要深挖今日机会，所以从 1:23 到 6:23 每小时排一次（2026-11-02 从 4:23 起的三次改成六次）；6 点前失败不发失败通知，等下一次重跑，6 点后还失败才通知。2026-11-27 起 GitHub 定时晚到 6 到 8 小时（11-27 的六次到 8:30 一次都没开始），改由 Cloudflare Worker 的定时器准点发 `daily_tick` 启动，GitHub 定时只兜底；Worker 用 wrangler 部署才会带上定时器。
- **日报只做三样**（2026-11-01 仓库主人定）：一人公司出海机会（高效、能自动化的那种）、GitHub 热门仓库、Skills。不写 AI 资讯，不用 TikHub 搜抖音、小红书（`platforms.py` 和「TikHub 试抓」已删），玩法风向和跟进栏也去掉了；X 只抓实践者账号和机会、Skills 相关的搜索。原因：他只要创业机会和能拿来用的工具，之前说过不看资讯，但一直没改到位。
- **机会分两步**（2026-11-01 到 11-25，已被上面的机会池取代，留作历史）：写日报时找 3–5 个候选（至少 1 个），每个要有打开过的、带数字的收入证据，2 条以上链接，点名的竞品，`validate.py` 检查；第一个候选是今日机会，由单独一步用更强的模型按 `prompts/deepdive.md` 深挖，网站和飞书卡片把深挖结论放在最前面。原因：10-17 定的门槛（收入证据 + 3 个竞品 + 5 条链接，凑不够就空）让 `sonnet` 在一次写日报里从没凑齐过，10-17 到 11-01 连续 16 期机会都是 0。深挖过的机会不再当今日机会（素材里的 `deepdived`，`validate.py` 也会拦）。
- **用法只写外贸、SEO、自媒体、供需、宣传、做产品六个方向**（2026-10-30 从四个扩到六个，跟着他转做海外生意）；安全「黄」只给要权限或凭证的、建仓不到 30 天的。
- **整期 1500 字左右（2026-11-26 起，深挖报告另算），超过 3000 字校验不过**：他在手机上扫读。11-01 到 11-25 是 5000 字以内。
- **跨期去重**：`fetch.py` 给前 7 天写过的条目标 `seen_before`，没有明显变化（星数翻倍、大版本、新的收入数字）的不再写。
- **五条长期主线**在 `config/tracks.json`，2026-10-17 定下，2026-10-20 把「AI短视频」换成「AI小工具」。2026-10-30 仓库主人转做「一个人做海外生意」，主线整个换成他的五个方向：全球贸易、SEO与GEO、图文自媒体、供需撮合、海外宣传；小工具、托管版和 API 是五个方向共用的产品形态，不再单列，Claude Code、Codex 和 Skills 的更新归 Skills 栏。
- **不做视频内容创业**（2026-10-20 仓库主人定）：AI 漫剧、faceless、数字人、AI UGC 这类靠生产视频赚钱的机会不写；视频工具只在本身好用时当工具收，每期最多 1 个。之前抖音、小红书搜回来的多是视频生意，他觉得太窄。
- **GitHub 榜单先由脚本预筛**：`fetch.py` 给日榜、周榜上的仓库补许可证、最后提交、fork 比例，记每日快照算前 7 天上榜天数，标出 HN、X 上同时出现的；没许可证、已归档、30 天没提交的标 `skip`。原因：星数只反映热度，单日暴涨里营销和围观多，连续上榜和有人讨论的才可能真有人用。
- **GitHub 按「能拿它做什么生意」挑**（2026-10-30 起，仓库主人在研究报告第六节第一批上点了「全做」）：
  - 候选仓库（日榜、行业话题、新项目）补许可证三档：能托管来卖（MIT、Apache、BSD、GPL 这类）、托管要公开改动（AGPL 这类）、不能托管来卖（BUSL、Elastic、SSPL、非商用）。GitHub 认不出的（NOASSERTION）读 LICENSE 原文按字样猜，猜的会标出来让 AI 核对。
  - 用 GitHub 2026-09-04 新出的星数历史接口（`/repos/{owner}/{repo}/stargazers/history`）补最近 7 天每天的增星，单日暴涨的标出来查刷星。
  - 日榜加中文区日榜（`spoken_language_code=zh`），两边对照找海外在火、中文圈还没写的；HelloGitHub 月刊 RSS 总留最新一期。新项目雷达一次取 100 个。
  - issue 需求榜（`raw.issue_demand`）：每天搜「要托管版」「愿意付钱」两类 issue，再查收藏过的仓库里点赞最多、还开着的 5 条。短语必须配 `in:title`，不然混进大量无关结果；「愿意付钱」排除 Claude Code、Codex 的额度抱怨。
  - 工具卡必填 `business`（能做什么生意，40 字以内）和 `license_tier`，可选 `demand`（issue 标题、链接、点赞数）和 `stars_7d`；网站和飞书卡片都显示。
  - 每天的 GitHub 搜索约 30 次，搜索接口每分钟最多 30 次，所以脚本每次搜索隔 2 秒；用 Actions 自带的 `GITHUB_TOKEN` 就够。
  - 不做的：抓 github.com 的搜索网页（robots.txt 禁止）；用 OSS Insight 趋势榜（2026-03-01 起没数据）；抓 star 用户名单（2026-07 起只有仓库管理员能看）。
- **Reddit RSS 不用了**：Reddit 2026-11-13 停 RSS，r/SideProject、r/microsaas 两个源 2026-10-30 去掉；机会候选改从 Show HN、Product Hunt、V2EX、acquire 和 issue 需求榜找。
- **深挖报告末尾三段固定写**：大陆个人怎么收款（先用 Creem 或 Dodo 这类代收平台，回款万里汇，不急着注册公司）、合规红线（发信、LinkedIn、WhatsApp、抓数据、开源许可证）、90 天五道关的过关数字。
- 脚本只用 Python 标准库，Actions 里不装依赖。
- 仓库是公开的（免费账号的 Pages 和 Actions 时长要求），所以数据和收藏夹别人能看到；**任何密钥都只放在 GitHub Secrets 和 Cloudflare 后台，不写进仓库**。

更细的原因写在各次提交说明里（`git log`），每条规则在 `prompts/daily.md` 里也附了依据。

## 改代码时注意

- 机器人每天往 main 提交 `data/daily/`、`data/trending/`、`data/favorites/`、`data/deepdive/`。改代码前先拉最新的 main。
- 本地自测（不用任何密钥）：
  - `python3 scripts/validate.py data/daily/<某天>.json`：校验一期（会就地补编号，先复制一份再试）。
  - `python3 scripts/build_site.py --single preview.html --preview`：生成单页预览。
  - `python3 scripts/fetch.py --date <日期>`：抓素材，没有密钥时只抓公开来源。
  - `python3 scripts/notify_feishu.py daily <日期>`：不配 `FEISHU_WEBHOOK` 时只打印卡片 JSON。
- 线上试跑：Actions → 每日日报 → Run workflow（手动运行总会重新生成当天这期并立刻推送）；只试飞书用「飞书推送测试」。
- 每次运行第一步「检查配置」把缺了哪些密钥写在运行摘要页。AI 那一步失败时，`scripts/claude_error.py` 把错误原因打在日志里。

## 换成别的 AI

写作标准（`prompts/daily.md`、`prompts/deepdive.md`）是普通中文说明，任何能干活的代理都能照着做；里面的 `WebSearch`、`WebFetch` 指「上网搜索」「打开网页」。和 Claude 绑定的只有三处：

1. `daily.yml` 的「Claude 写日报」（含备用密钥那步）、`weekly.yml` 的「Claude 写周报」和 `favorite.yml` 的「Claude 深挖」用的是 `anthropics/claude-code-action@v1`，`--allowedTools` 里是 Claude Code 的工具名。
2. 两个工作流里「检查配置」「准备 Claude 令牌」两步只认 `CLAUDE_CODE_OAUTH_TOKEN`、`ANTHROPIC_API_KEY`、`OPENROUTER_API_KEY`，没有就停。
3. `scripts/claude_error.py` 读的是 Claude Code 的运行记录格式。

换的时候把这三处换成对应代理的 GitHub Action，提示词照旧，例如：

| 代理 | Action | 密钥 | 要注意 |
|---|---|---|---|
| OpenAI Codex | `openai/codex-action@v1`，`prompt` 写法同现在，`sandbox: workspace-write` | `OPENAI_API_KEY` | 默认沙箱可能不让联网，要打开网页搜索和网络访问，第一次接时手动跑一次确认 |
| Google Gemini | `google-github-actions/run-gemini-cli` | Gemini API Key | 自带网页搜索和打开网页工具；它默认读 `GEMINI.md`，可以配置成读 `AGENTS.md` |
| 经 OpenRouter 用别家模型 | 不换 Action，只改 `DAILY_MODEL` 为 OpenRouter 的模型名 | `OPENROUTER_API_KEY` | Claude Code 配非 Claude 模型不保证能用，搜索等工具可能失效，不推荐 |

换完先手动跑一期，确认三件事：`validate.py` 通过；介绍卡里「效果」「别人怎么说」和 Skills 安全检查的链接真的打开过；字数和条数接近之前几期。写作质量取决于模型，`DAILY_MODEL` 默认 `sonnet`，深挖默认 `opus`。

只想用不带工具的普通对话接口（一次请求出一份 JSON）也行，但要先把「打开网页核实链接、读 Trendshift、读 SKILL.md 做安全检查」这些事挪到脚本里做，再把核实结果放进素材，这是较大的改造。

## 还没定的事（2026-12-30）

- X 搜索接口返回 410，Skills 讨论抓不到；只影响介绍卡的「别人怎么说」。

- **项目清单**：仓库主人还没填。在仓库 Settings → Secrets and variables → Actions → Variables 加 `MY_PROJECTS`，一行一个「项目名｜在哪｜用什么｜想找什么样的工具」；不填就按 `prompts/daily.md` 的默认清单。
- 按方向找跑两周（约 2027-01-14）后复盘：哪个方向他收藏得多就多给名额，不出货的方向换词或停；补漏队列一周左右排完。
- 写日报用 Sonnet 还是 Opus：初筛默认 Opus（`PICK_MODEL`），写介绍默认 Sonnet，要换在仓库变量 `DAILY_MODEL` 填 `opus`，更费订阅额度，等他定。
- 旧的复盘计划（约 2026-12-13，没做，并到上面）：每天实际留多少条、他收藏了多少、试了哪些、哪个来源贡献了收藏；不出货的来源删掉，条数上限按实际调。
- 收藏夹状态（待试、观察）网站上还改不了，试完要改得手动改 `data/favorites/` 里的 `status`；要不要加按钮没定。
- 洛克船长频道的 channel_id 还没查（`config/sources.json` 的 `youtube.backup_channels`）。
- Cloudflare Worker：2026-10-21 已部署并测通（`https://ai-radar-act.markyradar2.workers.dev`，写在 `config/site.json` 的 `worker_url`；仓库变量 `WORKER_URL` 填了则以它为准）。注意：`*.workers.dev` 在国内不开代理基本打不开，按钮要开着代理点；以后想不开代理也能点，备选是飞书多维表格工作流，见项目文件 `ai-radar-analysis/飞书一键收藏方案比较-2026-10-21.md`。可选的 KV（已读状态多设备同步）没配。Worker 定时器（PR #10）要用 wrangler 部署一次才生效。
- 收藏后的深挖仍用 `opus`（`DEEPDIVE_MODEL`），只在他点的时候跑；额度紧时改成 `sonnet`。
