#!/usr/bin/env python3
"""把抓来的素材整理成「一个项目一份档案」，分批给写日报的 AI 读。

  python3 scripts/material.py data/raw/2026-12-30.json

之前 AI 只看一份几十万字的素材清单，十来步就写完，没打开过任何项目，介绍照抄仓库自己的宣传语。
现在由脚本先把每个候选的 README（中文版优先）、Skill 的 SKILL.md 和截图都取好，分批写成 batch-NN.json，
AI 逐批读完才写得出来，每个候选都要给出「写」或「跳过的原因」（merge.py 检查）。

产出（data/raw/<日期>/，不提交）：
  batch-01.json…   要 AI 判断和写的新候选，每批 BATCH 个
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
BATCH = 12              # 每批几个候选
MAX_NEW = 108           # 一天最多交给 AI 多少个新候选，多出来的记「今天放不下」，明天接着排
README_CHARS = 1800
SKILL_CHARS = 900
REPEAT_DAYS = 14        # 这些天里写过、今天还在榜上的，算连续在榜（脚本自动写，AI 不用管）
COVERED_DAYS = 45       # 周刊、月刊里的条目：这些天里写过就不再出现
REJECT_DAYS = 7         # 这些天里 AI 以硬理由跳过的，不再重复判断
HARD_SKIPS = ("和创业无关", "游戏或纯学术", "质量差", "纯底层库", "视频生意", "疑似刷量")
LATER = "今天放不下"
RANK_LISTS = {"GitHub 日榜", "GitHub 周榜", "GitHub 月榜", "中文日榜", "Skills 话题", "skills.sh 总榜", "Trendshift"}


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
                  "days_on_list", "license", "license_tier", "screen", "skip", "age_days", "homepage", "topics", "hn"):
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
    """以前写过的（key → 第一次写的日期、最近一次离今天几天、用在哪一类）和最近以硬理由跳过的（key → 原因）。"""
    written, rejected = {}, {}
    for day, ago, doc in load_days(date, COVERED_DAYS):
        for section in ("skills", "tools"):
            for it in doc.get(section) or []:
                k = key_of(it.get("repo"), it.get("url"))
                w = written.setdefault(k, {"first": day, "section": section, "url": it.get("url"), "name": it.get("name")})
                w["ago"] = ago
                areas = [u.get("area") for u in it.get("uses") or [] if isinstance(u, dict)]
                areas = [a for a in areas + [it.get("area")] if a in AREAS]  # 老日报里还有「外贸」这类旧分类
                if areas:
                    w["area"] = areas[0]
                if (it.get("repeat") or {}).get("first"):
                    w["first"] = min(w["first"], it["repeat"]["first"])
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
    return written, rejected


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


def split(cands, date):
    """分成三份：要 AI 写的、连续在榜的、自动跳过的。"""
    written, rejected = history(date)
    new, repeats, skipped = [], [], []
    for c in cands.values():
        w = written.get(c["key"])
        if w:
            if w["ago"] <= REPEAT_DAYS and RANK_LISTS & set(c["on"]):
                repeats.append({**c, "first": w["first"], "section": w["section"], "area": w.get("area", "工作"),
                                "prev_url": w.get("url"), "prev_name": w.get("name")})
            continue  # 写过、现在只在周刊月刊里的，不用再出现
        if suspicious(c):
            skipped.append({**c, "why": "疑似刷量"})
        elif c["key"] in rejected:
            skipped.append({**c, "why": rejected[c["key"]]})
        elif c.get("skip") and "已归档" in (c.get("screen") or []):
            skipped.append({**c, "why": "质量差"})
        else:
            new.append(c)
    new.sort(key=priority, reverse=True)
    skipped += [{**c, "why": LATER} for c in new[MAX_NEW:]]
    return new[:MAX_NEW], repeats, skipped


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


def page_image(url):
    """不在 GitHub 上的工具：取网页的 og:image。"""
    try:
        page = fetch.get(url, timeout=15)[:200000]
    except Exception:  # noqa: BLE001
        return None
    m = (re.search(r'<meta[^>]+(?:property|name)=["\'](?:og:image|twitter:image)["\'][^>]+content=["\']([^"\']+)', page, re.I)
         or re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\']og:image', page, re.I))
    return urllib.parse.urljoin(url, m.group(1)) if m else None


def pick_images(c, readme):
    """README 里的截图 → 周刊月刊里的配图 → GitHub 仓库的分享卡片（名字、简介、星数），保证每条都有图。"""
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
    if not imgs and c.get("repo"):
        imgs = [f"https://opengraph.githubassets.com/1/{c['repo']}"]
    if not imgs:
        og = page_image(c["url"])
        imgs = [og] if og else []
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
    c["images"] = pick_images(c, readme)
    c["readme"] = clean_md(readme, README_CHARS)
    top = sorted(c["skills"], key=lambda s: -(s.get("installs") or 0))
    doc = skill_doc(repo, [s["name"] for s in top[:3]]) if repo and c["skills"] else None
    if doc:
        c["skill_md"] = doc
    c["skills"] = top[:8]
    return c


def main(path):
    raw = json.loads(Path(path).read_text("utf-8"))
    date = raw["date"]
    cands = collect(raw)
    new, repeats, skipped = split(cands, date)
    with ThreadPoolExecutor(max_workers=8) as pool:
        new = list(pool.map(dossier, new))
    out = ROOT / "data/raw" / date
    (out / "out").mkdir(parents=True, exist_ok=True)
    for p in list(out.glob("batch-*.json")) + list((out / "out").glob("*.json")):
        p.unlink()  # 同一天重跑时，上一次的批次和 AI 写的内容作废
    batches = []
    hide = ("skip", "curated_image", "images")
    for i in range(0, len(new), BATCH):
        name = f"batch-{i // BATCH + 1:02d}.json"
        items = [{**{k: v for k, v in c.items() if k not in hide and v not in (None, "", [])},
                  "pictures": len(c["images"])} for c in new[i:i + BATCH]]
        (out / name).write_text(json.dumps(items, ensure_ascii=False, indent=1), "utf-8")
        batches.append(name)
    (out / "candidates.json").write_text(json.dumps(
        {"new": new, "repeats": repeats, "skipped": skipped}, ensure_ascii=False, indent=1), "utf-8")
    index = {"date": date, "batches": batches, "new": len(new), "repeats": len(repeats), "auto_skipped": len(skipped),
             "projects": raw.get("projects"), "open_pages": raw.get("open_pages"),
             "youtube": [{k: v.get(k) for k in ("channel", "title", "url", "description")} for v in raw.get("youtube") or []],
             "errors": raw.get("errors")}
    (out / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=1), "utf-8")
    print(f"候选 {len(cands)} 个：新的 {len(new)} 个分 {len(batches)} 批，连续在榜 {len(repeats)} 个，自动跳过 {len(skipped)} 个")


if __name__ == "__main__":
    main(sys.argv[1])
