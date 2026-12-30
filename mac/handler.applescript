-- 浏览器点 ai-radar:// 链接时，macOS 会打开这个小程序，它把链接原样交给 radar.py，自己马上退出。
on open location theURL
	set base to POSIX path of (path to home folder) & "Library/Application Support/ai-radar/"
	do shell script "/usr/bin/python3 " & quoted form of (base & "radar.py") & " " & quoted form of theURL & " >/dev/null 2>&1 &"
end open location

on run
	display dialog "这个小程序不用自己打开。在日报网站上点「装到 Mac」或「试用」，它会自动出来。" with title "AI 雷达助手" buttons {"好"} default button 1 with icon note
end run
