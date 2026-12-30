#!/usr/bin/env python3
"""抓取日报的原始素材，写到 data/raw/<日期>.json。

只用标准库。每个来源单独 try，抓不到就记进 errors，不影响其他来源。
2026-11-29 起（format 4）日报只抓两样：GitHub 榜单和 Skills 榜单，外加 YouTube 上讲榜单的博主。
机会池、今日机会、按星期轮主线和它们的来源（Product Hunt、V2EX、TrustMRR、TED、SAM.gov、Apify、issue 需求榜、
行业话题搜索、新项目雷达）都停了，函数留着不删，main() 不再调用。

2026-11-30 起只从几个「锚定源」挑过的条目里选（仓库主人定：网上每天的热榜汇总帖大多是照搬官方日榜，
真正有人挑过、有解读的是 Trendshift、Github Awesome、IT咖啡馆、阮一峰周刊、HelloGitHub、skills.sh）。
官方日榜和 Skills 话题只当底数：当天涨星够猛、在榜够久、或被锚定源和 HN 提到的才进候选，其余只记个数（cut）。

素材：
  github_trending   GitHub 日榜（总榜、Python、TypeScript、中文区）和周榜，补许可证、上榜天数、7 天增星、预筛标记；已按 gate 过滤
  curated           锚定源里人工挑的条目（现在是阮一峰《科技爱好者周刊》最新一期的「工具」「资源」）；curated_repos 是只在这里出现的 GitHub 仓库
  skill_repos       GitHub 上 Skills 话题里最近有提交的仓库
  skills_sh         skills.sh 的总榜、近 24 小时趋势、Hot，标出新进总榜的和连续几天在趋势榜上
  youtube           几个固定博主最近 7 天的视频和描述里的仓库；youtube_repos 是只在视频里出现、不在榜上的仓库
  hn                候选仓库在 Hacker News 上的讨论（点数最高的一帖），写「别人怎么说」用
  open_pages        要写日报的模型自己用 WebFetch 打开的页面（Trendshift 要脚本渲染，脚本抓不到）
  projects          他的项目清单（Actions 变量 MY_PROJECTS，仓库公开所以不进仓库），对上项目的才写完整介绍卡
  favorites_pending 收藏了还没试的 GitHub 和 Skills

环境变量：
  GITHUB_TOKEN       可选，提高 GitHub API 的额度（Actions 里自动有）
  TWITTERAPI_IO_KEY  可选，有它才抓 X 上的 Skills 讨论
  MY_PROJECTS        可选，项目清单，一行一个：项目名｜在哪｜用什么｜想找什么样的工具

抓完会把前 7 天日报里出现过的仓库、Skills 标上 seen_before（哪天、哪条、当时的数字），前 7 天的条目清单放在 recent。
GitHub 日榜每天存一份快照到 data/trending/<日期>.json，skills.sh 存到 data/trending/skills/<日期>.json（随日报提交），
用来算前 7 天上榜几天、哪些是新进总榜的。
"""
import argparse
import base64
import datetime as dt
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UA = "Mozilla/5.0 (compatible; ai-radar/1.0; +https://github.com)"
TIMEOUT = 25
errors = []


def get(url, headers=None, timeout=TIMEOUT):
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="replace")


def get_json(url, headers=None):
    return json.loads(get(url, headers))


def strip_tags(s, limit=400):
    s = re.sub(r"<[^>]+>", " ", s or "")
    s = html.unescape(re.sub(r"\s+", " ", s)).strip()
    return s[:limit]


def parse_date(s):
    if not s:
        return None
    s = s.strip()
    for fmt in ("%a, %d %b %Y %H:%M:%S %z", "%a, %d %b %Y %H:%M:%S %Z", "%Y-%m-%dT%H:%M:%S%z",
                "%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%d"):
        try:
            d = dt.datetime.strptime(s.replace("Z", "+0000") if "%z" in fmt else s, fmt)
            if d.tzinfo is None:
                d = d.replace(tzinfo=dt.timezone.utc)
            return d
        except ValueError:
            continue
    try:
        return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None


def fetch_feed(feed, since):
    """解析 RSS 2.0 或 Atom，只保留 since 之后的条目。"""
    text = get(feed["url"])
    root = ET.fromstring(text.encode("utf-8"))
    ns = {"a": "http://www.w3.org/2005/Atom"}
    items = []
    if root.tag.endswith("rss") or root.find("channel") is not None:
        for it in root.iter("item"):
            items.append({
                "title": strip_tags(it.findtext("title"), 200),
                "url": (it.findtext("link") or "").strip(),
                "published": it.findtext("pubDate") or it.findtext("{http://purl.org/dc/elements/1.1/}date"),
                "summary": strip_tags(it.findtext("description")),
            })
    else:
        for it in root.findall("a:entry", ns):
            link = it.find("a:link[@rel='alternate']", ns)
            if link is None:
                link = it.find("a:link", ns)
            items.append({
                "title": strip_tags(it.findtext("a:title", default="", namespaces=ns), 200),
                "url": link.get("href") if link is not None else "",
                "published": it.findtext("a:published", namespaces=ns) or it.findtext("a:updated", namespaces=ns),
                "summary": strip_tags(it.findtext("a:summary", default="", namespaces=ns)
                                      or it.findtext("a:content", default="", namespaces=ns)),
            })
    out = []
    for n, i in enumerate(items):
        d = parse_date(i["published"])
        if d and d < since and n >= feed.get("keep_latest", 0):  # 月刊这类低频源，最新几条不管多旧都留
            continue
        i["published"] = d.isoformat() if d else None
        i.update(source=feed["name"], kind=feed["kind"])
        out.append(i)
    return out[:25]


def fetch_trending(url):
    """解析 github.com/trending 页面。页面结构变了就返回空，由 Claude 用 WebFetch 兜底。"""
    page = get(url)
    repos = []
    for block in page.split('<article class="Box-row')[1:]:
        m = re.search(r'<h2[^>]*>\s*<a[^>]*href="/([^"/]+/[^"/]+)"', block)
        if not m:
            continue
        name = m.group(1)
        desc = re.search(r'<p class="col-9[^"]*"[^>]*>(.*?)</p>', block, re.S)
        lang = re.search(r'itemprop="programmingLanguage">([^<]+)<', block)
        total = re.search(r'href="/%s/stargazers"[^>]*>.*?([\d,]+)\s*</a>' % re.escape(name), block, re.S)
        gain = re.search(r'([\d,]+)\s+stars? (today|this week|this month)', block)
        gain_n = int(gain.group(1).replace(",", "")) if gain else None
        repos.append({
            "repo": name,
            "url": f"https://github.com/{name}",
            "description": strip_tags(desc.group(1) if desc else "", 300),
            "language": lang.group(1).strip() if lang else None,
            "stars_total": int(total.group(1).replace(",", "")) if total else None,
            "stars_today": gain_n if gain and gain.group(2) == "today" else None,
            "stars_week": gain_n if gain and gain.group(2) == "this week" else None,
            "stars_month": gain_n if gain and gain.group(2) == "this month" else None,
            "on_page": url.split("github.com/")[-1],
        })
    return repos


def gh_headers():
    headers = {"Accept": "application/vnd.github+json"}
    if os.environ.get("GITHUB_TOKEN"):
        headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"
    return headers


# 许可证三档：能不能拿它做托管版来卖（2026-10-30 定）。GPL、LGPL、MPL 只在分发时要公开源码，托管不算分发；
# AGPL 这类带网络条款的，托管也要公开改动；BUSL、Elastic、SSPL、FSL 和非商用许可不许拿来做托管服务。
CAN_HOST, HOST_SHARE, NO_HOST = "能托管来卖", "托管要公开改动", "不能托管来卖"
LICENSE_TIERS = {
    CAN_HOST: {"MIT", "MIT-0", "Apache-2.0", "BSD-2-Clause", "BSD-2-Clause-Patent", "BSD-3-Clause", "BSD-3-Clause-Clear",
               "BSD-4-Clause", "0BSD", "ISC", "Unlicense", "CC0-1.0", "CC-BY-4.0", "Zlib", "BSL-1.0", "WTFPL", "PostgreSQL",
               "NCSA", "UPL-1.0", "MulanPSL-2.0", "BlueOak-1.0.0", "AFL-3.0", "ECL-2.0", "Artistic-2.0", "MS-PL", "MS-RL",
               "MPL-2.0", "LGPL-2.1", "LGPL-3.0", "GPL-2.0", "GPL-3.0", "EPL-1.0", "EPL-2.0", "Vim"},
    HOST_SHARE: {"AGPL-3.0", "EUPL-1.1", "EUPL-1.2", "OSL-3.0", "CPAL-1.0", "RPL-1.5"},
    NO_HOST: {"BUSL-1.1", "Elastic-2.0", "SSPL-1.0", "FSL-1.1-MIT", "FSL-1.1-ALv2", "CC-BY-NC-4.0", "CC-BY-NC-SA-4.0",
              "CC-BY-NC-ND-4.0", "PolyForm-Noncommercial-1.0.0", "PolyForm-Shield-1.0.0", "PolyForm-Perimeter-1.0.0"},
}
# GitHub 认不出的许可证（BUSL、Elastic、n8n 的这类多半认不出）显示 NOASSERTION：读 LICENSE 原文，按先后找这些字样
LICENSE_HINTS = [(r"business source license", NO_HOST, "BUSL"), (r"server side public license", NO_HOST, "SSPL"),
                 (r"elastic license", NO_HOST, "Elastic"), (r"sustainable use license", NO_HOST, "n8n Sustainable Use"),
                 (r"functional source license", NO_HOST, "FSL"), (r"fair core license", NO_HOST, "Fair Core"),
                 (r"commons clause", NO_HOST, "Commons Clause"), (r"polyform (noncommercial|shield|perimeter)", NO_HOST, "PolyForm"),
                 (r"gnu affero general public license", HOST_SHARE, "AGPL"), (r"\bnon-?commercial\b", NO_HOST, "非商用")]


def license_tier(spdx):
    """SPDX 许可证 → 三档之一；没有、NOASSERTION 或不在表里的返回 None。"""
    base = re.sub(r"-(only|or-later)$", "", spdx or "")
    return next((tier for tier, ids in LICENSE_TIERS.items() if base in ids), None)


def read_license(repo):
    """NOASSERTION 的仓库读 LICENSE 原文猜档位，返回 (档位, 依据)；猜不出返回 (None, None)。"""
    m = get_json(f"https://api.github.com/repos/{repo}/license", gh_headers())
    text = base64.b64decode(m.get("content") or "").decode("utf-8", "replace").lower()
    return next(((tier, name) for pat, tier, name in LICENSE_HINTS if re.search(pat, text)), (None, None))


_search_at = 0.0


def gh_search_get(kind, params):
    """GitHub 搜索接口（repositories、issues）每分钟最多 30 次（没有令牌 10 次），两次搜索之间隔开。"""
    global _search_at
    gap = (2.0 if os.environ.get("GITHUB_TOKEN") else 6.5) - (time.time() - _search_at)
    if gap > 0:
        time.sleep(gap)
    try:
        return get_json(f"https://api.github.com/search/{kind}?" + urllib.parse.urlencode(params), gh_headers())
    finally:
        _search_at = time.time()


def gh_search(q, per_page=30):
    data = gh_search_get("repositories", {"q": q, "sort": "stars", "order": "desc", "per_page": per_page})
    out = []
    for r in data.get("items", []):
        lic, stars = (r.get("license") or {}).get("spdx_id"), r.get("stargazers_count") or 0
        out.append({
            "repo": r["full_name"], "url": r["html_url"], "description": (r.get("description") or "")[:300],
            "stars_total": r.get("stargazers_count"), "created_at": r.get("created_at"),
            "pushed_at": r.get("pushed_at"), "license": lic, "license_tier": license_tier(lic),
            "fork_ratio": round(r["forks_count"] / stars, 3) if stars and r.get("forks_count") is not None else None,
            "topics": r.get("topics", [])[:8], "language": r.get("language"),
        })
    return out


def gh_issues(q, per_page, quote=False):
    """按点赞从高到低搜 issue。quote 时附上原话：正文里查询短语前后的一段，正文没有这个短语就取开头。"""
    data = gh_search_get("issues", {"q": q, "sort": "reactions-+1", "order": "desc", "per_page": per_page})
    phrase = re.search(r'"([^"]+)"', q)
    out = []
    for i in data.get("items", []):
        it = {"title": (i.get("title") or "")[:160], "url": i.get("html_url"),
              "in_repo": (i.get("repository_url") or "").split("/repos/")[-1],
              "reactions": (i.get("reactions") or {}).get("+1", 0), "comments": i.get("comments"),
              "state": i.get("state"), "created_at": (i.get("created_at") or "")[:10]}
        if quote:
            body = re.sub(r"\s+", " ", i.get("body") or "").strip()
            k = body.lower().find(phrase.group(1).lower()) if phrase else -1
            it["quote"] = (body[max(0, k - 80):k + 160] if k >= 0 else body[:200]).strip()
        out.append(it)
    return out


def screen_trending(repos, date, days=7):
    """给榜单上的仓库补建仓时间、最后提交、许可证、fork 数，算前 7 天上日榜的天数，标出不该选的。

    上榜天数靠 data/trending/<日期>.json 的每日快照，快照随日报一起提交。
    没有 GITHUB_TOKEN 时 API 每小时只有 60 次，只补前 25 个。
    """
    d0 = dt.date.fromisoformat(date)
    history = {}
    for p in sorted((ROOT / "data/trending").glob("*.json")):
        try:
            d = dt.date.fromisoformat(p.stem)
        except ValueError:
            continue
        if d0 - dt.timedelta(days=days) <= d < d0:
            for it in json.loads(p.read_text("utf-8")):
                if "since=daily" not in (it.get("on_page") or "since=daily"):  # 周榜、月榜一挂就是好几天，只数日榜
                    continue
                history.setdefault(it["repo"].lower(), []).append((p.stem, it.get("stars_total")))
    limit = len(repos) if os.environ.get("GITHUB_TOKEN") else 25
    for i, r in enumerate(repos):
        past = history.get(r["repo"].lower(), [])
        r["days_on_list"] = len(past) + ("since=daily" in r["on_page"])
        if past:
            r["first_seen"] = past[0][0]
            if past[0][1] and r.get("stars_total"):
                r["stars_since_first_seen"] = r["stars_total"] - past[0][1]
        if i >= limit:
            continue
        try:
            m = get_json(f"https://api.github.com/repos/{r['repo']}", gh_headers())
        except Exception as e:  # noqa: BLE001
            errors.append(f"GitHub 仓库信息 {r['repo']}: {e}")
            continue
        now = dt.datetime.now(dt.timezone.utc)
        created, pushed = parse_date(m.get("created_at")), parse_date(m.get("pushed_at"))
        age = (now - created).days if created else None
        idle = (now - pushed).days if pushed else None
        lic = (m.get("license") or {}).get("spdx_id")
        stars = m.get("stargazers_count") or 0
        r.update(created_at=m.get("created_at"), pushed_at=m.get("pushed_at"), license=lic, license_tier=license_tier(lic),
                 forks=m.get("forks_count"), open_issues=m.get("open_issues_count"),
                 homepage=m.get("homepage") or None, topics=(m.get("topics") or [])[:8],
                 age_days=age, fork_ratio=round(m["forks_count"] / stars, 3) if stars and m.get("forks_count") is not None else None)
        flags = []
        if m.get("archived"):
            flags.append("已归档")
        if not lic:
            flags.append("没有许可证，不能商用")
        elif lic == "NOASSERTION":
            flags.append("许可证要打开 LICENSE 看")
        if idle is not None and idle > 30:
            flags.append(f"{idle} 天没提交")
        if age is not None and age < 30:
            flags.append(f"建仓 {age} 天")
        if flags:
            r["screen"] = flags
        r["skip"] = bool(m.get("archived") or not lic or (idle is not None and idle > 30))
    return repos


def star_history(repo, today):
    """最近 7 天每天的增星，从早到晚 [(日期, 增星)]。接口按周给，周从周日 0 点（UTC）算，第一页是最近的几周。"""
    weeks = get_json(f"https://api.github.com/repos/{repo}/stargazers/history?per_page=2", gh_headers())
    days = [(dt.datetime.fromtimestamp(w["week"], dt.timezone.utc).date() + dt.timedelta(days=i), n)
            for w in weeks for i, n in enumerate(w.get("days") or [])]
    return sorted(d for d in days if d[0] <= today)[-7:]


def screen_more(groups, cfg):
    """候选仓库（日榜、行业话题、新项目）再补两样，同一个仓库只查一次：
    最近 7 天每天的增星（GitHub 2026-09-04 新出的星数历史接口），单日暴涨的在 screen 里标出来，要查是被带起来的还是刷星；
    GitHub 认不出许可证（NOASSERTION）的，读 LICENSE 原文按字样猜档位，猜的在 screen 里写明。
    没有 GITHUB_TOKEN 时 API 每小时只有 60 次，只补前 10 个。"""
    repos = {}
    for g in groups:
        for r in g:
            if not r.get("skip"):
                repos.setdefault(r["repo"].lower(), []).append(r)
    limit = cfg.get("max_repos", 200) if os.environ.get("GITHUB_TOKEN") else 10
    today = dt.datetime.now(dt.timezone.utc).date()
    failed, in_row, last_err = 0, 0, None
    for same in list(repos.values())[:limit]:
        name = same[0]["repo"]
        if in_row < 5:  # 连续 5 个取不到就当接口用不了，不再试
            try:
                days = star_history(name, today)
                in_row = 0
            except Exception as e:  # noqa: BLE001
                days, failed, in_row, last_err = [], failed + 1, in_row + 1, e
            if days:
                total = sum(n for _, n in days)
                top_day, top = max(days, key=lambda x: x[1])
                spike = top >= cfg.get("spike_min", 100) and top >= total * cfg.get("spike_share", 0.5)
                for r in same:
                    r.update(stars_7d=total, stars_by_day=" ".join(f"{d:%m-%d}:{n}" for d, n in days))
                    if spike:
                        r.setdefault("screen", []).append(f"单日暴涨：{top_day:%m-%d} 一天 +{top:,}，占 7 天的 {top * 100 // total}%")
        if same[0].get("license") == "NOASSERTION" and not same[0].get("license_tier"):
            try:
                tier, hint = read_license(name)
            except Exception as e:  # noqa: BLE001
                tier, hint = None, None
                errors.append(f"GitHub 许可证原文 {name}: {e}")
            if tier:
                for r in same:
                    r["license_tier"] = tier
                    r["screen"] = [f for f in r.get("screen", []) if not f.startswith("许可证要打开")] + [
                        f"许可证是按 LICENSE 原文猜的（{hint}），写之前打开核对"]
    if failed:
        errors.append(f"GitHub 星数历史：{failed} 个仓库没取到（{last_err}）")


def mark_also_on(repos, raw, hn_front):
    """榜单仓库同时出现在 HN（首页或 Show HN）、X 上的，标出 also_on，说明它为什么上榜。
    HN 首页只用在这里，不放进素材：日报不写新闻。"""
    blobs = {"HN": json.dumps([hn_front, raw.get("hn_show")], ensure_ascii=False).lower(),
             "X": json.dumps(raw.get("x") or {}, ensure_ascii=False).lower()}
    for r in repos:
        hit = [k for k, b in blobs.items() if f"github.com/{r['repo'].lower()}" in b]
        if hit:
            r["also_on"] = hit


def fetch_hn(cfg):
    front = get_json("https://hn.algolia.com/api/v1/search?tags=front_page&hitsPerPage=%d" % cfg["front_page_limit"])
    since = int((dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=36)).timestamp())
    show = get_json("https://hn.algolia.com/api/v1/search?tags=show_hn&hitsPerPage=30&numericFilters="
                    + urllib.parse.quote(f"points>{cfg['show_hn_min_points']},created_at_i>{since}"))

    def slim(h):
        return {"title": h.get("title"), "url": h.get("url") or f"https://news.ycombinator.com/item?id={h['objectID']}",
                "hn_url": f"https://news.ycombinator.com/item?id={h['objectID']}",
                "points": h.get("points"), "comments": h.get("num_comments")}
    return [slim(h) for h in front.get("hits", [])], [slim(h) for h in show.get("hits", [])]


class XBudget:
    def __init__(self, limit, interval=5.2):
        self.left, self.interval, self.last = limit, interval, 0.0


def x_get(url, key, budget):
    """twitterapi.io 有每秒请求数上限（免费额度大约 5 秒一次），超了返回 429：两次请求之间留间隔，429 时等一会儿再试。"""
    for wait in (8, 16, 32, None):
        gap = budget.interval - (time.time() - budget.last)
        if gap > 0:
            time.sleep(gap)
        budget.last = time.time()
        try:
            return get_json(url, {"X-API-Key": key})
        except urllib.error.HTTPError as e:
            if e.code != 429 or wait is None:
                raise
            time.sleep(wait)


def x_search(query, qtype, key, budget, pages=1):
    """twitterapi.io 高级搜索。按返回条数计费，budget 控制每天总量。"""
    out, cursor = [], ""
    for _ in range(pages):
        if budget.left <= 0:
            break
        url = "https://api.twitterapi.io/twitter/tweet/advanced_search?" + urllib.parse.urlencode(
            {"query": query, "queryType": qtype, "cursor": cursor})
        try:
            data = x_get(url, key, budget)
        except Exception:  # noqa: BLE001
            if out:  # 第二页失败时保留第一页
                break
            raise
        for t in data.get("tweets", []):
            a = t.get("author") or {}
            out.append({
                "url": t.get("url") or f"https://x.com/{a.get('userName')}/status/{t.get('id')}",
                "author": a.get("userName"), "author_name": a.get("name"),
                "text": (t.get("text") or "")[:600], "created_at": t.get("createdAt"),
                "likes": t.get("likeCount"), "retweets": t.get("retweetCount"),
                "replies": t.get("replyCount"), "views": t.get("viewCount"),
            })
        budget.left -= len(data.get("tweets", []))
        cursor = data.get("next_cursor") or ""
        if not data.get("has_next_page") or not cursor:
            break
    return out


def fetch_x(cfg, key):
    budget = XBudget(cfg["max_tweets"], cfg.get("min_interval_s", 5.2))
    accounts, hot = [], {}
    groups = cfg["accounts"]
    if isinstance(groups, list):  # 老配置：不分组
        groups = {"账号": groups}
    n = cfg["accounts_per_query"]
    for gname, names in groups.items():
        for i in range(0, len(names), n):
            q = "(" + " OR ".join(f"from:{a}" for a in names[i:i + n]) + f") {cfg['account_window']} -filter:replies"
            try:
                for t in x_search(q, "Latest", key, budget, pages=2):
                    t["group"] = gname
                    accounts.append(t)
            except Exception as e:  # noqa: BLE001
                errors.append(f"X {gname}批次 {i // n + 1}: {e}")
    for hq in cfg["hot_queries"]:
        try:
            hot[hq["name"]] = x_search(hq["query"], hq.get("type", "Top"), key, budget)
        except Exception as e:  # noqa: BLE001
            errors.append(f"X 搜索「{hq['name']}」: {e}")
    accounts.sort(key=lambda t: (t.get("likes") or 0), reverse=True)
    return {"accounts": accounts, "hot": hot, "tweets_used": cfg["max_tweets"] - budget.left}


def fetch_topics(cfg, since_day):
    """他行业里的 GitHub 话题：最近有提交、有一定星数的仓库，补总榜看不到的外贸、SEO、电商工具。"""
    out, seen = [], set()
    for t in cfg["topics"]:
        try:
            for r in gh_search(f"topic:{t} pushed:>{since_day} stars:>{cfg.get('min_stars', 200)}", per_page=cfg.get("per_topic", 8)):
                if r["repo"] not in seen:
                    seen.add(r["repo"])
                    r["topic"] = t
                    out.append(r)
        except Exception as e:  # noqa: BLE001
            errors.append(f"GitHub 话题 {t}: {e}")
    return out


# ---------- 按方向找（2026-12-30 起的主线） ----------

def fetch_openalternative(cfg):
    """开源替代品清单：{规整过的名字: [{name, desc, stars, category}]}。清单只给项目名和约数星数，没有仓库地址，用来认人工收录过的。"""
    out, cat = {}, ""
    for line in get(cfg["url"]).splitlines():
        h = re.match(r"### (.+)", line)
        if h:
            cat = h.group(1).strip()
        m = re.match(r"- \**\[([^\]]+)\]\(https://openalternative\.co/([\w-]+)\)\** - (.*?) (?:`[^`]*` )?`⭐ ([\d.]+)(K?)`", line)
        if m:
            e = {"name": m.group(1).strip(), "desc": m.group(3), "category": cat,
                 "stars": float(m.group(4)) * (1000 if m.group(5) else 1)}
            for k in {re.sub(r"[^a-z0-9]", "", x.lower()) for x in (m.group(1), m.group(2))}:
                out.setdefault(k, []).append(e)
    return out


def todays_needs(cfg, date):
    """今天轮到哪几个方向：每组各自从 start 那天起按顺序往下排，每天 groups[组] 个。"""
    days, out = (dt.date.fromisoformat(date) - dt.date.fromisoformat(cfg["start"])).days, []
    for group, n in cfg["groups"].items():
        lst = [x for x in cfg["list"] if x["group"] == group]
        out += [lst[(days * n + j) % len(lst)] for j in range(min(n, len(lst)))]
    return out


def looks_fake(r):
    """刷星的假仓库：上百颗星却几乎没人 fork。2026-12 有一批冒充商业软件安装包的（名字带 -desktop、-2026，几天 480 星、0 fork）。"""
    return (r.get("stars_total") or 0) >= 60 and (r.get("fork_ratio") or 0) < .002


FOREIGN = re.compile(r"[\u0400-\u04ff]|[ãõçáéíóúâêôàüößñăđơưığş]|\b(?:para|com|seu|sua|und|für|der|les|des|pour|della|ile)\b", re.I)


def need_score(r):
    """同一组里谁排前面。新的看平均每天涨多少星；老牌的和中文的看总星（开根号，免得几十万星的清单永远排前面）。
    开源替代品清单收录过的、几个词都搜到的加分；简介是俄语、葡语这类的多半只适合当地，往后放。"""
    if r["bucket"] == "新":
        v = r["stars_total"] / max(r["age_days"], 7)
    else:
        v = r["stars_total"] ** .5 * (3 if r.get("alt") else 1)
        if r["bucket"] == "中文" and r["age_days"] <= 365:
            v *= 2
    return v * (1 + .3 * (len(r["queries"]) - 1)) * (.2 if len(FOREIGN.findall(r.get("description") or "")) >= 2 else 1)


def fetch_needs(cfg, alt, date):
    """今天这几个方向在 GitHub 上搜一遍：每个词搜两次，一次按总星（老牌的），一次只看最近 new_days 天新建的。
    返回按方向排好的仓库：need 是方向；bucket 是 新 / 老牌 / 中文（中文关键词搜到的，星数常只有几十上百，单独留位置）；
    rank 是在那一组里的名次。写没写过由 material.py 查。"""
    d0 = dt.date.fromisoformat(date)
    active = (d0 - dt.timedelta(days=cfg.get("pushed_days", 45))).isoformat()
    born = (d0 - dt.timedelta(days=cfg.get("new_days", 270))).isoformat()
    out = []
    for need in todays_needs(cfg, date):
        found = {}
        for q in need["queries"]:
            low = cfg.get("keyword_min_stars", 60) if " in:" in q else cfg.get("min_stars", 200)
            for extra in (f"stars:>={low}", f"stars:>={cfg.get('new_min_stars', 60)} created:>{born}"):
                try:
                    hits = gh_search(f"{q} {extra} pushed:>{active} archived:false", per_page=60)
                except Exception as e:  # noqa: BLE001
                    errors.append(f"按方向找「{need['name']}」{q}: {e}")
                    continue
                for r in hits:
                    f = found.setdefault(r["repo"].lower(), {**r, "need": need["name"], "queries": []})
                    if q not in f["queries"]:
                        f["queries"].append(q)
        fake = [k for k, r in found.items() if looks_fake(r)]
        for k in fake:
            found.pop(k)
        for r in found.values():
            r["age_days"] = max(1, (d0 - parse_date(r["created_at"]).date()).days)
            zh = any(re.search(r"[\u4e00-\u9fff]", q) for q in r["queries"])
            r["bucket"] = "中文" if zh else "新" if r["age_days"] <= cfg.get("new_days", 270) else "老牌"
            name = re.sub(r"[^a-z0-9]", "", r["repo"].split("/")[1].lower())
            hit = next((e for e in alt.get(name, []) if abs(e["stars"] - r["stars_total"]) <= r["stars_total"] * .1 + 60), None)
            if hit:
                r["alt"] = f"{hit['category']}：{hit['desc']}"
        for b in ("新", "老牌", "中文"):
            same = sorted((r for r in found.values() if r["bucket"] == b), key=need_score, reverse=True)
            for i, r in enumerate(same[:150], 1):
                out.append({**r, "rank": i})
        print(f"按方向找「{need['name']}」：{len(found)} 个，去掉疑似刷星 {len(fake)} 个", file=sys.stderr)
    return out


def fetch_sites(cfg, date):
    """中国独立开发者项目列表：前一天登记的网站和小工具（当天的还没登记完），那天没有就取最近三天里最新的一天。"""
    d0 = dt.date.fromisoformat(date)
    for part in re.split(r"\n### (?=\d{4} 年)", get(cfg["url"]))[1:8]:
        head, _, body = part.partition("\n")
        m = re.match(r"(\d+) 年 (\d+) 月 (\d+) 号", head)
        ago = (d0 - dt.date(*map(int, m.groups()))).days if m else 99
        if not 1 <= ago <= 3:
            continue
        out = []
        for line in body.splitlines():
            t = re.match(r"\*\s*:white_check_mark:\s*\[([^\]]+)\]\((https?://[^)\s]+)\)[：:]?\s*(.*)", line)
            if t:
                text = re.sub(r"\s+-\s+\[[^\]]*\]\([^)]*\).*$", "", t.group(3))
                out.append({"title": t.group(1).strip(), "url": t.group(2), "description": strip_tags(text, 240),
                            "repos": repos_in(line)[:1], "day": f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"})
        if out:
            return out
    return []


def favorite_repos(limit):
    """收藏过的 GitHub 仓库（工具和 Skills），最近收藏的在前：[(仓库, 收藏编号)]。"""
    out, seen = [], set()
    for p in sorted((ROOT / "data/favorites").glob("*.json"), reverse=True):
        try:
            fav = json.loads(p.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        repo = str((fav.get("item") or {}).get("repo") or "").strip("/")
        if fav.get("type") in ("tools", "skills") and re.fullmatch(r"[\w.-]+/[\w.-]+", repo) and repo.lower() not in seen:
            seen.add(repo.lower())
            out.append((repo, p.stem))
    return out[:limit]


def fetch_issue_demand(cfg, date):
    """issue 需求榜：谁在要托管版、谁说愿意付钱（最近 window_days 天新开的，按点赞排），
    再加收藏过的每个仓库里还开着、点赞最多的几条：维护者还没做的东西，可以做成插件、Skill、教程或托管版。"""
    since = (dt.date.fromisoformat(date) - dt.timedelta(days=cfg.get("window_days", 30))).isoformat()
    out = {"searches": {}, "favorites": []}
    for qd in cfg.get("queries", []):
        try:
            out["searches"][qd["name"]] = gh_issues(qd["q"].replace("{since}", since), cfg.get("per_query", 10), quote=True)
        except Exception as e:  # noqa: BLE001
            errors.append(f"GitHub issue 需求「{qd['name']}」: {e}")
    for repo, fid in favorite_repos(cfg.get("max_favorites", 20)):
        try:
            issues = gh_issues(f"repo:{repo} is:issue is:open", cfg.get("per_favorite", 5))
        except Exception as e:  # noqa: BLE001
            errors.append(f"GitHub issue 需求 {repo}: {e}")
            continue
        out["favorites"].append({"favorite_repo": repo, "favorite": fid, "issues": issues})
    return out



SKILLS_PAGES = {"all-time": "https://skills.sh/"}


def parse_skills_page(page):
    """skills.sh 的榜单页：每行是一个指向 /owner/repo/skill 的链接，链接文字末尾是安装量（3.9M、12K）。"""
    rows, seen = [], set()
    for m in re.finditer(r'<a\b[^>]*href="(?:https?://(?:www\.)?skills\.sh)?/([^/"\s]+)/([^/"\s]+)/([^/"\s?#]+)"[^>]*>(.*?)</a>', page, re.S | re.I):
        owner, repo, slug, inner = m.groups()
        if owner in ("docs", "api", "site", "_next", "static", "audits") or f"{owner}/{repo}/{slug}" in seen:
            continue
        seen.add(f"{owner}/{repo}/{slug}")
        text = strip_tags(inner, 300)
        n = re.search(r"(\d+(?:\.\d+)?)\s*([KkMm])?\s*$", text)
        installs = int(float(n.group(1)) * {"k": 1e3, "m": 1e6}.get((n.group(2) or "").lower(), 1)) if n else None
        rows.append({"rank": len(rows) + 1, "id": f"{owner}/{repo}/{slug}", "name": slug, "repo": f"{owner}/{repo}",
                     "installs": installs, "url": f"https://skills.sh/{owner}/{repo}/{slug}",
                     "install": f"npx skills add {owner}/{repo} --skill {slug} -a claude-code"})
    return rows


def fetch_skills_sh(cfg, date):
    """skills.sh 的总榜。2026-12-22 起网站撤掉了趋势榜和 Hot 页（假 Skill 刷榜），接口要 Vercel 的令牌，
    原地址会返回总榜，所以只抓总榜，「涨得快」自己算：每天存一份带安装量的快照，和 7 天内最早的一份比。
    页面认不出来就记进 errors。"""
    out = {}
    for name, url in (cfg.get("pages") or SKILLS_PAGES).items():
        try:
            rows = parse_skills_page(get(url, {"Accept": "text/html"}))
            if not rows:
                raise ValueError("页面里没认出榜单")
            out[name] = rows[:cfg.get("limit", 200)]
        except Exception as e:  # noqa: BLE001
            errors.append(f"skills.sh {name}: {e}（请用 WebFetch 打开 {url} 看榜单）")
    snap_dir = ROOT / "data/trending/skills"
    d0 = dt.date.fromisoformat(date)
    past = []
    for p in sorted(snap_dir.glob("*.json")):
        try:
            d = dt.date.fromisoformat(p.stem)
        except ValueError:
            continue
        if d0 - dt.timedelta(days=7) <= d < d0:
            try:
                past.append(json.loads(p.read_text("utf-8")))
            except ValueError:
                continue
    if past and out.get("all-time"):
        before = set(past[-1].get("all-time") or [])
        base = next((s["installs"] for s in past if s.get("installs")), {})
        for r in out["all-time"]:
            if before and r["id"] not in before:
                r["new_on_all_time"] = True
            if r.get("installs") and base.get(r["id"]):
                r["installs_7d"] = r["installs"] - base[r["id"]]
    if out:
        snap_dir.mkdir(parents=True, exist_ok=True)
        snap = {k: [r["id"] for r in v] for k, v in out.items()}
        snap["installs"] = {r["id"]: r["installs"] for r in out.get("all-time") or [] if r.get("installs")}
        (snap_dir / f"{date}.json").write_text(json.dumps(snap, ensure_ascii=False), "utf-8")
    return out


# 视频描述里的仓库链接：github.com/owner/repo；这些不是仓库
GH_LINK = re.compile(r"github\.com/([A-Za-z0-9](?:[A-Za-z0-9-]{0,38})/[A-Za-z0-9_.-]{1,100})", re.I)
GH_NOT_REPO = {"sponsors", "orgs", "features", "topics", "trending", "settings", "marketplace", "apps", "login", "about",
               "collections", "explore", "pricing", "enterprise", "readme", "site", "security", "customer-stories"}


def repos_in(text):
    out = []
    for m in GH_LINK.finditer(text or ""):
        owner, name = m.group(1).split("/", 1)
        name = re.sub(r"(\.git|[.,;:)\]]+)$", "", name)
        repo = f"{owner}/{name}"
        if owner.lower() not in GH_NOT_REPO and name and repo.lower() not in (r.lower() for r in out):
            out.append(repo)
    return out


def fetch_youtube(cfg):
    """YouTube 榜单博主：频道 RSS（feeds/videos.xml?channel_id=，免费、不要密钥），只留最近 days 天的视频，
    从描述里抽出 GitHub 仓库链接。title_must 是只收标题匹配的视频（混着发 AI 新闻的频道用）。"""
    ns = {"a": "http://www.w3.org/2005/Atom", "m": "http://search.yahoo.com/mrss/"}
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=cfg.get("days", 7))
    out = []
    for ch in cfg.get("channels", []):
        try:
            root = ET.fromstring(get(f"https://www.youtube.com/feeds/videos.xml?channel_id={ch['id']}").encode("utf-8"))
        except Exception as e:  # noqa: BLE001
            errors.append(f"YouTube {ch['name']}: {e}")
            continue
        for e in root.findall("a:entry", ns):
            title = e.findtext("a:title", default="", namespaces=ns)
            pub = parse_date(e.findtext("a:published", default="", namespaces=ns))
            if pub and pub < since:
                continue
            if ch.get("title_must") and not re.search(ch["title_must"], title, re.I):
                continue
            desc = e.findtext("m:group/m:description", default="", namespaces=ns)
            link = e.find("a:link", ns)
            stats = e.find("m:group/m:community/m:statistics", ns)
            out.append({"channel": ch["name"], "focus": ch.get("focus"), "title": strip_tags(title, 200),
                        "url": link.get("href") if link is not None else None,
                        "published": pub.isoformat() if pub else None,
                        "views": int(stats.get("views")) if stats is not None and (stats.get("views") or "").isdigit() else None,
                        "repos": repos_in(desc)[:60], "description": strip_tags(desc, 500)})
    return out


def repo_brief(repo):
    """只在视频里出现、不在榜上的仓库：补简介、星数、许可证和预筛标记，和日榜的字段对齐。"""
    m = get_json(f"https://api.github.com/repos/{repo}", gh_headers())
    now = dt.datetime.now(dt.timezone.utc)
    pushed, created = parse_date(m.get("pushed_at")), parse_date(m.get("created_at"))
    idle = (now - pushed).days if pushed else None
    age = (now - created).days if created else None
    lic = (m.get("license") or {}).get("spdx_id")
    r = {"repo": m.get("full_name") or repo, "url": m.get("html_url") or f"https://github.com/{repo}",
         "description": (m.get("description") or "")[:300], "language": m.get("language"),
         "stars_total": m.get("stargazers_count"), "license": lic, "license_tier": license_tier(lic),
         "created_at": m.get("created_at"), "pushed_at": m.get("pushed_at"), "age_days": age,
         "homepage": m.get("homepage") or None, "topics": (m.get("topics") or [])[:8]}
    flags = []
    if m.get("archived"):
        flags.append("已归档")
    if not lic:
        flags.append("没有许可证")
    if idle is not None and idle > 60:
        flags.append(f"{idle} 天没提交")
    if age is not None and age < 30:
        flags.append(f"建仓 {age} 天")
    if flags:
        r["screen"] = flags
    r["skip"] = bool(m.get("archived") or (idle is not None and idle > 180))
    return r


def attach_youtube(videos, groups, limit, field="youtube"):
    """榜上的仓库标出哪些博主提过（youtube：频道和视频链接）；只在视频里出现的，前 limit 个补仓库信息放进 youtube_repos。"""
    by_repo = {}
    for v in videos:
        for repo in v["repos"]:
            by_repo.setdefault(repo.lower(), {"repo": repo, "videos": []})["videos"].append(
                {"channel": v["channel"], "title": v["title"], "url": v["url"]})
    on_list = set()
    for g in groups:
        for r in g:
            hit = by_repo.get(str(r.get("repo") or "").lower())
            if hit:
                r[field] = [{"channel": x["channel"], "url": x["url"]} for x in hit["videos"]]
                on_list.add(r["repo"].lower())
    rest = sorted((x for k, x in by_repo.items() if k not in on_list), key=lambda x: -len(x["videos"]))
    out = []
    for x in rest[:limit]:
        try:
            r = repo_brief(x["repo"])
        except Exception as e:  # noqa: BLE001
            errors.append(f"{'YouTube' if field == 'youtube' else '阮一峰周刊'} 提到的仓库 {x['repo']}: {e}")
            continue
        r[field] = [{"channel": v["channel"], "url": v["url"]} for v in x["videos"]]
        out.append(r)
    return out


def fetch_ruanyf(cfg):
    """阮一峰《科技爱好者周刊》（每周五）：从仓库 README 找最新一期，取「工具」「资源」两栏，每条标题、链接、介绍和里面的 GitHub 仓库。
    仓库是公开的 markdown（raw.githubusercontent.com），不用解析网页。"""
    base = cfg.get("base", "https://raw.githubusercontent.com/ruanyf/weekly/master/")
    m = re.search(r"\[([^\]]+)\]\((docs/issue-(\d+)\.md)\)", get(base + "README.md"))
    if not m:
        raise ValueError("README 里没找到最新一期")
    issue_url = f"https://github.com/ruanyf/weekly/blob/master/{m.group(2)}"
    text = get(base + m.group(2))
    out, want = [], cfg.get("sections", ["工具", "资源"])
    for sec in re.split(r"\n## ", text)[1:]:
        head, _, body = sec.partition("\n")
        if head.strip() not in want:
            continue
        for part in re.split(r"\n(?=\d+、)", "\n" + body)[1:]:
            t = re.match(r"\d+、\[([^\]]+)\]\(([^)]+)\)", part.strip())
            if not t:
                continue
            desc = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", part.strip()[t.end():])
            pic = re.search(r"!\[[^\]]*\]\((https?://[^)\s]+)", part)
            out.append({"channel": cfg.get("name", "阮一峰周刊"), "section": head.strip(), "issue": int(m.group(3)),
                        "image": pic.group(1) if pic else None,
                        "issue_url": issue_url, "title": t.group(1), "url": t.group(2),
                        "description": strip_tags(re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", desc), 300),
                        "repos": [r for r in repos_in(t.group(2) + " " + desc) if r.lower() != "ruanyf/weekly"][:5]})
    return out


def fetch_hellogithub(cfg):
    """HelloGitHub 月刊（每月 28 号）：读仓库里最新一期的 markdown，每个项目带中文介绍和截图。
    以前只抓 RSS 的几百字摘要，一个月里没有一条出自它。"""
    base = cfg.get("base", "https://raw.githubusercontent.com/521xueweihan/HelloGitHub/master/")
    nums = [int(n) for n in re.findall(r"HelloGitHub(\d+)\.md", get(base + "README.md"))]
    if not nums:
        raise ValueError("README 里没找到最新一期")
    issue = max(nums)
    text = get(f"{base}content/HelloGitHub{issue}.md")
    out = []
    for part in re.split(r"\n(?=\d+、\[)", text)[1:]:
        t = re.match(r"\d+、\[([^\]]+)\]\((\S+?)\)[：:](.*)", part.strip())
        if not t:
            continue
        url = urllib.parse.parse_qs(urllib.parse.urlparse(t.group(2)).query).get("target", [t.group(2)])[0]
        pic = re.search(r"<img[^>]+src=['\"](https?://[^'\"]+)", part)
        out.append({"channel": cfg.get("name", "HelloGitHub"), "issue": issue,
                    "issue_url": f"https://github.com/521xueweihan/HelloGitHub/blob/master/content/HelloGitHub{issue}.md",
                    "title": t.group(1), "url": url, "image": pic.group(1) if pic else None,
                    "description": strip_tags(re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t.group(3).split("来自 [@")[0]), 300),
                    "repos": repos_in(url)[:1]})
    return out


def fetch_trendshift(url):
    """Trendshift 日榜（GitHub 动量榜）。页面看着要脚本渲染，其实榜单数据嵌在网页的 Next.js 载荷里（initialData），直接读。"""
    page = get(url)
    chunks = []
    for m in re.finditer(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)', page):
        chunks.append(json.loads(m.group(1)))
    data = "".join(chunks)
    i = data.find('"initialData":[')
    if i < 0:
        raise ValueError("页面里没找到榜单数据")
    rows, _ = json.JSONDecoder().raw_decode(data, i + len('"initialData":'))
    return [{"repo": r["full_name"], "url": f"https://github.com/{r['full_name']}", "rank": r.get("rank"),
             "description": (r.get("repository_description") or "")[:300], "language": r.get("repository_language") or None,
             "stars_total": r.get("repository_stars")} for r in rows if "/" in str(r.get("full_name"))]


def gate(raw, cfg):
    """只留锚定源挑过的：官方日榜和 Skills 话题当底数，够格的才进候选，其余只记个数。
    够格：当天涨星 min_stars_today 以上、周榜 min_stars_week 以上（min_days 默认不用：日榜上的仓库常挂好几天）、
    或者被博主、阮一峰周刊、HN、X 提到；Skills 话题的仓库另要总星 skill_min_keep_stars 以上。"""
    g = cfg.get("gate") or {}
    cut = {}

    def mentioned(r):
        return bool(r.get("youtube") or r.get("curated") or r.get("also_on"))
    keep = [r for r in raw["github_trending"] if mentioned(r)
            or (r.get("stars_today") or 0) >= g.get("min_stars_today", 100)
            or (r.get("stars_week") or 0) >= g.get("min_stars_week", 1000)
            or (r.get("days_on_list") or 0) >= g.get("min_days", 99)]
    cut["github_trending"] = len(raw["github_trending"]) - len(keep)
    raw["github_trending"] = keep
    keep = [r for r in raw["skill_repos"] if mentioned(r) or (r.get("stars_total") or 0) >= g.get("skill_min_keep_stars", 300)]
    cut["skill_repos"] = len(raw["skill_repos"]) - len(keep)
    raw["skill_repos"] = keep
    return cut


def hn_lookup(groups, limit):
    """候选仓库在 Hacker News 上的讨论：按仓库链接搜（Algolia 接口免费），取点数最高的一帖。只查前 limit 个。"""
    done, n, fails = {}, 0, 0
    for g in groups:
        for r in g:
            key = str(r.get("repo") or "").lower()
            if not key or r.get("skip"):
                continue
            if key not in done:
                if n >= limit or fails >= 5:  # 连续 5 次取不到就当接口用不了，不再试
                    continue
                n += 1
                try:
                    data = get_json("https://hn.algolia.com/api/v1/search?hitsPerPage=5&restrictSearchableAttributes=url&query="
                                    + urllib.parse.quote(f"github.com/{r['repo']}"))
                    hits = [h for h in data.get("hits", []) if (h.get("points") or 0) >= 5]
                    best = max(hits, key=lambda h: h.get("points") or 0) if hits else None
                    done[key] = {"title": best.get("title"), "points": best.get("points"), "comments": best.get("num_comments"),
                                 "url": f"https://news.ycombinator.com/item?id={best['objectID']}",
                                 "date": (best.get("created_at") or "")[:10]} if best else None
                    fails = 0
                except Exception as e:  # noqa: BLE001
                    done[key], fails = None, fails + 1
                    if fails == 5:
                        errors.append(f"HN 讨论：连续 5 个仓库没取到，今天不查了（{e}）")
            if done.get(key):
                r["hn"] = done[key]


def favorites_pending():
    """收藏了、还停在「待试」的 GitHub 和 Skills，最早收藏的在前。"""
    out = []
    for p in sorted((ROOT / "data/favorites").glob("*.json")):
        try:
            f = json.loads(p.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        it = f.get("item") or {}
        if f.get("type") in ("tools", "skills") and f.get("status") == "待试":
            out.append({"id": f.get("id"), "type": f["type"], "name": it.get("name") or it.get("repo"), "repo": it.get("repo"),
                        "url": it.get("url"), "saved_at": (f.get("saved_at") or "")[:10], "deepdive": f.get("deepdive")})
    return sorted(out, key=lambda x: x["saved_at"])



def fetch_trustmrr(cfg, key):
    """TrustMRR 公开 API：一人团队里增长最快的和最近挂牌出售的，给机会卡当收入证据。"""
    out = {}
    for q in cfg["queries"]:
        url = "https://trustmrr.com/api/v1/startups?" + urllib.parse.urlencode(q["params"])
        try:
            data = get_json(url, {"Authorization": f"Bearer {key}", "Accept": "application/json"})
            out[q["name"]] = [{"name": x.get("name"), "url": f"https://trustmrr.com/startup/{x.get('slug')}", "website": x.get("website"),
                               "category": x.get("category"), "team_size": x.get("teamSize"), "mrr_usd": round((x.get("revenue") or {}).get("mrr", 0) / 100),
                               "growth_30d": x.get("growthMRR30d") or x.get("growth30d"), "customers": x.get("customers"),
                               "asking_price_usd": (x.get("askingPrice") or 0) // 100 or None, "description": (x.get("description") or "")[:200]}
                              for x in data.get("data", [])]
        except Exception as e:  # noqa: BLE001
            errors.append(f"TrustMRR「{q['name']}」: {e}")
    return out


def norm_url(u):
    u = str(u or "").strip().lower().replace("twitter.com/", "x.com/")
    u = re.sub(r"^https?://(www\.)?", "", u).split("#")[0].split("?")[0].rstrip("/")
    return u


def recent_items(date, days=7):
    """前 7 天日报里出现过的链接和仓库，以及它们当时的数字。返回 (按链接查的字典, 给模型看的清单)。"""
    seen, listing = {}, []
    d0 = dt.date.fromisoformat(date)
    for p in sorted((ROOT / "data/daily").glob("*.json"), reverse=True):
        try:
            d = dt.date.fromisoformat(p.stem)
        except ValueError:
            continue
        if not (d0 - dt.timedelta(days=days) <= d < d0):
            continue
        doc = json.loads(p.read_text("utf-8"))
        for key in ("tools", "skills", "opportunities"):  # 资讯、玩法风向、跟进 2026-11-01 停了；机会 11-29 停，老日报里的还认
            for it in doc.get(key) or []:
                base = {"date": p.stem, "id": it.get("id"), "section": key,
                        "title": it.get("title") or it.get("repo") or it.get("name") or it.get("topic") or ""}
                if it.get("stars_total") is not None:
                    base["stars_total"] = it["stars_total"]
                if it.get("installs") is not None:
                    base["installs"] = it["installs"]
                urls = [it.get("url"), (it.get("source") or {}).get("url") if isinstance(it.get("source"), dict) else None]
                if it.get("repo"):
                    urls.append(f"https://github.com/{it['repo']}")
                for e in (it.get("evidence") or []) + ((it.get("market") or {}).get("evidence_links") or []):
                    if isinstance(e, dict) and e.get("url"):
                        seen.setdefault(norm_url(e["url"]), {**base, "metrics": e.get("metrics")})
                for u in urls:
                    if u:
                        seen.setdefault(norm_url(u), base)
                listing.append({**base, "url": it.get("url") or (f"https://github.com/{it['repo']}" if it.get("repo") else None)})
    return seen, listing


def mark_seen(node, seen, depth=0):
    """把原始素材里前 7 天出现过的帖子、文章、仓库标上 seen_before（哪天、哪条、当时的数字）。"""
    if depth > 8:
        return
    if isinstance(node, dict):
        keys = [node.get("url"), node.get("hn_url"), f"https://github.com/{node['repo']}" if node.get("repo") else None]
        for u in keys:
            hit = seen.get(norm_url(u)) if u else None
            if hit:
                node["seen_before"] = {k: v for k, v in hit.items() if k in ("date", "id", "stars_total", "installs", "metrics")}
                break
        for v in node.values():
            mark_seen(v, seen, depth + 1)
    elif isinstance(node, list):
        for v in node:
            mark_seen(v, seen, depth + 1)


SECTION_OF = {"N": "news", "G": "tools", "S": "skills", "B": "opportunities", "P": "trends"}


def deepdived():
    """深挖过的条目（收藏后点了深挖的，和每天自动深挖的今日机会），机会候选不要再选这些。"""
    out, docs = [], {}
    for p in sorted((ROOT / "data/deepdive").glob("*.md")):
        m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})-([A-Z])\d{2}", p.stem)
        if not m:
            continue
        date, key = m.group(1), SECTION_OF.get(m.group(2))
        try:
            doc = docs.get(date) or docs.setdefault(date, json.loads((ROOT / "data/daily" / f"{date}.json").read_text("utf-8")))
            it = next(x for x in doc.get(key) or [] if x.get("id") == p.stem[11:])
        except (OSError, ValueError, StopIteration):
            continue
        out.append({"id": p.stem, "section": key, "url": it.get("url") or (it.get("source") or {}).get("url"),
                    "name": it.get("name") or it.get("repo") or it.get("topic") or it.get("title")})
    return out


WEEKDAYS = "一二三四五六日"


def today_track(date):
    """按星期轮主线：周一全球贸易、周二 SEO与GEO、周三供需撮合、周四海外宣传、周五图文自媒体、周六复盘、周日对标。"""
    conf = json.loads((ROOT / "config/tracks.json").read_text("utf-8"))
    wd = dt.date.fromisoformat(date).isoweekday()
    name = (conf.get("rotation") or {}).get(str(wd))
    track = next((t for t in conf["tracks"] if t["name"] == name), None)
    return {"weekday": "星期" + WEEKDAYS[wd - 1], "name": name,
            "title": (track or {}).get("title") or (conf.get("rotation_notes") or {}).get(name, ""),
            "watch": (track or {}).get("watch", ""), "keywords": (track or {}).get("keywords", [])}


def fetch_ted(cfg, date):
    """欧盟公开招标 TED（匿名可用的 v3 搜索接口），按关键词取最近 window_days 天的新公告。"""
    since = (dt.date.fromisoformat(date) - dt.timedelta(days=cfg.get("window_days", 7))).strftime("%Y%m%d")
    out = []
    for kw in cfg["keywords"]:
        body = {"query": cfg["query"].replace("{since}", since).replace("{kw}", kw), "fields": cfg["fields"],
                "limit": cfg.get("per_keyword", 5), "page": 1, "scope": "ACTIVE", "paginationMode": "PAGE_NUMBER"}
        req = urllib.request.Request(cfg["url"], data=json.dumps(body).encode(), method="POST",
                                     headers={"User-Agent": UA, "Content-Type": "application/json", "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                data = json.loads(r.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as e:
            errors.append(f"TED 招标「{kw}」: HTTP {e.code} {e.read().decode('utf-8', errors='replace')[:200]}")
            continue
        except Exception as e:  # noqa: BLE001
            errors.append(f"TED 招标「{kw}」: {e}")
            continue
        for n in data.get("notices") or []:
            title = n.get("notice-title") or {}
            if isinstance(title, dict):
                title = title.get("eng") or title.get("ENG") or next(iter(title.values()), "")
            pub = n.get("publication-number")
            out.append({"keyword": kw, "id": pub, "title": strip_tags(str(title), 200),
                        "country": n.get("buyer-country"), "published": n.get("publication-date"),
                        "deadline": n.get("deadline-receipt-tender-date-lot"),
                        "url": f"https://ted.europa.eu/en/notice/-/detail/{pub}" if pub else None})
    return out


def fetch_sam(cfg, key, date):
    """美国联邦采购 SAM.gov（要免费申请的 API Key），按关键词取最近 window_days 天的新机会。"""
    d1 = dt.date.fromisoformat(date)
    d0 = d1 - dt.timedelta(days=cfg.get("window_days", 7))
    out = []
    for kw in cfg["keywords"]:
        q = {"api_key": key, "postedFrom": d0.strftime("%m/%d/%Y"), "postedTo": d1.strftime("%m/%d/%Y"),
             "limit": cfg.get("per_keyword", 5), "title": kw}
        try:
            data = get_json(cfg["url"] + "?" + urllib.parse.urlencode(q), {"Accept": "application/json"})
        except Exception as e:  # noqa: BLE001
            errors.append(f"SAM.gov 招标「{kw}」: {str(e).replace(key, '***')}")
            continue
        for o in data.get("opportunitiesData") or []:
            out.append({"keyword": kw, "title": o.get("title"), "agency": o.get("fullParentPathName"),
                        "type": o.get("type"), "published": o.get("postedDate"), "deadline": o.get("responseDeadLine"),
                        "naics": o.get("naicsCode"), "set_aside": o.get("typeOfSetAsideDescription"), "url": o.get("uiLink")})
    return out


def fetch_apify(cfg, queries):
    """Apify Store 公开接口：按关键词取最受欢迎的数据 Actor，看别人在卖什么数据、多少人在用、怎么收费。"""
    out, seen = [], set()
    for q in queries:
        url = cfg["url"] + "?" + urllib.parse.urlencode({"search": q, "limit": cfg.get("per_query", 8), "sortBy": "popularity"})
        try:
            items = (get_json(url, {"Accept": "application/json"}).get("data") or {}).get("items") or []
        except Exception as e:  # noqa: BLE001
            errors.append(f"Apify Store「{q}」: {e}")
            continue
        for a in items:
            slug = f"{a.get('username')}/{a.get('name')}"
            if slug in seen:
                continue
            seen.add(slug)
            st, pr = a.get("stats") or {}, a.get("currentPricingInfo") or {}
            out.append({"query": q, "title": a.get("title"), "url": f"https://apify.com/{slug}",
                        "description": (a.get("description") or "")[:200], "users_total": st.get("totalUsers"),
                        "users_30d": st.get("totalUsers30Days"), "runs_total": st.get("totalRuns"),
                        "pricing": pr.get("pricingModel"), "price_usd": pr.get("pricePerUnitUsd") or pr.get("pricePerResultUsd")})
    return out


def pool_summary():
    """机会池现状（验证中、排队、到期没推进的），写日报时决定「今天只做一件事」、给候选查重用。"""
    try:
        sys.path.insert(0, str(ROOT / "scripts"))
        import pool  # noqa: PLC0415
        s = pool.summary()
        s["items"] = [{k: x.get(k) for k in ("id", "name", "track", "status", "hypothesis")}
                      for x in pool.load_all() if x.get("status") != "淘汰"]
        s["dropped"] = [x.get("name") for x in pool.load_all() if x.get("status") == "淘汰"]
        return s
    except Exception as e:  # noqa: BLE001
        errors.append(f"机会池: {e}")
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default=dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).strftime("%Y-%m-%d"))
    ap.add_argument("--hours", type=int, default=48, help="RSS 只保留最近多少小时")
    args = ap.parse_args()

    cfg = json.loads((ROOT / "config/sources.json").read_text("utf-8"))
    since = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=args.hours)
    raw = {"date": args.date, "fetched_at": dt.datetime.now(dt.timezone.utc).isoformat()}

    raw["feeds"] = []
    for f in cfg.get("feeds", []):
        try:
            raw["feeds"] += fetch_feed(f, since)
        except Exception as e:  # noqa: BLE001
            errors.append(f"RSS {f['name']}: {e}")

    # GitHub 日榜、周榜
    raw["github_trending"] = []
    seen, zh = set(), set()
    for url in cfg["github"]["trending_pages"]:
        try:
            for r in fetch_trending(url):
                if "spoken_language_code=zh" in url:
                    zh.add(r["repo"])
                if r["repo"] not in seen:
                    seen.add(r["repo"])
                    raw["github_trending"].append(r)
        except Exception as e:  # noqa: BLE001
            errors.append(f"GitHub Trending {url}: {e}")
    for url in cfg["github"].get("weekly_pages", []):
        try:
            for r in fetch_trending(url):
                if r["repo"] in seen:
                    old = next(x for x in raw["github_trending"] if x["repo"] == r["repo"])
                    old["stars_week"] = r["stars_week"] or old.get("stars_week")
                    old["stars_month"] = r["stars_month"] or old.get("stars_month")
                else:
                    seen.add(r["repo"])
                    raw["github_trending"].append(r)
        except Exception as e:  # noqa: BLE001
            errors.append(f"GitHub Trending {url}: {e}")
    for r in raw["github_trending"]:
        if r["repo"] in zh:
            r["zh_list"] = True  # 也在中文区日榜上
    if not raw["github_trending"]:
        errors.append("GitHub Trending 解析为空，请用 WebFetch 打开 trending 页面兜底")
    else:
        screen_trending(raw["github_trending"], args.date)
        snap = ROOT / "data/trending" / f"{args.date}.json"
        snap.parent.mkdir(parents=True, exist_ok=True)
        snap.write_text(json.dumps([{k: r.get(k) for k in ("repo", "stars_total", "stars_today", "stars_week", "on_page")}
                                    for r in raw["github_trending"]], ensure_ascii=False, indent=0), "utf-8")

    raw["trendshift"] = []
    if cfg.get("trendshift"):
        try:
            raw["trendshift"] = fetch_trendshift(cfg["trendshift"]["url"])
        except Exception as e:  # noqa: BLE001
            errors.append(f"Trendshift: {e}")

    # 主线：按他的方向去 GitHub 上搜，加独立开发者每天登记的新网站，和补漏队列
    raw["need_repos"], raw["needs_today"], raw["sites"] = [], [], []
    if cfg.get("needs"):
        alt = {}
        try:
            alt = fetch_openalternative(cfg["openalternative"]) if cfg.get("openalternative") else {}
        except Exception as e:  # noqa: BLE001
            errors.append(f"开源替代品清单: {e}")
        raw["needs_today"] = [{"name": n["name"], "want": n["want"]} for n in todays_needs(cfg["needs"], args.date)]
        raw["need_repos"] = fetch_needs(cfg["needs"], alt, args.date)
    if cfg.get("sites"):
        try:
            raw["sites"] = fetch_sites(cfg["sites"], args.date)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{cfg['sites'].get('name', '独立开发者名单')}: {e}")
    queue = ROOT / "config/backlog.txt"
    raw["backlog"] = [x.strip() for x in queue.read_text("utf-8").splitlines() if re.fullmatch(r"[\w.-]+/[\w.-]+", x.strip())] if queue.is_file() else []

    # Skills：GitHub 话题里最近有提交的仓库、skills.sh 总榜
    d0 = (dt.date.fromisoformat(args.date) - dt.timedelta(days=cfg["github"].get("skill_days", 7))).isoformat()
    raw["skill_repos"] = []
    got = set()
    for topic in cfg["github"]["skill_topics"]:
        try:
            for r in gh_search(f"topic:{topic} pushed:>{d0} stars:>{cfg['github'].get('skill_min_stars', 20)}", per_page=15):
                if r["repo"].lower() not in got:
                    got.add(r["repo"].lower())
                    r["topic"] = topic
                    raw["skill_repos"].append(r)
        except Exception as e:  # noqa: BLE001
            errors.append(f"GitHub Skills 搜索 {topic}: {e}")
    raw["skills_sh"] = fetch_skills_sh(cfg.get("skills_sh") or {}, args.date)

    # YouTube 博主
    raw["youtube"] = fetch_youtube(cfg["youtube"]) if cfg.get("youtube") else []
    raw["youtube_repos"] = attach_youtube(raw["youtube"], [raw["github_trending"], raw["skill_repos"]],
                                          (cfg.get("youtube") or {}).get("max_extra_repos", 40))
    # 锚定源：阮一峰周刊的「工具」「资源」（人工挑的），榜上的仓库标 curated，只在这里出现的补进 curated_repos
    raw["curated"] = []
    for c in cfg.get("curated", []):
        try:
            raw["curated"] += (fetch_hellogithub if c.get("type") == "hellogithub" else fetch_ruanyf)(c)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{c.get('name', '锚定源')}: {e}")
    raw["curated_repos"] = attach_youtube(raw["curated"], [raw["github_trending"], raw["skill_repos"], raw["youtube_repos"]],
                                          cfg.get("curated_max_repos", 80), field="curated")
    screen_more([raw["github_trending"], raw["youtube_repos"]], cfg["github"].get("star_history") or {})

    # 别人怎么说：HN 首页和 Show HN 标 also_on，候选仓库再按链接搜 HN 讨论
    try:
        hn_front, hn_show = fetch_hn(cfg["hackernews"])
    except Exception as e:  # noqa: BLE001
        hn_front, hn_show = [], []
        errors.append(f"Hacker News: {e}")
    raw["hn_show"] = hn_show
    key = "".join(os.environ.get("TWITTERAPI_IO_KEY", "").split())  # 复制时折行、多出的空格都去掉
    raw["x"] = fetch_x(cfg["x"], key) if key and cfg.get("x") else None
    for k in ("github_trending", "skill_repos", "youtube_repos", "curated_repos"):
        mark_also_on(raw[k], raw, hn_front)
    raw["cut"] = gate(raw, cfg["github"])
    hn_lookup([raw["github_trending"], raw["youtube_repos"], raw["curated_repos"], raw["skill_repos"]],
              (cfg.get("hackernews") or {}).get("lookup_limit", 80))
    raw.pop("hn_show")  # 只用来标 also_on，日报不写新闻

    raw["open_pages"] = cfg.get("open_pages", [])
    raw["projects"] = os.environ.get("MY_PROJECTS", "").strip()[:4000] or None
    if not raw["projects"]:
        errors.append("没有配置项目清单（Actions 变量 MY_PROJECTS），按 prompts/daily.md 里的默认清单对项目")
    raw["favorites_pending"] = favorites_pending()

    seen, raw["recent"] = recent_items(args.date)
    mark_seen(raw, seen)
    raw["errors"] = errors
    raw["counts"] = {k: len(v) for k, v in raw.items() if isinstance(v, list)}
    for k, v in (raw.get("skills_sh") or {}).items():
        raw["counts"][f"skills_sh.{k}"] = len(v)
    raw["counts"]["youtube_repo_links"] = sum(len(v["repos"]) for v in raw["youtube"])
    out = ROOT / "data/raw" / f"{args.date}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(raw, ensure_ascii=False, indent=1), "utf-8")
    print(json.dumps({"out": str(out.relative_to(ROOT)), "counts": raw["counts"],
                      "x_tweets": (raw["x"] or {}).get("tweets_used"), "errors": errors},
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    sys.exit(main())
