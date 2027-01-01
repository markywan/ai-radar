#!/usr/bin/env python3
"""给对得上他项目的几条写完整介绍卡（prompts/card.md）。

  python3 scripts/cards.py pick data/daily/2026-12-31.json    # 挑最多 3 条，写 data/raw/<日期>/cards-todo.json
  python3 scripts/cards.py apply data/daily/2026-12-31.json   # 把 AI 写的 cards.json 放回日报，写得不合格的不放

2026-12-31 起单独一步：放在写日报那步里时，AI 一次写七八十条，连着两天一张都没写。没写成不影响日报。
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate import SECTIONS, check_card  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PER_DAY = 3
FIELDS = ("url", "name", "repo", "project", "brief", "what", "uses", "setup", "install")


def pick(doc):
    """有 project、还没有卡的新条目：标「高」的在前，一个项目先只挑一条，不够再补。"""
    pool = [it for k in SECTIONS for it in doc.get(k) or [] if it.get("project") and not it.get("repeat") and not it.get("card")]
    pool.sort(key=lambda it: it.get("value") != "高")
    out, seen = [], set()
    for it in pool:
        if it["project"] not in seen:
            seen.add(it["project"])
            out.append(it)
    out += [it for it in pool if it not in out]
    return [{f: it[f] for f in FIELDS if it.get(f)} for it in out[:PER_DAY]]


def main(op, path):
    path = Path(path)
    doc = json.loads(path.read_text("utf-8"))
    folder = ROOT / "data/raw" / path.stem
    if op == "pick":
        todo = pick(doc)
        (folder / "cards-todo.json").write_text(json.dumps(todo, ensure_ascii=False, indent=1), "utf-8")
        print(f"要写介绍卡的 {len(todo)} 条：{'、'.join(it['name'] for it in todo)}")
        return
    try:
        cards = json.loads((folder / "cards.json").read_text("utf-8"))
    except (OSError, ValueError) as e:
        print(f"没有可用的介绍卡：{e}")
        return
    n = 0
    for it in (it for k in SECTIONS for it in doc.get(k) or []):
        card, bad = cards.get(it.get("url")), []
        if card is None or it.get("repeat"):
            continue
        check_card(it["name"], card, bad)
        if bad:
            print("不放：" + "；".join(bad))
            continue
        it["card"] = card
        n += 1
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1), "utf-8")
    print(f"放进日报 {n} 张介绍卡")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
