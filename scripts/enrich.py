#!/usr/bin/env python3
"""给日报里的 GitHub 工具和 Skills 配图：从仓库 README 里挑截图和演示图。

  python3 scripts/enrich.py data/daily/2026-10-15.json [--no-check]

已经有 images 的条目不动。徽章、Logo、头像、Star 曲线这类图会被过滤掉，
每个条目最多留 4 张，并逐张确认链接能打开、确实是图片、尺寸像截图（--no-check 跳过确认）。
排序：静态截图在前（网站拿第一张当封面），动图和横幅、标题图放后面。
"""
import json
import re
import struct
import sys
import urllib.parse
import urllib.request
from pathlib import Path

UA = {"User-Agent": "ai-radar/1.0"}
MAX_IMAGES = 4
SKIP = re.compile(
    r"shields\.io|badgen|badge|travis-ci|codecov|circleci|coveralls|star-history|starchart|contrib\.rocks|"
    r"opencollective|buymeacoffee|ko-fi|sponsor|discord|twitter\.com|x\.com/|logo|icon|avatar|favicon|wordmark|"
    r"qr|wechat|weixin|group|alipay|donate|"
    r"producthunt\.com/widgets|trendshift\.io|vercel\.com/button|deploy|\.svg(\?|$)",
    re.I,
)
SOFT = re.compile(r"banner|header|cover|title|social|og[-_]?image|wordmark|poster", re.I)  # 能用，但别当封面
IMG_EXT = re.compile(r"\.(png|jpe?g|gif|webp)(\?|$)", re.I)
ATTACH = re.compile(r"github\.com/(user-attachments/assets|[^/]+/[^/]+/assets)/", re.I)


def get(url, method="GET", timeout=15):
    req = urllib.request.Request(url, headers=UA, method=method)
    return urllib.request.urlopen(req, timeout=timeout)


def readme(repo):
    for name in ("README.md", "readme.md", "Readme.md", "README.MD", "README.zh-CN.md", "README_CN.md"):
        try:
            with get(f"https://raw.githubusercontent.com/{repo}/HEAD/{name}") as r:
                return r.read().decode("utf-8", "replace")
        except Exception:
            continue
    return ""


SKIP_SECTION = re.compile(r"sponsor|backer|donat|support (us|me|the project)|contributor|star history|stargazer|community|"
                          r"赞助|支持|贡献者|交流群|社群|加群|联系", re.I)


def useful_text(text):
    """去掉赞助、贡献者、交流群这类小节，它们的图基本都是 Logo 和二维码。"""
    keep, skipping, level, skipped = [], False, 0, 0
    for line in text.splitlines():
        h = re.match(r"^(#{1,6})\s+(.*)", line)
        html_h = re.search(r"<h[1-6][\s>]", line, re.I)
        if skipping and ((h and len(h.group(1)) <= level) or html_h or skipped > 30):
            skipping = False
        if not skipping and h and SKIP_SECTION.search(h.group(2)):
            skipping, level, skipped = True, len(h.group(1)), 0
        if skipping:
            skipped += 1
        else:
            keep.append(line)
    return "\n".join(keep)


def candidates(repo, text):
    text = useful_text(text)
    found = []
    for m in re.finditer(r"!\[[^\]]*\]\(\s*<?([^)\s>]+)|<img[^>]+>", text, re.I):
        around = text[max(0, m.start() - 300): m.end() + 200]
        before = text[max(0, m.start() - 300): m.start()]
        if re.search(r"utm_|[?&]ref=|affiliate", around):  # 广告位和赞助商横幅
            continue
        cell = re.findall(r"<td[^>]*width=[\"']?(\d+)(?:px)?[\"'\s>]", before)
        if cell and int(cell[-1]) < 300:  # 表格里的小格子，多半是赞助商 Logo
            continue
        if m.group(1):
            found.append(m.group(1))
            continue
        tag = m.group(0)
        src = re.search(r"src=[\"']([^\"']+)[\"']", tag)
        width = re.search(r"width=[\"']?(\d+)(?:px)?(?=[\"'\s/>])", tag)
        small = re.search(r"(?:max-)?height:\s*(\d+)px", tag)
        if src and not (width and int(width.group(1)) < 240) and not (small and int(small.group(1)) < 160):
            found.append(src.group(1))
    out = []
    for u in found:
        u = u.strip()
        if u.startswith("//"):
            u = "https:" + u
        elif not re.match(r"https?://", u):
            u = f"https://raw.githubusercontent.com/{repo}/HEAD/" + re.sub(r"^(\./|/)+", "", u)
        m = re.match(r"https://github\.com/([^/]+/[^/]+)/(?:blob|raw)/([^?#]+)", u)
        if m:
            u = f"https://raw.githubusercontent.com/{m.group(1)}/{m.group(2)}"
        if SKIP.search(u):
            continue
        if not (IMG_EXT.search(u) or ATTACH.search(u)):
            continue
        if u not in out:
            out.append(u)
    return out


def image_size(head):
    """从文件开头读出宽高（PNG、GIF、WebP、JPEG），认不出返回 None。"""
    if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
        return struct.unpack(">II", head[16:24])
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return struct.unpack("<HH", head[6:10])
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        kind = head[12:16]
        if kind == b"VP8X":
            return 1 + int.from_bytes(head[24:27], "little"), 1 + int.from_bytes(head[27:30], "little")
        if kind == b"VP8 ":
            w, h = struct.unpack("<HH", head[26:30])
            return w & 0x3FFF, h & 0x3FFF
        if kind == b"VP8L":
            bits = int.from_bytes(head[21:25], "little")
            return (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
    if head[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(head):
            if head[i] != 0xFF:
                i += 1
                continue
            marker = head[i + 1]
            if marker in (0xD8, 0x01, 0xFF) or 0xD0 <= marker <= 0xD7:
                i += 1 if marker == 0xFF else 2
                continue
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                h, w = struct.unpack(">HH", head[i + 5:i + 9])
                return w, h
            i += 2 + struct.unpack(">H", head[i + 2:i + 4])[0]
    return None


def probe(url):
    """只下载开头 64KB：确认是图片，顺便读出尺寸。打不开或不是图片返回 None。"""
    try:
        req = urllib.request.Request(url, headers={**UA, "Range": "bytes=0-65535"})
        with urllib.request.urlopen(req, timeout=15) as r:
            ctype = r.headers.get("Content-Type", "").split(";")[0].strip()
            if not ctype.startswith("image/"):
                return None
            return ctype, image_size(r.read(65536))
    except Exception:
        return None


def looks_like_screenshot(size):
    """太小的多半是图标，太扁的是横幅或分隔条。读不出尺寸就不按尺寸筛。"""
    if not size:
        return True
    w, h = size
    return w >= 320 and h >= 160 and 0.4 <= w / h <= 3.2


def repo_of(item):
    if item.get("repo") and "/" in item["repo"]:
        return item["repo"].strip()
    m = re.match(r"https://github\.com/([^/]+/[^/#?]+)", item.get("url", ""))
    return m.group(1) if m else None


def main(path, check=True):
    p = Path(path)
    doc = json.loads(p.read_text("utf-8"))
    for key in ("tools", "skills"):
        for item in doc.get(key) or []:
            if item.get("images"):  # 连续在榜的先由 carry_over.py 抄第一次的配图，没有的这里补
                continue
            repo = repo_of(item)
            if not repo:
                continue
            ranked = []
            for idx, u in enumerate(candidates(repo, readme(repo))[: MAX_IMAGES * 4]):
                if check:
                    info = probe(u)
                    if not info or not looks_like_screenshot(info[1]):
                        continue
                    gif = info[0] == "image/gif"
                else:
                    gif = bool(re.search(r"\.gif(\?|$)", u, re.I))
                ranked.append((gif, bool(SOFT.search(u)), idx, u))
                if len(ranked) >= MAX_IMAGES * 2:
                    break
            keep = [r[-1] for r in sorted(ranked)][:MAX_IMAGES]
            # README 没有截图的，用 GitHub 的分享卡片（名字、简介、星数），保证每条都有图
            item["images"] = keep or [f"https://opengraph.githubassets.com/1/{repo}"]
            print(f"{repo}: {len(keep)} 张图")
    p.write_text(json.dumps(doc, ensure_ascii=False, indent=1), "utf-8")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    main(args[0], check="--no-check" not in sys.argv)
