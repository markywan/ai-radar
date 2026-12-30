#!/usr/bin/env python3
"""把抓来的素材整理成「一个项目一份档案」，分批给写日报的 AI 读。

  python3 scripts/material.py data/raw/2026-12-30.json

之前 AI 只看一份几十万字的素材清单，十来步就写完，没打开过任何项目，介绍照抄仓库自己的宣传语。
现在由脚本先把每个候选的 README（中文版优先）、Skill 的 SKILL.md 和截图都取好，分批写成 batch-NN.json，
AI 逐批读完才写得出来，每个候选都要给出「写」或「跳过的原因」（merge.py 检查）。

2026-12-30 起分两步，候选先初筛再取详情：
  python3 scripts/material.py --shortlist data/raw/2026-12-30.json   # 写 shortlist.md（一行一个），AI 按 prompts/pick.md 挑，写 picks.json
  python3 scripts/material.py data/raw/2026-12-30.json               # 按 picks.json 取详情分批；没有 picks.json 就按名次取
来源四路，名额在 config/sources.json：按方向找（主线，GitHub 搜索）、补漏队列、榜单周刊视频、独立开发者登记的新网站。同一个方向放在同一批，AI 可以横着比。

产出（data/raw/<日期>/，不提交）：
  batch-01.json…   要 AI 判断和写的新候选，每个方向一批，其余每批 BATCH 个
  index.json       项目清单、博主视频、批次列表
  candidates.json  全部候选（含连续在榜、自动跳过的），merge.py 拼日报用
"""
import base64
import datetime as dt
import json
import re
import sys
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import enrich  # noqa: E402
import fetch  # noqa: E402
from validate import AREAS  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BATCH = 8               # 每批几个候选
CONFIG = ROOT / "config/sources.json"
QUOTA = {"backlog": 8, "lists": 20, "lists_shown": 160}   # 默认名额，config 的 quota 能改
README_CHARS = 2200
SKILL_CHARS = 900
REPEAT_DAYS = 14        # 这些天里写过、今天还在榜上的，算连续在榜（脚本自动写，AI 不用管）
COVERED_DAYS = 45       # 热榜上的条目：最近一次写它超过这么多天、又重新上榜的，当新的再写一次；其余写过就不再出现
REJECT_DAYS = 60        # 这些天里 AI 以硬理由跳过的，不再重复判断
PASSED_DAYS = 120       # 按方向找时初筛没选的，这么多天后才再给看一次（项目会变）
HISTORY_DAYS = 3650     # 写过没有，查全部老日报
HARD_SKIPS = ("工作生活都用不上", "游戏或纯学术", "质量差", "纯底层库", "视频生意", "疑似刷量", "有更好的同类", "只适合别的国家")
LATER = "今天放不下"
PASSED = "初筛没选"
RANK_LISTS = {"GitHub 日榜", "GitHub 周榜", "GitHub 月榜", "中文日榜", "Skills 话题", "skills.sh 总榜", "Trendshift"}
BY_NEED, BACKLOG, ALT = "按方向找", "补漏", "开源替代品清单"


def key_of(repo, url):
    repo = str(repo or "").strip().strip("/")
    if re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        return repo.lower()
    m = re.match(r"https?://(?:www\.)?(?:github\.com|skills\.sh)/([\w.-]+/[\w.-]+)", str(url or ""))
    return m.group(1).lower() if m else fetch.norm_url(url)


def collect(raw):
    """素材里所有来源的条目按仓库合并（skills.sh 上同一个仓库的几十个 Skill 算一个项目）。"""
    out = {}

    def add(r, on, repo=None, url=None):
        repo = repo or r.get("repo")
        url = url or r.get("url")
        k = key_of(repo, url)
        if not k:
            return None
        c = out.setdefault(k, {"key": k, "repo": repo, "url": f"https://github.com/{repo}" if repo else url,
                               "name": (repo or "").split("/")[-1], "on": [], "skills": [], "notes": []})
        if on and on not in c["on"]:
            c["on"].append(on)
        for f in ("description", "language", "stars_total", "stars_today", "stars_week", "stars_month", "stars_7d",
                  "days_on_list", "license", "license_tier", "screen", "skip", "age_days", "fork_ratio", "homepage", "topics", "hn"):
            if r.get(f) not in (None, "", []) and c.get(f) in (None, "", []):
                c[f] = r[f]
        for v in r.get("youtube") or []:
            mention(c, v.get("channel"))
        for v in r.get("curated") or []:
            mention(c, v.get("channel"))
        return c

    def mention(c, channel):
        if channel and channel not in c["on"]:
            c["on"].append(channel)

    for r in raw.get("github_trending") or []:
        page = r.get("on_page") or ""
        on = "GitHub 周榜" if "weekly" in page else "GitHub 月榜" if "monthly" in page else "GitHub 日榜"
        c = add(r, on)
        if not c:
            continue
        for flag, label in (("zh_list", "中文日榜"), ("stars_week", "GitHub 周榜"), ("stars_month", "GitHub 月榜")):
            if r.get(flag) and label not in c["on"]:
                c["on"].append(label)
    for r in raw.get("trendshift") or []:
        add(r, "Trendshift")
    for r in raw.get("skill_repos") or []:
        add(r, "Skills 话题")
    for r in (raw.get("skills_sh") or {}).get("all-time") or []:
        c = add(r, "skills.sh 总榜", url=f"https://github.com/{r['repo']}")
        if c:
            c["skills"].append({k: r.get(k) for k in ("name", "installs", "installs_7d", "new_on_all_time", "url", "install")
                                if r.get(k) is not None})
    for r in raw.get("need_repos") or []:
        c = add(r, BY_NEED)
        if c:
            if not c.get("need"):
                c.update(need=r["need"], bucket=r["bucket"], rank=r["rank"])
            if r.get("alt"):
                c["alt"] = r["alt"]
                mention(c, ALT)
    for i, repo in enumerate(raw.get("backlog") or []):
        c = add({"repo": repo}, BACKLOG)
        if c:
            c["queue"] = i
    for r in raw.get("youtube_repos") or []:
        add(r, None)
    for r in raw.get("curated_repos") or []:
        add(r, None)
    # 周刊、月刊里人工写的中文介绍和配图
    for e in raw.get("curated") or []:
        repos = e.get("repos") or []
        k = key_of(repos[0] if repos else None, e.get("url"))
        c = out.get(k)
        if not c:
            c = out[k] = {"key": k, "repo": repos[0] if repos else None,
                          "url": f"https://github.com/{repos[0]}" if repos else e.get("url"),
                          "name": repos[0].split("/")[-1] if repos else e.get("title"), "on": [], "skills": [], "notes": []}
        mention(c, e.get("channel"))
        c["notes"].append({"source": e.get("channel"), "text": e.get("description"), "url": e.get("issue_url")})
        if e.get("image"):
            c.setdefault("curated_image", e["image"])
    return out


def load_days(date, days):
    d0 = dt.date.fromisoformat(date)
    for p in sorted((ROOT / "data/daily").glob("*.json")):
        try:
            d = dt.date.fromisoformat(p.stem)
        except ValueError:
            continue
        if d0 - dt.timedelta(days=days) <= d < d0:
            try:
                yield p.stem, (d0 - d).days, json.loads(p.read_text("utf-8"))
            except ValueError:
                continue


def history(date):
    """以前写过的（key → 第一次写的日期、最近一次离今天几天、用在哪一类）、最近以硬理由跳过的（key → 原因）、
    按方向找时初筛看过没选的（key）。"""
    written, rejected, passed = {}, {}, set()
    for day, ago, doc in load_days(date, HISTORY_DAYS):
        for section in ("skills", "tools"):
            for it in doc.get(section) or []:
                k = key_of(it.get("repo"), it.get("url"))
                w = written.setdefault(k, {"first": day, "section": section, "url": it.get("url"), "name": it.get("name")})
                w["ago"] = ago
                if it.get("need"):
                    w["need"] = it["need"]
                areas = [u.get("area") for u in it.get("uses") or [] if isinstance(u, dict)]
                areas = [a for a in areas + [it.get("area")] if a in AREAS]  # 老日报里还有「外贸」这类旧分类
                if areas:
                    w["area"] = areas[0]
                if (it.get("repeat") or {}).get("first"):
                    w["first"] = min(w["first"], it["repeat"]["first"])
        if ago <= PASSED_DAYS:
            passed.update(doc.get("passed") or [])
        if ago <= REJECT_DAYS:
            for x in doc.get("dropped") or []:
                if x.get("why") in HARD_SKIPS:
                    rejected[key_of(x.get("repo"), x.get("url"))] = x["why"]
    for p in (ROOT / "data/favorites").glob("*.json"):
        try:
            it = json.loads(p.read_text("utf-8")).get("item") or {}
        except (OSError, ValueError):
            continue
        k = key_of(it.get("repo"), it.get("url"))
        written.setdefault(k, {"first": p.stem[:10], "section": "tools", "ago": 0, "url": it.get("url"), "name": it.get("name")})
    return written, rejected, passed


def suspicious(c):
    """skills.sh 上 2026-12 出过上万个带木马的假 Skill（仓库名多以 -kit 结尾），安装量可以刷。
    安装量很大而 GitHub 星数极少的，不推荐。"""
    installs = max((s.get("installs") or 0 for s in c["skills"]), default=0)
    stars = c.get("stars_total")
    if installs >= 20000 and stars is not None and stars < 100:
        return True
    return bool(c["skills"] and (c.get("repo") or "").lower().endswith("-kit") and (stars or 0) < 100)


def priority(c):
    return (len(c["on"]) + (2 if c.get("notes") else 0), c.get("stars_today") or 0, c.get("stars_week") or 0,
            c.get("stars_7d") or 0, c.get("stars_total") or 0)


def pools(new, cfg):
    """初筛要看的两份名单：每个方向一份（新的、老牌的、中文的轮流排，最多 shortlist 个），和各种榜单、周刊、视频里的一份。
    第三个返回值是补漏队列里今天该排到的几个，直接进，不用初筛。"""
    size, quota = (cfg.get("needs") or {}).get("shortlist", 40), {**QUOTA, **(cfg.get("quota") or {})}
    needs, taken = {}, set()
    for need in dict.fromkeys(c["need"] for c in new if c.get("need")):
        groups = [sorted((c for c in new if c.get("need") == need and c["bucket"] == b), key=lambda c: c["rank"])
                  for b in ("新", "老牌", "中文")]
        out = []
        while len(out) < size and any(groups):
            out += [g.pop(0) for g in groups if g]
        needs[need] = out[:size]
        taken |= {c["key"] for c in needs[need]}
    rest = [c for c in new if c["key"] not in taken]
    queue = sorted((c for c in rest if BACKLOG in c["on"]), key=lambda c: c["queue"])[:quota["backlog"]]
    taken |= {c["key"] for c in queue}
    lists = sorted((c for c in rest if c["key"] not in taken and (c.get("notes") or set(c["on"]) - {BY_NEED, BACKLOG, ALT})),
                   key=lambda c: (bool(c.get("notes") or RANK_LISTS & set(c["on"])), priority(c)), reverse=True)
    return needs, lists, queue


def choose(new, cfg, picks=None, sites=None):
    """今天给 AI 读详情的。picks 是初筛结果（picks.json）：{"needs": {方向: [key…]}, "lists": [key…], "sites": [key…]}；
    没有初筛结果（那一步失败了）就按名次取。返回 (挑中的, 没挑中的榜单条目, 方向搜索里看过没选的 key)。"""
    quota = {**QUOTA, **(cfg.get("quota") or {})}
    needs, lists, queue = pools(new, cfg)
    picked, passed, seen = [], [], set()

    def take(pool, keys, limit, lane):
        want = [str(k).lower() for k in keys] if keys is not None else [c["key"] for c in pool]
        by_key = {c["key"]: c for c in pool}
        for k in list(dict.fromkeys(want)):
            if limit and k in by_key and k not in seen:
                seen.add(k)
                limit -= 1
                picked.append({**by_key[k], "lane": lane})

    per_need = (cfg.get("needs") or {}).get("per_need", 8)
    for need, pool in needs.items():
        chosen = (picks or {}).get("needs", {}).get(need)
        if chosen and not {str(k).lower() for k in chosen} & {c["key"] for c in pool}:
            chosen = None  # 一个都对不上名单（名字抄错了），这个方向按名次取
        take(pool, chosen, per_need, "need")
        if chosen:
            passed += [c["key"] for c in pool if c["key"] not in seen]
    take(queue, None, quota["backlog"], "backlog")
    take(lists, picks.get("lists") if picks else None, quota["lists"], "lists")
    if picks:  # 新网站只有初筛挑了才进：几十条里大半用不上，没有初筛结果就不放
        take(sites or [], picks.get("sites") or [], (cfg.get("sites") or {}).get("max_picks", 6), "sites")
    left = [{**c, "why": PASSED if picks and i < quota["lists_shown"] else LATER} for i, c in enumerate(lists) if c["key"] not in seen]
    return picked, left, passed


def split(cands, date):
    """分成三份：没写过的、连续在榜的、自动跳过的（带原因）。"""
    written, rejected, passed = history(date)
    new, repeats, skipped = [], [], []
    for c in cands.values():
        w = written.get(c["key"])
        ranked = RANK_LISTS & set(c["on"])
        searched = not ranked and not c.get("notes") and (c.get("need") or BACKLOG in c["on"])  # 只是我们自己搜出来的
        if w and not (ranked and w["ago"] > COVERED_DAYS):
            if w["ago"] <= REPEAT_DAYS and ranked:
                repeats.append({**c, "first": w["first"], "section": w["section"], "area": w.get("area", "工作"),
                                "need": w.get("need") or c.get("need"), "prev_url": w.get("url"), "prev_name": w.get("name")})
            continue  # 写过、现在只在周刊月刊或方向搜索里的，不用再出现
        if w:  # 隔了很久又上榜的，只从榜单那边进，不占方向的名额
            c.pop("need", None)
        if c["key"] in passed:  # 按方向找时初筛看过没选的，不再占名额；它自己上了榜单、周刊的话还能从那边进来
            c.pop("need", None)
            if searched:
                continue
        why = ("疑似刷量" if suspicious(c) or (c.get("fork_ratio") is not None and fetch.looks_fake(c)) else rejected.get(c["key"])
               or ("质量差" if c.get("skip") and "已归档" in (c.get("screen") or []) else None))
        if not why:
            new.append(c)
        elif not searched:
            skipped.append({**c, "why": why})
    return new, repeats, skipped


# ---------- 取 README、SKILL.md、配图 ----------

README_NAMES = ("README.zh-CN.md", "README_CN.md", "README.zh.md", "README_zh.md", "README-CN.md", "README.md", "readme.md")


def get_readme(repo):
    """中文版优先；有些中文文件只是一句「请看 README.md」，太短的接着找，都短就取最长的。"""
    best = ""
    for name in README_NAMES:
        try:
            with enrich.get(f"https://raw.githubusercontent.com/{repo}/HEAD/{name}") as r:
                text = r.read().decode("utf-8", "replace")
        except Exception:  # noqa: BLE001
            continue
        if len(text) >= 800:
            return text
        best = max(best, text, key=len)
    return best


def clean_md(text, limit):
    """去掉徽章、图片、HTML 标签和大段代码，只留能读的文字。"""
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r"```.*?```", lambda m: m.group(0) if len(m.group(0)) < 200 else "", text, flags=re.S)
    text = re.sub(r"\[?!\[[^\]]*\]\([^)]*\)(\]\([^)]*\))?", "", text)
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\n\s*\n+", "\n", re.sub(r"[ \t]+", " ", text))
    return text.strip()[:limit]


# README 开头常只有口号，能不能在 Mac 上用、怎么装、要不要钱写在后面（12-30 写样张时有好几个是这样）
KEY_LINE = re.compile(r"npx |npm i|pip install|uv tool|brew install|docker compose|/plugin |plugin install|marketplace add|claude mcp add"
                      r"|只支持|仅支持|不支持|only (?:supports?|works|runs)|requires? |需要 ?(?:Node|Python|Docker|macOS|Windows)"
                      r"|free (?:plan|tier)|pricing|per month|收费|计费|付费|商用|commercial|封号|风控", re.I)


def key_lines(text, limit=8):
    """README_CHARS 之后还提到安装、平台、价格、许可、风险的几行。"""
    rest, out = clean_md(text, 60000)[README_CHARS:], []
    for line in rest.splitlines():
        line = line.strip(" #>-*|")
        if 12 <= len(line) and KEY_LINE.search(line) and line[:160] not in out:
            out.append(line[:160])
            if len(out) == limit:
                break
    return out


def skill_doc(repo, names):
    """榜上安装最多的那个 Skill 的 SKILL.md 开头（判断是做什么的、会不会执行命令）。"""
    if not names:
        return None
    try:
        tree = fetch.get_json(f"https://api.github.com/repos/{repo}/git/trees/HEAD?recursive=1", fetch.gh_headers())
    except Exception:  # noqa: BLE001
        return None
    paths = [t["path"] for t in tree.get("tree", []) if t["path"].endswith("SKILL.md")]
    for n in names:
        for p in paths:
            if p == f"{n}/SKILL.md" or p.endswith(f"/{n}/SKILL.md"):
                try:
                    text = fetch.get(f"https://raw.githubusercontent.com/{repo}/HEAD/{urllib.parse.quote(p)}")
                except Exception:  # noqa: BLE001
                    return None
                return {"path": p, "text": text[:SKILL_CHARS]}
    return None


def page_info(url):
    """不在 GitHub 上的工具和网站：取网页的分享图（og:image）和正文开头。返回 (图, 文字)。"""
    try:
        page = fetch.get(url, timeout=15)[:400000]
    except Exception:  # noqa: BLE001
        return None, ""
    m = (re.search(r'<meta[^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\'][^>]+content=["\']([^"\']+)', page, re.I)
         or re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\']og:image', page, re.I))
    text = re.sub(r"(?is)<(script|style|svg|noscript)\b.*?</\1>", " ", page)
    return urllib.parse.urljoin(url, m.group(1)) if m else None, fetch.strip_tags(text, README_CHARS)


def pick_images(c, readme):
    """README 里的截图 → 周刊月刊里的配图 → 官网的分享图 → GitHub 仓库的分享卡片（名字、简介、星数），保证每条都有图。"""
    imgs = []
    if c.get("repo") and readme:
        ranked = []
        for idx, u in enumerate(enrich.candidates(c["repo"], readme)[:12]):
            info = enrich.probe(u)
            if info and enrich.looks_like_screenshot(info[1]):
                ranked.append((info[0] == "image/gif", bool(enrich.SOFT.search(u)), idx, u))
                if len(ranked) >= enrich.MAX_IMAGES:
                    break
        imgs = [r[-1] for r in sorted(ranked)]
    if c.get("curated_image") and c["curated_image"] not in imgs:
        imgs.append(c["curated_image"])
    site = str(c.get("homepage") or "")
    if not imgs and c.get("repo") and not c.get("page_image") and site.startswith("http") and "github.com" not in site:
        c["page_image"] = page_info(site)[0]   # README 没有截图的，官网的分享图比 GitHub 卡片更看得出是什么
    if not imgs and c.get("page_image") and not enrich.probe(c["page_image"]):
        c.pop("page_image")
    if not imgs and c.get("repo") and not c.get("page_image"):
        imgs = [f"https://opengraph.githubassets.com/1/{c['repo']}"]
    if not imgs and c.get("page_image"):
        imgs = [c.pop("page_image")]
    return imgs[:enrich.MAX_IMAGES]


def dossier(c):
    repo = c.get("repo")
    if repo and (c.get("stars_total") is None or "license" not in c):
        try:
            m = fetch.repo_brief(repo)
            for f in ("description", "stars_total", "license", "license_tier", "screen", "age_days", "homepage", "topics"):
                if m.get(f) not in (None, "", []) and c.get(f) in (None, "", []):
                    c[f] = m[f]
        except Exception:  # noqa: BLE001
            pass
    readme = get_readme(repo) if repo else ""
    if not repo or c.get("lane") == "sites":
        c["page_image"], c["page"] = page_info(c["url"])
    c["images"] = pick_images(c, readme)
    c["readme"] = clean_md(readme, README_CHARS)
    more = key_lines(readme) if readme else []
    if more:
        c["readme_more"] = more
    top = sorted(c["skills"], key=lambda s: -(s.get("installs") or 0))
    doc = skill_doc(repo, [s["name"] for s in top[:3]]) if repo and c["skills"] else None
    if doc:
        c["skill_md"] = doc
    c["skills"] = top[:8]
    return c


def grouped(new):
    """分批：每个方向单独一批（同类放一起好比较），补漏一批，榜单和周刊按 BATCH 个一批。"""
    out = []
    for need in dict.fromkeys(c["need"] for c in new if c["lane"] == "need"):
        out.append((f"按方向找：{need}", [c for c in new if c["lane"] == "need" and c["need"] == need]))
    for name, title in (("backlog", "补漏：以前错过的"), ("lists", "榜单、周刊和视频里挑的"), ("sites", "独立开发者昨天登记的新网站")):
        same = [c for c in new if c["lane"] == name]
        out += [(title, same[i:i + BATCH]) for i in range(0, len(same), BATCH)]
    return out


def shortlist(raw, date, cfg):
    """写初筛名单 shortlist.md：一行一个，名字、星数、年龄、一句话介绍。"""
    new, _, _ = split(collect(raw), date)
    needs, lists, _ = pools(new, cfg)
    want = {n["name"]: n["want"] for n in (cfg.get("needs") or {}).get("list") or []}

    def line(c, extra=""):
        text = " ".join(str(c.get("description") or "").split())
        notes = "；".join(n["text"] for n in c.get("notes") or [] if n.get("text"))
        nums = [f"★{c['stars_total']}" if c.get("stars_total") is not None else "", f"建仓 {c['age_days']} 天" if c.get("age_days") else "",
                f"今日 +{c['stars_today']}" if c.get("stars_today") else "", extra]
        return f"- {c['key']} | {' '.join(x for x in nums if x)} | {(notes or text)[:170]}" + (f" | 开源替代品清单：{c['alt'][:80]}" if c.get("alt") else "")
    out = [f"# {date} 初筛名单\n"]
    for need, pool in needs.items():
        out += [f"\n## 方向：{need}（{want.get(need, '')}）\n"] + [line(c, c["bucket"]) for c in pool]
    out += ["\n## 新网站（国内独立开发者昨天登记的）\n"] + [f"- {c['key']} | {c['name']}：{c['description']}" for c in new_sites(raw, date, cfg)]
    shown = {**QUOTA, **(cfg.get("quota") or {})}["lists_shown"]
    out += ["\n## 榜单、周刊和视频\n"] + [line(c, "、".join(c["on"][:4])) for c in lists[:shown]]
    folder = ROOT / "data/raw" / date
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "picks.json").unlink(missing_ok=True)  # 同一天重跑，上一次的初筛作废
    (folder / "shortlist.md").write_text("\n".join(out) + "\n", "utf-8")
    print(f"初筛名单：{'、'.join(f'{k} {len(v)}' for k, v in needs.items())}，榜单周刊视频 {min(len(lists), shown)}")


def read_picks(folder):
    """初筛结果；没有、写坏了、几乎没挑，都当没有，按名次取。"""
    try:
        p = json.loads((folder / "picks.json").read_text("utf-8"))
        ok = isinstance(p.get("needs"), dict) and isinstance(p.get("lists"), list) and sum(len(v) for v in p["needs"].values()) >= 4
        return p if ok else None
    except (OSError, ValueError, AttributeError, TypeError):
        return None


def new_sites(raw, date, cfg):
    """独立开发者昨天登记的新网站，去掉写过的。"""
    written = history(date)[0]
    label = (cfg.get("sites") or {}).get("name", "独立开发者名单")
    out = {}
    for s in raw.get("sites") or []:
        k = key_of(s["repos"][0] if s.get("repos") else None, s["url"])
        if k not in written:
            out[k] = {"key": k, "repo": s["repos"][0] if s.get("repos") else None, "name": s["title"], "url": s["url"],
                      "description": s["description"], "on": [label], "skills": [], "notes": []}
    return list(out.values())


def main(path, only_shortlist=False):
    raw = json.loads(Path(path).read_text("utf-8"))
    date, cfg = raw["date"], json.loads(CONFIG.read_text("utf-8"))
    if only_shortlist:
        shortlist(raw, date, cfg)
        return
    cands = collect(raw)
    fresh, repeats, skipped = split(cands, date)
    picks = read_picks(ROOT / "data/raw" / date)
    new, left, passed = choose(fresh, cfg, picks, new_sites(raw, date, cfg))
    skipped += left
    with ThreadPoolExecutor(max_workers=8) as pool:
        new = list(pool.map(dossier, new))
    out = ROOT / "data/raw" / date
    (out / "out").mkdir(parents=True, exist_ok=True)
    for p in list(out.glob("batch-*.json")) + list((out / "out").glob("*.json")):
        p.unlink()  # 同一天重跑时，上一次的批次和 AI 写的内容作废
    batches = []
    hide = ("skip", "curated_image", "page_image", "images", "lane", "bucket", "rank", "queue")
    for title, group in grouped(new):
        name = f"batch-{len(batches) + 1:02d}.json"
        items = [{**{k: v for k, v in c.items() if k not in hide and v not in (None, "", [])},
                  "pictures": len(c["images"])} for c in group]
        (out / name).write_text(json.dumps(items, ensure_ascii=False, indent=1), "utf-8")
        batches.append({"file": name, "what": title, "count": len(items)})
    (out / "candidates.json").write_text(json.dumps(
        {"new": new, "repeats": repeats, "skipped": skipped, "passed": passed}, ensure_ascii=False, indent=1), "utf-8")
    index = {"date": date, "batches": batches, "needs_today": raw.get("needs_today"),
             "needs": [{"name": n["name"], "want": n["want"]} for n in (cfg.get("needs") or {}).get("list") or []],
             "total": len(cands), "new": len(new), "repeats": len(repeats), "auto_skipped": len(skipped),
             "projects": raw.get("projects"), "open_pages": raw.get("open_pages"),
             "youtube": [{k: v.get(k) for k in ("channel", "title", "url", "description")} for v in raw.get("youtube") or []],
             "errors": raw.get("errors")}
    (out / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), "utf-8")
    lanes = "、".join(f"{t} {sum(c['lane'] == k for c in new)}" for k, t in
                     (("need", "按方向找"), ("backlog", "补漏"), ("lists", "榜单周刊视频"), ("sites", "新网站")))
    print("用了初筛结果" if picks else "没有初筛结果，按名次取")
    print(f"候选 {len(cands)} 个：交给 AI {len(new)} 个（{lanes}）分 {len(batches)} 批，"
          f"连续在榜 {len(repeats)} 个，自动跳过和放不下 {len(skipped)} 个")


if __name__ == "__main__":
    main(next(a for a in sys.argv[1:] if not a.startswith("--")), "--shortlist" in sys.argv)
