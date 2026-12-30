/* AI 机会雷达 前端（2026-11-29 起只看 GitHub 和 Skills 榜单，format 4）。数据来自 data/*.json（GitHub Pages），或预览版里内嵌的 window.__RADAR__。
   每条先露出一行能做判断的信息（名字、一句话、热度、安全），点开才看细节和配图。 */
(function () {
  "use strict";
  var EMBED = window.__RADAR__ || null;
  var app = document.getElementById("app");
  var toastEl = document.getElementById("toast");
  var state = { index: null, config: {}, daily: {}, tab: "today", date: null, focus: null, week: null, gallery: {} };
  /* 栏目顺序。2026-11-01 起日报只有三样：今日机会（第一个候选和它的深挖报告）和其他候选、Skills、GitHub 工具；
     日报里有 pick 字段的按新版排。老日报还有玩法风向、跟进和 AI 资讯，照原来的样子排 */
  var SEC_NEW = [
    { key: "actions", title: "今天做什么", short: "做什么" },
    { key: "pick", title: "今日机会", short: "今日机会" },
    { key: "opportunities", title: "机会候选", short: "候选" },
    { key: "skills", title: "Skills", short: "Skills" },
    { key: "tools", title: "GitHub 工具", short: "GitHub" }
  ];
  /* 2026-11-26 起（format 3）：今天只做一件事和池子状态、今日机会（0–1 个）、GitHub、Skills */
  var SEC_V3 = [
    { key: "todo", title: "今天只做一件事", short: "一件事" },
    { key: "pick", title: "今日机会", short: "今日机会" },
    { key: "tools", title: "GitHub", short: "GitHub" },
    { key: "skills", title: "Skills", short: "Skills" }
  ];
  var SCORE = [["demand", "需求和付费证据", 25], ["channel", "获客渠道", 25], ["fit", "经验匹配", 20],
    ["automation", "自动化", 15], ["first_sale", "7 天首单路径", 10], ["payment", "收款合规", 5]];
  var GATES = [["mvp_days", "MVP", " 天内"], ["startup_cost_usd", "起步", " 美元"], ["weekly_hours", "稳定后每周", " 小时"],
    ["light_ops", "不重销售、不定制", ""], ["channel_reach", "够得着的渠道", ""], ["payment", "大陆个人收款", ""], ["direct_demand", "直接需求证据", ""]];
  var POOL_ORDER = ["验证中", "待验证", "待研究", "已启动", "已变现", "暂停", "淘汰"];
  var STATUS_CODE = { "验证中": "start", "待研究": "watch", "淘汰": "drop", "已启动": "launch", "已变现": "paid", "暂停": "pause" };
  var SEC_OLD = [
    { key: "actions", title: "今天做什么", short: "做什么" },
    { key: "trends", title: "玩法风向", short: "玩法" },
    { key: "opportunities", title: "一人公司机会", short: "机会" },
    { key: "followups", title: "跟进", short: "跟进" },
    { key: "news", title: "AI 资讯", short: "资讯" },
    { key: "tools", title: "GitHub 工具", short: "工具" },
    { key: "skills", title: "Skills", short: "Skills" }
  ];
  /* 刊头三句话各对应哪个栏目的颜色 */
  var LEAD_NEW = ["pick", "tools", "actions"], LEAD_OLD = ["news", "trends", "actions"];
  var TIER_TOP = "影响你的", GROUP_ORDER = ["大家都在用", "刚冒出来"];

  /* ---------- 小工具 ---------- */
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  /* 正文里的 **重点** 和 `命令`。返回的是行内内容，调用处要放进一个块元素里 */
  function rich(s) {
    return esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  }
  function plain(s) { return String(s || "").replace(/\*\*|`/g, ""); }
  function safeUrl(u) { return /^(https?:\/\/|data:image\/)/i.test(u || "") ? esc(u) : "#"; }
  function link(text, url, cls) { return '<a' + (cls ? ' class="' + cls + '"' : "") + ' href="' + safeUrl(url) + '" target="_blank" rel="noopener">' + esc(text) + "</a>"; }
  function store(k, v) {
    try { if (v === undefined) return localStorage.getItem(k); localStorage.setItem(k, v); } catch (e) { return null; }
    return null;
  }
  function toast(msg, ms) {
    toastEl.textContent = msg; toastEl.hidden = false;
    clearTimeout(toast.t); toast.t = setTimeout(function () { toastEl.hidden = true; }, ms || 3200);
  }
  function weekday(d) { return "日一二三四五六".charAt(new Date(Date.UTC(+d.slice(0, 4), +d.slice(5, 7) - 1, +d.slice(8, 10))).getUTCDay()); }
  function shortDate(d) { return Number(d.slice(5, 7)) + " 月 " + Number(d.slice(8, 10)) + " 日"; }
  function longDate(d) { return shortDate(d) + " · 星期" + weekday(d); }
  function getJSON(path) { return fetch(path, { cache: "no-store" }).then(function (r) { if (!r.ok) throw new Error(path); return r.json(); }); }
  function getText(path) { return fetch(path, { cache: "no-store" }).then(function (r) { if (!r.ok) throw new Error(path); return r.text(); }); }
  function num(n) { return n == null ? "–" : Number(n).toLocaleString("en-US"); }
  /* 6.7 万、1.04 万这种中文读法 */
  function wan(n) {
    if (n == null) return "–";
    n = Number(n);
    if (n < 10000) return n.toLocaleString("en-US");
    var v = n / 10000, d = v >= 100 ? 0 : v >= 10 ? 1 : 2;
    return String(Number(v.toFixed(d))) + " 万";
  }
  function worker() { return (state.config.worker_url || "").replace(/\/$/, ""); }
  function licenseShort(l) { return String(l || "").split(/[（(，,；;]/)[0].trim(); }
  /* 「anatomy（等距交互原理图）」拆成名字和注释 */
  function splitName(s) { var m = String(s || "").match(/^(.+?)\s*[（(](.+)[）)]\s*$/); return m ? [m[1], m[2]] : [String(s || ""), ""]; }
  function briefOf(it) {
    if (it.brief) return it.brief;
    var w = plain(it.what || it.one_liner || it.summary);
    var cut = w.search(/[。：:；]/);
    return cut > 8 ? w.slice(0, cut) : w.slice(0, 40);
  }
  function safeTag(s) {
    var cls = s === "绿" ? "g" : s === "黄" ? "y" : s === "红" ? "r" : "";
    return cls ? '<span class="safe ' + cls + '">安全 ' + esc(s) + "</span>" : "";
  }
  /* 安全说明：一句结论、「怎么防」，长的检查依据折起来，点开再看 */
  function riskBox(it) {
    var level = it.safety, note = String(it.safety_note || ""), rb = it.risk_brief;
    if (!note && !rb) return "";
    var long = function (s) { return plain(s).length > 120; };
    var fold = function (label, s) { return '<details class="audit"><summary>' + label + "</summary><p>" + rich(s) + "</p></details>"; };
    if (level === "红" || level === "黄") {
      var m = note.match(/^([\s\S]*?)\s*防范[:：]\s*([\s\S]+)$/);
      var basis = (m ? m[1] : note).trim(), fix = m ? m[2].trim() : "";
      return '<div class="risk ' + (level === "红" ? "bad" : "warn") + '"><span class="rh"><b>' + (level === "红" ? "⚠ 风险高" : "注意") + "</b>" + esc(rb || "") + "</span>" +
        (fix ? '<p class="fix"><b>怎么防</b>' + rich(fix) + "</p>" : "") +
        (!basis ? "" : long(basis) ? fold("看检查依据", basis) : "<p>" + rich(basis) + "</p>") + "</div>";
    }
    if (long(note)) return '<div class="risk ok">' + fold('<span class="rh">✓ 安全检查通过</span>看依据', note) + "</div>";
    return '<div class="risk ok"><p><span class="rh">✓ 安全检查</span>' + rich(note) + "</p></div>";
  }
  function verdictPill(v) {
    var cls = v === "值得验证" ? "good" : v === "放进观察" ? "warn" : "neutral";
    return '<span class="verdict ' + cls + '">' + esc(v) + "</span>";
  }

  /* ---------- 极简 Markdown（深挖报告用） ---------- */
  function inline(s) {
    s = esc(s);
    s = s.replace(/`([^`]+)`/g, "<code>$1</code>");
    s = s.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    s = s.replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
    return s;
  }
  function markdown(src) {
    var lines = String(src || "").replace(/\r/g, "").split("\n"), out = [], i = 0;
    while (i < lines.length) {
      var l = lines[i];
      if (!l.trim()) { i++; continue; }
      var h = l.match(/^(#{1,4})\s+(.*)$/);
      if (h) { var lv = Math.min(4, h[1].length + 1); out.push("<h" + lv + ">" + inline(h[2]) + "</h" + lv + ">"); i++; continue; }
      if (/^---+\s*$/.test(l)) { out.push("<hr>"); i++; continue; }
      if (/^\|/.test(l)) {
        var rows = [];
        while (i < lines.length && /^\|/.test(lines[i])) { rows.push(lines[i]); i++; }
        var cells = function (r) { return r.replace(/^\||\|\s*$/g, "").split("|").map(function (c) { return c.trim(); }); };
        var html = "<table><thead><tr>" + cells(rows[0]).map(function (c) { return "<th>" + inline(c) + "</th>"; }).join("") + "</tr></thead><tbody>";
        rows.slice(2).forEach(function (r) { html += "<tr>" + cells(r).map(function (c) { return "<td>" + inline(c) + "</td>"; }).join("") + "</tr>"; });
        out.push('<div style="overflow-x:auto">' + html + "</tbody></table></div>"); continue;
      }
      if (/^\s*([-*]|\d+\.)\s+/.test(l)) {
        var ordered = /^\s*\d+\./.test(l), items = [];
        while (i < lines.length && /^\s*([-*]|\d+\.)\s+/.test(lines[i])) {
          var depth = lines[i].match(/^\s*/)[0].length >= 2 ? ' style="margin-left:1.2em"' : "";
          items.push("<li" + depth + ">" + inline(lines[i].replace(/^\s*([-*]|\d+\.)\s+/, "")) + "</li>"); i++;
        }
        out.push((ordered ? "<ol>" : "<ul>") + items.join("") + (ordered ? "</ol>" : "</ul>")); continue;
      }
      if (/^>\s?/.test(l)) {
        var q = [];
        while (i < lines.length && /^>\s?/.test(lines[i])) { q.push(lines[i].replace(/^>\s?/, "")); i++; }
        out.push("<blockquote>" + inline(q.join(" ")) + "</blockquote>"); continue;
      }
      var p = [];
      while (i < lines.length && lines[i].trim() && !/^(#{1,4}\s|\||\s*([-*]|\d+\.)\s|>|---)/.test(lines[i])) { p.push(lines[i]); i++; }
      out.push("<p>" + inline(p.join(" ")) + "</p>");
    }
    return out.join("\n");
  }

  /* 深挖报告开头的结论：第一段不是标题、表格、引用的文字 */
  function firstPara(src) {
    var lines = String(src || "").replace(/\r/g, "").split("\n");
    for (var i = 0; i < lines.length; i++) { var l = lines[i].trim(); if (l && !/^(#|\||>|---)/.test(l)) return l; }
    return "";
  }

  /* ---------- 已读状态：存在本机，配了 Worker 存储时多设备同步 ---------- */
  function readMap() { try { return JSON.parse(store("radar-read") || "{}"); } catch (e) { return {}; } }
  function isRead(date) { var v = readMap()[date]; return !!(v && v.v); }
  function setRead(date, v, quiet) {
    var m = readMap(); m[date] = { v: v ? 1 : 0, t: Date.now() }; store("radar-read", JSON.stringify(m));
    var key = store("radar-key");
    if (!EMBED && worker() && key) {
      fetch(worker() + "/read?date=" + encodeURIComponent(date) + "&v=" + (v ? 1 : 0) + "&k=" + encodeURIComponent(key), { method: "POST" }).catch(function () {});
    }
    updateBadges();
    if (!quiet) updateReadState(date);
  }
  function pullRead() {
    var key = store("radar-key");
    if (EMBED || !worker() || !key) return Promise.resolve();
    return fetch(worker() + "/state?k=" + encodeURIComponent(key), { cache: "no-store" })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (j) {
        if (!j || !j.read) return;
        var m = readMap();
        Object.keys(j.read).forEach(function (d) { var s = j.read[d], l = m[d]; if (!l || (s.t || 0) > (l.t || 0)) m[d] = s; });
        store("radar-read", JSON.stringify(m));
      }).catch(function () {});
  }
  function dates() { return (state.index && state.index.dates) || []; }
  function latest() { return (dates()[0] || {}).date; }
  function issueNo(date) { var ds = dates(); for (var i = 0; i < ds.length; i++) if (ds[i].date === date) return ds.length - i; return null; }
  function unreadPast() { return dates().slice(1).filter(function (x) { return !isRead(x.date); }); }
  function updateBadges() {
    var t = document.getElementById("tab-today"), h = document.getElementById("tab-history");
    var dot = latest() && !isRead(latest()), n = unreadPast().length;
    var td = t.querySelector(".dot"); if (dot && !td) t.insertAdjacentHTML("beforeend", '<span class="dot" aria-label="未读"></span>'); if (!dot && td) td.remove();
    var hb = h.querySelector(".badge");
    if (n) { if (!hb) { h.insertAdjacentHTML("beforeend", '<span class="badge"></span>'); hb = h.querySelector(".badge"); } hb.textContent = n > 9 ? "9+" : n; hb.setAttribute("aria-label", n + " 期未读"); }
    else if (hb) hb.remove();
  }
  function readStateHtml(date) {
    return isRead(date)
      ? '<b class="read">✓ 已读</b><button class="linkbtn" data-read="0" data-d="' + esc(date) + '">标为未读</button>'
      : '<b class="unread">未读</b><button class="linkbtn" data-read="1" data-d="' + esc(date) + '">标为已读</button>';
  }
  function updateReadState(date) { var el = document.getElementById("read-" + date); if (el) el.innerHTML = readStateHtml(date); }
  function watchFoot(date) {
    var foot = document.getElementById("foot");
    if (!foot || isRead(date) || !("IntersectionObserver" in window)) return;
    var io = new IntersectionObserver(function (es) {
      if (es.some(function (e) { return e.isIntersecting; })) { io.disconnect(); if (!isRead(date)) { setRead(date, true); toast("这一期已标为已读"); } }
    });
    io.observe(foot);
  }

  /* ---------- 收藏按钮 ---------- */
  function savedSet() { try { return JSON.parse(store("radar-saved") || "{}"); } catch (e) { return {}; } }
  function actBtns(fid, withDeep, extra) {
    var s = savedSet()[fid];
    var fav = '<button class="btn" data-op="fav" data-id="' + esc(fid) + '"' + (s ? ' data-done="1"' : "") + ">" + (s ? "★ 已收藏" : "☆ 收藏") + "</button>";
    var deep = withDeep ? '<button class="btn' + (/data-mac/.test(extra || "") ? "" : " primary") + '" data-op="deep" data-id="' + esc(fid) + '"' + (s === "deep" ? " disabled" : "") + ">" + (s === "deep" ? "深挖中" : "收藏并深挖") + "</button>" : "";
    return '<div class="acts">' + (extra || "") + fav + deep + "</div>";
  }
  function doAction(btn, doneMsg) {
    var op = btn.getAttribute("data-op"), fid = btn.getAttribute("data-id"), st = btn.getAttribute("data-s") || "";
    var key = store("radar-key");
    if (EMBED && EMBED.preview) { toast("这是预览版，网站部署后按钮才能用"); return; }
    if (!worker()) { toast("收藏还没开通：Cloudflare Worker 还没部署，步骤见仓库 docs/setup.md 第 7、8 步"); return; }
    if (!key) { toast("浏览器里还没有口令：从飞书卡片的「打开今日日报」进一次网站"); return; }
    btn.disabled = true;
    fetch(worker() + "/act?op=" + op + "&id=" + encodeURIComponent(fid) + (st ? "&s=" + st : "") + "&k=" + encodeURIComponent(key), { method: "POST" })
      .then(function (r) { return r.json().then(function (j) { if (!r.ok || !j.ok) throw new Error(j.message || "失败"); return j; }); })
      .then(function (j) {
        if (op === "status") { toast(j.title + "，一两分钟后网站更新"); btn.textContent = "✓ " + btn.textContent; return; }
        var s = savedSet(); s[fid] = op === "deep" ? "deep" : (s[fid] || "fav"); store("radar-saved", JSON.stringify(s));
        toast(doneMsg || (op === "deep" ? "已收藏，Claude 开始深挖，完成后飞书通知你" : "已收藏，几分钟后出现在收藏页"));
        var box = btn.parentNode, fav = box && box.querySelector('[data-op="fav"]');
        if (fav) { fav.setAttribute("data-done", "1"); fav.textContent = "★ 已收藏"; fav.disabled = false; }
        if (op === "deep") { btn.textContent = "深挖中"; btn.disabled = true; }
      })
      .catch(function (e) { btn.disabled = false; toast("没成功：" + e.message); });
  }

  /* ---------- 装到 Mac / 试用 ----------
     网页不能往电脑里写文件，按钮打开 ai-radar:// 链接，由 Mac 上的助手（仓库 mac/）下载、检查、安装。
     手机和别的电脑上点了先收藏，回到 Mac 在收藏页再点。装和试用都顺便收藏，方便以后回头看 */
  var ON_MAC = /Mac/.test(navigator.platform || "") && !(navigator.maxTouchPoints > 1);  /* iPad 也自称 Mac */
  function macBtn(fid, it) {
    var kind = /-S\d\d$/.test(fid) ? "skill" : /-G\d\d$/.test(fid) ? "try" : "";
    if (!kind || !(/^[\w.-]+\/[\w.-]+$/.test(it.repo || "") || /(github\.com|skills\.sh)\/[\w.-]+\/[\w.-]+/.test(it.url || ""))) return "";
    return '<button class="btn primary" data-mac="' + kind + '" data-id="' + esc(fid) + '">' + (kind === "skill" ? "装到 Mac" : "试用") + "</button>";
  }
  function siteBtn(it) { var u = (it.try_it || {}).site; return u ? link("官网 ↗", u, "btn") : ""; }
  function doMac(btn) {
    var fid = btn.getAttribute("data-id"), kind = btn.getAttribute("data-mac");
    if (EMBED && EMBED.preview) { toast("这是预览版，网站部署后按钮才能用"); return; }
    var fav = btn.parentNode.querySelector('[data-op="fav"]');
    var saved = !fav || !!savedSet()[fid];  /* 收藏页里没有收藏按钮，都是收藏过的 */
    if (!ON_MAC) {
      if (saved) toast("要在 Mac 上点。已经在收藏里，回到 Mac 打开收藏页再点一次");
      else doAction(fav, "已收藏。回到 Mac 打开收藏页，再点一次「" + btn.textContent + "」");
      return;
    }
    location.href = "ai-radar://" + kind + "/" + fid;
    var hint = "已交给 Mac 上的助手。浏览器问要不要打开时，勾上「始终允许」";
    if (saved) toast(hint);
    else if (!store("radar-key")) toast("已交给 Mac 上的助手，但没收藏上：这个浏览器里没有口令。从飞书卡片的「打开今日日报」进一次网站，以后就会自动收藏", 9000);
    else { toast(hint); doAction(fav, kind === "skill" ? "正在安装，也收藏好了" : "正在打开，也收藏好了"); }
  }

  /* ---------- 配图：右侧一张封面，点开后一排缩略图，点任意一张看大图 ---------- */
  function images(gid, list) {
    var imgs = (list || []).filter(function (u) { return /^(https?:\/\/|data:image\/)/i.test(u); });
    state.gallery[gid] = imgs;
    return imgs;
  }
  function imgTag(u, k) { return '<img src="' + safeUrl(u) + '" alt="" loading="lazy" decoding="async" referrerpolicy="no-referrer" data-k="' + k + '">'; }
  function cover(gid, imgs) {
    if (!imgs.length) return "";
    return '<span class="thumb" data-g="' + esc(gid) + '" data-i="0" role="img" aria-label="配图，共 ' + imgs.length + ' 张">' + imgTag(imgs[0], 0) +
      (imgs.length > 1 ? '<span class="n">' + imgs.length + " 图</span>" : "") + "</span>";
  }
  function strip(gid, imgs) {
    if (!imgs.length) return "";
    return '<div class="strip' + (imgs.length === 1 ? " one" : "") + '">' + imgs.map(function (u, i) {
      return '<button class="shot" data-g="' + esc(gid) + '" data-i="' + i + '" aria-label="看大图 ' + (i + 1) + "/" + imgs.length + '">' + imgTag(u, i) + "</button>";
    }).join("") + "</div>";
  }
  var lb = null;
  function openLightbox(gid, i) {
    var imgs = state.gallery[gid]; if (!imgs || !imgs.length) return;
    if (!lb) {
      lb = document.createElement("div"); lb.className = "lb"; lb.setAttribute("role", "dialog"); lb.setAttribute("aria-label", "看大图");
      lb.innerHTML = '<div class="lb-top"><span class="lb-n"></span><button class="lb-x">关闭</button></div><div class="lb-img"><img alt="" referrerpolicy="no-referrer"></div><div class="lb-nav"><button class="lb-p">上一张</button><button class="lb-nx">下一张</button></div>';
      document.body.appendChild(lb);
      lb.addEventListener("click", function (e) {
        if (e.target.closest(".lb-p")) lb.show(lb.i - 1);
        else if (e.target.closest(".lb-nx")) lb.show(lb.i + 1);
        else if (e.target.closest(".lb-x") || !e.target.closest("button, img")) close();
      });
      var x0 = null;
      lb.addEventListener("touchstart", function (e) { x0 = e.touches[0].clientX; }, { passive: true });
      lb.addEventListener("touchend", function (e) { if (x0 == null) return; var dx = e.changedTouches[0].clientX - x0; if (Math.abs(dx) > 50) lb.show(lb.i + (dx < 0 ? 1 : -1)); x0 = null; });
      document.addEventListener("keydown", function (e) {
        if (lb.hidden) return;
        if (e.key === "Escape") close(); else if (e.key === "ArrowLeft") lb.show(lb.i - 1); else if (e.key === "ArrowRight") lb.show(lb.i + 1);
      });
      lb.show = function (k) {
        if (k < 0 || k >= lb.imgs.length) return;
        lb.i = k; lb.querySelector(".lb-img img").src = lb.imgs[k];
        lb.querySelector(".lb-n").textContent = (k + 1) + " / " + lb.imgs.length;
        lb.querySelector(".lb-p").disabled = k === 0; lb.querySelector(".lb-nx").disabled = k === lb.imgs.length - 1;
      };
    }
    function close() { lb.hidden = true; document.body.style.overflow = ""; }
    lb.imgs = imgs; lb.hidden = false; document.body.style.overflow = "hidden"; lb.show(i);
  }

  /* ---------- 今日 ---------- */
  function secHead(s, count, tool) {
    return '<div class="sec-h"><h2>' + esc(s.title) + '</h2><span class="cnt">' + count + "</span>" + (tool || "") + "</div>";
  }
  function expandTool(key) { return '<button class="tool" data-expand="' + key + '">全部展开</button>'; }
  var FOLD = '<button class="fold" data-fold>收起</button>';
  function trackTag(it) { return it.track ? '<span class="track">' + esc(it.track) + "</span>" : ""; }
  function newsRow(d, n) {
    var fid = d.date + "-" + n.id, bid = "b-" + n.id;
    var forMe = n.for_me ? '<p class="forme"><b>对你</b>' + rich(n.for_me) + "</p>" : "";
    var src = [n.source, n.published].filter(Boolean).join(" · ");
    return '<li class="row news-row"><button class="row-h" aria-expanded="false" aria-controls="' + bid + '">' +
      '<span class="t">' + rich(n.title) + '</span><span class="chev" aria-hidden="true"></span></button>' +
      '<div class="row-b" id="' + bid + '" hidden>' + forMe + '<p class="sum">' + rich(n.summary) + "</p>" +
      (src || n.track ? '<p class="src-l">' + trackTag(n) + esc(src) + "</p>" : "") +
      actBtns(fid, false, link("看原文 ↗", n.url, "btn")) + FOLD + "</div></li>";
  }
  /* 资讯分两档：「影响你的」直接列出，行业动态折在下面 */
  function renderNews(d) {
    if (!d.news.length) return '<p class="empty">今天没有入选的资讯。</p>';
    var tiered = d.news.some(function (n) { return n.tier; });
    var top = tiered ? d.news.filter(function (n) { return n.tier === TIER_TOP; }) : d.news;
    var rest = tiered ? d.news.filter(function (n) { return n.tier !== TIER_TOP; }) : [];
    var rows = function (list) { return '<ul class="list">' + list.map(function (n) { return newsRow(d, n); }).join("") + "</ul>"; };
    var html = top.length ? (tiered ? '<p class="grp-l">影响你的</p>' : "") + rows(top) : "";
    if (rest.length) html += '<details class="more-n"><summary>还有 ' + rest.length + " 条行业动态</summary>" + rows(rest) + "</details>";
    return html;
  }
  function itemRow(kind, d, it) {
    var gid = d.date + "-" + it.id, bid = "b-" + it.id, imgs = images(gid, it.images);
    var name, sub, meta = [], v4 = d.format === 4, rep = v4 && it.repeat;
    /* 2026-11-30 起新版也用这套 Skills / GitHub 介绍格式，只多了对上的项目、介绍卡、在哪出现、连续在榜 */
    /* 连续在榜的介绍是从第一次写它那天沿用的（carry_over.py），这里标出第一次写的日期和这几天的变化 */
    if (rep) meta.push('<span class="why">连续在榜 · ' + esc(shortDate(rep.first)) + "首次" + (rep.change ? "：" + esc(plain(rep.change)) : "") + "</span>");
    if (it.value === "高") meta.push('<span class="hot">推荐先看</span>');
    if (it.project) meta.push('<span class="prj">对上：' + esc(it.project) + "</span>");
    if (it.card) meta.push('<span class="stage">有介绍卡</span>');
    if (kind === "tools") {
      var parts = String(it.repo || "").split("/");
      name = parts[1] || it.name || it.repo; sub = parts[1] ? parts[0] : "";
      if (d.needs_today && /（/.test(it.name || "")) { var tn = splitName(it.name); name = tn[0]; sub = tn[1]; }  /* 「麦田（mdldm-maitian）」：看得懂的名字在前 */
      if (it.why_today) meta.push('<span class="why">' + esc(it.why_today) + "</span>");
      if (it.stars_total != null) meta.push("<span>★ " + wan(it.stars_total) + "</span>");
      if (it.stars_today != null && !/今日/.test(it.why_today || "")) meta.push('<span class="up">今日 +' + num(it.stars_today) + "</span>");
      if (it.stars_7d != null && !/7 ?天 ?\+/.test(it.why_today || "")) meta.push("<span>7 天 +" + num(it.stars_7d) + "</span>");
      if (it.days_on_list > 1) meta.push("<span>在榜第 " + num(it.days_on_list) + " 天</span>");
      if (it.license_tier && !v4) meta.push("<span>" + esc(it.license_tier) + "</span>");  /* 一眼看出能不能做托管版来卖 */
      if (it.stage) meta.push('<span class="stage">' + esc(it.stage) + "</span>");
    } else {
      if (d.format === 3 && it.id === "S01") meta.push('<span class="hot">本周装这个</span>');
      if (it.stage) meta.push('<span class="stage">' + esc(it.stage) + "</span>");
      var nm = splitName(it.name); name = nm[0]; sub = it.brief && !d.needs_today ? "" : nm[1];
      if (it.hot === "新晋热门") meta.push('<span class="hot">新晋热门</span>');
      if (it.stars_total != null) meta.push("<span>★ " + wan(it.stars_total) + "</span>");
      if (it.installs != null) meta.push("<span>" + wan(it.installs) + " 安装</span>");
    }
    meta.push(safeTag(it.safety));
    var areas = (it.uses || []).map(function (u) { return u.area; });
    if (!areas.length) areas = it.area ? [it.area] : it.tags || [];
    areas = areas.filter(function (x, i, a) { return x && a.indexOf(x) === i; });
    var brief = rep && !(it.brief || it.what) ? "第一次写于 " + shortDate(rep.first) + "：" + plain(rep.change) : plain(briefOf(it));
    var head = '<button class="row-h" aria-expanded="false" aria-controls="' + bid + '">' + cover(gid, imgs) +
      '<span class="t">' + esc(name) + (sub ? '<span class="sub">' + esc(sub) + "</span>" : "") + "</span>" +
      '<span class="brief">' + esc(brief) + "</span>" +
      /* 2026-12-30：列表里直接露出简单介绍，只看名字和一句话看不出是什么；点开后这段换成完整的 */
      (v4 && it.what ? '<span class="intro">' + esc(plain(it.what)) + "</span>" : "") +
      '<span class="m">' + meta.join("") + "</span>" +
      '<span class="areas"><span class="a">' + (it.need && it.need !== "其他" ? '<b class="nd">' + esc(it.need) + "</b>" : "") + (areas.length ? "用在：" + esc(areas.join(" · ")) : "") + '</span><span class="more-l">详情</span></span></button>';
    var risk = it.safety === "红" ? '<p class="risk-line"><b>⚠ 风险高</b>' + esc(it.risk_brief || "点开看风险说明") + "</p>" : "";
    var uses = (it.uses || []).length
      ? '<div><p class="label">' + (v4 ? "能怎么用" : "一人公司能怎么用") + '</p><dl class="uses">' + it.uses.map(function (u) { return "<dt>" + esc(u.area) + "</dt><dd>" + rich(u.how) + "</dd>"; }).join("") + "</dl></div>"
      : (it.use_for_me || it.how_i_use ? '<div><p class="label">对我有用</p><p>' + rich(it.use_for_me || it.how_i_use) + "</p></div>" : "");
    /* 2026-10-30 起工具按能做什么生意挑：生意放在展开后第一行，需求证据是 issue 原标题和点赞数 */
    var biz = it.business ? '<p class="forme"><b>生意</b>' + rich(it.business) + "</p>" : "";
    if (it.why_now) biz += '<p class="forme"><b>为什么是这周</b>' + rich(it.why_now) + "</p>";
    var demand = (it.demand || []).length ? '<div><p class="label">需求证据</p><ul class="ev">' + it.demand.map(function (e) {
      return '<li><span class="pf">' + (e.reactions != null ? num(e.reactions) + " 赞" : "issue") + '</span><span class="et">' + link(e.title || e.url, e.url) + "</span></li>";
    }).join("") + "</ul></div>" : "";
    var facts = [];
    if (it.pairs_with && it.pairs_with !== "无") facts.push(["搭配", rich(it.pairs_with)]);
    if (it.business_evidence) facts.push(["生意证据", rich(it.business_evidence)]);
    if (it.setup) facts.push(["上手", rich(it.setup)]);
    if (it.install) facts.push(["安装", rich(it.install)]);
    if (it.popularity_note) facts.push(["热度", rich(it.popularity_note)]);
    if (kind === "tools" && (it.license || it.license_tier)) facts.push(["许可证", esc([it.license, it.license_tier].filter(Boolean).join(" · "))]);
    if (it.works_with) facts.push(["适用于", esc(it.works_with)]);
    if (v4 && (it.on || []).length) facts.push(["在哪出现", esc(it.on.join(" · "))]);
    var factsHtml = facts.length ? '<dl class="facts">' + facts.map(function (f) { return "<dt>" + f[0] + "</dt><dd>" + f[1] + "</dd>"; }).join("") + "</dl>" : "";
    var red = it.safety === "红";  /* 红色条目点开后先看风险 */
    var did = hasDeep(gid) ? gid : rep && rep.from && hasDeep(rep.from) ? rep.from : "";  /* 连续在榜的显示第一次那条的深挖 */
    var deep = v4 && did ? '<details data-deep="' + esc(did) + '"><summary>深挖介绍</summary><div class="deep" id="deep-' + esc(did) + '"><p class="empty">加载中……</p></div></details>' : "";
    var extra = v4 ? (it.card ? cardHtml(it.card) : "") + deep : "";
    var body = '<div class="row-b" id="' + bid + '" hidden>' + (red ? riskBox(it) : "") + biz + (it.what ? '<p class="what">' + rich(it.what) + "</p>" : "") + strip(gid, imgs) + uses + demand + factsHtml + (red ? "" : riskBox(it)) + extra +
      actBtns(gid, v4 ? !did && !it.card : true, macBtn(gid, it) + link(kind === "tools" ? "GitHub ↗" : /skills\.sh/.test(it.url || "") ? "skills.sh ↗" : "看仓库 ↗", it.url, "btn") + siteBtn(it)) + FOLD + "</div>";
    return '<li class="row item' + (imgs.length ? " has-img" : "") + '"' + (v4 ? ' data-area="' + esc(areas.join(" ")) + '"' : "") + ">" + head + risk + body + "</li>";
  }
  function renderItems(kind) {
    return function (d) {
      var list = d[kind] || [];
      if (!list.length) return '<p class="empty">今天没有入选的' + (kind === "tools" ? "工具" : " Skills") + "。</p>";
      var rows = function (l) { return '<ul class="list">' + l.map(function (it) { return itemRow(kind, d, it); }).join("") + "</ul>"; };
      if (kind !== "tools" || !list.some(function (it) { return it.group; })) return rows(list);
      /* 工具分「大家都在用」和「刚冒出来」两组 */
      var groups = GROUP_ORDER.map(function (g) { return [g, list.filter(function (it) { return it.group === g; })]; });
      var other = list.filter(function (it) { return GROUP_ORDER.indexOf(it.group) < 0; });
      if (other.length) groups.push(["其他", other]);
      return groups.filter(function (g) { return g[1].length; }).map(function (g) { return '<p class="grp-l">' + esc(g[0]) + "</p>" + rows(g[1]); }).join("");
    };
  }
  /* 机会卡。有深挖报告的多一个「完整深挖报告」折叠块；今日机会还把报告开头的结论直接露出来 */
  function hasDeep(fid) { return ((state.index && state.index.deepdives) || []).indexOf(fid) >= 0; }
  function oppCard(d, b, isPick) {
    var a = b.automation || {}, m = b.market || {}, f = b.fit || {}, nm = splitName(b.name);
    var fid = d.date + "-" + b.id, deep = hasDeep(fid);
    var ev = (m.evidence_links || []).map(function (e) { return "<li>" + link(e.title, e.url) + "</li>"; }).join("");
    var dl = function (rows) { return '<dl class="facts">' + rows.filter(function (r) { return r[1]; }).map(function (r) { return "<dt>" + r[0] + "</dt><dd>" + rich(r[1]) + "</dd>"; }).join("") + "</dl>"; };
    var lead = isPick && deep ? '<div class="deep-lead" hidden><b>深挖结论</b><p id="lead-' + esc(fid) + '"></p></div>' : "";
    var note = isPick && !deep ? '<p class="note">深挖报告还没出来：日报写好后还要十来分钟，过一会儿刷新；一直没有的话点「收藏并深挖」补一份。</p>' : "";
    var report = deep ? '<details data-deep="' + esc(fid) + '"><summary>完整深挖报告</summary><div class="deep" id="deep-' + esc(fid) + '"><p class="empty">加载中……</p></div></details>' : "";
    return '<article class="opp" id="opp-' + esc(fid) + '"><div class="top">' + verdictPill(b.verdict) + (b.category ? "<span>" + esc(b.category) + "</span>" : "") + trackTag(b) + "</div>" +
      "<h3>" + esc(nm[0]) + (nm[1] ? '<span class="sub">' + esc(nm[1]) + "</span>" : "") + "</h3>" +
      '<p class="one">' + rich(b.one_liner) + "</p>" + lead + note +
      '<div class="metrics"><div><b>$' + num(f.startup_cost_usd) + "</b><small>起步资金</small></div><div><b>" + num(f.mvp_days) + " 天</b><small>做出 MVP</small></div><div><b>" + num(a.weekly_hours) + " 小时</b><small>稳定后每周</small></div></div>" +
      (f.match ? '<p class="match"><b>适不适合我</b>' + rich(f.match) + "</p>" : "") +
      '<div class="fold-g">' + report + "<details><summary>证据" + (ev ? '<small>' + (m.evidence_links || []).length + " 条链接</small>" : "") + "</summary>" + dl([["需求", m.demand], ["收入证据", m.revenue_evidence], ["竞争", m.competition]]) + (ev ? '<ul class="evidence">' + ev + "</ul>" : "") + "</details>" +
      "<details><summary>怎么做</summary>" + dl([["获客", a.acquisition], ["生产交付", a.production], ["收款客服", a.payment_support], ["仍要我做", a.manual], ["要用的服务", f.services], ["最大风险", f.biggest_risk]]) + "</details></div>" +
      (b.source && b.source.url ? '<p class="src">灵感来源：' + link(b.source.title || b.source.url, b.source.url) + "</p>" : "") +
      actBtns(fid, !deep) + "</article>";
  }
  function pickOf(d) {
    var list = d.opportunities || [];
    for (var i = 0; i < list.length; i++) if (list[i].id === d.pick) return list[i];
    return null;
  }
  function cands(d) { var p = pickOf(d); return (d.opportunities || []).filter(function (b) { return b !== p; }); }
  function renderPick(d) {
    var b = pickOf(d);
    return b ? '<div class="opps">' + oppCard(d, b, true) + "</div>" : '<p class="empty">今天没有机会候选。</p>';
  }
  function renderCands(d) {
    var list = cands(d);
    if (!list.length) return '<p class="empty">今天只有上面这一个候选。</p>';
    return '<div class="opps">' + list.map(function (b) { return oppCard(d, b, false); }).join("") + "</div>";
  }
  /* 老日报的「一人公司机会」 */
  function renderOpps(d) {
    if (!d.opportunities.length) return '<p class="empty">今天没有合格的机会，不凑数。</p>';
    return '<div class="opps">' + d.opportunities.map(function (b) { return oppCard(d, b, false); }).join("") + "</div>";
  }
  /* 玩法风向：X、小红书、抖音、TikTok 等平台上的新玩法、使用技巧、爆款形式和需求原话，证据带数字和链接 */
  function renderTrends(d) {
    var list = d.trends || [];
    if (!list.length) return '<p class="empty">今天平台上没有像样的信号，不凑数。</p>';
    return '<ul class="list">' + list.map(function (it) {
      var gid = d.date + "-" + it.id, bid = "b-" + it.id, ev = it.evidence || [], qs = it.quotes || [];
      var plats = (it.platforms && it.platforms.length ? it.platforms : ev.map(function (e) { return e.platform; }))
        .filter(function (x, i, a) { return x && a.indexOf(x) === i; });
      var meta = (it.signal ? '<span class="hot">' + esc(it.signal) + "</span>" : "") + (plats.length ? "<span>" + esc(plats.join(" · ")) + "</span>" : "") + trackTag(it);
      var head = '<button class="row-h" aria-expanded="false" aria-controls="' + bid + '">' +
        '<span class="t">' + esc(it.topic) + "</span>" +
        '<span class="brief">' + esc(plain(briefOf(it))) + "</span>" +
        '<span class="m">' + meta + "</span>" +
        '<span class="areas"><span class="a">证据 ' + ev.length + " 条" + (qs.length ? " · 用户原话 " + qs.length + " 条" : "") + '</span><span class="more-l">详情</span></span></button>';
      var evHtml = ev.length ? '<div><p class="label">证据</p><ul class="ev">' + ev.map(function (e) {
        return '<li><span class="pf">' + esc(e.platform || "") + '</span><span class="et">' + link(e.title || e.url, e.url) +
          (e.metrics ? "<small>" + esc(e.metrics) + "</small>" : "") + "</span></li>";
      }).join("") + "</ul></div>" : "";
      var qHtml = qs.length ? '<div><p class="label">用户原话</p><ul class="quotes">' + qs.map(function (q) {
        return "<li><p>" + esc(q.text) + "</p><small>" + esc([q.platform, q.likes != null ? wan(q.likes) + " 赞" : ""].filter(Boolean).join(" · ")) + "</small></li>";
      }).join("") + "</ul></div>" : "";
      var how = it.how ? '<div><p class="label">一人公司怎么接</p><p class="how">' + rich(it.how) + "</p></div>" : "";
      var risk = it.risk ? '<dl class="facts"><dt>风险</dt><dd>' + rich(it.risk) + "</dd></dl>" : "";
      var body = '<div class="row-b" id="' + bid + '" hidden>' + (it.why ? '<p class="what">' + rich(it.why) + "</p>" : "") +
        evHtml + qHtml + how + risk + actBtns(gid, true) + FOLD + "</div>";
      return '<li class="row item trend">' + head + body + "</li>";
    }).join("") + "</ul>";
  }
  function renderActions(d) {
    return '<ol class="todo">' + (d.actions || []).map(function (t) {
      return '<li><span class="min">' + esc(t.minutes) + " 分钟</span><p>" + rich(t.text) + "</p></li>";
    }).join("") + "</ol>";
  }
  /* 跟进：前几天写过的东西今天有什么变化 */
  function renderFollowups(d) {
    return '<ul class="list fus">' + (d.followups || []).map(function (f) {
      return '<li class="fu">' + (f.ref ? '<span class="ref">' + esc(f.ref) + "</span>" : "") +
        "<p><b>" + esc(f.title) + "</b>" + rich(f.update) + "</p>" + (f.url ? link("看最新 ↗", f.url, "lnk") : "") + "</li>";
    }).join("") + "</ul>";
  }
  function hasSec(d, key) {
    if (key === "trends") return Array.isArray(d.trends);
    if (key === "actions" || key === "followups") return (d[key] || []).length > 0;
    if (key === "news") return !d.pick || (d.news || []).length > 0;
    return true;
  }
  function secCount(d, key) {
    if (key === "pick") return d.format === 3 ? (d.opportunities || []).length : pickOf(d) ? 1 : 0;
    if (key === "todo") return d.today ? 1 : 0;
    if (key === "opportunities" && d.pick) return cands(d).length;
    return (d[key] || []).length;
  }
  /* ---------- 2026-11-26 起的新版（format 3） ---------- */
  function poolItems() { return ((state.index && state.index.pool) || {}).items || []; }
  function poolSummary() { return ((state.index && state.index.pool) || {}).summary || null; }
  function poolById(id) { var l = poolItems(); for (var i = 0; i < l.length; i++) if (l[i].id === id) return l[i]; return null; }
  function statusBtns(pid, list) {
    if (!pid) return "";
    return list.map(function (x) {
      return '<button class="btn' + (x[2] ? " " + x[2] : "") + '" data-op="status" data-id="' + esc(pid) + '" data-s="' + STATUS_CODE[x[0]] + '">' + esc(x[1]) + "</button>";
    }).join("");
  }
  function btnsFor(it) {
    var s = it.status;
    if (s === "验证中") return statusBtns(it.id, [["已启动", "已启动", "primary"], ["暂停", "暂停"], ["淘汰", "淘汰", "danger"]]);
    if (s === "已启动") return statusBtns(it.id, [["已变现", "有收入了", "primary"], ["暂停", "暂停"], ["淘汰", "淘汰", "danger"]]);
    if (s === "淘汰" || s === "已变现") return "";
    return statusBtns(it.id, [["验证中", "开始验证", "primary"], ["待研究", "继续观察"], ["淘汰", "淘汰", "danger"]]);
  }
  function statusChip(s) { return '<span class="pst" data-s="' + esc(s) + '">' + esc(s) + "</span>"; }
  function renderTodo(d) {
    var t = d.today || {}, isLatest = d.date === latest(), sum = poolSummary(), ref = poolById(t.ref);
    var html = '<div class="one-thing"><div class="ot-h"><span class="min">' + esc(t.minutes || "") + ' 分钟</span>' +
      (ref ? '<span class="ref">推进：' + esc(ref.name) + "</span>" : t.ref ? '<span class="ref">推进：' + esc(t.ref) + "</span>" : "") + "</div>" +
      "<p>" + rich(t.text) + "</p>" + (t.why ? '<p class="why">' + rich(t.why) + "</p>" : "");
    if (isLatest && ref && ["待验证", "待研究", "暂停"].indexOf(ref.status) >= 0) html += '<div class="acts">' + statusBtns(ref.id, [["验证中", "开始验证", "primary"]]) + "</div>";
    html += "</div>";
    if (isLatest && sum) {
      var v = (sum.validating || [])[0];
      html += '<div class="pool-line"><p>' + esc(sum.line) + "</p>";
      if (v) html += '<p class="v">' + (v.experiment_metric ? "过关指标：" + rich(v.experiment_metric) : "") + (v.due_at ? "　到期 " + esc(v.due_at) : "") + "</p>" +
        '<div class="acts">' + btnsFor({ id: v.id, status: "验证中" }) + "</div>";
      (sum.overdue || []).forEach(function (o) { html += '<p class="over">「' + esc(o.name) + "」" + esc(o.due_at) + " 到期了，看指标过没过</p>"; });
      html += '<button class="linkbtn" data-tab="pool">看整个池子 →</button></div>';
    }
    return html;
  }
  function scoreBars(sc) {
    return '<div class="score"><div class="score-h"><b>' + num(sc.total) + '</b><small>/ 100 分</small></div>' + SCORE.map(function (r) {
      var v = sc[r[0]] || 0;
      return '<div class="sbar"><span>' + r[1] + '</span><i style="--w:' + Math.round(v / r[2] * 100) + '%"></i><em>' + v + "/" + r[2] + "</em></div>";
    }).join("") + "</div>";
  }
  function oppCardV3(d, b) {
    var h = b.hypothesis || {}, g = b.gates || {}, sc = b.score || {}, nm = splitName(b.name);
    var fid = d.date + "-" + b.id, pid = b.pool_id || fid, deep = hasDeep(fid), pit = poolById(pid), isLatest = d.date === latest();
    var dl = function (rows) { return '<dl class="facts">' + rows.filter(function (r) { return r[1]; }).map(function (r) { return "<dt>" + r[0] + "</dt><dd>" + rich(r[1]) + "</dd>"; }).join("") + "</dl>"; };
    var ev = (b.evidence || []).map(function (e) {
      return '<li><span class="pf">' + esc(e.type || "") + '</span><span class="et">' + link(e.title || e.url, e.url) + (e.note ? "<small>" + rich(e.note) + "</small>" : "") + "</span></li>";
    }).join("");
    var gates = GATES.map(function (x) { var v = g[x[0]]; return [x[1], v == null ? "" : (typeof v === "number" ? num(v) + x[2] : String(v))]; });
    var notes = b.score_notes || {};
    var lead = deep ? '<div class="deep-lead" hidden><b>深挖结论</b><p id="lead-' + esc(fid) + '"></p></div>' : "";
    var note = !deep && d.pick === b.id && isLatest ? '<p class="note">深挖报告还没出来：日报写好后还要十来分钟，过一会儿刷新。</p>' : "";
    var report = deep ? '<details data-deep="' + esc(fid) + '"><summary>验证设计（深挖报告）</summary><div class="deep" id="deep-' + esc(fid) + '"><p class="empty">加载中……</p></div></details>' : "";
    var stNow = pit ? '<span class="pst" data-s="' + esc(pit.status) + '">池子：' + esc(pit.status) + "</span>" : "";
    var actions = isLatest && pit ? btnsFor(pit) : (isLatest ? statusBtns(pid, [["验证中", "开始验证", "primary"], ["待研究", "继续观察"], ["淘汰", "淘汰", "danger"]]) : "");
    return '<article class="opp v3" id="opp-' + esc(fid) + '"><div class="top">' + verdictPill(b.verdict) + trackTag(b) + (b.category ? "<span>" + esc(b.category) + "</span>" : "") + stNow + "</div>" +
      "<h3>" + esc(nm[0]) + (nm[1] ? '<span class="sub">' + esc(nm[1]) + "</span>" : "") + "</h3>" +
      '<p class="one">' + rich(b.one_liner) + "</p>" + lead + note +
      '<dl class="hyp"><dt>卖给谁</dt><dd>' + rich(h.customer) + "</dd><dt>什么痛</dt><dd>" + rich(h.pain) + "</dd><dt>交付</dt><dd>" + rich(h.deliverable) +
      "</dd><dt>价格</dt><dd>" + rich(h.price) + "</dd><dt>第一批客户</dt><dd>" + rich(h.channel) + "</dd></dl>" +
      '<div class="metrics"><div><b>' + num(g.mvp_days) + ' 天</b><small>做出 MVP</small></div><div><b>$' + num(g.startup_cost_usd) + '</b><small>起步资金</small></div><div><b>' + num(g.weekly_hours) + " 小时</b><small>稳定后每周</small></div></div>" +
      (b.biggest_risk ? '<p class="match"><b>最大风险</b>' + rich(b.biggest_risk) + "</p>" : "") +
      '<div class="fold-g">' + report +
      "<details><summary>证据<small>" + (b.evidence || []).length + " 条链接</small></summary>" + (ev ? '<ul class="ev pad">' + ev + "</ul>" : "") + dl([["竞争", b.competition]]) + "</details>" +
      "<details><summary>打分<small>" + num(sc.total) + " 分</small></summary>" + scoreBars(sc) +
        (Object.keys(notes).length ? dl(SCORE.map(function (r) { return [r[1], notes[r[0]]]; })) : "") + "</details>" +
      "<details><summary>7 条门槛</summary>" + dl(gates) + "</details>" +
      "<details><summary>第一批 10 个客户</summary>" + dl([["从哪来", b.first_10_customers]]) + "</details></div>" +
      (b.source && b.source.url ? '<p class="src">最先看到：' + link(b.source.title || b.source.url, b.source.url) + "</p>" : "") +
      '<div class="acts">' + actions + (deep ? "" : "") + "</div></article>";
  }
  function leadsHtml(d, open) {
    var ls = d.leads || [];
    if (!ls.length) return "";
    return '<details class="leads"' + (open ? " open" : "") + "><summary>" + (open ? "查过的线索" : "还看过这些线索") + "<small>" + ls.length + " 条</small></summary><ul>" + ls.map(function (l) {
      return "<li>" + link(l.name, l.url) + "<span>" + rich(l.why_not) + "</span></li>";
    }).join("") + "</ul></details>";
  }
  function renderPickV3(d) {
    var list = d.opportunities || [];
    if (!list.length) {
      var why = d.track === "复盘" ? "周六复盘，今天不出新机会，推进池子里的项目。" : "今天" + (d.track ? "「" + esc(d.track) + "」这条线" : "") + "没有过门槛、够 60 分的机会，不凑数。";
      return '<div class="opps"><article class="opp none"><p class="one">' + why + "</p>" + leadsHtml(d, true) + "</article></div>";
    }
    return '<div class="opps">' + list.map(function (b) { return oppCardV3(d, b); }).join("") + leadsHtml(d, false) + "</div>";
  }
  function renderTrending(d) {
    var tb = d.trending_brief || [];
    if (!tb.length) return "";
    return '<p class="grp-l">日榜速览</p><ul class="list tb">' + tb.map(function (x) {
      return '<li class="row"><div class="row-h" style="cursor:default"><span class="t">' + link(x.repo, x.url) + '</span><span class="brief">' + esc(x.line) + "</span></div></li>";
    }).join("") + "</ul>";
  }

  /* ---------- 机会池 ---------- */
  function renderPool() {
    var items = poolItems(), sum = poolSummary();
    var head = '<div class="page-h"><h1>机会池</h1><p>' + (sum ? esc(sum.line) : "") + "。一次只验证一个，开始验证新的会把旧的改成暂停。仓库公开，这里只放状态和数字。</p></div>";
    if (!items.length) { app.innerHTML = head + '<p class="empty">池子还是空的。</p>'; return; }
    var groups = {};
    items.forEach(function (x) { (groups[x.status] = groups[x.status] || []).push(x); });
    var today = new Date(Date.now() + 8 * 3600e3).toISOString().slice(0, 10);
    app.innerHTML = head + POOL_ORDER.filter(function (s) { return groups[s]; }).map(function (s) {
      var list = groups[s].slice().sort(function (a, b) { return ((b.score || {}).total || 0) - ((a.score || {}).total || 0); });
      var body = list.map(function (x) {
        var h = x.hypothesis || {}, sc = (x.score || {}).total, over = x.due_at && x.due_at < today && ["验证中", "待验证", "已启动"].indexOf(x.status) >= 0;
        var facts = [["卖给谁", h.customer], ["交付", h.deliverable], ["价格", h.price], ["第一批客户", h.channel], ["下一步", x.next_action],
          ["过关指标", x.experiment_metric], ["停止条件", x.stop_condition], ["结果", x.result]].filter(function (r) { return r[1]; });
        var origin = x.origin || {}, src = origin.kind === "种子" ? "种子 · " + (origin.ref || "") : (origin.ref ? origin.kind + " · " + origin.ref : "");
        var hist = (x.history || []).slice().reverse().map(function (e) { return "<li>" + esc(String(e.at || "").slice(0, 10)) + " " + esc(e.status) + "：" + esc(e.note || "") + "</li>"; }).join("");
        return '<li class="row pool-it' + (over ? " over" : "") + '" id="pool-' + esc(x.id) + '"><div class="row-h" style="cursor:default">' +
          '<span class="t">' + esc(x.name) + (sc != null ? '<span class="sc">' + num(sc) + " 分</span>" : "") + "</span>" +
          '<span class="brief">' + esc(plain(h.pain || "")) + "</span>" +
          '<span class="m">' + (x.track ? "<span>" + esc(x.track) + "</span>" : "") + (src ? "<span>" + esc(src) + "</span>" : "") +
          (x.due_at ? '<span class="' + (over ? "late" : "") + '">到期 ' + esc(x.due_at) + "</span>" : "") + "</span></div>" +
          '<div class="pool-b">' + (facts.length ? '<dl class="facts">' + facts.map(function (r) { return "<dt>" + r[0] + "</dt><dd>" + rich(r[1]) + "</dd>"; }).join("") + "</dl>" : "") +
          (x.deepdive && hasDeep(x.deepdive) ? '<details class="deep-d" data-deep="' + esc(x.deepdive) + '"><summary class="btn">深挖报告</summary><div class="deep" id="deep-' + esc(x.deepdive) + '"><p class="empty">加载中……</p></div></details>' : "") +
          (hist ? '<details class="hist"><summary>变化记录</summary><ul>' + hist + "</ul></details>" : "") +
          '<div class="acts">' + btnsFor(x) + "</div></div></li>";
      }).join("");
      return '<section class="sec" data-k="pool" data-s="' + esc(s) + '">' + secHead({ title: s }, list.length) + '<ul class="list">' + body + "</ul></section>";
    }).join("");
    Array.prototype.forEach.call(app.querySelectorAll("details[data-deep]"), function (el) {
      el.addEventListener("toggle", function () { if (el.open) loadDeep(el.getAttribute("data-deep")); });
    });
    if (state.focus) { var t = document.getElementById("pool-" + state.focus); if (t) { var dd = t.querySelector("details[data-deep]"); if (dd) dd.open = true; setTimeout(function () { t.scrollIntoView(); }, 0); } state.focus = null; }
  }

  function renderToday(d) {
    if (d.format === 4) return renderTodayV4(d);
    state.gallery = {};
    var v3 = d.format === 3, isNew = v3 || !!d.pick, leadKeys = v3 ? ["pick", "pick"] : isNew ? LEAD_NEW : LEAD_OLD;
    var isLatest = d.date === latest(), no = issueNo(d.date), st = d.stats || {};
    var lead = (d.headline || []).map(function (h, i) {
      return '<li data-k="' + (leadKeys[i] || "actions") + '"><span class="n">' + (i + 1) + "</span><p>" + rich(h) + "</p></li>";
    }).join("");
    /* 没接平台数据的旧日报不显示「玩法风向」；没有跟进的那天不显示「跟进」 */
    var secs = (v3 ? SEC_V3 : isNew ? SEC_NEW : SEC_OLD).filter(function (s) { return v3 || hasSec(d, s.key); });
    var tocSecs = secs.filter(function (s) { return s.key !== "actions" && s.key !== "todo"; });  /* 今天做什么就在刊头下面，不用导航 */
    var toc = tocSecs.map(function (s) {
      return '<a href="#sec-' + s.key + '" data-k="' + s.key + '"><b>' + secCount(d, s.key) + "</b><small>" + s.short + "</small></a>";
    }).join("");
    var back = isLatest ? unreadPast() : [];
    var backlog = back.length ? '<div class="backlog"><span>还有 ' + back.length + " 期没看</span>" + back.slice(0, 6).map(function (x) { return '<button data-date="' + esc(x.date) + '">' + shortDate(x.date) + "</button>"; }).join("") + "</div>" : "";
    var fns = { actions: renderActions, pick: v3 ? renderPickV3 : renderPick, trends: renderTrends, opportunities: isNew ? renderCands : renderOpps,
      followups: renderFollowups, news: renderNews, tools: v3 ? function (x) { return renderItems("tools")(x) + renderTrending(x); } : renderItems("tools"),
      skills: renderItems("skills"), todo: renderTodo };
    var noTool = { actions: 1, pick: 1, opportunities: 1, followups: 1, todo: 1 };
    var body = secs.map(function (s) {
      var n = secCount(d, s.key);
      var tool = !noTool[s.key] && n ? expandTool(s.key) : "";
      return '<section class="sec" id="sec-' + s.key + '" data-k="' + s.key + '">' + secHead(s, n, tool) + fns[s.key](d) + "</section>";
    }).join("");
    var todo = "";
    var mins = st.read_minutes ? " · 读完约 " + num(st.read_minutes) + " 分钟" : "";
    app.innerHTML = '<div class="mast">' +
      '<div class="kicker"><span>' + (no ? "第 " + no + " 期 · " : "") + "扫描 " + num(st.scanned) + " 条，入选 " + num(st.selected) + " 条" + mins + '</span><span class="rs" id="read-' + esc(d.date) + '">' + readStateHtml(d.date) + "</span></div>" +
      "<h1>" + longDate(d.date) + "</h1>" +
      (v3 ? (d.track ? '<p class="lead-l">今天的主线：' + esc(d.track) + "</p>" : "") + '<ol class="lead">' + lead + "</ol>"
          : '<p class="lead-l">' + (isLatest ? "今天先看这三件" : "这一期的三件事") + '</p><ol class="lead">' + lead + "</ol>") + backlog +
      '<nav class="toc" aria-label="栏目" style="--cols:' + tocSecs.length + '">' + toc + "</nav></div>" + body + todo +
      '<div class="foot" id="foot"><span>生成于 ' + esc((d.generated_at || "").replace("T", " ").slice(0, 16)) + "。</span><span>看到这里，这一期就算看过了。</span></div>";
    watchFoot(d.date);
    /* 深挖报告点开才加载；今日机会的结论直接加载出来；从飞书「看深挖报告」进来的，展开那份报告并滚过去 */
    Array.prototype.forEach.call(app.querySelectorAll("details[data-deep]"), function (el) {
      el.addEventListener("toggle", function () { if (el.open) loadDeep(el.getAttribute("data-deep")); });
    });
    var p = v3 ? (d.opportunities || [])[0] : pickOf(d);
    if (p && hasDeep(d.date + "-" + p.id)) loadDeep(d.date + "-" + p.id);
    if (state.focus) {
      var card = document.getElementById("opp-" + state.focus), det = card && card.querySelector("details[data-deep]");
      if (det) det.open = true;
      if (card) setTimeout(function () { card.scrollIntoView(); }, 0);
      state.focus = null;
    }
  }

  /* ---------- 2026-11-29 起的新版（format 4）：只有 GitHub 榜单和 Skills 榜单 ----------
     每条照原来 Skills / GitHub 的介绍格式（一句话、是什么、能怎么用、安装和热度、安全），对上项目的多一张完整介绍卡；按生活、工作、创业、宣传筛 */
  var SEC_V4 = [
    { key: "skills", title: "Skills 榜", short: "Skills", data: "skills" },
    { key: "tools", title: "GitHub 榜", short: "GitHub", data: "tools" },
    { key: "youtube", title: "博主这周在聊", short: "博主", data: "trends" },
    { key: "nudge", title: "收藏夹待试", short: "待试", data: "todo" }
  ];
  var AREAS4 = ["生活", "工作", "创业", "宣传", "科技"];
  function cardHtml(c) {
    var li = function (l) { return (l || []).map(function (x) { return "<li>" + rich(x) + "</li>"; }).join(""); };
    var refs = function (l) {
      return (l || []).map(function (e) {
        return "<li>" + (e.kind ? '<span class="pf">' + esc(e.kind) + "</span>" : "") + '<span class="et">' + rich(e.text) + " " + link("↗", e.url) + "</span></li>";
      }).join("");
    };
    var dep = c.deploy || {};
    var depRows = [["难度", dep.level], ["要的工具", dep.tools], ["跑在哪", dep.where], ["每月花费", dep.cost]].filter(function (r) { return r[1]; });
    return '<details class="card4" open><summary>完整介绍</summary><div class="c4">' +
      ((c.uses || []).length ? '<div><p class="label">用在哪</p><ul class="c4l">' + li(c.uses) + "</ul></div>" : "") +
      ((c.how || []).length || c.example ? '<div><p class="label">怎么用</p><ul class="c4l">' + li(c.how) + "</ul>" + (c.example ? '<p class="ex"><b>最小示例</b>' + rich(c.example) + "</p>" : "") + "</div>" : "") +
      ((c.effect || []).length ? '<div><p class="label">效果</p><ul class="c4l">' + c.effect.map(function (e) { return "<li>" + rich(e.text) + " " + link("↗", e.url) + "</li>"; }).join("") + "</ul></div>" : "") +
      '<div><p class="label">别人怎么说</p>' + ((c.reviews || []).length ? '<ul class="ev">' + refs(c.reviews) + "</ul>" : '<p class="empty-s">' + esc(c.reviews_note || "还没人评价") + "</p>") + "</div>" +
      (depRows.length ? '<div><p class="label">部署</p><dl class="facts">' + depRows.map(function (r) { return "<dt>" + r[0] + "</dt><dd>" + rich(r[1]) + "</dd>"; }).join("") + "</dl></div>" : "") +
      ((c.steps || []).length ? '<div><p class="label">步骤</p><ol class="c4l">' + li(c.steps) + "</ol></div>" : "") +
      (c.fit ? '<p class="forme"><b>跟你的项目</b>' + rich(c.fit) + "</p>" : "") +
      "</div></details>";
  }
  /* 这些条目属于哪几个方向：今天重点找的排前面，其余按条数，「其他」最后 */
  function needsOf(d, items) {
    var n = {}, today = d.needs_today || [];
    items.forEach(function (it) { var k = it.need || "其他"; n[k] = (n[k] || 0) + 1; });
    var rank = function (k) { return k === "其他" ? 999 : today.indexOf(k) >= 0 ? today.indexOf(k) : 100 - n[k]; };
    return Object.keys(n).sort(function (a, b) { return rank(a) - rank(b); });
  }
  /* 先看这几个：推荐先看的单独列在最上面，一行一个，点了跳到那条 */
  function picksHtml(d) {
    var l = (d.tools || []).concat(d.skills || []).filter(function (it) { return it.value === "高" && !it.repeat; });
    var today = d.needs_today || [], at = function (it) { var i = today.indexOf(it.need); return i < 0 ? 99 : i; };
    l.sort(function (a, b) { return at(a) - at(b); });
    if (!l.length) return "";
    return '<div class="pk"><p class="grp-l">先看这 ' + Math.min(l.length, 8) + " 个</p><ol>" + l.slice(0, 8).map(function (it) {
      return '<li><button data-goto="' + esc(it.id) + '"><b>' + esc(plain(it.brief)) + "</b><span>" + esc(/^[\w.-]+\/[\w.-]+$/.test(it.name) ? it.name.split("/")[1] : it.name) + "</span></button></li>";
    }).join("") + "</ol></div>";
  }
  function renderItemsV4(kind) {
    return function (d) {
      var list = d[kind] || [];
      if (!list.length) return '<p class="empty">今天榜上没有对你有帮助的' + (kind === "tools" ? " GitHub 仓库" : " Skills") + "。</p>";
      var fresh = list.filter(function (it) { return !it.repeat; }), again = list.filter(function (it) { return it.repeat; });
      var rows = function (l) { return '<ul class="list">' + l.map(function (it) { return itemRow(kind, d, it); }).join("") + "</ul>"; };
      if (d.needs_today) {
        /* 2026-12-31 起按方向分组，同一个方向的放一起好比较；连续在榜的收起来，点开还是有介绍 */
        return needsOf(d, fresh).map(function (n) {
          var l = fresh.filter(function (it) { return (it.need || "其他") === n; });
          return '<div class="ng" data-need="' + esc(n) + '"><p class="grp-l">' + esc(n) + " · " + l.length + "</p>" + rows(l) + "</div>";
        }).join("") + (again.length ? '<details class="more-n"><summary>以前写过、还在榜上的 ' + again.length + " 个</summary>" + rows(again) + "</details>" : "");
      }
      return (fresh.length ? rows(fresh) : "") + (again.length ? '<p class="grp-l">连续在榜</p>' + rows(again) : "");
    };
  }
  function renderYoutube(d) {
    var yt = d.youtube || [];
    if (!yt.length) return '<p class="empty">这几天博主没讲到和你相关的。</p>';
    return '<ul class="list">' + yt.map(function (v) {
      return '<li class="row"><div class="row-h" style="cursor:default"><span class="t">' + link(v.title, v.url) + '<span class="sub">' + esc(v.channel) + "</span></span>" +
        '<span class="brief">' + rich(v.line) + "</span></div></li>";
    }).join("") + "</ul>";
  }
  function renderNudge(d) {
    var n = d.nudge;
    if (!n) return '<p class="empty">收藏夹里没有待试的了。</p>';
    var isLatest = d.date === latest(), pending = n.deepdive === "pending" || savedSet()[n.id] === "deep";
    var btns = (n.url ? link("看原文 ↗", n.url, "btn") : "") + (n.deepdive === "done" || !isLatest ? "" :
      pending ? '<button class="btn primary" disabled>深挖中</button>' : '<button class="btn primary" data-op="deep" data-id="' + esc(n.id) + '">深挖：写一份介绍卡</button>');
    return '<div class="one-thing"><div class="ot-h"><span class="min">' + esc(shortDate(n.saved_at || d.date)) + ' 收藏</span><span class="ref">还有 ' + num(n.pending) + " 个待试</span></div>" +
      "<p><b>" + esc(n.name) + "</b>" + (n.what ? "：" + rich(n.what) : "") + "</p>" + (n.install ? '<p class="why">' + rich(n.install) + "</p>" : "") +
      (n.deepdive === "done" ? '<details data-deep="' + esc(n.id) + '"><summary>深挖报告</summary><div class="deep" id="deep-' + esc(n.id) + '"><p class="empty">加载中……</p></div></details>' : "") +
      '<div class="acts">' + btns + "</div></div>";
  }
  function droppedHtml(d) {
    var ls = d.dropped || [];
    if (!ls.length && !d.dropped_note) return "";
    return '<section class="sec" data-k="done"><details class="leads"><summary>今天过滤掉 ' + num((d.stats || {}).dropped != null ? d.stats.dropped : ls.length) + " 条<small>点开看原因，觉得漏了就告诉我</small></summary>" +
      (d.dropped_note ? '<p class="dn">' + rich(d.dropped_note) + "</p>" : "") +
      "<ul>" + ls.map(function (x) { return "<li>" + link(x.name, x.url) + "<span>" + esc((x.why ? [x.why + (x.note ? "（" + x.note + "）" : "")] : []).concat(x.on || []).join(" · ")) + "</span></li>"; }).join("") + "</ul></details></section>";
  }
  function renderTodayV4(d) {
    state.gallery = {};
    var isLatest = d.date === latest(), no = issueNo(d.date), st = d.stats || {};
    var count = function (k) { return k === "nudge" ? (d.nudge ? 1 : 0) : (d[k] || []).length; };
    var secs = SEC_V4.filter(function (s) { return s.key !== "nudge" || d.nudge; });
    if (d.needs_today) secs = [secs[1], secs[0]].concat(secs.slice(2));  /* 按方向找来的多是工具和网站，放前面 */
    var lead = (d.headline || []).map(function (h, i) { return '<li data-k="' + (i ? "tools" : "skills") + '"><span class="n">' + (i + 1) + "</span><p>" + rich(h) + "</p></li>"; }).join("");
    var toc = secs.map(function (s) { return '<a href="#sec-' + s.key + '" data-k="' + s.data + '"><b>' + count(s.key) + "</b><small>" + s.short + "</small></a>"; }).join("");
    var back = isLatest ? unreadPast() : [];
    var backlog = back.length ? '<div class="backlog"><span>还有 ' + back.length + " 期没看</span>" + back.slice(0, 6).map(function (x) { return '<button data-date="' + esc(x.date) + '">' + shortDate(x.date) + "</button>"; }).join("") + "</div>" : "";
    var areasOf = function (it) { return (it.uses || []).map(function (u) { return u.area; }).concat(it.area ? [it.area] : []); };
    var used = AREAS4.filter(function (a) { return (d.skills || []).concat(d.tools || []).some(function (it) { return areasOf(it).indexOf(a) >= 0; }); });
    var byNeed = !!d.needs_today, fresh = (d.skills || []).concat(d.tools || []).filter(function (it) { return !it.repeat; });
    var chips = byNeed ? needsOf(d, fresh) : [];
    var filter = byNeed ? (chips.length > 1 ? '<div class="af" role="group" aria-label="按方向筛"><button data-nf="" aria-pressed="true">全部</button>' +
      chips.map(function (n) { return '<button data-nf="' + esc(n) + '" aria-pressed="false">' + esc(n) + " " + fresh.filter(function (it) { return (it.need || "其他") === n; }).length + "</button>"; }).join("") + "</div>" : "")
      : used.length > 1 ? '<div class="af" role="group" aria-label="按用途筛"><button data-af="" aria-pressed="true">全部</button>' +
      used.map(function (a) { return '<button data-af="' + a + '" aria-pressed="false">' + a + "</button>"; }).join("") + "</div>" : "";
    var fns = { skills: renderItemsV4("skills"), tools: renderItemsV4("tools"), youtube: renderYoutube, nudge: renderNudge };
    var body = secs.map(function (s) {
      var n = count(s.key), tool = (s.key === "skills" || s.key === "tools") && n ? expandTool(s.key) : "";
      return '<section class="sec" id="sec-' + s.key + '" data-k="' + s.data + '">' + secHead(byNeed && s.key === "tools" ? { title: "工具和网站" } : byNeed && s.key === "skills" ? { title: "Skills" } : s, n, tool) + fns[s.key](d) + "</section>";
    }).join("");
    var mins = st.read_minutes ? " · 读完约 " + num(st.read_minutes) + " 分钟" : "";
    var scan = st.scanned != null ? "扫描 " + num(st.scanned) + " 条，留下 " + num(st.kept) + " 条" : "留下 " + num(st.kept) + " 条";
    app.innerHTML = '<div class="mast">' +
      '<div class="kicker"><span>' + (no ? "第 " + no + " 期 · " : "") + scan + mins + '</span><span class="rs" id="read-' + esc(d.date) + '">' + readStateHtml(d.date) + "</span></div>" +
      "<h1>" + longDate(d.date) + '</h1><p class="lead-l">' + (byNeed && d.needs_today.length ? "今天重点找：" + esc(d.needs_today.join("、")) : "GitHub 和 Skills 榜上对你有用的") + '</p><ol class="lead">' + lead + "</ol>" + backlog +
      '<nav class="toc" aria-label="栏目" style="--cols:' + secs.length + '">' + toc + "</nav>" + (byNeed ? picksHtml(d) : "") + filter + "</div>" + body + droppedHtml(d) +
      '<div class="foot" id="foot"><span>生成于 ' + esc((d.generated_at || "").replace("T", " ").slice(0, 16)) + "。</span><span>看到这里，这一期就算看过了。</span></div>";
    watchFoot(d.date);
    Array.prototype.forEach.call(app.querySelectorAll("details[data-deep]"), function (el) {
      el.addEventListener("toggle", function () { if (el.open) loadDeep(el.getAttribute("data-deep")); });
    });
    if (state.focus) {
      var fid = state.focus.slice(11), rowBtn = document.querySelector('[aria-controls="b-' + fid + '"]');
      if (rowBtn) { toggleRow(rowBtn, true); var dd = rowBtn.parentNode.querySelector("details[data-deep]"); if (dd) dd.open = true; setTimeout(function () { rowBtn.scrollIntoView(); }, 0); }
      state.focus = null;
    }
  }
  function applyNeedFilter(btn) {
    var a = btn.getAttribute("data-nf");
    Array.prototype.forEach.call(btn.parentNode.querySelectorAll("button"), function (b) { b.setAttribute("aria-pressed", b === btn ? "true" : "false"); });
    Array.prototype.forEach.call(app.querySelectorAll(".ng"), function (g) { g.hidden = !!a && g.getAttribute("data-need") !== a; });
    Array.prototype.forEach.call(app.querySelectorAll(".sec .more-n"), function (g) { g.hidden = !!a; });
  }
  function gotoItem(id) {
    var btn = document.querySelector('[aria-controls="b-' + id + '"]');
    if (!btn) return;
    var all = app.querySelector('.af [data-nf=""]');
    if (all) applyNeedFilter(all);
    toggleRow(btn, true);
    btn.scrollIntoView({ block: "start" });
  }
  function applyAreaFilter(btn) {
    var a = btn.getAttribute("data-af");
    Array.prototype.forEach.call(btn.parentNode.querySelectorAll("button"), function (b) { b.setAttribute("aria-pressed", b === btn ? "true" : "false"); });
    Array.prototype.forEach.call(app.querySelectorAll(".row[data-area]"), function (r) { r.hidden = !!a && r.getAttribute("data-area").split(" ").indexOf(a) < 0; });
  }

  /* ---------- 历史：没看的和看过的分开 ---------- */
  function dayItem(x) {
    var c = x.counts || {}, r = isRead(x.date);
    var parts = x.format === 4 ? [["Skills", c.skills || 0], ["GitHub", c.tools || 0]]
      : [["机会", c.opportunities || 0], ["Skills", c.skills || 0], ["工具", c.tools || 0]];
    if (x.track) parts.unshift([x.track, x.score != null ? x.score + " 分" : ""]);
    if (c.news) parts.push(["资讯", c.news]);  /* 老日报才有 */
    if (c.trends) parts.push(["风向", c.trends]);
    return '<li class="row day ' + (r ? "read" : "unread") + '"><button class="row-h" data-date="' + esc(x.date) + '">' +
      '<span class="t">' + longDate(x.date) + (r ? "" : '<span class="tag">未读</span>') + "</span>" +
      '<span class="brief">' + esc(plain(x.headline)) + "</span>" +
      '<span class="m">' + parts.map(function (q) { return "<span>" + q[0] + " " + q[1] + "</span>"; }).join("") + "</span></button></li>";
  }
  function weekliesHtml() {
    var ws = (state.index && state.index.weeklies) || [];
    if (!ws.length) return "";
    return '<section class="sec" data-k="pool">' + secHead({ title: "周报" }, ws.length) + '<ul class="list">' + ws.map(function (w) {
      return '<li class="row fav" id="week-' + esc(w) + '"><details class="deep-d" data-week="' + esc(w) + '"' + (state.week === w ? " open" : "") + '><summary class="btn">' + shortDate(w) + " 周报</summary>" +
        '<div class="deep" id="weekly-' + esc(w) + '"><p class="empty">加载中……</p></div></details></li>';
    }).join("") + "</ul></section>";
  }
  var weekReq = {};
  function loadWeek(w) {
    if (!weekReq[w]) weekReq[w] = EMBED ? Promise.resolve((EMBED.weekly || {})[w] || null) : getText("data/weekly/" + w + ".md").catch(function () { return null; });
    weekReq[w].then(function (md) { var box = document.getElementById("weekly-" + w); if (box) box.innerHTML = md ? markdown(md) : '<p class="empty">没有找到这份周报。</p>'; });
  }
  function bindWeeks() {
    Array.prototype.forEach.call(app.querySelectorAll("details[data-week]"), function (el) {
      var load = function () { if (el.open) loadWeek(el.getAttribute("data-week")); };
      el.addEventListener("toggle", load); load();
    });
    if (state.week) { var t = document.getElementById("week-" + state.week); if (t) setTimeout(function () { t.scrollIntoView(); }, 0); state.week = null; }
  }
  function renderHistory() {
    var past = dates().slice(1);
    var head = '<div class="page-h"><h1>历史日报</h1><p>新的一期出来后，前一天的会移到这里。每周六的周报在最上面。</p></div>' + weekliesHtml();
    if (!past.length) { app.innerHTML = head + '<p class="empty">还没有往期。明天新的一期出来后，今天这期会出现在这里；没看过的会标红。</p>'; bindWeeks(); return; }
    var un = past.filter(function (x) { return !isRead(x.date); }), rd = past.filter(function (x) { return isRead(x.date); });
    app.innerHTML = head +
      (un.length ? '<section class="sec" data-k="unread">' + secHead({ title: "没看的" }, un.length) + '<ul class="list">' + un.map(dayItem).join("") + "</ul></section>" : "") +
      (rd.length ? '<section class="sec" data-k="done">' + secHead({ title: "看过的" }, rd.length) + '<ul class="list">' + rd.map(dayItem).join("") + "</ul></section>" : "");
    bindWeeks();
  }

  /* ---------- 收藏 ---------- */
  function favName(f) { var it = f.item || {}; return it.name || it.repo || it.title || it.topic || f.id; }
  var FAV_GROUPS = [["skills", "Skills"], ["tools", "GitHub 仓库"], ["opportunities", "机会"], ["trends", "玩法风向"], ["news", "资讯"]];
  var FAV_TYPE = { B: "opportunities", G: "tools", S: "skills", P: "trends", N: "news" };
  function favType(f) { return f.type || FAV_TYPE[String(f.id).slice(11, 12)] || "news"; }
  function renderFav() {
    var favs = (state.index.favorites || []).slice().sort(function (a, b) { return String(b.saved_at || "").localeCompare(String(a.saved_at || "")); });
    var head = '<div class="page-h"><h1>收藏</h1><p>按类别放。在 Mac 上可以直接点「装到 Mac」或「试用」。没深挖的可以点「深挖」，深挖完的报告直接显示在条目下面。</p></div>';
    if (!favs.length) { app.innerHTML = head + '<p class="empty">还没有收藏。在日报里点「收藏」或「收藏并深挖」，几分钟后会出现在这里。</p>'; return; }
    var groups = {}, local = savedSet();
    favs.forEach(function (f) { var k = favType(f); (groups[k] = groups[k] || []).push(f); });
    app.innerHTML = head + FAV_GROUPS.filter(function (g) { return groups[g[0]]; }).map(function (g) {
      return '<section class="sec" data-k="' + g[0] + '">' + secHead({ title: g[1] }, groups[g[0]].length) + '<ul class="list">' + groups[g[0]].map(function (f) {
        var it = f.item || {}, nm = splitName(favName(f));
        var pending = f.deepdive === "pending" || (f.deepdive !== "done" && local[f.id] === "deep");
        var dd = f.deepdive === "done" ? '<span class="st done">已深挖</span>' : pending ? '<span class="st pending">深挖中</span>' : '<span class="st">未深挖</span>';
        var mac = macBtn(f.id, it);
        var body = f.deepdive === "done"
          ? (mac ? '<div class="acts">' + mac + link("看原文 ↗", it.url, "btn") + siteBtn(it) + "</div>" : "") + '<details class="deep-d" data-deep="' + esc(f.id) + '" open><summary class="btn">深挖报告</summary><div class="deep" id="deep-' + esc(f.id) + '"><p class="empty">加载中……</p></div></details>'
          : '<div class="acts">' + mac + (it.url ? link("看原文 ↗", it.url, "btn") : "") + siteBtn(it) +
            (pending ? '<button class="btn primary" disabled>深挖中</button>' : '<button class="btn' + (mac ? "" : " primary") + '" data-op="deep" data-id="' + esc(f.id) + '">深挖</button>') + "</div>";
        return '<li class="row fav" id="fav-' + esc(f.id) + '"><div class="row-h" style="cursor:default">' +
          '<span class="t">' + (it.url ? link(nm[0], it.url) : esc(nm[0])) + dd + "</span>" +
          '<span class="brief">' + esc(plain(it.brief || it.one_liner || it.what || it.summary || "")) + "</span>" +
          '<span class="m"><span>' + esc(f.date || "") + " 日报 · " + esc(f.saved_at ? String(f.saved_at).slice(0, 10) : "") + " 收藏</span></span></div>" +
          body + "</li>";
      }).join("") + "</ul></section>";
    }).join("");
    Array.prototype.forEach.call(app.querySelectorAll("details[data-deep]"), function (el) {
      var load = function () { if (el.open) loadDeep(el.getAttribute("data-deep")); };
      el.addEventListener("toggle", load); load();
    });
    if (state.focus) { var t = document.getElementById("fav-" + state.focus); if (t) t.scrollIntoView(); }
  }
  /* 深挖报告：每份只取一次；放进报告框，有结论框（今日机会）的同时填上开头那段结论 */
  var deepReq = {};
  function loadDeep(id) {
    if (!deepReq[id]) {
      deepReq[id] = EMBED ? Promise.resolve((EMBED.deepdive || {})[id] || null)
        : getText("data/deepdive/" + id + ".md").catch(function () { return null; });
    }
    deepReq[id].then(function (md) {
      /* 末尾的「池子卡片」是给脚本读的 JSON，内容已经显示在池子页，这里不显示 */
      if (md) md = md.replace(/\n#{2,3}\s*池子卡片[\s\S]*$/, "\n");
      var box = document.getElementById("deep-" + id);
      if (box) box.innerHTML = md ? markdown(md) : '<p class="empty">没有找到深挖内容。</p>';
      var lead = document.getElementById("lead-" + id), p = plain(firstPara(md)).replace(/\[([^\]]+)\]\([^)]+\)/g, "$1");
      if (p.length > 160) { var cut = p.slice(0, 160).lastIndexOf("。"); p = cut >= 40 ? p.slice(0, cut + 1) : p.slice(0, 159) + "…"; }
      if (lead && p) { lead.textContent = p; lead.parentNode.hidden = false; }  /* 结论只露一两句，全文在「完整深挖报告」里 */
    });
  }

  /* ---------- 路由 ---------- */
  function loadDaily(date) {
    if (state.daily[date]) return Promise.resolve(state.daily[date]);
    if (EMBED) return Promise.resolve(EMBED.daily[date]);
    return getJSON("data/daily/" + date + ".json").then(function (d) { state.daily[date] = d; return d; });
  }
  function setTab(tab) {
    state.tab = tab;
    ["today", "pool", "history", "fav"].forEach(function (t) {
      var b = document.getElementById("tab-" + t);
      if (!b) return;  /* 池子页 2026-11-29 起不在顶栏，老日报里的链接还能进 */
      if (t === tab && !(t === "today" && state.date && state.date !== latest())) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
    });
  }
  function render() {
    setTab(state.tab);
    updateBadges();
    if (state.tab === "history") return renderHistory();
    if (state.tab === "fav") return renderFav();
    if (state.tab === "pool") return renderPool();
    var date = state.date || latest();
    if (!date) { app.innerHTML = '<p class="empty">还没有日报。第一期会在明早 7 点前生成。</p>'; return; }
    loadDaily(date).then(renderToday).catch(function () { app.innerHTML = '<p class="empty">这一期没加载出来，刷新试试。</p>'; });
  }

  function toggleRow(btn, force) {
    var open = force != null ? force : btn.getAttribute("aria-expanded") !== "true";
    btn.setAttribute("aria-expanded", open ? "true" : "false");
    var panel = document.getElementById(btn.getAttribute("aria-controls"));
    if (panel) panel.hidden = !open;
    var row = btn.closest(".row"); if (row) row.classList.toggle("open", open);
    var ml = btn.querySelector(".more-l"); if (ml) ml.textContent = open ? "收起" : "详情";
  }
  document.addEventListener("click", function (e) {
    if (!e.target.closest) return;
    var g = e.target.closest("[data-g]");
    if (g) { openLightbox(g.getAttribute("data-g"), +g.getAttribute("data-i")); return; }
    var t = e.target.closest("button");
    if (!t) return;
    if (t.hasAttribute("data-af")) { applyAreaFilter(t); return; }
    if (t.hasAttribute("data-nf")) { applyNeedFilter(t); return; }
    if (t.hasAttribute("data-goto")) { gotoItem(t.getAttribute("data-goto")); return; }
    if (t.hasAttribute("data-tab")) { state.tab = t.getAttribute("data-tab"); if (state.tab === "today") state.date = null; state.focus = null; render(); window.scrollTo(0, 0); }
    else if (t.hasAttribute("data-mac")) doMac(t);
    else if (t.hasAttribute("data-op")) doAction(t);
    else if (t.hasAttribute("data-date")) { state.tab = "today"; state.date = t.getAttribute("data-date"); render(); window.scrollTo(0, 0); }
    else if (t.hasAttribute("data-read")) setRead(t.getAttribute("data-d"), t.getAttribute("data-read") === "1");
    else if (t.hasAttribute("data-expand")) {
      var all = t.closest(".sec").querySelectorAll(".row-h[aria-controls]");
      var anyClosed = Array.prototype.some.call(all, function (b) { return b.getAttribute("aria-expanded") !== "true"; });
      Array.prototype.forEach.call(all, function (b) { toggleRow(b, anyClosed); });
      t.textContent = anyClosed ? "全部收起" : "全部展开";
    }
    else if (t.hasAttribute("data-fold")) {
      /* 面板底部的「收起」：收起后如果标题已经滚出屏幕，把它拉回来 */
      var row = t.closest(".row"), head = row && row.querySelector(".row-h");
      if (!head) return;
      toggleRow(head, false);
      var sh = row.closest(".sec") && row.closest(".sec").querySelector(".sec-h");
      var top = (document.querySelector(".bar") || {}).offsetHeight + (sh ? sh.offsetHeight : 0);
      var y = head.getBoundingClientRect().top;
      if (y < top) { var de = document.documentElement; de.style.scrollBehavior = "auto"; window.scrollTo(0, window.scrollY + y - top - 6); de.style.scrollBehavior = ""; }
    }
    else if (t.hasAttribute("aria-controls")) toggleRow(t);
  });

  /* 打不开的图：封面换下一张，缩略图直接拿掉，一张都不剩时恢复纯文字 */
  document.addEventListener("error", function (e) {
    var img = e.target;
    if (!img || img.tagName !== "IMG" || !img.closest) return;
    var box = img.closest(".thumb, .shot"); if (!box) return;
    var gid = box.getAttribute("data-g"), list = state.gallery[gid] || [], row = box.closest(".row");
    if (box.classList.contains("thumb")) {
      var k = +img.getAttribute("data-k") + 1;
      if (list[k]) { img.setAttribute("data-k", k); box.setAttribute("data-i", k); img.src = list[k]; return; }
      box.remove(); if (row) row.classList.remove("has-img"); return;
    }
    var st = box.parentNode; box.remove();
    if (st && !st.querySelector(".shot")) st.remove();
  }, true);

  /* 顶栏高度给吸顶的栏目标题定位 */
  function syncBar() {
    var bar = document.querySelector(".bar");
    if (bar) document.documentElement.style.setProperty("--bar-h", bar.offsetHeight + "px");
  }
  window.addEventListener("resize", syncBar);

  function boot() {
    syncBar();
    try {
      var qs = new URLSearchParams(location.search);
      if (qs.get("k")) { store("radar-key", qs.get("k")); qs.delete("k"); history.replaceState(null, "", location.pathname + (qs.toString() ? "?" + qs : "") + location.hash); }
      if (qs.get("tab")) state.tab = qs.get("tab");
      if (qs.get("date")) state.date = qs.get("date");
      if (qs.get("id")) state.focus = qs.get("id");
      if (qs.get("week")) state.week = qs.get("week");
    } catch (e) { /* 预览环境里拿不到地址参数 */ }
    var ready = EMBED ? Promise.resolve([EMBED.index, EMBED.config || {}])
      : Promise.all([getJSON("data/index.json"), getJSON("config.json").catch(function () { return {}; })]);
    ready.then(function (r) { state.index = r[0]; state.config = r[1]; return pullRead(); })
      .then(render)
      .catch(function () { app.innerHTML = '<p class="empty">数据没加载出来，刷新试试。</p>'; });
  }
  boot();
})();
