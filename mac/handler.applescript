-- 浏览器点 ai-radar:// 链接时，macOS 会打开这个小程序，它把链接原样交给 radar.py，自己马上退出。
on open location theURL
	set base to POSIX path of (path to home folder) & "Library/Application Support/ai-radar/"
	do shell script "/usr/bin/python3 " & quoted form of (base & "radar.py") & " " & quoted form of theURL & " >/dev/null 2>&1 &"
end open location

on run
	-- 双击打开：直接看装过的 Skill
	set base to POSIX path of (path to home folder) & "Library/Application Support/ai-radar/"
	do shell script "/usr/bin/python3 " & quoted form of (base & "radar.py") & " library >/dev/null 2>&1 &"
end run
