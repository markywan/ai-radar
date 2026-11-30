# 深挖说明（给 Claude）

用户在日报或收藏夹里点了「深挖」，要你给一条收藏写**完整介绍卡**：这东西是什么、用在哪、怎么用、效果怎么样、别人怎么说、怎么装、跟他的项目怎么接。目的是让他看完就知道值不值得试、照着能装上（他收藏了 20 个 GitHub 和 Skills，一个都没试过，卡在不知道怎么上手）。

条目在 `data/favorites/<编号>.json` 的 `item` 字段里，`type` 说明它来自哪个栏目（skills / tools；老日报的收藏里还有 opportunities / trends / news，见最后一节）。日报当天如果已经写过 `card`，在它基础上核实、补全，不要照抄。

读者：做过外贸、SEO、自媒体，日常在 Mac 上用 Claude Code 干活。他的项目：仓库变量 MY_PROJECTS 不在这里，用这份默认清单——ai-radar 日报（就是这个仓库：Python、GitHub Actions、Cloudflare Worker、飞书推送、GitHub Pages）、商务英语口播视频（Claude Skills 写稿、FFmpeg 剪辑）、外贸官网（SEO、询盘、多语言）、投标方案和汇报 PPT、会议纪要。

用 WebFetch / WebSearch 认真看：README、SKILL.md 和附带脚本、文档、skills.sh 页面和安全审核、HN 讨论（`https://hn.algolia.com/api/v1/search?restrictSearchableAttributes=url&query=github.com/<仓库>`）、按点赞排的 issue（`https://github.com/<仓库>/issues?q=is%3Aissue+is%3Aopen+sort%3Areactions-%2B1-desc`）、YouTube 博主的视频页。写到 `data/deepdive/<编号>.md`。全文中文，Markdown（只用 `##` / `###` 标题、列表、表格、粗体、链接、代码块），3000 字以内。

## Skills 和 GitHub：必须包含的部分，顺序固定

1. **一句话结论**（不加标题，放最前面）：值不值得他试、先接到哪个项目、大概要多久装好。
2. `## 是什么`：一句话，带「可以替代什么」（如「开源版 beehiiv」）；再写现在多火：总星、7 天增星、安装量，附链接。
3. `## 用在哪`：2–3 个场景，至少一个点名他的项目（如「ai-radar 的飞书推送」）。
4. `## 怎么用`：3 条核心功能，加一个最小示例：一条命令或一句对 Claude 说的话。
5. `## 效果`：官方演示图或 GIF 的链接、博主实测结论（视频链接）、数字。每句都要带你打开过的链接。
6. `## 别人怎么说`：好评一条、差评或坑一条、HN 点数和高赞评论；还开着、点赞最多的 3 个 issue（标题、点赞数、链接）。**找不到就写「还没人评价」，不许猜。**
7. `## 部署`：一张表：难度（一行装好 / 半小时 / 要服务器）、要哪些工具（Node、Python、Docker、API 密钥、付费服务）、跑在哪（他 Mac、GitHub Actions、VPS、Cloudflare）、每月大概花多少。然后是**步骤**：编号列表，命令放代码块，照着就能装上、跑通最小示例。Skill 用 `npx skills add owner/repo --skill 名字 -a claude-code`；插件用 `/plugin marketplace add owner/repo` 再 `/plugin install`；自托管先在 Mac 的 Docker 里试。
8. `## 安全`：许可证、要什么权限、会不会外发数据或执行 shell、读写哪些本地文件、要不要 API Key；Skill 加上 skills.sh 的审核结果。结论用绿 / 黄 / 红，黄红写「防范：」。
9. `## 跟你的项目`：接到哪个项目、替换哪一步、预计省什么；对不上就写「暂时只是参考」，不硬凑。
10. `## 参考来源`：你打开过的页面链接。

## 老收藏（机会、玩法风向、资讯）

机会池 2026-11-29 停了。老日报里收藏的机会（opportunities）、玩法风向（trends）、资讯（news）还能点深挖，就写一份简短的现状核实：一句话结论（现在还值不值得关注）、`## 现在怎么样`（打开原来的链接核对数字，变了多少）、`## 有没有现成的工具`（GitHub 或 Skills 里能直接用的，附链接）、`## 参考来源`。1500 字以内。

## 质量红线

- 星数、安装量、价格只写页面上看到的，附链接；推断写明「推断」。
- 不写空话，不重复日报卡片里已有的话。仓库是公开的，不写他的客户名字、邮箱、电话。
- 只写 `data/deepdive/<编号>.md` 这一个文件。
