#!/bin/bash
# 把「AI 雷达助手」装到这台 Mac。重复运行就是更新。
#   bash mac/install.sh "$HOME/AI项目"      # 参数是放「精选skills」和「GitHub试用-Trials」的总目录
# 不需要管理员密码。只写三个地方：~/Applications、~/Library/Application Support/ai-radar、总目录下的两个文件夹。
# 卸载：bash mac/install.sh --uninstall（装好的 Skill 和试用文件夹不动）
set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
support="$HOME/Library/Application Support/ai-radar"
app="$HOME/Applications/AI雷达助手.app"
lsreg=/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister

if [ "${1:-}" = "--uninstall" ]; then
  [ -d "$app" ] && "$lsreg" -u "$app" || true
  rm -rf "$app" "$support"
  echo "已卸载。精选skills 和试用文件夹还在，不要的话自己删。"
  exit 0
fi

base="${1:?请给总目录，例如 \"\$HOME/AI项目\"}"
[ -d "$base" ] || { echo "没有这个文件夹：$base"; exit 1; }
base="$(cd "$base" && pwd)"
/usr/bin/python3 -c 'import sys; assert sys.version_info >= (3, 9)' || { echo "/usr/bin/python3 不能用，先运行 xcode-select --install"; exit 1; }

mkdir -p "$support" "$HOME/Applications" "$base/精选skills"
cp "$here/radar.py" "$support/radar.py"

# 链接放到哪些 AI 工具：Claude Code 一定放；装了 Codex 或别的读 ~/.agents 的工具也放。已有的 proxy 等设置保留
BASE="$base" SUPPORT="$support" /usr/bin/python3 - <<'PY'
import json, os
from pathlib import Path
home, base, p = Path.home(), Path(os.environ["BASE"]), Path(os.environ["SUPPORT"]) / "config.json"
old = json.loads(p.read_text("utf-8")) if p.exists() else {}
links = [str(home / ".claude/skills")]
if (home / ".agents").is_dir() or (home / ".codex").is_dir():
    links.append(str(home / ".agents/skills"))
old.update(library=str(base / "精选skills"), trials=str(base / "GitHub试用-Trials"), links=links)
p.write_text(json.dumps(old, ensure_ascii=False, indent=1), "utf-8")
PY

rm -rf "$app"
/usr/bin/osacompile -o "$app" "$here/handler.applescript"
plist="$app/Contents/Info.plist"
/usr/libexec/PlistBuddy \
  -c "Add :CFBundleURLTypes array" \
  -c "Add :CFBundleURLTypes:0 dict" \
  -c "Add :CFBundleURLTypes:0:CFBundleURLName string AI Radar" \
  -c "Add :CFBundleURLTypes:0:CFBundleURLSchemes array" \
  -c "Add :CFBundleURLTypes:0:CFBundleURLSchemes:0 string ai-radar" \
  -c "Add :LSUIElement bool true" "$plist"
/usr/libexec/PlistBuddy -c "Set :CFBundleIdentifier local.ai-radar.helper" "$plist" 2>/dev/null ||
  /usr/libexec/PlistBuddy -c "Add :CFBundleIdentifier string local.ai-radar.helper" "$plist"
/usr/bin/codesign --force --deep --sign - "$app"   # 改过 Info.plist，要重新签名才能打开
"$lsreg" -f "$app"

echo "装好了。Skill 放在 $base/精选skills，在日报网站上点「装到 Mac」试一下。"
