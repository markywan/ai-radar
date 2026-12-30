# AI 雷达助手（装在 Mac 上）

日报网站上的「装到 Mac」和「试用」按钮靠它干活。网页自己不能往电脑里写文件，所以点按钮时浏览器打开一个 `ai-radar://` 链接，macOS 把它交给这个小程序。

## 安装

```bash
bash mac/install.sh "$HOME/AI项目"
```

参数是总目录，里面会建「精选skills」，第一次搭项目时再建「GitHub试用-Trials」。双击 `~/Applications/AI雷达助手.app` 会打开「精选skills」。更新就再运行一次，卸载用 `bash mac/install.sh --uninstall`。

## 装到 Mac（Skills）

1. 按日报编号查到仓库，下载源码包，找出这条说的是哪个 Skill；说不准就列出来让你勾。
2. 检查：带程序或压缩包、下载脚本直接运行、读密钥和钥匙串、藏了看不见的字符、安装量和星数对不上。查到就弹窗，默认不装。
3. 只复制文件到 `精选skills/<名字>/`，不运行仓库里的东西；写一份 `说明.txt`（是干嘛的、有什么用、怎么用），深挖过的再存一份 `完整介绍.md`，更新 `精选skills/目录.md`。
4. 在 `~/.claude/skills`（有 Codex 的话还有 `~/.agents/skills`）放一个指过去的链接，不用重启就能用。原来有同名 Skill 的不动，会告诉你。

不想要了，删掉 `精选skills` 里那个文件夹就行，链接下次安装时自动清掉。更新时旧版挪到 `精选skills/.旧版本/`。

整套插件（claude-mem、superpowers 这类，几十个 Skill 加后台功能）不拆开装，弹窗里给 `/plugin` 命令，复制到 Claude Code 里粘贴。

## 试用（GitHub 项目）

弹出几种试法让你选：下载 Mac 安装包、打开官网、让 Claude Code 搭起来、当作 Skill 装。安装包走浏览器下载，macOS 自己的安全检查照常。

「搭起来」会把源码放进 `GitHub试用-Trials/<项目名-作者>/源码`，打开终端让 Claude Code 照 `试用任务.md` 做。不要了删掉这个文件夹，下载的依赖也都在里面。

第三方程序拿不到你电脑里的东西，靠这几层：

- 启动时只带 PATH、HOME 这几个变量，终端配置里导出的密钥不传进去。
- 沙盒里读不到主目录（只放行这个文件夹和 node、uv 等工具），也写不到外面，不许跳出沙盒重试。连 npm、PyPI 以外的网站先问。
- 默认不能开网页服务，也连不到本机的数据库等服务。macOS 上这两件事是同一个开关，所以要开网页的项目，再点一次「试用」选「放行网页服务」，看清本机开着什么再决定，只管那一次。
- 你平时配的 MCP 服务不加载。
- 任务第一步先验证上面几条管用，不管用就停。

沙盒设置放在 `~/Library/Application Support/ai-radar/trials/`，不在试用文件夹里，项目改不到。

## 出问题

- 记录在 `~/Library/Logs/ai-radar.log`。
- 连不上 GitHub：打开代理。代理只给浏览器用时，在 `~/Library/Application Support/ai-radar/config.json` 里加 `"proxy": "http://127.0.0.1:端口"`。
- 自测：`python3 mac/test_radar.py`（不联网、不弹窗）。
