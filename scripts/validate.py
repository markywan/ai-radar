#!/usr/bin/env python3
"""校验并规整一期日报 JSON：补编号、检查必填字段和字数、统计条数、补过滤掉的名单和收藏夹待试。

用法：python3 scripts/validate.py data/daily/2026-11-30.json
有错误时退出码为 1，并打印要修的地方（Claude 在 Actions 里会据此改正）。
加 --final 是发布前的最后一关：字数超了、少个次要字段只提醒；缺名字、链接、简介这类没法看的条目单独拿掉，
不让一两条的毛病把整期拦下来（2026-12-30 试跑就因为少写介绍卡整期没发出去）。只有几乎什么都没写时才报错。

2026-11-29 起（format 4）日报只有 GitHub 榜单和 Skills 榜单：
  榜上对他生活、工作、创业、宣传有帮助的都列出来，每条一段初步分析；
  2026-11-30 起每条的字段照原来 Skills / GitHub 的介绍格式（brief、what、uses、install / setup、热度、安全），他定的；
  对上他具体项目的最多 5 个再写完整介绍卡（card）；还有博主这周在聊的视频（youtube）。
  过滤掉的名单（dropped）和收藏夹待试（nudge）由这个脚本从素材和收藏夹算出来，不用模型写。
老格式（format 3 的机会池版和更早的）不再校验，网站照老样子显示。
"""
import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FORMAT = 4
# 栏目键: (编号前缀, 数量上限)。键名沿用 tools、skills，收藏和深挖（favorite.py、Worker）不用改
SECTIONS = {"skills": ("S", 99), "tools": ("G", 99)}   # 编号两位数，每块最多 99 条
TOTAL = (3, 198)         # 2026-12-30 仓库主人：「需要精，多也没关系」，范围放宽，不再卡 35 条
MAX_CARDS = 5            # 完整介绍卡每天最多几张
AREAS = {"生活", "工作", "创业", "宣传", "科技"}
SETUP = {"一行装好", "半小时", "要服务器"}   # 介绍卡 deploy.level
HOT = {"新晋热门", "长期热门"}
ON = {"skills.sh 趋势", "skills.sh Hot", "skills.sh 总榜", "Skills 话题", "GitHub 日榜", "GitHub 周榜", "GitHub 月榜", "中文日榜",
      "Trendshift", "HelloGitHub", "阮一峰周刊", "Github Awesome", "IT咖啡馆", "AI LABS", "洛克船长", "HN", "X",
      "anthropics/skills", "ClaudeMarketplaces", "按方向找", "补漏", "开源替代品清单", "独立开发者名单"}
# 他的方向（config/sources.json 的 needs），网站按它分组；都对不上的写「其他」
NEEDS = [n["name"] for n in json.loads((ROOT / "config/sources.json").read_text("utf-8"))["needs"]["list"]] + ["其他"]
REVIEW_KINDS = {"好评", "差评", "坑", "讨论"}
SAFETY = {"绿", "黄", "红"}
CLICHES = ("降本增效", "赋能", "具有重要意义", "一站式", "全方位", "助力企业", "颠覆")
URL = re.compile(r"^https?://[^\s<>\"']+$")
MAX_WIDTH = 60000        # 全文字数上限（中文算 1，英文数字算 0.5），只防写飞了
MIN_WHAT = 40            # what 至少这么长：只看名字看不出是什么（2026-12-30 仓库主人）
READ_SPEED = 500         # 每分钟读多少字，算「读完约 N 分钟」
# 字数上限：(字段, 上限)
LIMITS = {"brief": 26, "what": 160, "why_today": 20, "popularity_note": 30, "setup": 60, "risk_brief": 30, "safety_note": 200}
# 不算进阅读量的字段：链接、编号、枚举值、数字
SKIP_KEYS = {"value", "need", "needs_today", "passed", "seen", "note", "why", "assembled", "url", "id", "repo", "published", "safety", "hot", "works_with", "on", "area", "license", "license_tier", "images",
             "stars_total", "stars_today", "stars_7d", "installs", "days_on_list", "generated_at", "date", "name",
             "format", "stats", "dropped", "nudge", "install", "safety_note", "level", "kind", "channel", "first", "from"}


def plain(s):
    return re.sub(r"\*\*|`", "", str(s or ""))


def width(s):
    """按字数算长度：中文算 1，英文和数字算半个。加粗和反引号标记不算。"""
    return sum(1 if ord(c) > 0x2E7F else 0.5 for c in plain(s))


def text_width(node, key=None):
    if isinstance(node, dict):
        return sum(text_width(v, k) for k, v in node.items() if k not in SKIP_KEYS)
    if isinstance(node, list):
        return sum(text_width(v, key) for v in node)
    if isinstance(node, str) and not URL.match(node):
        return width(node)
    return 0


def popular(it):
    """红色条目只收热度很高的。"""
    return ((it.get("stars_total") or 0) >= 5000 or (it.get("stars_today") or 0) >= 500
            or (it.get("installs") or 0) >= 5000)


def repo_key(s):
    """github.com/owner/repo、skills.sh/owner/repo/skill、owner/repo 都归成 owner/repo（小写）。"""
    s = re.sub(r"^https?://(www\.)?", "", str(s or "").strip().lower()).rstrip("/")
    s = re.sub(r"^(github\.com|skills\.sh)/", "", s)
    parts = s.split("/")
    return "/".join(parts[:2]) if len(parts) >= 2 else s


def short(s, n):
    return f"{plain(s)[:n]}…" if width(s) > n else plain(s)


def check_card(i, card, problems):
    """完整介绍卡：八件事，顺序固定；效果和别人怎么说每句都要带打开过的链接。"""
    if not isinstance(card, dict):
        problems.append(f"{i} 的 card 要是对象")
        return
    uses = card.get("uses")
    if not isinstance(uses, list) or not 2 <= len(uses) <= 3 or not all(isinstance(u, str) and u for u in uses):
        problems.append(f"{i} 的 card.uses 写 2–3 个场景（字符串），至少一个点名他的项目")
    how = card.get("how")
    if not isinstance(how, list) or not 1 <= len(how) <= 3:
        problems.append(f"{i} 的 card.how 写 1–3 条核心功能")
    if not card.get("example"):
        problems.append(f"{i} 的 card.example 要写一个最小示例：一条命令或一句对 Claude 说的话")
    for k, lo, hi in (("effect", 1, 3), ("reviews", 0, 4)):
        lst = card.get(k)
        if not isinstance(lst, list) or not lo <= len(lst) <= hi:
            problems.append(f"{i} 的 card.{k} 写 {lo}–{hi} 条，每条 text 和打开过的 url")
            continue
        for e in lst:
            if not (isinstance(e, dict) and e.get("text") and URL.match(str(e.get("url", "")))):
                problems.append(f"{i} 的 card.{k} 每条都要有 text 和打开过的 url（找不到就不写这条，不许猜）：{e}")
            elif k == "reviews" and e.get("kind") not in REVIEW_KINDS:
                problems.append(f"{i} 的 card.reviews 的 kind 只能是 {'/'.join(sorted(REVIEW_KINDS))}")
    if card.get("reviews") == [] and not card.get("reviews_note"):
        card["reviews_note"] = "还没人评价"
    dep = card.get("deploy") or {}
    if dep.get("level") not in SETUP:
        problems.append(f"{i} 的 card.deploy.level 只能是 {'/'.join(sorted(SETUP))}")
    for k in ("tools", "where", "cost"):
        if not str(dep.get(k) or "").strip():
            problems.append(f"{i} 的 card.deploy.{k} 没写（要哪些工具和密钥、跑在哪、每月大概花多少）")
    steps = card.get("steps")
    if not isinstance(steps, list) or not 2 <= len(steps) <= 6:
        problems.append(f"{i} 的 card.steps 写 2–6 步，照着就能装上")
    if not card.get("fit") or width(card.get("fit")) > 80:
        problems.append(f"{i} 的 card.fit 要写，80 字以内：接到哪个项目、替换哪一步、省什么")


def check_item(key, it, problems):
    i = it["id"]
    repeat = it.get("repeat")
    required = ["name", "url", "on"]
    if repeat:
        if not (isinstance(repeat, dict) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(repeat.get("first", "")))
                and repeat.get("change")):
            problems.append(f"{i} 的 repeat 要有 first（第一次写它的日期）和 change（这几天有什么变化，40 字以内）")
        elif width(repeat["change"]) > 40:
            problems.append(f"{i} 的 repeat.change 要在 40 字以内：{short(repeat['change'], 20)}")
    else:
        required += ["brief", "what", "uses", "safety", "need"]
        required += ["install", "hot"] if key == "skills" else ["why_today", "setup"]
    for f in required:
        if it.get(f) in (None, "", [], {}):
            problems.append(f"{i} 缺少 {f}")
    if it.get("url") and not URL.match(str(it["url"])):
        problems.append(f"{i} 的 url 不是合法链接：{it['url']}")
    if repeat and not it.get("area"):
        problems.append(f"{i} 连续在榜的也要写 area（{'/'.join(sorted(AREAS))}），网站按它筛")
    if it.get("area") and it["area"] not in AREAS:
        problems.append(f"{i} 的 area 只能是 {'/'.join(sorted(AREAS))}：对哪一类都没帮助的不放")
    if repeat:
        return  # 介绍是 carry_over.py 从第一次写它的那天抄来的，那天已经校验过
    uses = it.get("uses")
    if uses is not None:
        if not isinstance(uses, list) or not 1 <= len(uses) <= 2:
            problems.append(f"{i} 的 uses 写 1–2 条，每条 area 和 how")
        else:
            for u in uses:
                if not (isinstance(u, dict) and u.get("area") in AREAS and u.get("how")):
                    problems.append(f"{i} 的 uses 每条要有 area（只能是 {'/'.join(sorted(AREAS))}）和 how：{u}")
                elif width(u["how"]) > 60:
                    problems.append(f"{i} 的 uses.how 要在 60 字以内：{short(u['how'], 24)}")
    if it.get("need") and it["need"] not in NEEDS:
        problems.append(f"{i} 的 need 只能是 {' / '.join(NEEDS)}：{it['need']}")
    if it.get("hot") and it["hot"] not in HOT:
        problems.append(f"{i} 的 hot 只能是 新晋热门/长期热门")
    on = it.get("on")
    if on is not None:
        if not isinstance(on, list):
            problems.append(f"{i} 的 on 是数组：在哪几个榜或博主那里出现")
        else:
            bad = [x for x in on if x not in ON]
            if bad:
                problems.append(f"{i} 的 on 里「{'、'.join(map(str, bad))}」不认识，只能是 {'/'.join(sorted(ON))}")
    for f, n in LIMITS.items():
        if it.get(f) and width(it[f]) > n:
            problems.append(f"{i} 的 {f} 要在 {n} 字以内：{short(it[f], 24)}")
    if not repeat and it.get("what") and width(it["what"]) < MIN_WHAT:
        problems.append(f"{i} 的 what 太短（至少 {MIN_WHAT} 字）：写清它是做什么的、怎么用、和常见做法比好在哪")
    for f in ("brief", "why_today", "risk_brief"):
        if "**" in str(it.get(f) or ""):
            problems.append(f"{i} 的 {f} 不加粗")
    for f in ("stars_total", "stars_today", "stars_7d", "installs", "days_on_list"):
        v = it.get(f)
        if v is not None and (not isinstance(v, int) or isinstance(v, bool)):
            problems.append(f"{i} 的 {f} 是素材里的整数，没有就不写")
    if it.get("safety") and it["safety"] not in SAFETY:
        problems.append(f"{i} 的 safety 只能是 绿/黄/红")
    if it.get("safety") in ("黄", "红"):
        if not it.get("risk_brief"):
            problems.append(f"{i} 安全是{it['safety']}，要写 risk_brief（30 字以内的最大风险）")
        if not it.get("safety_note"):
            problems.append(f"{i} 安全是{it['safety']}，要写 safety_note（一句结论、最多两句依据、一段「防范：」）")
    if it.get("safety") == "红" and not popular(it):
        problems.append(f"{i} 安全是红，但热度不够（要 5000 星以上、今日 500 星以上或安装 5000 以上），不放")
    if it.get("card") is not None:
        if not it.get("project"):
            problems.append(f"{i} 写了 card，但没写 project：只有对上他具体项目的才写完整介绍卡")
        check_card(i, it["card"], problems)
    imgs = it.get("images")
    if imgs is not None:
        if not isinstance(imgs, list) or any(not URL.match(str(u)) for u in imgs):
            problems.append(f"{i} 的 images 必须是图片链接数组")
        else:
            it["images"] = imgs[:6]


def usable(it):
    """最后一关：这条能不能看。连续在榜的只要有名字和链接。"""
    if not (it.get("name") and URL.match(str(it.get("url") or ""))):
        return False
    if it.get("repeat"):
        return True
    uses = it.get("uses")
    return bool(it.get("brief") and it.get("what") and isinstance(uses, list) and uses
                and all(isinstance(u, dict) and u.get("area") in AREAS and u.get("how") for u in uses)
                and it.get("safety") in SAFETY and not (it["safety"] == "红" and not popular(it)))


def tidy(doc):
    """--final 时先把没法看的条目拿掉、把写坏的介绍卡去掉，剩下的照发。返回做了哪些改动。"""
    notes = []
    for key in SECTIONS:
        keep = []
        for it in doc.get(key) or []:
            if not isinstance(it, dict) or not usable(it):
                name = it.get("name") if isinstance(it, dict) else "?"
                notes.append(f"{name} 没写完整，拿掉了")
                if isinstance(it, dict):
                    doc.setdefault("dropped", []).append({"name": it.get("repo") or name, "url": it.get("url"), "on": it.get("on") or [],
                                                          "why": "今天放不下"})
                continue
            bad = []
            if it.get("card") is not None:
                check_card(name := it["name"], it["card"], bad)
                if bad or not it.get("project"):
                    it.pop("card")
                    notes.append(f"{name} 的介绍卡没写完整，去掉了")
            if it.get("need") not in NEEDS and not it.get("repeat"):
                it["need"] = "其他"
            it["uses"] = it["uses"][:2] if it.get("uses") else it.get("uses")
            keep.append(it)
        doc[key] = keep
    if not doc.get("headline"):
        first = next((it for k in ("tools", "skills") for it in doc[k] if not it.get("repeat")), None)
        doc["headline"] = [f"今天先看 {first['name']}：{plain(first['brief'])}"] if first else ["今天没有新条目"]
    return notes


def candidates(raw):
    """素材里所有榜单条目（同一个仓库只算一次），用来算扫描了多少、过滤掉了哪些。"""
    out = {}

    def add(key, name, url, label):
        if not key:
            return
        c = out.setdefault(key, {"name": name, "url": url, "on": []})
        if label not in c["on"]:
            c["on"].append(label)
    for r in raw.get("github_trending") or []:
        page = r.get("on_page") or ""
        add(repo_key(r.get("repo")), r.get("repo"), r.get("url"), "GitHub 周榜" if "weekly" in page else "GitHub 日榜")
    for r in raw.get("skill_repos") or []:
        add(repo_key(r.get("repo")), r.get("repo"), r.get("url"), "Skills 话题")
    sh = raw.get("skills_sh") or {}
    for name, label in (("trending", "skills.sh 趋势"), ("hot", "skills.sh Hot")):
        for r in sh.get(name) or []:
            add(repo_key(r.get("url")) + "#" + str(r.get("name")), r.get("name"), r.get("url"), label)
    for r in sh.get("all-time") or []:
        if r.get("new_on_all_time"):
            add(repo_key(r.get("url")) + "#" + str(r.get("name")), r.get("name"), r.get("url"), "skills.sh 总榜")
    for r in raw.get("youtube_repos") or []:
        add(repo_key(r.get("repo")), r.get("repo"), r.get("url"), "YouTube")
    for r in raw.get("curated_repos") or []:
        add(repo_key(r.get("repo")), r.get("repo"), r.get("url"), "阮一峰周刊")
    return out


def kept_keys(doc):
    """留下的条目：GitHub 仓库按 owner/repo 认，skills.sh 的 Skill 按名字或页面链接认（同一个仓库里常有几十个 Skill）。"""
    repos, names = set(), set()
    for key in SECTIONS:
        for it in doc.get(key) or []:
            for u in (it.get("url"), it.get("repo"), it.get("skills_sh")):
                if u:
                    repos.add(repo_key(u))
                    if "skills.sh/" in str(u):
                        names.add(str(u).rstrip("/").split("/")[-1].lower())
            if it.get("name"):
                names.add(str(it["name"]).lower())
    return repos, names


def is_kept(ck, kept):
    repos, names = kept
    base, _, skill = ck.partition("#")
    return skill.lower() in names if skill else base in repos


def favorite_nudge():
    """收藏夹待试：最早收藏、还停在「待试」的一个 GitHub 或 Skill，加上一共还有几个待试。"""
    pending = []
    for p in (ROOT / "data/favorites").glob("*.json"):
        try:
            f = json.loads(p.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        if f.get("type") in ("tools", "skills") and f.get("status") == "待试":
            pending.append(f)
    if not pending:
        return None
    pending.sort(key=lambda f: f.get("saved_at") or "")
    f, it = pending[0], pending[0].get("item") or {}
    return {"id": f.get("id"), "name": it.get("name") or it.get("repo"), "url": it.get("url"),
            "what": it.get("brief") or it.get("what"), "install": it.get("install") or it.get("setup"),
            "saved_at": (f.get("saved_at") or "")[:10], "deepdive": f.get("deepdive"), "pending": len(pending)}


def saved(date):
    """这一天的日报里已经收藏过的条目：{编号: 收藏时的那条}。同一天重跑日报时，收藏过的原样留在日报里、编号不变，
    不然收藏和深挖报告会对到别的条目上（2026-12-30：重跑前他已经收藏了 3 条）。
    data/raw/saved/ 是 daily.yml 在拼日报前取的最新收藏（写日报的十几分钟里可能又收藏了新的）。"""
    out = {}
    for root in (ROOT / "data/raw/saved", ROOT):
        for p in sorted((root / "data/favorites").glob(f"{date}-[SG][0-9][0-9].json")):
            try:
                it = json.loads(p.read_text("utf-8")).get("item") or {}
            except (OSError, ValueError):
                continue
            if it.get("name") and it.get("url"):
                out.setdefault(p.stem[len(date) + 1:], it)
    return out


def number(items, prefix, kept):
    """编号：收藏过的用原编号，其余从 01 往下排，跳过收藏占用的。"""
    mine = {it["url"]: i for i, it in kept.items() if i.startswith(prefix)}
    free = (i for i in (f"{prefix}{n:02d}" for n in range(1, 1000)) if i not in kept)
    for it in items:
        it["id"] = mine.pop(it.get("url"), None) or next(free)


def main(path, final=False):
    p = Path(path)
    doc = json.loads(p.read_text("utf-8"))
    problems = []
    if final:
        for note in tidy(doc):
            print("提醒：" + note)
    date = str(doc.get("date", ""))
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        problems.append("date 必须是 YYYY-MM-DD")
    doc["format"] = FORMAT
    if not isinstance(doc.get("headline"), list) or not 1 <= len(doc["headline"]) <= 2:
        problems.append("headline 写 1–2 句：今天榜上对他最有用的是什么")
    for old in ("news", "trends", "followups", "actions", "opportunities", "leads", "today", "pick", "trending_brief", "track"):
        if doc.get(old):
            problems.append(f"{old} 栏目不用了（2026-11-29 起只写 GitHub 和 Skills 榜单），脚本已经删掉")
        doc.pop(old, None)

    total, cards, kept = 0, 0, saved(date)
    for key, (prefix, hi) in SECTIONS.items():
        items = doc.get(key) or []
        doc[key] = items
        if len(items) > hi:
            problems.append(f"{key} 有 {len(items)} 条，最多 {hi} 条")
        number(items, prefix, kept)
        for it in items:
            check_item(key, it, problems)
            cards += it.get("card") is not None and not it.get("repeat")
        total += len(items)
    if not TOTAL[0] <= total <= TOTAL[1]:
        problems.append(f"Skills 和 GitHub 一共 {total} 条，要在 {TOTAL[0]}–{TOTAL[1]} 条之间")
    need = [it["id"] for k in SECTIONS for it in doc[k] if it.get("project") and not it.get("repeat") and it.get("card") is None
            and it["id"] not in kept]
    if need and cards < MAX_CARDS:
        # 只提醒不拦：少一张介绍卡，不能让整期日报发不出去（2026-12-30 试跑就是这样失败的）
        print(f"提醒（不影响通过）：{'、'.join(need[:MAX_CARDS - cards])} 对上了他的项目，最好写完整介绍卡 card（每天最多 {MAX_CARDS} 张）："
              "打开 README、文档、HN 帖、博主视频页核实效果和评价，找不到评价就写空数组")
    if cards > MAX_CARDS:
        problems.append(f"完整介绍卡写了 {cards} 张，最多 {MAX_CARDS} 张：只给对上他具体项目、来源最多的写")

    seen = {}
    for key in SECTIONS:
        for it in doc[key]:
            k = repo_key(it.get("url")) + "#" + str(it.get("name") or "").lower()
            if k in seen:
                problems.append(f"{it['id']} 和 {seen[k]} 是同一条，只留一条")
            seen[k] = it["id"]

    yt = doc.get("youtube") or []
    doc["youtube"] = yt
    if len(yt) > 8:
        problems.append("youtube 最多 8 条：只写这周和他相关的视频")
    for v in yt:
        if not (isinstance(v, dict) and v.get("channel") and v.get("title") and v.get("line") and URL.match(str(v.get("url", "")))):
            problems.append(f"youtube 每条要有 channel、title、url、line：{v}")
        elif width(v["line"]) > 60:
            problems.append(f"youtube「{short(v['title'], 12)}」的 line 要在 60 字以内")

    for key in SECTIONS:
        for it in doc[key]:
            if it.get("repeat"):
                continue
            text = json.dumps({k: v for k, v in it.items() if k not in ("url", "repo", "card")}, ensure_ascii=False)
            hit = [c for c in CLICHES if c in text]
            if hit:
                problems.append(f"{it['id']} 里有空话「{'、'.join(hit)}」，换成具体的场景和数字")

    # 过滤掉的：素材里的榜单条目减去留下的，脚本算，不用模型写
    stats = doc.setdefault("stats", {})
    raw_path = ROOT / "data/raw" / f"{date}.json"
    if doc.get("assembled"):  # merge.py 拼的：过滤名单（带原因）已经在里面
        stats["dropped"] = len(doc.get("dropped") or [])
        stats["scanned"] = max(doc.get("seen") or 0, total + stats["dropped"] + len(doc.get("passed") or []))
    elif raw_path.is_file():
        raw = json.loads(raw_path.read_text("utf-8"))
        cand = candidates(raw)
        kept = kept_keys(doc)
        dropped = [dict(c) for k, c in cand.items() if not is_kept(k, kept)]
        doc["dropped"] = dropped[:200]
        stats["scanned"] = max(len(cand), total)
        stats["dropped"] = len(dropped)
    elif "dropped" not in doc:
        doc["dropped"] = []
    if doc.get("dropped_note") and width(doc["dropped_note"]) > 80:
        problems.append("dropped_note 要在 80 字以内：过滤掉的大概是哪几类")

    nudge = favorite_nudge()
    if nudge:
        doc["nudge"] = nudge
    else:
        doc.pop("nudge", None)

    # 连续在榜的只算 repeat：介绍是从第一次那天抄来的，不算新写的字
    fresh = {k: [{"repeat": it["repeat"]} if it.get("repeat") else it for it in doc[k]] for k in SECTIONS}
    w = text_width({"headline": doc.get("headline"), **fresh, "youtube": doc.get("youtube"), "dropped_note": doc.get("dropped_note")})
    stats["kept"] = total
    stats["selected"] = total
    stats["cards"] = cards
    stats["chars"] = int(w)
    stats["read_minutes"] = max(1, math.ceil(w / READ_SPEED))
    if w > MAX_WIDTH:
        problems.append(f"全文约 {int(w)} 字，超过 {MAX_WIDTH} 字：先压缩 what 和 uses，再少写几张介绍卡")
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=1), "utf-8")

    if problems:
        print(("提醒（照发）：" if final and total >= TOTAL[0] else "需要修改：") + "\n- " + "\n- ".join(problems))
        if not final or total < TOTAL[0]:
            return 1
    print(f"通过：Skills {len(doc['skills'])}，GitHub {len(doc['tools'])}，介绍卡 {cards} 张，博主视频 {len(yt)} 条，"
          f"扫描 {stats.get('scanned', '?')} 条、过滤 {stats.get('dropped', '?')} 条，约 {int(w)} 字、读完 {stats['read_minutes']} 分钟")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], "--final" in sys.argv[2:]))
