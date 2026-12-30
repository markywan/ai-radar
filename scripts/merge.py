#!/usr/bin/env python3
"""把 AI 分批写的介绍（data/raw/<日期>/out/*.json）和脚本抓的事实拼成日报 data/daily/<日期>.json。

  python3 scripts/merge.py 2026-12-30

星数、链接、在哪出现、许可证、配图由脚本填，AI 只写介绍和判断，不会抄错数字，也省得重复敲。
batch-*.json 里的每个候选都要有结果：写进 items，或在 skip 里给原因。漏了的会列出来，退出码 1。
  python3 scripts/merge.py 2026-12-30 --final   # 兜底：有漏的、写错的不报错，能拼多少拼多少（daily.yml 在 AI 写完后跑）
连续在榜的由脚本自动加（介绍由 carry_over.py 从第一次写它那天抄来）。可以反复运行。
"""
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from material import HARD_SKIPS, LATER  # noqa: E402
from validate import repo_key, saved  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SKIPS = HARD_SKIPS + (LATER, "和别的条目重复")
# 单看仓库名看不出是什么的，带上作者一起显示（「cli」写成「gitruck/cli」）
VAGUE = {"cli", "skills", "skill", "agent", "agents", "app", "apps", "web", "server", "docs", "core", "weekly", "plugins", "plugin", "mcp",
         "everything", "awesome", "tools", "templates", "examples", "website"}
MAX_PER_SECTION = 99    # 编号两位数（收藏和深挖靠「日期-编号」找条目）
TOP = 8                 # 「先看这几个」一天最多几个
AI_FIELDS = ("name", "brief", "what", "uses", "project", "safety", "risk_brief", "safety_note", "setup", "install",
             "works_with", "why_today", "card", "need")


def load_out(folder):
    items, skips, head, problems = {}, {}, {}, []
    for p in sorted(folder.glob("*.json")):
        try:
            d = json.loads(p.read_text("utf-8"))
        except ValueError as e:
            problems.append(f"{p.name} 不是合法 JSON：{e}")
            continue
        for it in d.get("items") or []:
            items[str(it.get("key", "")).lower()] = it
        for s in d.get("skip") or []:
            if s.get("why") not in SKIPS:
                problems.append(f"{p.name}：{s.get('key')} 的跳过原因只能是 {' / '.join(SKIPS)}")
            elif s["why"] == "有更好的同类" and not s.get("note"):
                problems.append(f"{p.name}：{s.get('key')} 说有更好的同类，note 里写是哪个")
            skips[str(s.get("key", "")).lower()] = {"why": s.get("why"), "note": str(s.get("note") or "")[:40]}
        for f in ("headline", "youtube", "dropped_note"):
            if d.get(f):
                head[f] = d[f]
    return items, skips, head, problems


def facts(c, section):
    """脚本填的字段。"""
    out = {"name": c["name"], "url": c["url"], "on": c["on"][:8]}
    if c.get("repo"):
        out["repo"] = c["repo"]
        if c["name"].lower() in VAGUE:
            out["name"] = c["repo"]
    for f in ("stars_total", "license", "license_tier"):
        if c.get(f) not in (None, ""):
            out[f] = c[f]
    if section == "tools":
        for f in ("stars_today", "stars_7d", "days_on_list"):
            if c.get(f) not in (None, ""):
                out[f] = c[f]
    elif c.get("skills"):
        top = c["skills"][0]
        out.update(url=top.get("url") or c["url"], installs=top.get("installs"), install=f"`{top['install']}`")
    return out


def auto_why(c):
    if c.get("lane") == "need":  # 按方向找来的不在热榜上，写新老（星数旁边已经有了）
        return f"新项目，建仓 {c['age_days']} 天" if (c.get("age_days") or 999) < 365 else "老牌项目，还在更新"
    if c.get("lane") == "sites":
        return "昨天新登记"
    if c.get("stars_today"):
        return f"今日 +{c['stars_today']:,} 星"
    if c.get("stars_week"):
        return f"本周 +{c['stars_week']:,} 星"
    if c.get("stars_month"):
        return f"本月 +{c['stars_month']:,} 星"
    if c.get("stars_7d"):
        return f"7 天 +{c['stars_7d']:,} 星"
    return f"{c['on'][0]}推荐"[:20] if c.get("on") else "新上榜"


def build(c, ai):
    section = ai.get("section") if ai.get("section") in ("skills", "tools") else ("skills" if c.get("skills") else "tools")
    it = facts(c, section)
    if c.get("need"):
        it["need"] = c["need"]
    it.update({f: ai[f] for f in AI_FIELDS if ai.get(f) not in (None, "", [], {})})
    if c.get("images"):
        it["images"] = c["images"]
    if section == "skills":
        age = c.get("age_days")
        it["hot"] = "新晋热门" if age is not None and age < 90 else "长期热门"
        it.setdefault("works_with", "Claude Code")
        if not it.get("popularity_note"):
            bits = [f"★ {c['stars_total']:,}" if c.get("stars_total") else "",
                    f"{it['installs']:,} 次安装" if it.get("installs") else ""]
            it["popularity_note"] = "，".join(b for b in bits if b)[:30]
    else:
        it.setdefault("why_today", auto_why(c))
    if ai.get("value") == "高":
        it["value"] = "高"
    return section, it, ai.get("value") == "高"


def limit_high(items, needs_today, n=TOP):
    """「先看这几个」一天最多 n 个：AI 分批写，每批都会标几个「高」，合起来常有二三十个。
    按方向轮流取，今天重点找的方向在前，免得全被一个方向占满；其余的去掉「高」。"""
    groups = {k: [] for k in needs_today}
    for it in items:
        if it.get("value") == "高":
            groups.setdefault(it.get("need") or "其他", []).append(it)
    keep = []
    while len(keep) < n and any(groups.values()):
        keep += [g.pop(0) for g in groups.values() if g]
    ids = {id(it) for it in keep[:n]}
    for it in items:
        if id(it) not in ids:
            it.pop("value", None)


def repeat_entry(c):
    section = c["section"]
    it = facts(c, section)
    it.pop("install", None)
    it["url"] = c.get("prev_url") or it["url"]
    if c.get("prev_name"):
        it["name"] = c["prev_name"]
    change = auto_why(c)
    if c.get("days_on_list", 0) > 1:
        change = f"在榜第 {c['days_on_list']} 天，{change}"
    it.update(area=c.get("area") or "工作", repeat={"first": c["first"], "change": change[:40]})
    if c.get("need"):
        it["need"] = c["need"]
    return section, it


def main(date, final=False):
    folder = ROOT / "data/raw" / date
    pool = json.loads((folder / "candidates.json").read_text("utf-8"))
    index = json.loads((folder / "index.json").read_text("utf-8"))
    ai_items, skips, head, problems = load_out(folder / "out")
    new = {c["key"]: c for c in pool["new"]}
    missing = [k for k in new if k not in ai_items and k not in skips]
    if missing:
        problems.append(f"还有 {len(missing)} 个候选没有结果（写进 items，或在 skip 里给原因）：{'、'.join(missing[:30])}")
    unknown = [k for k in list(ai_items) + list(skips) if k not in new]
    if unknown:
        problems.append(f"这些 key 不在批次里（照抄批次文件里的 key）：{'、'.join(unknown[:20])}")
    if problems and final:
        print("有没写好的，先按已有的拼：\n- " + "\n- ".join(problems))
        ai_items = {k: v for k, v in ai_items.items() if k in new}
        skips = {k: v if v["why"] in SKIPS else {"why": LATER, "note": ""} for k, v in skips.items() if k in new}
        skips.update({k: {"why": LATER, "note": ""} for k in missing})
        if not ai_items:
            print("一条都没写出来")
            return 1
    elif problems:
        print("需要修改：\n- " + "\n- ".join(problems))
        return 1

    sections = {"skills": [], "tools": []}
    ranked = []
    for k, ai in ai_items.items():
        if k in skips:
            continue
        c = new[k]
        section, it, high = build(c, ai)
        ranked.append(((not high, not it.get("project"), -len(c["on"]), -(c.get("stars_today") or c.get("stars_week") or 0)), section, it))
    ranked.sort(key=lambda x: x[0])
    needs_today = [n["name"] for n in index.get("needs_today") or []]
    limit_high([it for _, _, it in ranked], needs_today)
    ranked.sort(key=lambda x: not x[2].get("value"))
    for _, section, it in ranked:
        sections[section].append(it)
    for c in sorted(pool["repeats"], key=lambda c: (-(c.get("stars_today") or 0), -(c.get("stars_total") or 0))):
        section, it = repeat_entry(c)
        sections[section].append(it)

    # 同一天重跑：今天已经收藏过的原样留着（编号由 validate.py 保持不变），这次重写的同一条不要
    kept = saved(date)
    urls = {repo_key(it["url"]) for it in kept.values()}
    for name, prefix in (("skills", "S"), ("tools", "G")):
        mine = [{"need": "其他", **{k: v for k, v in it.items() if k != "value"}} for i, it in kept.items() if i.startswith(prefix)]
        sections[name] = ([it for it in mine if not it.get("repeat")] + [it for it in sections[name] if repo_key(it["url"]) not in urls]
                          + [it for it in mine if it.get("repeat")])

    dropped = [{"name": c.get("repo") or c["name"], "url": c["url"], "on": c["on"], "why": c["why"]} for c in pool["skipped"]]
    dropped += [{"name": new[k].get("repo") or new[k]["name"], "url": new[k]["url"], "on": new[k]["on"], "why": s["why"],
                 **({"note": s["note"]} if s["note"] else {})} for k, s in skips.items()]
    now = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).replace(microsecond=0).isoformat()
    doc = {"date": date, "generated_at": now, "assembled": True, "headline": head.get("headline") or [],
           "skills": sections["skills"][:MAX_PER_SECTION], "tools": sections["tools"][:MAX_PER_SECTION],
           "needs_today": needs_today, "passed": pool.get("passed") or [],
           "seen": index.get("total"),
           "youtube": head.get("youtube") or [], "dropped_note": head.get("dropped_note") or "", "dropped": dropped}
    out = ROOT / "data/daily" / f"{date}.json"
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=1), "utf-8")
    print(f"拼好了：Skills {len(doc['skills'])}，GitHub {len(doc['tools'])}，跳过 {len(dropped)}。接着运行 validate.py")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], "--final" in sys.argv[2:]))
