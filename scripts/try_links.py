#!/usr/bin/env python3
"""给日报里的 GitHub 项目查好「怎么试」：官网地址、最新发布里的 Mac 安装包，写进每条的 try_it。

  python3 scripts/try_links.py data/daily/2026-12-31.json

  try_it: {"site": "https://…", "mac": {"name": "x-arm64.dmg", "url": "https://github.com/…", "mb": 12}}   两样都没有就是 {}

网站用它显示「官网」按钮，Mac 上的助手（mac/radar.py）用它列试法。在这里查好，是因为他 Mac 走代理，
不登录的 GitHub 接口额度常被同一出口的人用完。每条最多两次接口，用 Actions 自带的 GITHUB_TOKEN 够用。
"""
import json
import sys
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "mac")]
import fetch  # noqa: E402
from radar import mac_asset, repo_of, site_of  # noqa: E402


def api(path):
    return fetch.get_json("https://api.github.com/" + path, fetch.gh_headers())


def look(repo):
    out, site = {}, site_of(api(f"repos/{repo}").get("homepage"))
    if site:
        out["site"] = site
    try:
        a = mac_asset(api(f"repos/{repo}/releases/latest"), arm=True)
    except urllib.error.HTTPError as e:
        if e.code != 404:  # 404 是没有发布过
            raise
        a = None
    if a:
        out["mac"] = {"name": a["name"], "url": a["browser_download_url"], "mb": round(a.get("size", 0) / 1024 / 1024)}
    return out


def main(path):
    path = Path(path)
    doc = json.loads(path.read_text("utf-8"))
    done = failed = 0
    for it in doc.get("tools") or []:
        repo = repo_of(it)
        if not repo or "try_it" in it:
            continue
        try:
            it["try_it"] = look(repo)
            done += 1
        except Exception as e:  # noqa: BLE001 单条查不到就空着，助手会现查
            failed += 1
            print(f"{repo}：{e}")
            if failed >= 10 and not done:
                print("接口一直不通，不查了")
                break
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1), "utf-8")
    print(f"查了 {done} 个项目怎么试，{failed} 个没查到")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
