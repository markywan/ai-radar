#!/usr/bin/env python3
"""连续在榜的条目沿用第一次写它时的介绍。

  python3 scripts/carry_over.py data/daily/2026-12-30.json      # 补一期（每日任务里在「写日报」之后跑）
  python3 scripts/carry_over.py --all                            # 补全部 format 4 日报

日报 AI 对连续在榜的只写 repeat（第一次写的日期、这几天的变化），不重复分析，省字数。
但只看名字看不出是做什么的（2026-12-30 仓库主人：「这里怎么连简单介绍都没了？」），
所以这里从更早的日报里找同一个仓库最近一次的完整介绍，把 brief、what、uses、安装、安全、配图、介绍卡抄过来，
repeat.from 记下抄自哪一条（日期-编号），网站据此还能显示那天的深挖。抄来的字不算进当天的字数（validate.py）。
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SECTIONS = ("skills", "tools")
# 沿用的字段：介绍本身，不含当天的数字和热度（stars_today、why_today、popularity_note、hot 这些每天变）
FIELDS = ("brief", "what", "uses", "install", "setup", "works_with", "license", "safety", "risk_brief", "safety_note",
          "project", "card", "images", "need")


def norm_url(s):
    s = re.sub(r"^https?://(www\.)?", "", str(s or "").strip().lower()).rstrip("/")
    return re.sub(r"\.git$", "", s)


def repo_key(s):
    s = re.sub(r"^(github\.com|skills\.sh)/", "", norm_url(s))
    parts = s.split("/")
    return "/".join(parts[:2]) if len(parts) >= 2 else s


def norm_name(s):
    s = re.sub(r"[（(].*?[)）]", "", str(s or "")).strip().lower()
    return s.rsplit("/", 1)[-1]


def full_entries(before):
    """date 之前所有日报里有完整介绍的条目，新的在前。"""
    out = []
    for p in sorted((ROOT / "data/daily").glob("*.json"), reverse=True):
        if p.stem >= before:
            continue
        try:
            doc = json.loads(p.read_text("utf-8"))
        except (OSError, ValueError):
            continue
        for key in SECTIONS:
            for it in doc.get(key) or []:
                if isinstance(it, dict) and not it.get("repeat") and it.get("brief"):
                    out.append((p.stem, it))
    return out


def find(it, entries):
    """同一个链接 > 同一仓库同名 > 同一仓库（skills.sh 上一个仓库常有几十个 Skill，具体某个 Skill 只认同名）。"""
    url, rk, nm = norm_url(it.get("url")), repo_key(it.get("url") or it.get("repo")), norm_name(it.get("name"))
    same_repo = [(d, e) for d, e in entries if repo_key(e.get("url") or e.get("repo")) == rk]
    for pick in (lambda e: norm_url(e.get("url")) == url,
                 lambda e: norm_name(e.get("name")) == nm,
                 lambda e: "skills.sh/" not in url):
        for d, e in same_repo:
            if pick(e):
                return d, e
    return None


def carry(doc, entries):
    n = 0
    for key in SECTIONS:
        for it in doc.get(key) or []:
            rep = it.get("repeat")
            if not isinstance(rep, dict) or it.get("brief"):
                continue
            hit = find(it, entries)
            if not hit:
                continue
            d, src = hit
            for f in FIELDS:
                if src.get(f) not in (None, "", [], {}) and it.get(f) in (None, "", [], {}):
                    it[f] = src[f]
            if src.get("id"):
                rep["from"] = f"{d}-{src['id']}"
            n += 1
    return n


def main(paths):
    total = 0
    for path in paths:
        p = Path(path)
        doc = json.loads(p.read_text("utf-8"))
        if doc.get("format") not in (None, 4):  # 新写的日报 validate.py 才补 format；老格式不动
            continue
        n = carry(doc, full_entries(p.stem))
        if n:
            p.write_text(json.dumps(doc, ensure_ascii=False, indent=1), "utf-8")
        print(f"{p.stem}：连续在榜的 {n} 条补上了介绍")
        total += n
    return total


if __name__ == "__main__":
    args = sys.argv[1:]
    if args == ["--all"]:
        args = [str(p) for p in sorted((ROOT / "data/daily").glob("*.json"))]
    main(args)
