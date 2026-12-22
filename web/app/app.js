// Helm phone app. Plain JS, no dependencies, nothing loaded from outside the Mac.
"use strict";

// ---------------------------------------------------------------- state
const S = {
  token: localStorage.getItem("helm.token"),
  ws: null, online: false, everOnline: false, iterm: true, offSince: Date.now(),
  chats: JSON.parse(localStorage.getItem("helm.chats") || "[]"), chatsAt: +localStorage.getItem("helm.chatsAt") || 0,
  view: "inbox", cur: null, mode: "chat",
  ev: {}, more: {}, titles: {}, screen: {},
  open: new Set(), todosOpen: false, recapOpen: false,
  cmds: {}, slash: [], req: 0, pending: {}, account: null, acctOn: false,
  stopArmed: 0, fit: localStorage.getItem("helm.fit") === "1", lastSend: null, seenNeed: new Set(),
};
S.qa = {}; S.psig = {}; S.qopen = {}; S.dsel = {}; S.grace = {}; S.qseed = {}; S.ptext = {}; S.answering = {}; S.failed = {}; S.hidden = {}; S.textOpt = {}; S.lastAnswer = {};
const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const base = (p) => String(p || "").split("/").pop();
const api = (path, opts = {}) => fetch(path, { ...opts, headers: { "Content-Type": "application/json", Authorization: "Bearer " + S.token, ...(opts.headers || {}) } });

const ICON = {
  chevup: `<svg class="icon" viewBox="0 0 24 24"><path d="M6 15l6-6 6 6"/></svg>`,
  pgup: `<svg class="icon" viewBox="0 0 24 24"><path d="M6 11l6-6 6 6M6 18l6-6 6 6"/></svg>`,
  pgdn: `<svg class="icon" viewBox="0 0 24 24"><path d="M6 6l6 6 6-6M6 13l6 6 6-6"/></svg>`,
  search: '<svg class="icon" style="width:18px;height:18px" viewBox="0 0 24 24"><circle cx="11" cy="11" r="6"/><path d="M20 20l-4-4"/></svg>',
  term: '<svg class="icon" viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 10l3 2-3 2M12 15h5"/></svg>',
  shield: '<svg class="icon" viewBox="0 0 24 24"><path d="M12 3l7 3v6c0 4-3 7-7 9-4-2-7-5-7-9V6z"/></svg>',
  back: '<svg class="icon" viewBox="0 0 24 24"><path d="M15 5l-7 7 7 7"/></svg>',
  chev: '<svg class="icon" viewBox="0 0 24 24"><path d="M9 6l6 6-6 6"/></svg>',
  down: '<svg class="icon" style="width:14px;height:14px" viewBox="0 0 24 24"><path d="M6 9l6 6 6-6"/></svg>',
  plus: '<svg class="icon" viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></svg>',
  gear: '<svg class="icon" viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06A1.65 1.65 0 0 0 4.6 15a1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06A1.65 1.65 0 0 0 9 4.6a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06A1.65 1.65 0 0 0 19.4 9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/></svg>',
  send: '<svg class="icon" viewBox="0 0 24 24"><path d="M12 19V5M6 11l6-6 6 6"/></svg>',
  inbox: '<svg class="icon" viewBox="0 0 24 24"><path d="M4 13h4l2 3h4l2-3h4"/><path d="M5 6h14l1 7v5H4v-5z"/></svg>',
  list: '<svg class="icon" viewBox="0 0 24 24"><path d="M5 6h14M5 12h14M5 18h9"/></svg>',
  check: '<svg class="icon" viewBox="0 0 24 24"><path d="M5 12l5 5 9-10"/></svg>',
  todo: '<svg class="icon" viewBox="0 0 24 24"><path d="M4 7l2 2 4-4M4 17l2 2 4-4M13 7h7M13 17h7"/></svg>',
  agents: '<svg class="icon" viewBox="0 0 24 24"><circle cx="8" cy="9" r="3"/><circle cx="16" cy="9" r="3"/><path d="M3 19c1-3 3-4 5-4s4 1 5 4M11 19c1-3 3-4 5-4s4 1 5 4"/></svg>',
  laptop: '<svg class="icon" style="width:16px;height:16px" viewBox="0 0 24 24"><rect x="4" y="5" width="16" height="11" rx="1"/><path d="M2 19h20"/></svg>',
  offline: '<svg class="icon" viewBox="0 0 24 24"><path d="M3 3l18 18M8.5 16.5a5 5 0 017 0M5 12.9a10 10 0 015.2-2.7M19 12.9a10 10 0 00-2.4-1.6M2 8.8a15 15 0 014.4-2.6M22 8.8A15 15 0 0011 5"/></svg>',
  bell: '<svg class="icon" viewBox="0 0 24 24"><path d="M6 16V11a6 6 0 0112 0v5l1.5 2h-15z"/><path d="M10 20.5a2 2 0 004 0"/></svg>',
  phone: '<svg class="icon" viewBox="0 0 24 24"><rect x="7" y="2.5" width="10" height="19" rx="2.5"/><path d="M11 18.5h2"/></svg>',
  user: '<svg class="icon" viewBox="0 0 24 24"><circle cx="12" cy="8.5" r="3.5"/><path d="M5 20c1.2-3.5 3.8-5 7-5s5.8 1.5 7 5"/></svg>',
  paper: '<svg class="icon" viewBox="0 0 24 24"><path d="M4 12l16-8-6 16-2-6z"/></svg>',
  branch: '<svg class="icon" viewBox="0 0 24 24"><circle cx="6" cy="5" r="2"/><circle cx="6" cy="19" r="2"/><circle cx="18" cy="7" r="2"/><path d="M6 7v10M18 9c0 5-12 3-12 8"/></svg>',
  pencil: '<svg class="icon" viewBox="0 0 24 24"><path d="M4 20h4L19 9l-4-4L4 16zM13.5 6.5l4 4"/></svg>',
  hide: '<svg class="icon" viewBox="0 0 24 24"><path d="M6 9l6 6 6-6"/></svg>',
  chat: '<svg class="icon" viewBox="0 0 24 24"><path d="M4 5h16v11H9l-5 4z"/></svg>',
  pencil: '<svg class="icon" viewBox="0 0 24 24"><path d="M4 20h4L19 9l-4-4L4 16z"/></svg>',
  doc: '<svg class="icon" viewBox="0 0 24 24"><path d="M7 3h7l5 5v13H7z"/><path d="M14 3v5h5"/></svg>',
  globe: '<svg class="icon" viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18"/></svg>',
  copy: '<svg class="icon" viewBox="0 0 24 24"><rect x="9" y="9" width="11" height="11" rx="2"/><path d="M5 15V6a2 2 0 0 1 2-2h8"/></svg>',
  xmark: '<svg class="icon" viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg>',
  pulse: '<svg class="icon" viewBox="0 0 24 24"><path d="M3 12h4l3-7 4 14 3-7h4"/></svg>',
  history: '<svg class="icon" viewBox="0 0 24 24"><path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5M12 7v5l3 2"/></svg>',
  win: '<svg class="icon" viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18"/></svg>',
  image: '<svg class="icon" viewBox="0 0 24 24"><rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="9" cy="10" r="2"/><path d="M21 16l-5-5-9 8"/></svg>',
  awake: '<svg class="icon" viewBox="0 0 24 24"><path d="M4 9h12v6a4 4 0 0 1-4 4H8a4 4 0 0 1-4-4zM16 10.5h1.5a2.5 2.5 0 0 1 0 5H16M8 3v2.5M12 3v2.5"/></svg>',
  dot: '<svg class="icon" viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/></svg>',
};
const CHEV = ICON.chev.replace('class="icon"', 'class="icon chev"');
const MODES = { default: "manual", acceptEdits: "accept edits", plan: "plan", auto: "auto", bypassPermissions: "bypass", dontAsk: "don't ask" };

// ---------------------------------------------------------------- time helpers
const fmtTime = (ts) => ts ? new Date(ts).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) : "";
function fmtWhen(ts) {
  if (!ts) return "";
  const d = new Date(ts), now = new Date();
  if (d.toDateString() === now.toDateString()) return "at " + fmtTime(ts);
  const y = new Date(now); y.setDate(now.getDate() - 1);
  if (d.toDateString() === y.toDateString()) return "yesterday";
  return d.toLocaleDateString([], { month: "short", day: "numeric" });
}
function fmtDur(ms) {
  const s = Math.round((ms || 0) / 1000);
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  return m < 60 ? `${m}m ${s % 60}s` : `${Math.floor(m / 60)}h ${m % 60}m`;
}
function ago(ts) {
  const s = (Date.now() - ts) / 1000;
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  return fmtTime(ts);
}

// ---------------------------------------------------------------- tiny markdown (escape first, then format)
function md(src) {
  const blocks = [];
  let text = String(src || "").replace(/```[^\n]*\n([\s\S]*?)```/g, (_, code) => { blocks.push(code.replace(/\n$/, "")); return `\u0000${blocks.length - 1}\u0000`; });
  const inline = (s) => esc(s)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
    .replace(/(^|[^*])\*([^*\s][^*]*)\*/g, "$1<i>$2</i>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener noreferrer">$1</a>');
  const out = [];
  let list = null;
  const closeList = () => { if (list) { out.push(`</${list}>`); list = null; } };
  let para = [];
  const flush = () => { if (para.length) { out.push(`<p>${para.map(inline).join("<br>")}</p>`); para = []; } };
  // markdown tables: collect the | lines, then draw a real table that scrolls sideways in its own frame
  let tbl = [];
  const cells = (l) => l.trim().replace(/^\||\|$/g, "").split("|").map((x) => x.trim());
  const flushTbl = () => {
    if (!tbl.length) return;
    const rows = tbl.filter((l) => !/^\s*\|[\s:|-]+\|?\s*$/.test(l)).map(cells), [h, ...b] = rows;
    if (h) out.push(`<div class="tbl"><table><tr>${h.map((x) => `<th>${inline(x)}</th>`).join("")}</tr>${b.map((r) => `<tr>${r.map((x) => `<td>${inline(x)}</td>`).join("")}</tr>`).join("")}</table></div>`);
    tbl = [];
  };
  for (const line of text.split("\n")) {
    if (tbl.length && !/^\s*\|/.test(line)) flushTbl();
    const blk = line.match(/^\u0000(\d+)\u0000$/);
    if (blk) { flush(); closeList(); out.push(`<pre><code>${esc(blocks[+blk[1]])}</code></pre>`); continue; }
    if (/^\s*$/.test(line)) { flush(); closeList(); continue; }
    const h = line.match(/^#{1,6}\s+(.*)/);
    if (h) { flush(); closeList(); out.push(`<h4>${inline(h[1])}</h4>`); continue; }
    const ul = line.match(/^\s*[-*•]\s+(.*)/), ol = line.match(/^\s*\d+[.)]\s+(.*)/);
    if (ul || ol) {
      flush(); const kind = ul ? "ul" : "ol";
      if (list !== kind) { closeList(); out.push(`<${kind}>`); list = kind; }
      out.push(`<li>${inline((ul || ol)[1])}</li>`); continue;
    }
    if (/^\s*\|/.test(line)) { flush(); closeList(); tbl.push(line); continue; }
    if (/^>\s?/.test(line)) { flush(); closeList(); out.push(`<blockquote>${inline(line.replace(/^>\s?/, ""))}</blockquote>`); continue; }
    closeList(); para.push(line);
  }
  flushTbl(); flush(); closeList();
  return out.join("");
}


// Screen geometry, logged on the Mac once per connection (to check the app really reaches the screen edges).
function sendDiag(why) {
  const probe = document.createElement("div");
  probe.style.cssText = "position:fixed;left:0;top:0;width:0;padding-top:env(safe-area-inset-top);padding-bottom:env(safe-area-inset-bottom);visibility:hidden";
  document.body.appendChild(probe); const cs = getComputedStyle(probe);
  const r = (el) => { const b = el && el.getBoundingClientRect(); return b ? [Math.round(b.top), Math.round(b.bottom)] : null; };
  const d = { standalone: navigator.standalone, screen: [screen.width, screen.height], inner: [innerWidth, innerHeight],
    vv: window.visualViewport ? [Math.round(visualViewport.width), Math.round(visualViewport.height)] : null,
    docH: document.documentElement.clientHeight,  safeTop: cs.paddingTop, safeBottom: cs.paddingBottom,
    body: r(document.body), app: r($("#app")), view: r($("#app > .view")), scroll: r($("#app > .view > .scroll")),
    css: [...document.styleSheets].map((s) => s.href).join(" "), why: why || "hello", ms: Math.round(performance.now()),
    pageY: Math.round(scrollY), vvTop: window.visualViewport ? Math.round(visualViewport.offsetTop) : null, term: r($("#term")), keys: r($("#keys")),
    termScroll: $("#term") ? [$("#term").scrollTop, $("#term").scrollHeight, $("#term").clientHeight] : null };
  probe.remove();
  send({ t: "diag", d });
}
// The page itself must never stay scrolled: iOS can leave it shifted (e.g. after the keyboard closes),
// which slides the whole app down behind the bottom bars. Snap it back unless someone is typing.
const typing = () => { const a = document.activeElement; return a && /^(INPUT|TEXTAREA)$/.test(a.tagName); };
const unshift = () => { if (!typing() && (scrollY || document.scrollingElement.scrollTop)) { scrollTo(0, 0); document.scrollingElement.scrollTop = 0; } };
window.addEventListener("scroll", unshift, { passive: true });
if (window.visualViewport) visualViewport.addEventListener("resize", () => setTimeout(unshift, 350));
document.addEventListener("focusout", () => setTimeout(unshift, 350));
// iOS grows the page to full height up to ~1 s after launch: report again once it settles, and on any resize.
let diagT = null;
window.addEventListener("resize", () => { clearTimeout(diagT); diagT = setTimeout(() => sendDiag("resize"), 600); });

// ---------------------------------------------------------------- socket
// The Mac counts as unreachable only after OFFLINE_GRACE of failed tries. Opening the app (or bringing it back
// from the background, where iOS drops the socket) always needs a second or three to reconnect, and that is not an outage.
const OFFLINE_GRACE = 7000;
const offline = () => !S.online && Date.now() - (S.offSince || 0) > OFFLINE_GRACE;
function markOff(restart) {
  if (S.offSince == null || restart) S.offSince = Date.now();
  clearTimeout(S.offT);
  S.offT = setTimeout(() => { if (!S.online) { render(); awakeRefresh(); } }, OFFLINE_GRACE + 100);
}
function connect() {
  if (!S.token) return;
  const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`);
  S.ws = ws;
  ws.onopen = () => { ws.send(JSON.stringify({ t: "auth", token: S.token })); };
  ws.onclose = () => {
    if (S.ws !== ws) return;
    S.online = false; markOff(); render(); awakeRefresh();
    setTimeout(connect, offline() ? 3000 : 800);   // quick retries while it's probably just waking up
  };
  ws.onmessage = (e) => { if (S.ws === ws) S.lastRx = Date.now(); onMsg(JSON.parse(e.data)); };
}
// iOS freezes a backgrounded web app and silently drops its socket, which still looks open afterwards.
// So: ping on return and every 15 s; no reply in time means the socket is dead, so open a new one
// (the bridge then sends the current state of every chat).
function reconnect() {
  const old = S.ws; S.ws = null;
  if (old) { try { old.onclose = null; old.close(); } catch (_) {} }
  connect();
}
function checkAlive(wait) {
  if (!S.token || document.visibilityState !== "visible") return;
  if (!S.ws || S.ws.readyState > 1) { reconnect(); return; }
  if (S.ws.readyState !== 1) return;
  const sent = Date.now(), ws = S.ws;
  send({ t: "ping" });
  setTimeout(() => { if (S.ws === ws && (S.lastRx || 0) < sent) reconnect(); }, wait);
}
setInterval(() => checkAlive(5000), 15000);
const send = (m) => { if (S.ws && S.ws.readyState === 1) { S.ws.send(JSON.stringify(m)); return true; } return false; };
// Phone-side errors are logged on the Mac (there is no console to read on the iPhone).
const errQueue = [];
function reportErr(kind, info) {
  errQueue.push({ kind, ...info, view: S.view, chat: (S.cur || "").slice(0, 8), ms: Math.round(performance.now()) });
  while (errQueue.length && send({ t: "diag", d: { why: "error", ...errQueue[0] } })) errQueue.shift();
}
window.addEventListener("error", (e) => reportErr("error", { msg: String(e.message), at: `${e.filename}:${e.lineno}:${e.colno}`, stack: e.error && String(e.error.stack).slice(0, 400) }));
window.addEventListener("unhandledrejection", (e) => reportErr("rejection", { msg: String(e.reason && e.reason.message || e.reason), stack: e.reason && String(e.reason.stack || "").slice(0, 400) }));
setInterval(() => { while (errQueue.length && send({ t: "diag", d: { why: "error", ...errQueue[0] } })) errQueue.shift(); }, 3000);
function visible() { send({ t: "visible", on: document.visibilityState === "visible", chat: S.view === "chat" ? S.cur : null }); }
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") {
    if (!S.online) markOff(true);   // time spent in the background doesn't count towards "unreachable"
    if (Date.now() - (S.hiddenAt || Date.now()) > 20000) reconnect(); else checkAlive(2000);
  } else S.hiddenAt = Date.now();
  visible();
});
window.addEventListener("pageshow", (e) => { if (e.persisted) reconnect(); });
window.addEventListener("online", () => checkAlive(2000));

function onMsg(m) {
  switch (m.t) {
    case "auth_failed":
      localStorage.removeItem("helm.token"); S.token = null; S.ws = null; go("pair"); toast("This phone was unpaired. Pair it again.", true); return;
    case "pong": return;
    case "login_changed": loadAccount(); if (S.view === "accounts") loadAccounts(); return;
    case "hello":
      setTimeout(() => sendDiag("hello"), 2000);
      S.online = true; S.everOnline = true; S.offSince = null; clearTimeout(S.offT); visible();
      if (S.view === "chat" && S.cur) subscribe(S.cur);
      loadAccount(); checkPush(); return;
    case "chats":
      for (const c of m.chats) noteAnswered(c);
      for (const c of m.chats) if (c.state === "blocked" && !S.chats.find((o) => o.id === c.id && o.state === "blocked")) S.seenNeed.delete(c.id);
      S.chats = m.chats; S.iterm = m.iterm; S.chatsAt = Date.now(); S.terminals = m.terminals || []; S.windows = m.windows || []; S.health = m.health || null; S.battery = m.battery || null; S.awake = m.awake || null; if ($("#modal .battbig")) battSheet(); awakeRefresh();
      if (S.view === "chat" && S.autoChat === S.cur && byId(S.cur)) { S.autoChat = null; S.mode = "chat"; go("chat", S.cur, true); }
      localStorage.setItem("helm.chats", JSON.stringify(m.chats)); localStorage.setItem("helm.chatsAt", S.chatsAt);
      render(); return;
    case "state": {
      noteAnswered(m.chat);
      const i = S.chats.findIndex((c) => c.id === m.chat.id);
      if (i >= 0) S.chats[i] = { ...S.chats[i], ...m.chat };
      if (S.view === "chat" && S.cur === m.chat.id) renderChat();
      else if (S.view === "chats") render();
      return;
    }
    case "events": {
      if (m.reset || !S.ev[m.id]) S.ev[m.id] = [];
      const have = S.ev[m.id], last = have.length ? have[have.length - 1].seq : 0;
      have.push(...m.items.filter((e) => e.seq > last));
      if (m.reset) S.more[m.id] = !!m.more;
      if (m.title) S.titles[m.id] = m.title;
      if (S.view === "chat" && S.cur === m.id && S.mode === "chat") renderThread(true);
      return;
    }
    case "older": {
      const have = S.ev[m.id] || [];
      S.ev[m.id] = [...m.items, ...have]; S.more[m.id] = !!m.more; S.loadingMore = false;
      if (S.view === "chat" && S.cur === m.id) renderThread(false, true);
      return;
    }
    case "screen": {
      const before = S.screen[m.id] && S.screen[m.id].draft, beforeSugg = S.screen[m.id] && S.screen[m.id].suggestion;
      S.screen[m.id] = m;
      if (S.view === "chat" && S.cur === m.id && S.mode === "screen") renderScreen();
      if (S.view === "chat" && S.cur === m.id && S.mode === "chat" && (before !== m.draft || beforeSugg !== m.suggestion)) renderDock();
    }
      return;
    case "ack": {
      const p = S.pending[m.req]; delete S.pending[m.req];
      if (p && p.done) p.done(m);
      if (!m.ok) onAckError(m, p);
      return;
    }
  }
}

function noteAnswered(nc) {
  const old = byId(nc.id);
  if (!old || !old.prompt || (nc.state === "blocked" && nc.prompt) || S.answering[nc.id]) return;
  const looking = (S.view === "chat" && S.cur === nc.id && S.mode === "chat") || (S.view === "inbox" && needs()[0] && needs()[0].id === nc.id);
  if (looking && Date.now() - (S.lastAnsweredAt || 0) > 4000) toast("Answered on the laptop");
  S.qa[nc.id] = null; delete S.textOpt[nc.id]; S.failed[nc.id] = false;
}
function onAckError(m, p) {
  if (p && p.answer) return;
  if (m.error === "laptop_typing") {
    modal(`<h2>You're typing on the laptop</h2><p>Someone is typing in this chat on the Mac right now. Sending from the phone could mix into what's being typed.</p>
      <button class="btn go" data-act="force-send">Send anyway</button><button class="btn line" data-act="close-modal">Cancel</button>`);
    return;
  }
  if (m.error === "mac_draft") {
    modal(`<h2>Text is already typed on the Mac</h2><p>This chat's box on the Mac has:</p><div class="cmd">${esc(m.draft)}</div>
      <button class="btn go" data-act="send-stash">Set it aside, send mine</button>
      <p class="meta" style="margin-top:-4px">Claude Code puts it back in the box after your message is sent.</p>
      <button class="btn line" data-act="send-append">Add mine after it</button><button class="btn line" data-act="close-modal">Cancel</button>`);
    return;
  }
  if (m.error === "dialog_open") {
    modal(`<h2>Claude is asking you something</h2><p>A question or permission prompt is open in this chat on the Mac. Text sent now would be typed into that prompt as your answer.</p>
      <button class="btn go" data-act="sheet-show">Show the question</button><button class="btn line" data-act="force-send">Send it as my answer</button><button class="btn line" data-act="close-modal">Cancel</button>`);
    return;
  }
  if (m.error === "confirm_ctrl_c") return;
  toast(m.error || "That didn't work", true);
}

// ---------------------------------------------------------------- routing
// Navigation never adds browser history: iOS's own edge-swipe would walk back through it (showing old chats)
// on top of Helm's back. Helm's back button and edge swipe go up one level instead.
function go(view, arg) {
  const h = "#" + (view === "chat" ? `chat=${arg}` + (S.mode === "screen" ? "&screen" : "") : view);
  if (location.hash !== h) location.replace(h);
}
const LEVEL = { chats: 0, inbox: 0, chat: 1, new: 1, settings: 1, accounts: 2, pair: 0 };
function route() {
  const pairCode = new URLSearchParams(location.hash.slice(1)).get("pair");
  if (pairCode) { S.view = "pair"; render(); $("#code").value = pairCode; history.replaceState(null, "", "/"); doPair(); return; }
  if (!S.token) { S.view = "pair"; render(); return; }
  const h = new URLSearchParams(location.hash.slice(1));
  const prev = S.view === "chat" ? S.cur : null;
  if (h.has("chat")) {
    const id = h.get("chat");
    S.view = "chat"; S.mode = h.has("screen") ? "screen" : "chat";
    if (prev !== id) { if (prev) unsubscribe(prev); S.cur = id; S.open = new Set(); S.todosOpen = false; S.recapOpen = false; S.segShown = S.mode; subscribe(id); loadCommands(id); }
  } else {
    if (prev) unsubscribe(prev);
    S.cur = null;
    S.view = ["chats", "settings", "pair", "new", "accounts"].includes(location.hash.slice(1)) ? location.hash.slice(1) : "chats";
    if (S.view === "new") loadProjects();
    if (S.view === "accounts") { loadAccounts(); S.cameFrom = S.prevView === "settings" || (S.prevView === "accounts" && S.cameFrom === "settings") ? "settings" : "chats"; }
  }
  const from = S.prevView, to = S.view;
  S.anim = S.noAnim ? "" : from && from !== to ? ((LEVEL[to] ?? 1) >= (LEVEL[from] ?? 1) ? "push" : "pop") : "";
  S.noAnim = false;
  S.prevView = to;
  visible(); render();
  S.anim = "";
}
window.addEventListener("hashchange", route);
function subscribe(id) { const have = S.ev[id]; send({ t: "sub", id, since: have && have.length ? have[have.length - 1].seq : 0 }); }
function unsubscribe(id) { send({ t: "unsub", id }); }

// ---------------------------------------------------------------- data helpers
const byId = (id) => S.chats.find((c) => c.id === id);
const needs = () => S.chats.filter((c) => c.state === "blocked");
const chatTitle = (c) => S.titles[c.id] || c.title || c.project || "Chat";
// context meter: mist, chalk at 80% or more, coral at 90% or more (never the signal colour)
function ring(ctx) {
  if (ctx == null) return "";
  const cls = ctx >= 90 ? "full" : ctx >= 80 ? "high" : "";
  return `<span class="ctxm ${cls}"><span class="ring" style="--p:${ctx}"></span>${ctx}%</span>`;
}
function lampFor(c, stale) {
  if (stale) return "off";
  return c.state === "blocked" ? "need" : c.state === "working" ? "work" : "idle";
}
// the chat's git branch, always shown in full width it can get (it matters which branch Claude is working on)
const branchChip = (b) => b ? `<span class="brn">${ICON.branch}<span>${esc(b)}</span></span>` : "";
function subline(c, stale) {
  let first;
  if (c.state === "blocked") first = `<span class="ask">${esc(c.activity || "Needs you")}</span>`;
  else if (c.state === "working") first = `<span class="act">${esc(c.activity || "Working")}</span>`;
  else first = `<span>${c.lastDoneAt ? "Done " + esc(fmtWhen(c.lastDoneAt)) : "Idle"}</span>`;
  return first;
}

// ---------------------------------------------------------------- rendering: shell
function render() {
  const app = $("#app");
  if (S.view === "pair") { app.innerHTML = viewPair(); return; }
  if (S.view === "chats" && document.activeElement && document.activeElement.id === "chatq" && $("#chatlist")) { $("#chatlist").innerHTML = chatList(); return; }
  if (S.view === "chat") { renderChat(); return; }
  let body = "";
  if (S.view === "inbox") body = viewInbox();
  else if (S.view === "chats") body = viewChats();
  else if (S.view === "settings") body = viewSettings();
  else if (S.view === "new") body = viewNew();
  else if (S.view === "accounts") body = viewAccounts();
  // Mid edge-swipe, redraw once the finger lets go (replacing the dragged page would make it jump).
  if (SW.live || RS.live) { S.renderLater = true; return; }
  const cur = () => $("#app > .view:not(.leaving):not(.under) > .scroll");
  const keepScroll = cur() ? cur().scrollTop : 0;
  swapView(`<div class="view ${S.anim || ""}">${body}</div>`);
  const sc = cur(); if (sc && S.lastView === S.view) sc.scrollTop = keepScroll;
  S.lastView = S.view;
  bindNav();
  for (const c of needs()) S.seenNeed.add(c.id);
  restoreText();
}

// Swap the visible screen. On push/pop the old screen is kept (live DOM, so it looks exactly as it was) and
// slides away under/over the new one, like UINavigationController. Re-renders during the transition keep it
// running instead of cutting it off. Only a real view change (S.anim set by route()) animates.
const NAV_MS = 500;
function swapView(html) {
  const app = $("#app"), now = performance.now();
  const old = app.querySelector(":scope > .view:not(.leaving):not(.under)");
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const t = document.createElement("template"); t.innerHTML = html;
  if (S.anim && old && !reduce) {
    app.querySelectorAll(":scope > .leaving").forEach((n) => n.remove());
    old.classList.remove("push", "pop", "dragging"); old.style.transform = ""; old.style.transition = "";
    old.classList.add("leaving", S.anim === "push" ? "outL" : "outR");
    old.inert = true;
    old.removeAttribute("id"); old.querySelectorAll("[id]").forEach((n) => n.removeAttribute("id")); // $("#x") must find the new screen
    [...app.children].forEach((n) => n !== old && n.remove());
    app.insertBefore(t.content, old);
    S.navT = { dir: S.anim, t0: now };
    setTimeout(() => old.remove(), NAV_MS + 50);
    return;
  }
  const running = S.navT && now - S.navT.t0 < NAV_MS ? S.navT : null;
  [...app.children].forEach((n) => (!running || !n.classList.contains("leaving")) && n.remove());
  const v = t.content.firstElementChild;
  if (running && v && v.classList.contains("view")) { v.classList.add(running.dir); v.style.animationDelay = `${-(now - running.t0)}ms`; }
  app.prepend(t.content);
}

// Navigation bar: the material appears once content runs under the bar, and the large title hands over to the
// small centred one as it passes under. Pulling down stretches the title; a half-collapsed title snaps.
let touching = false;
document.addEventListener("touchstart", () => { touching = true; }, { passive: true, capture: true });
document.addEventListener("touchend", () => {   // a release with no momentum still gets its snap
  touching = false; const sc = $("#app > .view:not(.leaving):not(.under) > .scroll"); if (sc && sc._snap) sc.dispatchEvent(new Event("scroll"));
}, { passive: true, capture: true });
document.addEventListener("touchcancel", () => { touching = false; }, { passive: true, capture: true });
function bindNav() {
  const v = $("#app > .view:not(.leaving):not(.under)"), nav = v && v.querySelector(":scope > .nav"), sc = v && v.querySelector(":scope > .scroll");
  if (!nav || !sc) return;
  const lt = sc.querySelector(".lt");
  const upd = (snap) => {
    const y = sc.scrollTop;
    nav.classList.toggle("scrolled", y > 1);
    if (!lt) return;
    nav.classList.toggle("compact", y > lt.offsetHeight - 12);
    lt.style.transform = y < 0 ? `scale(${Math.min(1.1, 1 - y / 700)})` : "";
    if (!snap) return;
    clearTimeout(sc._snap);
    sc._snap = setTimeout(() => {
      const h = lt.offsetHeight, yy = sc.scrollTop;
      if (!touching && yy > 0 && yy < h) sc.scrollTo({ top: yy < h / 2 ? 0 : h, behavior: "smooth" });
    }, 180);
  };
  sc.addEventListener("scroll", () => upd(true), { passive: true });
  upd(false); // sync, so a re-render never flashes the wrong bar state
}
function tabbar() {
  const n = needs().length;
  return `<nav class="tabbar">
    <button class="${S.view === "inbox" ? "on" : ""}" data-go="inbox">${ICON.inbox}Inbox${n ? `<span class="badge">${n}</span>` : ""}</button>
    <button class="${S.view === "chats" ? "on" : ""}" data-go="chats">${ICON.list}Chats</button></nav>`;
}
function strip() {
  if (!S.token) return "";
  if (offline()) {
    const asOf = S.chatsAt ? ` Showing chats as of ${fmtTime(S.chatsAt)}.` : "";
    return `<div class="strip">${ICON.offline}<span><b>Can't reach the Mac.</b> It may be asleep or off the network.${asOf}</span></div>`;
  }
  const hp = S.online && S.health && S.health.problems && S.health.problems.length;
  if (hp && S.view !== "settings") return `<button class="strip warn" data-go="settings">${ICON.pulse}<span><b>Helm may be misreading Claude Code${S.health.version ? " " + esc(S.health.version) : ""}.</b> ${esc(S.health.problems[0].title)}${hp > 1 ? ` and ${hp - 1} more` : ""}. Tap for details.</span></button>`;
  if (S.online && !S.iterm) return `<div class="strip"><span><b>iTerm2 isn't connected.</b> Open iTerm2 on the Mac, and check that its Python API is on.</span></div>`;
  return "";
}
const stale = () => offline();

// ---------------------------------------------------------------- Inbox
function viewInbox() {
  const list = needs();
  const st = strip();
  if (!list.length) {
    const working = S.chats.filter((c) => c.state === "working");
    return `<div class="list-head"><h1 class="title">Needs you</h1></div>${st}
      <div class="scroll" style="display:flex;flex-direction:column">
        <div class="clear"><div class="ok">${ICON.check}</div><h2>Nothing needs you</h2>
        <p>${S.chats.length ? "You'll get a notification when a chat asks a question, needs permission, or finishes." : "No Claude chats are open in iTerm2 right now."}</p></div>
        ${working.length ? `<div class="group">Working now</div><div class="cells">${working.map(rowHtml).join("")}</div>` : ""}
      </div>`;
  }
  const first = list[0], rest = list.slice(1);
  const pn = stale() ? null : panelFor(first);
  const working = S.chats.filter((c) => c.state === "working").length, idle = S.chats.filter((c) => c.state === "idle").length;
  const pulse = S.seenNeed.has(first.id) ? "" : " pulse";
  return `<div class="list-head"><h1 class="title">Needs you</h1>${list.length > 1 ? `<span class="of">1 of ${list.length}</span>` : ""}</div>${st}
    <div class="scroll">
      <article class="task">
        <div class="top"><span class="lamp need${pulse}"></span><span class="proj">${esc(first.project)}</span>${branchChip(first.branch)}</div>
        ${pn ? `${pn.pg ? `<p class="meta">${esc(pn.pg)}</p>` : ""}${pn.title ? `<h3>${esc(pn.title)}</h3>` : ""}<p class="ctx">${esc(chatTitle(first))}</p>${pn.tabs || ""}${pn.body}`
          : `<h3>${esc(first.activity || "Needs you")}</h3><p class="ctx">${esc(chatTitle(first))}</p><p class="meta">Reading the question from the Mac…</p>`}
      </article>
      ${rest.map((c) => `<button class="next" data-chat="${c.id}"><span class="lamp need"></span><span class="t">${esc(c.activity || "Needs you")}</span><span class="proj">${esc(c.project)}</span>${ICON.chev}</button>`).join("")}
      <div class="rest"><div><span class="lamp work"></span><b>${working}</b> working</div><div><span class="lamp idle"></span><b>${idle}</b> idle</div></div>
    </div>
    <div class="answers">${pn ? pn.actions : `<button class="btn answer" data-chat="${first.id}" data-screen="1" ${stale() ? "disabled" : ""}>Answer on the live screen</button>`}
      <button class="textrow center" data-chat="${first.id}">Open the chat</button>
    </div>`;
}

// ---------------------------------------------------------------- Chats
// a list row you can swipe left to reveal Close (closes its iTerm2 tab)
const swipeWrap = (id, inner) => `<div class="swipe${S.swipeOpen === id ? " open" : ""}" data-sw="${esc(id)}"><button class="sw-close" data-act="close-chat" data-id="${esc(id)}" tabindex="-1">${ICON.xmark}Close</button>${inner}</div>`;
function rowHtml(c) {
  const s = stale();
  return swipeWrap(c.id, rowInner(c, s));
}
function rowInner(c, s) {
  return `<button class="row ${c.state === "blocked" ? "need" : ""} ${s ? "stale" : ""}" data-chat="${c.id}">
    <span class="lamp ${lampFor(c, s)}"></span>
    <div class="main"><div class="t"><span>${esc(chatTitle(c))}</span></div>
    <div class="s">${subline(c, s)}${branchChip(c.branch)}</div></div>
    <div class="right">${ring(c.ctx)}<span class="pj">${esc(c.project || "")}</span></div></button>`;
}
const winById = (id) => (S.windows || []).find((w) => w.id === id) || {};
// a window's name: the label the user gave it, else iTerm2's number
const winName = (id) => { const w = winById(id); return w.label || (w.n ? `Window ${w.n}` : ""); };
// iTerm2 windows in the order the user chose (saved on this phone), new windows after them in iTerm2's order.
function windowOrder(every) {
  const seen = new Map();
  if (every) for (const w of S.windows || []) seen.set(w.id, w);
  for (const c of S.chats) if (c.windowId != null && !seen.has(c.windowId)) seen.set(c.windowId, { ...winById(c.windowId), id: c.windowId, n: c.windowIndex });
  const saved = JSON.parse(localStorage.getItem("helm.winOrder") || "[]");
  const all = [...seen.values()].sort((a, b) => a.n - b.n);
  return [...saved.map((id) => seen.get(id)).filter(Boolean), ...all.filter((w) => !saved.includes(w.id))];
}
function moveWindow(id, d) {
  const ids = windowOrder().map((w) => w.id), i = ids.indexOf(id), j = i + d;
  if (i < 0 || j < 0 || j >= ids.length) return;
  [ids[i], ids[j]] = [ids[j], ids[i]];
  localStorage.setItem("helm.winOrder", JSON.stringify(ids));
  const l = $("#chatlist"); if (l) l.innerHTML = chatList();
}
function chatList() {
  const q = (S.chatQ || "").toLowerCase().trim();
  const match = (c) => !q || [chatTitle(c), c.project, c.activity, c.branch, winName(c.windowId)].some((s) => (s || "").toLowerCase().includes(q));
  // "Needs you" first, then one section per iTerm2 window in its own order, tabs left to right = top to bottom.
  // Blocked chats appear again in their window so each window reads complete.
  const sec = (label, arr) => arr.length ? `<div class="group">${label}</div><div class="cells">${arr.map(rowHtml).join("")}</div>` : "";
  if (!S.chats.length) return `<div class="empty"><div class="eicon">${ICON.list}</div><b>No chats open</b><p>No Claude chats are open in iTerm2. Tap + to start one.</p></div>` + termGroup();
  const shown = S.chats.filter(match);
  const wins = windowOrder();
  const byTab = (a, b) => (a.tabIndex ?? 1e9) - (b.tabIndex ?? 1e9);
  const name = (w) => w.label || (wins.length === 1 ? "Tabs" : `Window ${w.n}`);
  const head = (w, i) => `<span class="wname">${esc(name(w))}</span>${q ? "" : `<button class="wren" data-act="win-label" data-w="${esc(w.id)}" aria-label="Name this window">${ICON.pencil}</button>`}` + (wins.length === 1 ? "" : `${q ? "" : `<span class="wmove">
      <button data-act="win-move" data-w="${esc(w.id)}" data-d="-1" ${i === 0 ? "disabled" : ""} aria-label="Move ${esc(name(w))} up">${ICON.chevup}</button>
      <button data-act="win-move" data-w="${esc(w.id)}" data-d="1" ${i === wins.length - 1 ? "disabled" : ""} aria-label="Move ${esc(name(w))} down">${ICON.down}</button></span>`}`);
  const body = sec("Needs you", shown.filter((c) => c.state === "blocked"))
    + wins.map((w, i) => sec(head(w, i), shown.filter((c) => c.windowId === w.id).sort(byTab))).join("")
    + sec("Other", shown.filter((c) => c.windowIndex == null).sort(byTab));
  return (body || `<div class="empty"><b>No results</b><p>No chat matches "${esc(S.chatQ)}".</p></div>`) + (q ? "" : termGroup());
}
function viewChats() {
  const acct = S.account && S.account.active;
  return `<header class="nav">
      <div class="lead">${acct ? `<button class="gb cap" data-go="accounts" aria-label="Accounts, ${esc(acct)} in use"><span class="av">${esc(acct[0])}</span>${esc(acct)}</button>` : ""}</div>
      <div class="ct">Chats</div>
      <div class="trail"><div class="gbg"><button class="gb" data-go="new" aria-label="New chat">${ICON.plus}</button><button class="gb" data-go="settings" aria-label="Settings">${ICON.gear}</button></div></div>
    </header>
    <div class="scroll">
      <div class="lthead"><h1 class="lt">Chats</h1><div class="pills">${awakePill()}${battPill()}</div></div>
      <div class="search">${ICON.search}<input id="chatq" type="search" placeholder="Search chats" value="${esc(S.chatQ || "")}" autocorrect="off" autocapitalize="off" spellcheck="false">${S.chatQ ? `<button class="hit" data-act="clear-chatq" aria-label="Clear">✕</button>` : ""}</div>
      ${strip()}${pushStrip()}
      <div id="chatlist">${chatList()}</div>
    </div>`;
}
// ---------------------------------------------------------------- Mac battery
const fmtLeft = (m) => m ? `${Math.floor(m / 60)}:${String(m % 60).padStart(2, "0")}` : "";
// draining: on battery, or on a charger too weak to keep up (older bridges don't send it)
const battDrain = (b) => b.draining ?? (!b.power && !b.charging);
// plugged in and not losing charge: the bolt shows for this, also when full ("charged") or paused, as on an iPhone
const battPlugged = (b) => b.charging || (b.power && !battDrain(b));
const battLow = (b) => battDrain(b) && b.pct <= 10;
const battService = (b) => b.condition && b.condition !== "Normal";
function battIcon(b) {
  const w = Math.max(1.5, 17 * Math.min(100, b.pct) / 100);
  return `<svg class="icon batt-i" viewBox="0 0 26 14"><rect x=".75" y=".75" width="21.5" height="12.5" rx="3.5" fill="none"/><path d="M24.5 5v4" /><rect class="lvl" x="3" y="3" width="${w.toFixed(1)}" height="8" rx="1.6" stroke="none"/>${battPlugged(b) ? `<path class="bolt" d="M12.6 2.2 8.4 7.6h3.4l-1 4.2 4.2-5.4h-3.4z"/>` : ""}</svg>`;
}
// what the battery is doing, for VoiceOver: the pill shows only the percentage, the sheet has the time left
const battDoing = (b) => b.charging ? "charging" : battDrain(b) ? (b.power ? "draining" : "") : b.power ? "on power" : "";
function battPill() {
  const b = S.battery;
  if (!b) return "";
  const old = stale();
  const spoken = old ? "" : battDoing(b);
  const cls = [old && "stale", battLow(b) && "low", battPlugged(b) && "chg"].filter(Boolean).join(" ");
  const svc = battService(b);
  return `<button class="batt ${cls}" data-act="battery" aria-label="Mac battery ${b.pct}%${spoken ? ", " + esc(spoken) : ""}${old ? ", last known" : ""}${svc ? ", battery needs service" : ""}">${battIcon(b)}<span><b>${b.pct}%</b></span>${svc ? `<span class="bdot"></span>` : ""}</button>`;
}
function battSheet() {
  const b = S.battery;
  if (!b) { modal(""); return; }
  const now = b.charging ? (b.left ? `Charging, full in ${fmtLeft(b.left)}` : "Charging")
    : b.power && !battDrain(b) ? (b.state === "charged" ? "Charged, on power" : "On power, not charging")
    : b.power ? `Draining: the charger can't keep up${b.left ? `, about ${fmtLeft(b.left)} left` : ""}`
    : b.left ? `About ${fmtLeft(b.left)} left` : "";
  const cell = (k, v) => `<div class="cell noicon"><span class="main">${k}</span><span class="val">${v}</span></div>`;
  const rows = (b.max != null ? cell("Maximum capacity", `${b.max}%`) : "") + (b.condition ? cell("Condition", esc(b.condition)) : "") + (b.cycles != null ? cell("Charge cycles", b.cycles) : "");
  const health = rows ? `<div class="group sheetgroup">Battery health</div><div class="cells bcells">${rows}</div>${battService(b) ? `<p class="foot-note bnote warn">macOS says this battery needs service.</p>` : ""}` : "";
  modal(`<h2>Mac battery</h2>
    <div class="battbig ${battLow(b) ? "low" : battPlugged(b) ? "chg" : ""}">${battIcon(b)}<b>${b.pct}%</b></div>
    ${now || stale() ? `<p class="meta center">${esc(now)}${stale() ? `${now ? " · " : ""}as of ${esc(fmtTime(S.chatsAt))}` : ""}</p>` : ""}
    ${health}
    <p class="foot-note bnote">You'll get a notification when the battery is draining and drops to 10%, and again at 2%.</p>
    <button class="btn line" data-act="close-modal">Done</button>`);
}
// ---------------------------------------------------------------- Keep the Mac awake
const AWAKE_FOR = [[30, "30 min"], [60, "1 hour"], [120, "2 hours"], [240, "4 hours"], [480, "8 hours"]];
const awakeSig = () => JSON.stringify([S.awake, stale()]);
const awakeRefresh = () => { if ($("#modal .awk") && awakeSig() !== S.awkSig) awakeSheet(); };
const awakeFailed = (a) => a.on && a.ok === false;   // asked for, but not running on the Mac
// "3:40 AM", with the day when it isn't today
function awakeUntil(a) {
  const d = new Date(a.until * 1000);
  return (d.toDateString() === new Date().toDateString() ? "" : d.toLocaleDateString([], { weekday: "short" }) + " ") + fmtTime(d);
}
function awakePill() {
  const a = S.awake;
  if (!a) return "";
  const old = stale(), on = a.on && !old, bad = on && awakeFailed(a);
  if (bad) return `<button class="batt awake low" data-act="awake" aria-label="Keep the Mac awake, not working">${ICON.awake}<span><b>Not working</b></span></button>`;
  return `<button class="batt awake ${on ? "on" : ""} ${old ? "stale" : ""}" data-act="awake" aria-label="Keep the Mac awake${old ? "" : on ? (a.until ? ", on until " + esc(awakeUntil(a)) : ", on, no end time") : ", off"}">${ICON.awake}${on ? `<span><b>${a.until ? esc(awakeUntil(a)) : "On"}</b></span>` : ""}</button>`;
}
function awakeSheet() {
  const a = S.awake;
  if (!a) { modal(""); return; }
  S.awkSig = awakeSig();
  const time = $("#awtime")?.value || "";   // keep a time picked but not set yet
  const off = stale() || S.awkBusy ? "disabled" : "";
  const b = S.battery;
  modal(`<div class="awk"><h2>Keep the Mac awake</h2>
    <p>${stale() ? "Not connected to the Mac. It may be asleep." : awakeFailed(a) ? "This isn't working right now, so the Mac may sleep. Helm keeps trying." : a.on ? (a.until ? `On until <b>${esc(awakeUntil(a))}</b>.` : "On until you turn it off.") : "Off. The Mac sleeps on its usual schedule, except while a chat is working."}</p>
    ${a.on ? `<button class="btn deny" data-act="awake-off" ${off}>Turn off</button>` : ""}
    <div class="group sheetgroup">${a.on ? "Change to" : "Keep awake for"}</div>
    <div class="awgrid">${AWAKE_FOR.map(([m, t]) => `<button class="btn line" data-act="awake-on" data-m="${m}" ${off}>${t}</button>`).join("")}<button class="btn line" data-act="awake-on" ${off}>No end</button></div>
    <div class="group sheetgroup">Or until a time</div>
    <div class="awtime"><input id="awtime" class="input" type="time" value="${esc(time)}" aria-label="Keep awake until"><button class="btn" data-act="awake-time" ${off}>Set</button></div>
    ${b && !b.power ? `<p class="foot-note bnote warn">The Mac is on battery (${b.pct}%). Staying awake drains it faster.</p>` : ""}
    <p class="foot-note bnote">The display can still turn off. Closing the lid still puts the Mac to sleep.</p>
    <button class="btn line" data-act="close-modal">Done</button></div>`);
}
async function setAwake(body) {
  if (S.awkBusy) return;
  S.awkBusy = true; awakeSheet();
  try {
    const r = await api("/api/awake", { method: "POST", body: JSON.stringify(body), signal: AbortSignal.timeout(10000) }), d = await r.json().catch(() => ({}));
    if (r.ok) { S.awake = d; if ($("#awtime")) $("#awtime").value = ""; toast(!d.on ? "Keep awake is off" : d.until ? `Awake until ${awakeUntil(d)}` : "Awake until you turn it off"); }
    else toast(d.detail || "That didn't work", true);
  } catch (_) { toast("No answer from the Mac. It may be asleep.", true); }
  S.awkBusy = false;
  if ($("#modal .awk")) awakeSheet();
  if (S.view === "chats") render();
}
// minutes from now to the next time the clock shows hh:mm
function minutesTo(hhmm, now = new Date()) {
  const [h, m] = hhmm.split(":").map(Number), d = new Date(now);
  d.setHours(h, m, 0, 0);
  if (d <= now) d.setDate(d.getDate() + 1);
  return Math.max(1, Math.ceil((d - now) / 60000));
}
// header of a pushed list screen: glass back button, small title that appears once the large one scrolls away
const navBar = (title) => `<header class="nav"><div class="lead"><button class="gb back" data-act="back" aria-label="Back">${ICON.back}</button></div><div class="ct">${title}</div><div class="trail"></div></header>`;

// ---------------------------------------------------------------- Settings
function viewSettings() {
  const push = S.push || "checking";   // what's really set up, not only the phone's permission
  const pv = { on: "On", denied: "Blocked", unsupported: "Not available", lost: "Not working", checking: "…" }[push] || "Off";
  const pfoot = push === "on" ? "On. You'll hear about chats that need you, finish, or stop with an error. If you started the work on the Mac, only once you've stepped away from it."
    : push === "checking" ? "Checking…" : push === "lost" ? "This phone is no longer signed up. Turn them on again."
    : push === "denied" ? "Blocked in this phone's settings. Allow notifications for Helm there." : "Turn these on to hear when a chat needs you.";
  const acct = S.account;
  return `${navBar("Settings")}
    <div class="scroll">
      <h1 class="lt">Settings</h1>
      <div class="group">Notifications</div><div class="cells">
        ${push === "off" || push === "lost"
          ? `<button class="cell action" data-act="push-on"><span class="tile">${ICON.bell}</span><span class="main">Turn on notifications</span><span class="val">${pv}${CHEV}</span></button>`
          : `<div class="cell"><span class="tile">${ICON.bell}</span><span class="main">Notifications</span><span class="val">${pv}</span></div>`}
        <button class="cell" data-act="push-test"><span class="tile">${ICON.paper}</span><span class="main">Send a test notification</span></button></div>
      <p class="foot-note">${pfoot}</p>
      ${healthGroup()}
      <div class="group">Paired devices</div><div class="cells" id="devices"><div class="cell noicon"><span class="main" style="color:var(--mist)">Loading…</span></div></div>
      ${S.acctOn ? `<div class="group">Account</div><div class="cells">
        <button class="cell" data-go="accounts"><span class="tile">${ICON.user}</span><span class="main">Accounts</span><span class="val">${acct ? esc(acct.active) : ""}${CHEV}</span></button></div>
      <p class="foot-note">${acct ? `${esc(acct.active)} is in use. Its sign-in lasts ${Math.floor(acct.daysLeft || 0)} more days.` : "Unknown."}</p>` : ""}
      <div class="group">About</div><div class="cells flat"><button class="cell danger" data-act="unpair">Unpair this phone</button></div>
      <p class="foot-note">Helm runs on your Mac and is reached only through your Tailscale network. It has no servers and no analytics. Claude Code itself still talks to Anthropic as usual, and notifications travel encrypted through your phone maker's push service.</p>
    </div>`;
}
function healthGroup() {
  const h = S.health, ps = (h && h.problems) || [];
  const ver = h && h.version ? `Claude Code ${esc(h.version)}` : "";
  const cells = ps.length
    ? ps.map((p) => `<div class="cell health bad"><span class="tile">${ICON.pulse}</span><div class="main"><div>${esc(p.title)}</div>
        <div class="sub">${esc(p.detail)}</div><div class="sub dim">Noticed ${esc(fmtWhen(p.since * 1000))}${p.where ? " · seen in " + esc(p.where) : ""}${p.version ? " · Claude Code " + esc(p.version) : ""}</div></div></div>`).join("")
    : `<div class="cell"><span class="tile">${ICON.check}</span><span class="main">${S.online ? "All checks passing" : "Not connected to the Mac"}</span><span class="val">${ver}</span></div>`;
  return `<div class="group">Health</div><div class="cells">${cells}</div>
    <p class="foot-note">Helm keeps checking that it can still read Claude Code: chat states, question and permission dialogs, the message box, hooks and transcripts. After a Claude Code update breaks one, you get one notification about it.</p>`;
}
async function loadDevices() {
  const el = $("#devices"); if (!el) return;
  const none = (t) => `<div class="cell noicon"><span class="main" style="color:var(--mist)">${t}</span></div>`;
  try {
    const d = await (await api("/api/devices")).json();
    el.innerHTML = d.devices.map((x) => `<div class="cell"><span class="tile">${ICON.phone}</span>
      <div class="main"><div>${esc(x.name)}</div><div class="sub">Paired ${new Date(x.created * 1000).toLocaleDateString([], { day: "numeric", month: "short", year: "numeric" })}</div></div>
      ${x.id === d.me ? `<span class="val">This phone</span>` : `<button class="linkbtn" data-act="revoke" data-id="${esc(x.id)}">Remove</button>`}</div>`).join("") || none("None");
  } catch (_) { el.innerHTML = none("Can't load while offline."); }
}
async function loadAccount() {
  try { const a = await (await api("/api/account")).json(); S.acctOn = !!a.enabled; S.account = S.acctOn ? a : null; if (S.view === "chats" || S.view === "settings" || S.view === "accounts") render(); } catch (_) {}
}

// ---------------------------------------------------------------- Pairing
function viewPair(err) {
  return `<div class="view"><div class="scroll" style="display:flex;flex-direction:column;justify-content:center;padding:24px">
    <div class="clear" style="flex:none;padding:0 0 24px"><span class="lamp need" style="width:20px;height:20px"></span><h2>Pair this phone</h2>
    <p>On the Mac, in the Helm folder, run<br><code>./helm pair</code><br>then type the code it shows.</p></div>
    <input id="code" class="codein" placeholder="XXXX-XXXX" autocapitalize="characters" autocomplete="one-time-code" spellcheck="false" maxlength="9">
    <button class="btn answer" data-act="pair">Pair</button>
    ${err ? `<p class="meta" style="color:var(--coral);text-align:center;margin-top:12px">${esc(err)}</p>` : ""}
  </div></div>`;
}
async function doPair() {
  const code = $("#code").value;
  const r = await fetch("/api/pair", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ code, name: (/iPhone|iPad|Android/.exec(navigator.userAgent) || ["Phone"])[0] }) });
  if (!r.ok) { $("#app").innerHTML = viewPair("Wrong or expired code. Make a new one on the Mac."); return; }
  S.token = (await r.json()).token; localStorage.setItem("helm.token", S.token);
  connect(); location.replace("#chats"); route();
}

// ---------------------------------------------------------------- Chat view
function renderChat() {
  const c = byId(S.cur) || { id: S.cur, project: "", state: "idle" };
  const app = $("#app");
  const cv = $("#chatview");
  if (!cv || cv.dataset.id !== S.cur || cv.dataset.mode !== S.mode || cv.dataset.online !== String(!offline() && S.iterm)) {
    swapView(`<div class="view ${S.anim || ""}" id="chatview" data-id="${esc(S.cur)}" data-mode="${S.mode}" data-online="${!offline() && S.iterm}">
      <div class="navstack" id="navstack"><header class="chat-top" id="chathead"></header>${strip()}<div id="todos"></div></div>
      ${S.mode === "chat"
        ? `<div class="scroll" id="threadwrap"><div class="thread" id="thread"></div></div><div class="dock" id="dock"></div>`
        : `<div class="termwrap"><div class="term${byId(S.cur) ? " mac" : ""}" id="term"><div class="pane"><div class="tbody" id="tbody">Waiting for the screen…</div></div></div><button class="latest" id="latest" data-scroll="ctrl-end" hidden>Latest ${ICON.pgdn}</button></div>
           <div class="typerow"><input id="rawin" placeholder="${!byId(S.cur) ? "Type a command" : "Type into this chat"}" autocapitalize="off" autocorrect="off" spellcheck="false" enterkeyhint="send"><button class="use" data-act="raw-send">Send</button></div>${keysHtml()}`}
      <div id="sheetwrap"></div>
    </div>`);
    renderChatHead(); syncStack();
    if (S.mode === "chat") { renderDock(); renderThread(true); bindScroll(); } else { S.pan = 0; S.macUp = false; renderScreen(); bindKeys(); }
  } else if (S.mode === "chat") {
    renderDock();
    // The live "working" line at the end of the thread depends on the chat's state and activity.
    const live = `${c.state}|${c.activity || ""}`;
    if (cv.dataset.live !== live) renderThread(true);
  }
  if ($("#chatview")) $("#chatview").dataset.live = `${c.state}|${c.activity || ""}`;
  renderChatHead();
  if (S.mode === "chat") renderTodos();
  syncStack();
  renderSheet();
}
// The header stack floats over the thread (which runs under its blur), so the thread is padded by its height.
// Kept in sync whenever the stack can change height; a thread that sat at the bottom stays at the bottom.
function syncStack() {
  const ns = $("#navstack"), cv = $("#chatview"); if (!ns || !cv) return;
  const h = ns.offsetHeight + "px";
  if (cv.style.getPropertyValue("--stackh") === h) return;
  const w = $("#threadwrap"), atBottom = w && w.scrollHeight - w.scrollTop - w.clientHeight < 4;
  cv.style.setProperty("--stackh", h);
  if (w && atBottom) w.scrollTop = w.scrollHeight;
}
window.addEventListener("resize", () => syncStack());
function renderChatHead() {
  const el = $("#chathead"); if (!el) return;
  const c = byId(S.cur) || {};
  const term = !byId(S.cur) && termById(S.cur);
  const back = `<button class="gb back" data-act="back" aria-label="Back">${ICON.back}</button>`;
  if (term) {
    el.innerHTML = `${back}
      <div class="main"><div class="t">${term.kind === "claude" ? "Starting Claude" : "Terminal"}</div><div class="s"><span>${esc(term.project)}${term.kind === "claude" ? " · opens the chat view once Claude is running" : ""}</span></div></div><span></span>`;
    return;
  }
  const pct = c.ctx != null ? `<span class="pct ${c.ctx >= 90 ? "full" : c.ctx >= 80 ? "high" : ""}">${c.ctx}% context</span>` : "";
  const status = c.laptopTyping ? `<span class="typing">typing on the laptop</span>` : "";
  // The control is built once per screen and then only updated, so its thumb can spring from the
  // previously shown mode to the new one.
  if (!el.querySelector(".seg")) {
    const from = S.segShown || S.mode;
    el.innerHTML = `${back}<div class="main"></div>
      <div class="seg" role="tablist" data-on="${from}"><button role="tab" data-act="mode-chat" aria-label="Chat">${ICON.chat}</button><button role="tab" data-act="mode-screen" aria-label="Screen">${ICON.term}</button></div>`;
  }
  S.segShown = S.mode;
  el.querySelector(".main").innerHTML = `<div class="t">${esc(chatTitle(c))}</div>
      <div class="s"><span>${esc(c.project || "")}</span>${branchChip(c.branch)}${pct}${status || (c.model ? `<span>${esc(c.model)}</span>` : "")}</div>`;
  const sg = el.querySelector(".seg");
  sg.querySelectorAll("button").forEach((b, i) => { const on = (i === 0) === (S.mode === "chat"); b.classList.toggle("on", on); b.setAttribute("aria-selected", on); });
  if (sg.dataset.on !== S.mode) { void sg.offsetWidth; sg.dataset.on = S.mode; }
}

function latestTodos() {
  const evs = S.ev[S.cur] || [];
  for (let i = evs.length - 1; i >= 0; i--) if (evs[i].k === "tool" && evs[i].name === "TodoWrite" && evs[i].input) return evs[i].input.todos || [];
  return null;
}
function renderTodos() {
  const el = $("#todos"); if (!el) return;
  const todos = latestTodos();
  if (!todos || !todos.length || todos.every((t) => t.status === "completed")) { if (el.innerHTML) { el.innerHTML = ""; syncStack(); } return; }
  const done = todos.filter((t) => t.status === "completed").length;
  const now = todos.find((t) => t.status === "in_progress") || todos.find((t) => t.status !== "completed");
  el.innerHTML = `<button class="todos" data-act="todos">${ICON.todo}<b>${esc(now ? (now.activeForm || now.content) : "")}</b><span class="n">${done} of ${todos.length}</span></button>
    ${S.todosOpen ? `<div class="todolist">${todos.map((t) => `<div class="${t.status === "completed" ? "done" : t.status === "in_progress" ? "doing" : ""}">${t.status === "completed" ? "✓" : t.status === "in_progress" ? "›" : "○"} <span>${esc(t.content)}</span></div>`).join("")}</div>` : ""}`;
  syncStack();
}

// thread
function diffCounts(name, input) {
  if (!input) return null;
  const lines = (s) => (s ? String(s).split("\n").length : 0);
  if (name === "Edit") return [lines(input.new_string), lines(input.old_string)];
  if (name === "Write") return [lines(input.content), 0];
  if (name === "MultiEdit" && input.edits) return input.edits.reduce((a, e) => [a[0] + lines(e.new_string), a[1] + lines(e.old_string)], [0, 0]);
  return null;
}
const CD = /^\s*cd\s+("[^"]*"|'[^']*'|\S+)\s*(&&|;|\n)\s*/;   // also strips `cd x;` and `cd x\n`
function toolLabel(e) {
  if (e.name === "Bash") return String(e.summary || "").replace(CD, "");
  if (e.name === "ToolSearch") return String(e.summary || "").replace(/^select:/, "");
  const files = ["Edit", "Write", "MultiEdit", "Read", "NotebookEdit"];
  return files.includes(e.name) ? base(e.summary) || e.summary : e.summary;
}
// tool lines read as icon + plain verb + dim target
const TOOL_UI = { Bash: ["term", "Ran"], Edit: ["pencil", "Edited"], MultiEdit: ["pencil", "Edited"], NotebookEdit: ["pencil", "Edited"],
  Write: ["doc", "Wrote"], Read: ["doc", "Read"], Grep: ["search", "Searched"], Glob: ["search", "Found files"],
  WebFetch: ["globe", "Fetched"], WebSearch: ["globe", "Searched the web"], ToolSearch: ["search", "Loaded tools"] };
function toolHead(e, live) {
  let [ic, verb] = TOOL_UI[e.name] || ["dot", e.name.startsWith("mcp__") ? e.name.split("__")[2] || e.name : e.name];
  if (live && e.name === "Bash") verb = "Running";
  return `<span class="ti">${ICON[ic].replace(' style="width:18px;height:18px"', "")}</span><span class="k">${esc(verb)}</span>`;
}
// your message: pasted-content tags stripped, uploads shown as a chip, long ones clamped with "Show more"
function youHtml(e) {
  let t = String(e.text || ""), att = "";
  t = t.replace(/^@\S*\/\.helm\/uploads\/(\S+)\s*$/gm, (_, f) => { att += `<span class="att">${ICON.image}${/\.(png|jpe?g|heic|gif|webp)$/i.test(f) ? "Photo" : esc(f)}</span>`; return ""; });
  t = t.replace(/<\/?pasted_content[^>]*>/g, "").trim();
  const key = "u" + e.seq, long = t.length > 600 || t.split("\n").length > 12;
  return `<div class="you${long ? " long" : ""}${long && S.open.has(key) ? " open" : ""}"${long ? ` data-open="${key}"` : ""}>${att ? att + "\n" : ""}${esc(t)}</div>`;
}
// what a message's copy button copies: the whole text as written (pasted-content tags and upload lines left out of yours)
function copyText(e) {
  if (e.k !== "user") return String(e.text || "");
  return String(e.text || "").replace(/^@\S*\/\.helm\/uploads\/\S+\s*$/gm, "").replace(/<\/?pasted_content[^>]*>/g, "").trim();
}
// the tick stays for a moment even when a live chat redraws its thread
const copyBtn = (e, mine) => {
  if (!copyText(e)) return "";
  const done = S.copied && S.copied.seq === e.seq && Date.now() - S.copied.at < 1400;
  return `<button class="copy${mine ? " mine" : ""}${done ? " done" : ""}" data-act="copy-msg" data-seq="${e.seq}" aria-label="Copy message">${done ? ICON.check : ICON.copy}</button>`;
};
// Copy inside the tap itself (a hidden text box and the copy command), which works on every browser;
// the clipboard API is only the fallback, since it can wait forever without a real tap.
function copyToClipboard(text) {
  const ta = document.createElement("textarea");
  ta.value = text; ta.setAttribute("readonly", "");
  ta.style.cssText = "position:fixed;top:0;left:0;opacity:0;font-size:16px";
  document.body.appendChild(ta);
  ta.select(); ta.setSelectionRange(0, text.length);
  let ok = false;
  try { ok = document.execCommand("copy"); } catch (_) {}
  ta.remove();
  return ok ? Promise.resolve() : navigator.clipboard.writeText(text);
}
function copyMsg(btn) {
  const e = (S.ev[S.cur] || []).find((x) => String(x.seq) === btn.dataset.seq);
  if (!e) return;
  copyToClipboard(copyText(e)).then(() => {
    S.copied = { seq: e.seq, at: Date.now() };
    const mark = (on) => document.querySelectorAll(`.copy[data-seq="${e.seq}"]`).forEach((x) => { x.classList.toggle("done", on); x.innerHTML = on ? ICON.check : ICON.copy; });
    mark(true); setTimeout(() => mark(false), 1400);
  }, () => toast("Couldn't copy; press and hold the text instead", true));
}
function threadHtml(evs, chat) {
  const results = {};
  for (const e of evs) if (e.k === "tool_result" && e.toolUseId) results[e.toolUseId] = e;
  const parts = [];
  let toolRun = [];
  const flushTools = () => { if (toolRun.length) { parts.push(`<div class="tools">${toolRun.join("")}</div>`); toolRun = []; } };
  const lastToolIdx = (() => { for (let i = evs.length - 1; i >= 0; i--) if (evs[i].k === "tool") return i; return -1; })();
  const lastIsLive = chat.state === "working";
  evs.forEach((e, i) => {
    if (e.side) return;
    if (e.k === "tool") {
      if (e.name === "TodoWrite") return;
      const r = results[e.id];
      const open = S.open.has("t" + e.seq);
      if (e.name === "Task" || e.name === "Agent") {
        flushTools();
        parts.push(`<button class="card" data-open="t${e.seq}"><div class="h">${ICON.agents}Agent${r ? "" : lastIsLive ? '<span class="spin"></span>' : ""}</div>${esc(e.summary)}
          ${open && r ? `<div class="tool"><div class="detail">${esc(r.text)}</div></div>` : ""}</button>`);
        return;
      }
      if (e.name === "AskUserQuestion" && e.input && e.input.questions) {
        flushTools();
        const noNum = (q) => String(q);
        const pairs = r ? [...String(r.text).matchAll(/"([^"]+)"="([^"]*)"/g)].map((m) => [noNum(m[1]), m[2]]) : [];
        parts.push(`<div class="card"><div class="h">${r ? ICON.check.replace('class="icon"', 'class="icon" style="color:var(--sage)"') + "You answered" : "Asked you"}</div>${
          pairs.length ? pairs.map(([q, a]) => `<div class="qa"><div class="q">${esc(q)}</div><div class="a">${esc(a)}</div></div>`).join("")
          : e.input.questions.map((q) => `<div class="qa"><div class="q">${esc(noNum(q.question))}</div></div>`).join("")
            + (r ? `<div class="qa"><div class="q">${esc(r.text.slice(0, 400))}</div></div>` : "")}</div>`);
        return;
      }
      if (e.name === "ExitPlanMode" && e.input) {
        flushTools();
        parts.push(`<button class="card" data-open="t${e.seq}"><div class="h">Plan</div>${open ? `<div class="say">${md(e.input.plan || "")}</div>` : esc(String(e.input.plan || "").split("\n").find((l) => l.trim()) || "Plan")}</button>`);
        return;
      }
      const dc = diffCounts(e.name, e.input);
      const fail = r && r.error;
      const live = !r && lastIsLive && i === lastToolIdx;
      let right = "";
      if (dc) right = `<span class="d"><span class="add">+${dc[0]}</span>${dc[1] ? ` <span class="del">−${dc[1]}</span>` : ""}</span>`;
      if (fail) right = `<span class="d del">failed</span>`;
      if (live) right = `<span class="spin"></span>`;
      let detail = "";
      if (open) {
        if (e.input && (e.name === "Edit" || e.name === "MultiEdit")) {
          const edits = e.name === "Edit" ? [e.input] : e.input.edits || [];
          detail = edits.map((x) => String(x.old_string || "").split("\n").map((l) => "- " + l).join("\n") + "\n" + String(x.new_string || "").split("\n").map((l) => "+ " + l).join("\n")).join("\n\n");
        } else detail = (e.name === "Bash" ? "$ " + e.summary + "\n" : "") + (r ? r.text : "");
      } else if (fail) detail = (r.text || "").split("\n").filter(Boolean).slice(-2).join("\n");
      toolRun.push(`<button class="tool ${fail ? "fail" : ""} ${live ? "live" : ""}" data-open="t${e.seq}">${toolHead(e, live)}<span class="v">${esc(toolLabel(e))}</span>${right}${detail ? `<div class="detail">${esc(detail)}</div>` : ""}</button>`);
      return;
    }
    if (e.k === "tool_result") return;
    flushTools();
    if (e.k === "user") parts.push(youHtml(e) + copyBtn(e, true));
    else if (e.k === "user_image") parts.push(`<div class="you"><span class="att">${ICON.image}Photo</span></div>`);
    else if (e.k === "command") {
      const name = (e.text.match(/<command-name>([^<]*)<\/command-name>/) || [])[1];
      const args = (e.text.match(/<command-args>([^<]*)<\/command-args>/) || [])[1];
      const out = (e.text.match(/<local-command-stdout>([\s\S]*?)<\/local-command-stdout>/) || [])[1];
      if (name) parts.push(`<div class="you cmdmsg">${esc(name)}${args ? " " + esc(args) : ""}</div>`);
      else if (out && out.trim()) {
        const key = "c" + e.seq, open = S.open.has(key), body = out.trim();
        parts.push(`<button class="tool" data-open="${key}"><span class="ti">${ICON.term}</span><span class="k">Output</span><span class="v">${esc(body.split("\n")[0])}</span><div class="detail">${esc(open ? body : body.split("\n").slice(0, 6).join("\n"))}</div></button>`);
      }
    } else if (e.k === "assistant") parts.push(`<div class="say">${md(e.text)}</div>` + copyBtn(e, false));
    else if (e.k === "thinking") {
      const key = "k" + e.seq, open = S.open.has(key);
      parts.push(`<button class="thinking" data-open="${key}">${open ? ICON.down : ICON.chev.replace('class="icon"', 'class="icon" style="width:16px;height:16px"')}Thinking</button>${open ? `<div class="thinking-body">${esc(e.text)}</div>` : ""}`);
    } else if (e.k === "turn_done") parts.push(`<div class="turn-end">${ICON.check}Worked for ${fmtDur(e.ms)}, done at ${fmtTime(e.ts)}</div>`);
    else if (e.k === "recap") parts.push(`<div class="card recapcard"><div class="h">Recap</div>${esc(e.text)}</div>`);
    else if (e.k === "compact") parts.push(`<div class="divider-note">Conversation compacted</div>`);
    else if (e.k === "note") parts.push(`<div class="divider-note">${esc(e.text)}</div>`);
  });
  flushTools();
  if (chat.state === "working") parts.push(`<div class="working"><span class="w">Working…</span>${chat.activity ? `<span class="a">${esc(chat.activity)}</span>` : ""}</div>`);
  return parts.join("");
}
function renderThread(stick, keepTop) {
  const wrap = $("#threadwrap"), el = $("#thread"); if (!el) return;
  const atBottom = wrap.scrollHeight - wrap.scrollTop - wrap.clientHeight < 120;
  const oldH = wrap.scrollHeight, oldTop = wrap.scrollTop;
  const evs = S.ev[S.cur];
  const c = byId(S.cur) || {};
  el.innerHTML = (S.more[S.cur] ? `<button class="btn small line loadmore" data-act="more">Show earlier</button>` : "") +
    (evs ? threadHtml(evs, c) || `<div class="empty">No messages yet.</div>` : `<div class="empty">Loading…</div>`);
  if (keepTop) wrap.scrollTop = wrap.scrollHeight - oldH + oldTop;
  else if (stick && (atBottom || !S.didScroll)) { wrap.scrollTop = wrap.scrollHeight; S.didScroll = !!evs; }
  renderTodos();
  const r = $("#recapbtn"); if (r) renderDock();
}
function bindScroll() {
  S.didScroll = false;
  const wrap = $("#threadwrap");
  wrap.addEventListener("scroll", () => {
    if (wrap.scrollTop < 60 && S.more[S.cur] && !S.loadingMore) loadMore();
  }, { passive: true });
}
function loadMore() {
  const evs = S.ev[S.cur]; if (!evs || !evs.length) return;
  S.loadingMore = true; send({ t: "more", id: S.cur, before: evs[0].seq });
}

// dock
function latestRecap() {
  const evs = S.ev[S.cur] || [];
  for (let i = evs.length - 1; i >= 0; i--) if (evs[i].k === "recap") return evs[i].text;
  return null;
}
function renderDock() {
  const el = $("#dock"); if (!el) return;
  const c = byId(S.cur) || {};
  const field = $("#msg");
  const draft = field ? field.value : (sessionStorage.getItem("draft:" + S.cur) || "");
  const hadFocus = field && document.activeElement === field;
  const recap = latestRecap();
  const mode = MODES[c.mode] || (c.mode ? c.mode : null);
  const macDraft = S.screen[S.cur] && S.screen[S.cur].draft;
  const sugg = S.screen[S.cur] && S.screen[S.cur].suggestion;
  const working = c.state === "working", armed = Date.now() - S.stopArmed < 2500;
  el.innerHTML = `${needBar(c)}${c.laptopTyping ? `<div class="laptop">${ICON.laptop}Someone is typing on the laptop in this chat</div>` : ""}
    ${macDraft ? `<div class="laptop" style="color:var(--mist)">${ICON.laptop}<span style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap">Typed on the Mac: ${esc(macDraft)}</span></div>` : ""}
    <div id="slash"></div>
    ${queuedHtml()}${sugg && !draft ? `<button class="suggrow" data-act="use-sugg"><span class="sugg">${esc(sugg)}</span></button>` : ""}
    ${recap && S.recapOpen ? `<button id="recapbtn" class="recap open" data-act="recap"><b>Recap</b><span>${esc(recap)}</span></button>` : ""}
    <div class="composer${working ? " working" : ""}">
      <textarea id="msg" class="field" rows="1" placeholder="Message, or / for commands" enterkeyhint="enter" autocapitalize="sentences"></textarea>
      <div class="bar">
        <button class="rb" data-act="attach" aria-label="Attach a photo or file">${ICON.plus}</button><input type="file" id="filein" multiple hidden>
        ${mode ? `<button class="pillbtn" data-act="mode-menu" ${c.state === "blocked" ? "disabled" : ""}>${esc(mode)}${ICON.down}</button>` : ""}
        ${recap && !S.recapOpen ? `<button id="recapbtn" class="pillbtn" data-act="recap">Recap</button>` : ""}
        <span class="grow"></span>
        <button class="rb send" data-act="send" id="sendbtn" aria-label="Send">${ICON.send}</button>
        ${working ? `<button class="rb stopbtn${armed ? " armed" : ""}" data-act="stop" aria-label="Stop Claude"><i></i>${armed ? "Tap to stop" : ""}</button>` : ""}
      </div></div>`;
  const f = $("#msg"); f.value = draft; grow(f); renderSlash();
  $("#filein").addEventListener("change", (e) => uploadFiles([...e.target.files]));
  f.addEventListener("input", () => { grow(f); sessionStorage.setItem("draft:" + S.cur, f.value); renderSlash(); });
  if (hadFocus) { f.focus(); f.setSelectionRange(f.value.length, f.value.length); }
}
function grow(f) { f.style.height = "auto"; f.style.height = Math.min(f.scrollHeight, 168) + "px"; }

// slash autocomplete
async function loadCommands(id) {
  try { const d = await (await api("/api/commands?chat=" + encodeURIComponent(id))).json(); S.cmds[id] = d.commands || []; } catch (_) {}
}
function renderSlash() {
  const el = $("#slash"), f = $("#msg"); if (!el || !f) return;
  const v = f.value;
  if (!v.startsWith("/") || /\s/.test(v)) { el.innerHTML = ""; return; }
  const q = v.slice(1).toLowerCase();
  const all = S.cmds[S.cur] || [];
  const hit = (c) => c.name.toLowerCase().startsWith(q) || (c.aliases || []).some((a) => a.startsWith(q));
  const contains = (c) => !hit(c) && c.name.toLowerCase().includes(q);
  const list = [...all.filter(hit), ...(q.length > 1 ? all.filter(contains) : [])].slice(0, 30);
  if (!list.length) { el.innerHTML = ""; return; }
  el.innerHTML = `<div class="slash">${list.map((c) => {
    const tag = c.panel ? "opens Screen" : c.kind !== "built-in" ? c.kind : (c.aliases || []).length ? "/" + c.aliases[0] : "";
    return `<button data-cmd="${esc(c.name)}"><span class="nm">/${esc(c.name)}</span><span class="ds">${esc(c.desc)}</span>${tag ? `<span class="tag">${esc(tag)}</span>` : ""}</button>`;
  }).join("")}</div>`;
}

function doSend(opts) {
  const f = $("#msg"); if (!f) return;
  const text = opts ? S.lastSend.text : f.value;
  if (!text.trim()) return;
  const req = ++S.req;
  const msg = { t: "send", req, id: S.cur, text, force: !!(opts && opts.force) || !!(S.lastSend && opts && S.lastSend.force),
    draft: (opts && opts.draft) || (opts && S.lastSend && S.lastSend.draft) || undefined };
  S.lastSend = msg;
  const btn = $("#sendbtn"); if (btn) btn.innerHTML = '<span class="spin"></span>';
  S.pending[req] = { done: (m) => {
    const b = $("#sendbtn"); if (b) b.innerHTML = ICON.send;
    if (m.ok) {
      const g = $("#msg"); if (g && g.value === text) { g.value = ""; grow(g); }
      sessionStorage.removeItem("draft:" + S.cur); renderSlash();
      const name = text.trim().startsWith("/") ? text.trim().slice(1).split(/\s/)[0] : null;
      const cmd = name && (S.cmds[S.cur] || []).find((c) => c.name === name || (c.aliases || []).includes(name));
      if (cmd && cmd.panel) { toast(`/${name} opens a panel. Showing the live screen.`); S.mode = "screen"; go("chat", S.cur); }
    }
  } };
  if (!send(msg)) { delete S.pending[req]; if (btn) btn.innerHTML = ICON.send; toast("Not connected to the Mac. Your message is kept in the box.", true); }
}

// ---------------------------------------------------------------- Screen view
function keysHtml() {
  return `<div class="keys" id="keys">
    <button class="hold" id="holdc"><i></i><span style="position:relative">Hold for Ctrl-C</span></button>${byId(S.cur) ? `<button class="pg" data-scroll="pgup" aria-label="Scroll up half a screen">${ICON.pgup}</button><button class="pg" data-scroll="pgdn" aria-label="Scroll down half a screen">${ICON.pgdn}</button>` : ""}<button class="fitkey" data-act="fit">${S.fit ? "Actual size" : "Fit width"}</button>
    <button data-k="esc">Esc</button><button data-k="tab">Tab</button><button data-k="stab">⇧Tab</button><button data-k="1">1</button><button data-k="2">2</button><button data-k="3">3</button>
    <button class="left" data-k="left">←</button><button class="up" data-k="up">↑</button><button class="down" data-k="down">↓</button><button class="right" data-k="right">→</button>
    <button class="enter" data-k="enter">Enter</button></div>`;
}
// The Mac's screen is taller than the space here at actual size. It is held at its bottom by layout, never by a
// scroll position: iOS drops a position set on a box that can't scroll up and down as soon as you swipe it sideways.
// S.pan = how far up from the bottom it is moved, in px.
const panMax = () => Math.max(0, $("#tbody").offsetHeight - $("#term").clientHeight);
function setPan(px, glide) {
  const b = $("#tbody"); if (!b) return;
  S.pan = Math.max(0, Math.min(panMax(), px));
  b.style.transition = glide ? "transform .3s cubic-bezier(.2,.8,.3,1)" : "";
  b.style.transform = S.pan ? `translateY(${S.pan}px)` : "";
  const lb = $("#latest"); if (lb) lb.hidden = !(S.macUp || S.pan > 8);
}
// Moves by px (down = towards older lines) within the part that doesn't fit; returns what is left for the Mac.
function panBy(px, glide) {
  const take = px > 0 ? Math.min(px, panMax() - S.pan) : Math.max(px, -S.pan);
  if (take) setPan(S.pan + take, glide);
  return px - take;
}
function renderScreen() {
  const el = $("#term"), box = $("#tbody"); if (!el || !box) return;
  const s = S.screen[S.cur];
  if (!s) { box.textContent = !offline() ? "Waiting for the screen…" : "The live screen needs a connection to the Mac."; return; }
  const lines = s.lines.map((ln, i) => {
    const ranges = (s.faint && s.faint[i]) || [];
    let html = "", pos = 0;
    for (const [a, b] of ranges) { html += esc(ln.slice(pos, a)) + `<span class="f">${esc(ln.slice(a, b))}</span>`; pos = b; }
    return (html + esc(ln.slice(pos))).replace(/\s+$/, "");
  });
  while (lines.length && !lines[lines.length - 1]) lines.pop();
  const mac = el.classList.contains("mac");
  const atBottom = !mac && el.scrollHeight - el.scrollTop - el.clientHeight < 40;
  const atTop = mac && S.pan > 0 && S.pan >= panMax() - 1;
  box.innerHTML = lines.join("\n");
  if (S.fit) {   // measured, because symbols can be wider than a letter
    const pad = 20; el.style.fontSize = "10px";
    el.style.fontSize = Math.min(11.2, Math.floor(1000 * (el.clientWidth - pad) / Math.max(1, box.offsetWidth - pad)) / 100) + "px";
  } else el.style.fontSize = "";
  if (!mac) { if (atBottom) el.scrollTop = el.scrollHeight; return; }
  // Claude Code shows "Jump to bottom" / "N new messages" while its view is scrolled up.
  S.macUp = s.lines.slice(-14).some((l) => /Jump to bottom|new messages?\b/.test(l));
  setPan(atTop ? Infinity : S.pan || 0);
}
function scrollMac(how, n) {
  if (!send({ t: "scroll", req: ++S.req, id: S.cur, how, n })) toast("Not connected to the Mac.", true);
}
// Swipe up/down on the live screen scrolls Claude Code's own view on the Mac (wheel events), so the
// phone shows the whole conversation one screen at a time. The part of that screen that doesn't fit on the phone
// comes first. Sideways swipes still pan a wide screen.
function bindTermSwipe() {
  const el = $("#term"); if (!el || !el.classList.contains("mac")) return;
  let y0 = 0, x0 = 0, lastY = 0, lastT = 0, v = 0, axis = null, acc = 0, timer = null;
  const STEP = 16;   // px of finger travel per wheel notch
  const flush = () => {
    timer = null;
    const n = Math.trunc(acc / STEP); if (!n) return;
    acc -= n * STEP;
    scrollMac(n > 0 ? "wheel-up" : "wheel-down", Math.min(12, Math.abs(n)));
  };
  el.addEventListener("touchstart", (e) => { const t = e.touches[0]; y0 = lastY = t.clientY; x0 = t.clientX; lastT = e.timeStamp; axis = null; acc = 0; v = 0; }, { passive: true });
  el.addEventListener("touchmove", (e) => {
    const t = e.touches[0];
    if (!axis) { const dx = Math.abs(t.clientX - x0), dy = Math.abs(t.clientY - y0); if (dx < 6 && dy < 6) return; axis = dy >= dx ? "y" : "x"; }
    if (axis !== "y") return;
    e.preventDefault();
    const d = t.clientY - lastY; acc += panBy(d);
    v = d / Math.max(1, e.timeStamp - lastT); lastY = t.clientY; lastT = e.timeStamp;
    if (!timer) timer = setTimeout(flush, 50);
  }, { passive: false });
  el.addEventListener("touchend", () => {
    if (axis !== "y") return;
    clearTimeout(timer); flush();
    const extra = Math.min(10, Math.round(Math.abs(panBy(v * 120, true)) / 24));   // a short glide after a flick
    if (extra >= 2) scrollMac(v > 0 ? "wheel-up" : "wheel-down", extra);
  }, { passive: true });
}
// Half-page keys: first the part that doesn't fit, then the Mac's own view.
function pageKey(how) {
  const mac = $("#term").classList.contains("mac"), up = how === "pgup", left = mac ? (up ? panMax() - S.pan : S.pan) : 0;
  if (left) setPan(up ? Infinity : 0, true);
  if (left < 45) scrollMac(how);
}
function bindKeys() {
  bindTermSwipe();
  const tm = $("#term");
  if (tm && tm.classList.contains("mac") && "ResizeObserver" in window) new ResizeObserver(() => { if (S.pan) setPan(S.pan); }).observe(tm);
  const lb = $("#latest"); if (lb) lb.addEventListener("click", () => { setPan(0, true); if (S.macUp) scrollMac("ctrl-end"); });
  const k = $("#keys"); if (!k) return;
  k.addEventListener("click", (e) => {
    const s = e.target.closest("[data-scroll]"); if (s) { pageKey(s.dataset.scroll); return; }
    const b = e.target.closest("[data-k]"); if (!b) return;
    sendKeys([b.dataset.k], true);
  });
  const h = $("#holdc"); let timer = null;
  const start = (e) => { e.preventDefault(); h.classList.add("holding"); timer = setTimeout(() => { h.classList.remove("holding"); sendKeys(["ctrl-c"], true); navigator.vibrate && navigator.vibrate(30); }, 600); };
  const stop = () => { h.classList.remove("holding"); clearTimeout(timer); };
  h.addEventListener("touchstart", start, { passive: false }); h.addEventListener("mousedown", start);
  ["touchend", "touchcancel", "mouseup", "mouseleave"].forEach((ev) => h.addEventListener(ev, stop));
}
function sendKeys(keys, confirm) {
  const req = ++S.req;
  if (!send({ t: "keys", req, id: S.cur, keys, confirm: !!confirm })) toast("Not connected to the Mac.", true);
}

// ---------------------------------------------------------------- push
function b64u(s) { const p = "=".repeat((4 - (s.length % 4)) % 4); return Uint8Array.from(atob((s + p).replace(/-/g, "+").replace(/_/g, "/")), (c) => c.charCodeAt(0)); }
// S.push: "on" = this phone is signed up and the Mac has it; "off" = never allowed; "lost" = allowed, but no sign-up
// (iOS can drop it, and re-adding the app to the Home Screen starts without one); "denied"; "unsupported".
async function pushSignUp() {
  const reg = await navigator.serviceWorker.ready;
  let sub = await reg.pushManager.getSubscription();
  if (!sub) {
    const { key } = await (await fetch("/api/push/key")).json();
    sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64u(key) });
  }
  const r = await api("/api/push/subscribe", { method: "POST", body: JSON.stringify(sub) });
  if (!r.ok) throw new Error("sign-up refused: " + r.status);
}
function setPush(v) {
  if (S.push === v) return;
  S.push = v;
  if (S.view === "chats" || S.view === "settings") { render(); if (S.view === "settings") loadDevices(); }
}
async function pushOn() {
  const perm = await Notification.requestPermission();
  if (perm !== "granted") { toast("Notifications weren't allowed.", true); setPush(perm === "denied" ? "denied" : "off"); return; }
  try { await pushSignUp(); } catch (e) { sendDiag("push: " + e); setPush("lost"); toast("Couldn't turn notifications on. Try again.", true); return; }
  localStorage.removeItem("helm.pushLater");
  setPush("on"); toast("Notifications are on.");
}
// On every connect: check this phone is really signed up, and sign it up again if that got lost.
async function checkPush() {
  if (!("Notification" in window) || !("serviceWorker" in navigator) || !("PushManager" in window)) return setPush("unsupported");
  if (Notification.permission !== "granted") return setPush(Notification.permission === "denied" ? "denied" : "off");
  try { await pushSignUp(); setPush("on"); } catch (e) { sendDiag("push: " + e); setPush("lost"); }
}
function pushStrip() {
  if (offline() || !(S.push === "lost" || (S.push === "off" && !localStorage.getItem("helm.pushLater")))) return "";
  return `<div class="strip pushoff">${ICON.bell}<span><b>${S.push === "lost" ? "Notifications stopped working on this phone." : "Notifications are off on this phone."}</b></span>
    ${S.push === "off" ? `<button class="linkbtn" data-act="push-later">Not now</button>` : ""}<button class="btn quiet" data-act="push-on">Turn on</button></div>`;
}

// ---------------------------------------------------------------- UI bits
let toastTimer;
function toast(text, bad) {
  const t = $("#toast"); t.textContent = text; t.className = "toast" + (bad ? " bad" : ""); t.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => { t.hidden = true; }, 3200);
}
function modal(html) {
  $("#modal").innerHTML = html ? `<div class="dim" data-act="close-modal"></div><section class="sheet"><div class="grab"></div>${html}</section>` : "";
}

// ---------------------------------------------------------------- events
document.addEventListener("click", (e) => {
  const t = e.target.closest("[data-act],[data-go],[data-chat],[data-open],[data-cmd]");
  if (!t) return;
  if (t.dataset.go) { go(t.dataset.go); return; }
  if (t.dataset.chat) { S.mode = t.dataset.screen ? "screen" : "chat"; go("chat", t.dataset.chat); return; }
  if (t.dataset.open) { const k = t.dataset.open; S.open.has(k) ? S.open.delete(k) : S.open.add(k); renderThread(false); return; }
  if (t.dataset.cmd) { const f = $("#msg"); f.value = "/" + t.dataset.cmd + " "; grow(f); f.focus(); sessionStorage.setItem("draft:" + S.cur, f.value); renderSlash(); return; }
  switch (t.dataset.act) {
    case "back": goBack(); break;
    case "mode-chat": S.mode = "chat"; go("chat", S.cur, true); break;
    case "mode-screen": S.mode = "screen"; go("chat", S.cur, true); break;
    case "send": doSend(null); break;
    case "force-send": modal(""); doSend({ force: true }); break;
    case "send-stash": modal(""); doSend({ draft: "stash" }); break;
    case "send-append": modal(""); doSend({ draft: "append" }); break;
    case "answer-screen": modal(""); S.mode = "screen"; go("chat", S.cur); break;
    case "close-modal": S.pickFor = null; modal(""); break;
    case "win-move": moveWindow(t.dataset.w, +t.dataset.d); break;
    case "clear-chatq": S.chatQ = ""; render(); break;
    case "raw-send": rawSend(); break;
    case "new-chat": openProject(t.dataset.id); break;
    case "new-term": pickWindow({ terminal: true }); break;
    case "new-in": { const body = S.pickFor; S.pickFor = null; modal(""); if (body) { localStorage.setItem("helm.lastWin", t.dataset.w); const { title, ...req } = body; newChat({ ...req, window: t.dataset.w }); } break; }
    case "win-label": labelWindow(t.dataset.w); break;
    case "win-label-go": saveWindowLabel(t.dataset.w); break;
    case "win-label-back": modal(""); if (S.pickFor) pickWindow(S.pickFor); break;
    case "copy-msg": copyMsg(t); break;
    case "close-chat": closeChat(t.dataset.id); break;
    case "battery": battSheet(); break;
    case "awake": awakeSheet(); break;
    case "awake-on": setAwake(t.dataset.m ? { on: true, minutes: +t.dataset.m } : { on: true, minutes: null }); break;
    case "awake-off": setAwake({ on: false }); break;
    case "awake-time": { const v = $("#awtime").value; if (v) setAwake({ on: true, minutes: minutesTo(v) }); else toast("Pick a time first", true); break; }
    case "close-chat-go": closeChatGo(t.dataset.id); break;
    case "new-fresh": { const body = S.pickFor; modal(""); if (body) pickWindow({ project: body.project }); break; }
    case "resume-chat": { const body = S.pickFor; modal(""); if (body) pickWindow({ project: body.project, resume: t.dataset.sid, title: t.dataset.title }); break; }
    case "acct-switch": acctSwitch(t.dataset.label, false); break;
    case "acct-force": modal(""); acctSwitch(t.dataset.label, true); break;
    case "acct-renew": acctLogin(t.dataset.label); break;
    case "acct-renew-go": modal(""); acctLogin(t.dataset.label); break;
    case "acct-save": modal(`<h2>Save this login</h2><p>A short name for ${esc((S.account || {}).email || "it")}, like home or work.</p><input id="acctname" class="input" maxlength="24" autocapitalize="characters" autocorrect="off"><button class="btn go" data-act="acct-save-go">Save</button><button class="btn line" data-act="close-modal">Cancel</button>`); setTimeout(() => $("#acctname") && $("#acctname").focus(), 50); break;
    case "acct-save-go": { const n = ($("#acctname").value || "").trim(); if (n) { modal(""); acctSave(n); } break; }
    case "acct-add": modal(`<h2>Add an account</h2><p>A short name for it, like home or work.</p><input id="acctname" class="input" maxlength="24" autocapitalize="characters" autocorrect="off"><button class="btn go" data-act="acct-add-go">Continue</button><button class="btn line" data-act="close-modal">Cancel</button>`); setTimeout(() => $("#acctname") && $("#acctname").focus(), 50); break;
    case "acct-add-go": { const n = ($("#acctname").value || "").trim(); if (n) { modal(""); acctLogin(n); } break; }
    case "acct-copy": navigator.clipboard.writeText(S.accounts.login.url).then(() => toast("Link copied"), () => toast("Couldn't copy; press and hold the link instead", true)); break;
    case "acct-open": window.open(S.accounts.login.url, "_blank", "noopener"); break;
    case "acct-code": acctCode(); break;
    case "acct-cancel": api("/api/accounts/login/cancel", { method: "POST" }).then(loadAccounts); break;
    case "acct-done": S.accounts.login = null; loadAccounts(); break;
    case "attach": $("#filein") && $("#filein").click(); break;
    case "mode-menu": modeMenu(); break;
    case "set-mode": setMode(t.dataset.mode); break;
    case "use-sugg": { const f = $("#msg"), s = S.screen[S.cur] && S.screen[S.cur].suggestion; if (f && s) { f.value = s; grow(f); sessionStorage.setItem("draft:" + S.cur, s); renderDock(); $("#msg").focus(); } break; }
    case "stop":
      if (Date.now() - S.stopArmed < 2500) { S.stopArmed = 0; sendKeys(["esc"], false); toast("Stopping…"); }
      else { S.stopArmed = Date.now(); setTimeout(renderDock, 2600); }
      renderDock(); break;
    case "fit": S.fit = !S.fit; localStorage.setItem("helm.fit", S.fit ? "1" : ""); t.textContent = S.fit ? "Actual size" : "Fit width"; S.pan = 0; renderScreen(); setTimeout(() => sendDiag("fit+4s"), 4000); break;
    case "todos": S.todosOpen = !S.todosOpen; renderTodos(); break;
    case "recap": S.recapOpen = !S.recapOpen; renderDock(); break;
    case "more": loadMore(); break;
    case "pair": doPair(); break;
    case "push-on": pushOn(); break;
    case "push-later": localStorage.setItem("helm.pushLater", "1"); render(); break;
    case "push-test": api("/api/push/test", { method: "POST" }).then((r) => toast(r.ok ? "Sent. It should arrive in a few seconds." : r.status === 409 ? "Turn on notifications first." : "Couldn't send.", !r.ok)); break;
    case "revoke": api("/api/devices/revoke", { method: "POST", body: JSON.stringify({ id: t.dataset.id }) }).then(loadDevices); break;
    case "unpair": modal(`<h2>Unpair this phone?</h2><p>You'll need a new code from the Mac to pair it again.</p><button class="btn deny" data-act="unpair-yes">Unpair</button><button class="btn line" data-act="close-modal">Cancel</button>`); break;
    case "unpair-yes": api("/api/devices").then((r) => r.json()).then((d) => api("/api/devices/revoke", { method: "POST", body: JSON.stringify({ id: d.me }) })).finally(() => { modal(""); localStorage.removeItem("helm.token"); S.token = null; if (S.ws) S.ws.close(); go("pair"); route(); }); break;
    case "account": go("accounts"); break;
  }
});
document.addEventListener("keydown", (e) => { if (e.target.id === "code" && e.key === "Enter") doPair(); });

// Swipe a chat row left to reveal Close, like iOS Mail. One row open at a time; touching anywhere else shuts it.
const RS = { on: false, live: false, x: 0, y: 0, dx: 0, el: null, swallowUntil: 0 };
const RS_W = 88;
function shutSwipe() {
  if (!S.swipeOpen) return false;
  S.swipeOpen = null;
  document.querySelectorAll(".swipe.open").forEach((x) => x.classList.remove("open"));
  return true;
}
document.addEventListener("touchstart", (e) => {
  const sw = e.target.closest("#chatlist .swipe");
  RS.on = false;
  if (S.swipeOpen && !e.target.closest(".sw-close")) {
    // a touch elsewhere only closes the open row (and isn't a tap on what's under it)
    if (shutSwipe()) { RS.swallowUntil = Date.now() + 600; if (!sw || sw.dataset.sw !== S.swipeOpen) return; }
  }
  if (!sw || e.touches.length !== 1) return;
  const t = e.touches[0];
  Object.assign(RS, { on: true, live: false, x: t.clientX, y: t.clientY, dx: 0, el: sw, base: sw.classList.contains("open") ? -RS_W : 0 });
}, { passive: true });
document.addEventListener("touchmove", (e) => {
  if (!RS.on) return;
  const t = e.touches[0], dx = t.clientX - RS.x, dy = t.clientY - RS.y;
  if (!RS.live) {
    if (Math.abs(dy) > 10 && Math.abs(dy) > Math.abs(dx)) { RS.on = false; return; }
    if (Math.abs(dx) < 10) return;
    RS.live = true; RS.el.classList.add("drag");
  }
  e.preventDefault();
  RS.dx = dx;
  const x = Math.min(0, Math.max(-RS_W * 1.4, RS.base + dx));
  RS.el.querySelector(".row").style.transform = `translateX(${x}px)`;
}, { passive: false });
function endRowSwipe() {
  if (!RS.on) return; RS.on = false;
  if (!RS.live) return;
  RS.live = false; RS.swallowUntil = Date.now() + 400;
  const el = RS.el, open = RS.base + RS.dx < -RS_W / 2;
  el.classList.remove("drag"); el.querySelector(".row").style.transform = "";
  shutSwipe();
  if (open) { S.swipeOpen = el.dataset.sw; el.classList.add("open"); }
  if (S.renderLater) { S.renderLater = false; setTimeout(render, 260); }
}
document.addEventListener("touchend", endRowSwipe, { passive: true });
document.addEventListener("touchcancel", endRowSwipe, { passive: true });
// the tap that ends a swipe, or that shuts an open row, must not open a chat
document.addEventListener("click", (e) => {
  if (Date.now() < RS.swallowUntil && !e.target.closest(".sw-close")) { e.stopPropagation(); e.preventDefault(); }
}, true);
function closeChat(id) {
  const c = byId(id), term = !c && termById(id);
  const name = c ? chatTitle(c) : term ? (term.kind === "claude" ? "Starting Claude" : "Terminal") : "this tab";
  const warn = c && c.state === "working" ? "<p><b>It's working right now.</b> Closing stops it in the middle of its turn.</p>"
    : c && c.state === "blocked" ? "<p><b>It's waiting for you.</b> Closing ends it without an answer.</p>" : "";
  modal(`<h2>Close “${esc(name)}”?</h2>${warn}<p>Its iTerm2 tab on the Mac closes and Claude stops.${c ? " The conversation is kept: you can pick it up again from New chat, under its project." : ""}</p>
    <button class="btn deny" data-act="close-chat-go" data-id="${esc(id)}">Close tab</button><button class="btn line" data-act="close-modal">Cancel</button>`);
}
async function closeChatGo(id) {
  modal(""); shutSwipe();
  try {
    const r = await api("/api/close", { method: "POST", body: JSON.stringify({ id }) });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || "Couldn't close it");
    S.chats = S.chats.filter((c) => c.id !== id); S.terminals = (S.terminals || []).filter((x) => x.id !== id);
    render(); toast("Closed");
  } catch (err) { toast(err.message, true); }
}

// swipe from the left edge = back, following the finger like iOS (the screen underneath is the one Back goes to)
function upView() { return { chat: "chats", new: "chats", settings: "chats", accounts: S.cameFrom === "settings" ? "settings" : "chats" }[S.view] || "chats"; }
function viewHtml(v) { return v === "settings" ? viewSettings() : viewChats(); }
const SW = { x: 0, y: 0, on: false, live: false, t: 0, lastX: 0, lastT: 0 };
document.addEventListener("touchstart", (e) => {
  const t = e.touches[0];
  SW.on = e.touches.length === 1 && t.clientX < 28 && S.view !== "chats" && S.view !== "pair" && !$("#sheetwrap .sheet") && !$("#modal .sheet");
  SW.live = false; SW.x = SW.lastX = t.clientX; SW.y = t.clientY; SW.t = SW.lastT = e.timeStamp;
}, { passive: true });
document.addEventListener("touchmove", (e) => {
  if (!SW.on) return;
  const t = e.touches[0], dx = t.clientX - SW.x, dy = t.clientY - SW.y;
  if (!SW.live) {
    if (Math.abs(dy) > 12 && Math.abs(dy) > dx) { SW.on = false; return; }
    if (dx < 10) return;
    const cur = $("#app > .view:not(.leaving):not(.under)"); if (!cur) { SW.on = false; return; }
    SW.live = true;
    if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
    const under = document.createElement("div");
    under.className = "view under"; under.innerHTML = viewHtml(upView());
    $("#app").insertBefore(under, cur); cur.classList.remove("push", "pop"); cur.classList.add("dragging");
  }
  e.preventDefault();
  const w = innerWidth, x = Math.max(0, dx), f = Math.min(1, x / w);
  const cur = $("#app > .view.dragging"), under = $("#app > .view.under");
  if (cur) cur.style.transform = `translateX(${x}px)`;
  if (under) { under.style.transform = `translateX(${-30 * (1 - f)}%)`; under.style.setProperty("--shade", String(0.35 * (1 - f))); }
  SW.lastX = t.clientX; SW.lastT = e.timeStamp;
}, { passive: false });
function endSwipe(e) {
  if (!SW.on) return; SW.on = false;
  if (!SW.live) return;
  const t = e.changedTouches[0], dx = t.clientX - SW.x, v = (t.clientX - SW.lastX) / Math.max(1, e.timeStamp - SW.lastT);
  const cur = $("#app > .view.dragging"), under = $("#app > .view.under");
  const go = e.type === "touchend" && (dx > innerWidth * 0.4 || (v > 0.35 && dx > 30));
  [cur, under].forEach((el) => el && (el.style.transition = "transform .22s cubic-bezier(.2,.8,.2,1)"));
  if (go) {
    if (cur) cur.style.transform = `translateX(${innerWidth}px)`;
    if (under) { under.style.transform = "none"; under.style.setProperty("--shade", "0"); }
    setTimeout(() => { SW.live = false; S.noAnim = true; S.renderLater = false; goBack(); }, 200);
  } else {
    if (cur) cur.style.transform = "none";
    if (under) under.style.transform = "translateX(-30%)";
    setTimeout(() => {
      SW.live = false; under && under.remove(); if (cur) { cur.classList.remove("dragging"); cur.style.transform = cur.style.transition = ""; }
      if (S.renderLater) { S.renderLater = false; render(); }
    }, 230);
  }
}
document.addEventListener("touchend", endSwipe, { passive: true });
document.addEventListener("touchcancel", endSwipe, { passive: true });

// a notification tapped while the app is open
if ("serviceWorker" in navigator) navigator.serviceWorker.addEventListener("message", (e) => { if (e.data && e.data.open) { const u = new URL(e.data.open, location.href); location.replace(u.hash || "#chats"); } });

// settings view needs its device list
const _render = render;
render = function () { _render(); if (S.view === "settings") loadDevices(); };

// keep "typing on the laptop" and relative times fresh
setInterval(() => { if (S.view === "chat") renderChatHead(); else if (S.view !== "pair") render(); }, 30000);

// ---------------------------------------------------------------- boot

// ---------------------------------------------------------------- Answer panels
// One panel per open dialog, read off the Mac's screen by the bridge (c.prompt). Shown as a sheet in the
// chat and as the card in the Inbox. Every answer is pressed on the Mac by the bridge, which checks it landed.
const TEXTY = /^(type something|tell claude|no, and tell claude|keep planning)/i;
const promptSig = (p) => (p ? JSON.stringify([p.kind, p.head, p.options.map((o) => o.label), p.q]) : "");

function toolQuestions(p) {
  const qs = p && p.tool && p.tool.name === "AskUserQuestion" && p.tool.input && p.tool.input.questions;
  if (!Array.isArray(qs) || !qs.length) return null;
  // Only drive the whole set when the Mac still shows the first question. Compare the text itself: a
  // "Question X of Y" inside the question is the asker's own numbering, not Claude Code's page count.
  const norm = (t) => String(t || "").replace(/Question \d+ of \d+:?\s*/g, "").replace(/\s+/g, " ").trim().toLowerCase();
  const shown = norm(p.head.join(" ")).slice(0, 80), first = norm(qs[0].question);
  return shown && first.startsWith(shown.slice(0, Math.min(shown.length, 60))) ? qs : null;
}
// A new question starts clean: no typed-answer box, picks, open cards or drafts left from the last one.
function forgetQuestion(cid) {
  delete S.dsel[cid]; delete S.textOpt[cid];
  for (const o of [S.qopen, S.qseed, S.textOpt, S.ptext]) for (const k of Object.keys(o)) if (k.startsWith(cid + ":")) delete o[k];
  if (S.ptextFocus && S.ptextFocus.startsWith(cid + ":")) S.ptextFocus = null;
}
function qaState(c) {
  const qs = toolQuestions(c.prompt), key = JSON.stringify(qs);
  let st = S.qa[c.id];
  if (!st || st.key !== key) { st = S.qa[c.id] = { key, i: 0, ans: [] }; forgetQuestion(c.id); }
  return st;
}
function optBtn(c, o, cls, inner) {
  const a = S.answering[c.id], busy = !!a, mine = a && a.n === o.n;
  return `<button class="${cls}${mine ? " sending" : ""}" data-act="${TEXTY.test(o.label) ? "pick-text" : "pick"}" data-chat="${c.id}" data-n="${o.n}" data-label="${esc(o.label)}" ${busy ? "disabled" : ""}>
    ${mine ? `<span class="spin"></span>Sending ${esc(o.label)}` : inner || esc(o.label)}</button>`;
}
function textBox(c, key, placeholder, sendAct, extra = "") {
  return `<div class="ptext"><textarea data-ptext="${esc(key)}" rows="2" placeholder="${esc(placeholder)}">${esc(S.ptext[key] || "")}</textarea>
    <button class="btn go" data-act="${sendAct}" data-chat="${c.id}" ${extra} ${S.answering[c.id] ? "disabled" : ""}>Send</button></div>`;
}
function failHtml(c) {
  return S.failed[c.id] ? `<div class="fail"><span>Your answer didn't reach the chat.</span><button data-act="answer-on-screen" data-chat="${c.id}">Open Screen</button><button data-act="retry-answer" data-chat="${c.id}">Retry</button></div>` : "";
}
const screenLink = (c) => `<button class="textrow center" data-act="answer-on-screen" data-chat="${c.id}">Answer on the live screen instead</button>`;

function permTitle(p) {
  const t = p.tool || {}, inp = t.input || {};
  if (t.name === "Bash") return "Run this command?";
  if (t.name === "Edit" || t.name === "MultiEdit") return `Make this edit to ${base(inp.file_path)}?`;
  if (t.name === "Write") return `Write ${base(inp.file_path)}?`;
  if (t.name === "NotebookEdit") return `Edit ${base(inp.notebook_path)}?`;
  if (t.name === "WebFetch") return "Fetch this page?";
  if (t.name && t.name.startsWith("mcp__")) { const [, srv, tool] = t.name.split("__"); return `Use ${tool} from ${srv}?`; }
  return p.head[p.head.length - 1] || "Claude needs your permission";
}
function diffHtml(path, pairs) {
  const rows = [], cwd = ((byId(S.cur) || needs()[0] || {}).cwd || "").replace(/\/$/, "") + "/";
  if (path && path.startsWith(cwd)) path = path.slice(cwd.length);
  const lines = (s) => String(s || "").replace(/\n$/, "").split("\n");
  for (const [a, b] of pairs) {
    if (a) for (const l of lines(a)) rows.push(`<div class="r">- ${esc(l)}</div>`);
    if (b) for (const l of lines(b)) rows.push(`<div class="a">+ ${esc(l)}</div>`);
  }
  const more = rows.length > 60 ? `<div class="h">… ${rows.length - 60} more lines</div>` : "";
  return `<div class="diff"><div class="h">${esc(path || "")}</div>${rows.slice(0, 60).join("")}${more}</div>`;
}
function permBody(p) {
  const t = p.tool || {}, inp = t.input || {};
  if (t.name === "Bash") return `<div class="cmd">${esc(String(inp.command || "").replace(CD, ""))}</div>${inp.description ? `<p class="where">${esc(inp.description)}</p>` : ""}`;
  if (t.name === "Edit") return diffHtml(inp.file_path, [[inp.old_string, inp.new_string]]);
  if (t.name === "MultiEdit") return diffHtml(inp.file_path, (inp.edits || []).map((e) => [e.old_string, e.new_string]));
  if (t.name === "Write") return diffHtml(inp.file_path, [["", inp.content]]);
  if (t.name === "WebFetch") return `<div class="cmd">${esc(inp.url || "")}</div>`;
  const lines = p.head.slice(0, -1).filter((l, i, a) => l || (i && a[i - 1]));
  return lines.length ? `<div class="cmd">${esc(lines.join("\n"))}</div>` : "";
}

// A box taller than the Mac's window: its first lines aren't on the screen. Say so, unless the whole text came with the hook.
function withCut(p, panel) {
  const t = p.tool || {}, inp = t.input || {};
  const whole = p.kind === "permission" ? ["Bash", "Edit", "MultiEdit", "Write", "WebFetch"].includes(t.name) : p.kind === "plan" && t.name === "ExitPlanMode" && inp.plan;
  if (p.cut === 0 || p.cut === undefined || whole) return panel;
  const n = p.cut ? `${p.cut} more line${p.cut === 1 ? "" : "s"}` : "More lines";
  return { ...panel, body: `<p class="where">↑ ${n} above, not visible on the Mac's screen</p>${panel.body || ""}` };
}
function permPanel(c, p) {
  const main = [], rare = [];
  p.options.forEach((o, i) => {
    if (/^yes,/i.test(o.label) && i > 0) rare.push(o); else main.push(o);
  });
  const btn = (o) => optBtn(c, o, /^no\b/i.test(o.label) ? "btn deny" : o === main[0] ? "btn answer" : "btn", esc(o.label + (o.more.length ? " " + o.more.join(" ") : "")));
  const t = S.textOpt[c.id];
  return { title: permTitle(p), body: permBody(p),
    actions: `${failHtml(c)}${main.map(btn).join("")}
      ${t ? textBox(c, c.id + ":t", "Tell Claude what to do instead", "send-text", `data-n="${t.n}" data-label="${esc(t.label)}"`) : ""}
      ${rare.length ? `<div class="divider"></div>${rare.map((o) => optBtn(c, o, "textrow", `${ICON.shield || ""}<span>${esc(o.label + (o.more.length ? " " + o.more.join(" ") : ""))}</span>`)).join("")}` : ""}
      ${screenLink(c)}` };
}
function planPanel(c, p) {
  const plan = p.tool && p.tool.name === "ExitPlanMode" && p.tool.input && p.tool.input.plan;
  const t = S.textOpt[c.id];
  return { title: "Ready to code?", tall: true,
    body: plan ? `<div class="say plandoc">${md(plan)}</div>` : `<div class="cmd">${esc(p.head.join("\n"))}</div>`,
    actions: `${failHtml(c)}${p.options.map((o, i) => optBtn(c, o, i === 0 ? "btn answer" : TEXTY.test(o.label) ? "btn line" : "btn")).join("")}
      ${t ? textBox(c, c.id + ":t", "What should Claude change?", "send-text", `data-n="${t.n}" data-label="${esc(t.label)}"`) : ""}${screenLink(c)}` };
}
function dialogPanel(c, p) {
  const [title, ...rest] = p.kind === "review" ? ["Review your answers", ...p.head.filter((l) => l)] : p.head.filter((l) => l);
  const t = S.textOpt[c.id];
  const limit = /usage limit|limit reached|out of (extra )?usage|limit to reset|usage credits/i.test(p.head.join(" ") + " " + p.options.map((o) => o.label).join(" "));
  if (!p.multi && (p.options.some((o) => o.more.length) || p.head.join(" ").length > 160)) return richPanel(c, p);
  return { title: title || "Claude is asking you something",
    body: `${rest.length ? `<div class="qtext">${rest.map((l) => `<p>${esc(l)}</p>`).join("")}</div>` : ""}`,
    actions: `${failHtml(c)}${p.options.map((o) => optBtn(c, o, o.sel ? "btn go" : "btn", esc(o.label + (o.more.length ? " · " + o.more.join(" ") : "")))).join("")}
      ${t ? textBox(c, c.id + ":t", "Type your answer", "send-text", `data-n="${t.n}" data-label="${esc(t.label)}"`) : ""}
      ${limit && S.acctOn ? `<button class="btn line" data-go="accounts">Switch Claude account</button>` : ""}${screenLink(c)}` };
}
function questionPanel(c, p) {
  return richPanel(c, p);
}
// ---------------------------------------------------------------- question sheet (rich)
// The mix of three expert designs: iOS nav bar + grouped options (native), the ask as a headline with the
// rest as a folded brief of sentences and bold numbers (reading), and pick → Send with a 3 s Undo (answering).
// Words are never changed, only placed.
const ABBR = /\b(?:e\.g|i\.e|vs|etc|No|approx|cf)\.$/i;
function sentences(text) {
  const t = String(text || "").replace(/\s+/g, " ").trim();
  if (!t) return [];
  const out = []; let cur = "", depth = 0, code = false;
  for (let i = 0; i < t.length; i++) {
    const ch = t[i]; cur += ch;
    if (ch === "`") code = !code;
    else if (!code && ch === "(") depth++;
    else if (!code && ch === ")") depth = Math.max(0, depth - 1);
    else if (!code && !depth && ".!?".includes(ch) && t[i + 1] === " " && /[A-Z0-9("'`]/.test(t[i + 2] || "") && !ABBR.test(cur)) {
      out.push(cur.trim()); cur = ""; i++;
    }
  }
  if (cur.trim()) out.push(cur.trim());
  return out;
}
// Inline text: `code` and file paths as code, numbers bold; everything else escaped as is.
const NUM = /(?<![\w./-])#?\d[\d,]*(?:\.\d+)?%?(?:\s+(?:to|of|–|-)\s+\d[\d,]*(?:\.\d+)?%?)*(?![\w/])/g;
function fmt(s) {
  return String(s).split(/(`[^`]+`|(?:[\w.-]+\/)+[\w.-]+\.\w+)/g).map((part, j) => {
    if (j % 2) { const p = part.replace(/^`|`$/g, ""); return `<code class="path">${esc(p).replace(/\//g, "/<wbr>")}</code>`; }
    let out = "", last = 0;
    for (const m of part.matchAll(NUM)) { out += esc(part.slice(last, m.index)) + `<b class="n">${esc(m[0])}</b>`; last = m.index + m[0].length; }
    return out + esc(part.slice(last));
  }).join("");
}
const LABELED = /^([A-Z][^:.?!]{1,40}):\s+(.+)$/s;
const lead = (s) => { const m = s.match(LABELED); return m ? `<b class="lb">${esc(m[1])}:</b> ${fmt(m[2])}` : fmt(s); };
function splitAsk(text) {
  const t = String(text || ""), mm = t.match(/^\s*(Question \d+ of \d+):?\s*/i);
  const ss = sentences(mm ? t.slice(mm[0].length) : t);
  let k = ss.slice(0, 2).findIndex((s) => s.endsWith("?"));
  if (k < 0) k = 0;
  return { num: mm ? mm[1] : "", ask: ss[k] || "", ctx: ss.filter((_, i) => i !== k) };
}
function ctxHtml(cid, ctx, qi) {
  if (!ctx.length) return "";
  const open = S.qopen[cid + ":" + qi + ":ctx"], chars = ctx.join(" ").length;
  const fold = !open && (ctx.length > 2 || chars > 220);
  const shown = fold ? ctx.slice(0, 2) : ctx;
  const groups = []; let g = null;
  for (const s of shown) {
    const m = s.match(LABELED);
    if (m || !g) { g = { label: m ? m[1] : "", items: [] }; groups.push(g); }
    g.items.push(m ? m[2] : s);
  }
  const more = ctx.length - shown.length;
  return `<div class="ctx${fold ? " fold" : ""}">${groups.map((gr) => `${gr.label ? `<div class="lab">${esc(gr.label)}</div>` : ""}<ul>${gr.items.map((s) => `<li>${fmt(s)}</li>`).join("")}</ul>`).join("")}
    ${fold || open ? `<button class="more" data-act="qs-more" data-chat="${cid}" data-k="${qi}:ctx">${fold ? `Show all context <i>· ${more} more</i>` : "Show less"}${fold ? ICON.down : ICON.chevup}</button>` : ""}</div>`;
}
// The question on screen, as one model for both AskUserQuestion sets and dialogs read off the Mac's screen.
function qModel(c, p) {
  const chat = p.options.find((o) => /^chat about this/i.test(o.label));
  const qs = toolQuestions(p);
  if (qs) {
    const st = qaState(c), N = qs.length, i = Math.min(st.i, N);
    const q = qs[i] || {};
    return { tool: true, qs, st, N, i, review: i >= N, header: q.header || "", text: q.question || "", multi: !!q.multiSelect,
      opts: (q.options || []).map((o, k) => ({ k: k + 1, label: o.label, desc: o.description && o.description !== o.label ? o.description : "", preview: o.preview || "" })),
      typeOk: !p.preview && !q.multiSelect, otherOk: !!q.multiSelect && p.options.some((o) => o.check != null && TEXTY.test(o.label)),
      typing: !q.multiSelect && !!S.textOpt[c.id + ":" + i], tkey: c.id + ":q" + i, ans: st.ans[i] || {}, chat };
  }
  const textOpt = p.options.find((o) => TEXTY.test(o.label)), multi = !!p.multi;
  // A multi-select starts from the boxes already ticked on the Mac.
  const ans = S.dsel[c.id] || (multi ? { picks: p.options.filter((o) => o.check && o !== textOpt).map((o) => o.n) } : {});
  return { tool: false, N: 1, i: 0, header: "", text: p.head.filter((l) => l).join(" "), multi,
    opts: p.options.filter((o) => o !== textOpt && o !== chat).map((o) => ({ k: o.n, label: o.label, desc: o.more.join(" ") })),
    typeOk: !!textOpt && !multi, otherOk: multi && !!textOpt, textOpt, typing: !multi && !!S.textOpt[c.id], tkey: c.id + ":t", ans, chat };
}
const isRec = (o) => /\(Recommended\)\s*$/i.test(o.label);
const isNotRec = (o) => /\bI (?:do not|don't|would not|wouldn't) recommend\b/i.test(o.desc);
// Multi-select: the ticked options plus, when its box is ticked, what was typed in "Type something else".
function multiState(a) {
  const picks = (a && a.picks) || [], typed = a && a.text != null, txt = typed ? a.text.trim() : "";
  const n = picks.length + (typed ? 1 : 0);
  return { n, ready: n > 0 && (!typed || !!txt), label: `${n} choice${n === 1 ? "" : "s"}` };
}
function otherCard(c, m, busy) {
  const on = m.ans.text != null;
  return `<div class="qo other${on ? " sel" : ""}">
    <button class="qo-hit" data-act="qs-other" data-chat="${c.id}" ${busy ? "disabled" : ""}>
      <span class="cb">${on ? ICON.check : ""}</span>
      <div class="qo-t"><b>Type something else</b>${on ? "" : `<p class="lede">Your own answer, sent along with the ticked ones</p>`}</div></button>
    ${on ? `<div class="ta in"><textarea data-ptext="${esc(m.tkey)}" data-multi="${c.id}" rows="2" placeholder="Type your answer">${esc(m.ans.text || "")}</textarea></div>` : ""}</div>`;
}
function optCard(c, m, o, busy) {
  const multi = m.multi, picked = multi ? (m.ans.picks || []).includes(o.k) : m.ans.pick === o.k;
  const anyPicked = multi ? false : m.ans.pick != null && !m.typing;
  const ss = sentences(o.desc), open = picked || S.qopen[c.id + ":" + m.i + ":" + o.k];
  let lede = ss.slice(0, 1); while (lede.length < ss.length && lede.join(" ").length < 40 && ss.slice(0, lede.length + 1).join(" ").length <= 90) lede = ss.slice(0, lede.length + 1);
  const rest = ss.length - lede.length, pv = o.preview || "";
  const tag = isRec(o) ? `<span class="tag ok">★ Recommended</span>` : isNotRec(o) ? `<span class="tag no">Not recommended</span>` : "";
  const pvHtml = pv && open ? `<pre class="pv">${esc(pv)}</pre>` : "";
  const body = (!ss.length ? "" : open && (ss.length > 2 || o.desc.length > 160) ? `<ul class="full">${ss.map((s) => `<li>${lead(s)}</li>`).join("")}</ul>`
    : open ? `<p class="lede all">${ss.map(lead).join(" ")}</p>` : `<p class="lede">${lede.map(lead).join(" ")}</p>`) + pvHtml;
  return `<div class="qo${picked ? " sel" : ""}${anyPicked && !picked ? " mute" : ""}${isRec(o) ? " isrec" : ""}">
    <button class="qo-hit" data-act="qs-pick" data-chat="${c.id}" data-k="${o.k}" ${busy ? "disabled" : ""}>
      <span class="${multi ? "cb" : "rad"}">${picked ? (multi ? ICON.check : "<i></i>") : ""}</span>
      <div class="qo-t">${tag}<b>${esc(o.label.replace(/\s*\(Recommended\)\s*$/i, ""))}</b>${body}</div></button>
    ${!picked && (rest > 0 || ss.length || pv) ? `<button class="more in${rest > 0 || open || pv ? "" : " ifcut"}" data-act="qs-more" data-chat="${c.id}" data-k="${m.i}:${o.k}">${open ? "Less" : rest > 0 || pv ? `More <i>· ${[rest > 0 ? `${rest} sentence${rest > 1 ? "s" : ""}` : "", pv ? "preview" : ""].filter(Boolean).join(" + ")}</i>` : "More"}${open ? ICON.chevup : ICON.down}</button>` : ""}</div>`;
}
function composer(c, m) {
  const seed = S.qseed[m.tkey];
  return `<div class="compose"><div class="cap">${ICON.pencil}Your answer${seed ? ` <i>· starts from ${esc(seed)}</i>` : ""}</div>
    <div class="ta"><textarea data-ptext="${esc(m.tkey)}" rows="3" placeholder="Type your answer to Claude">${esc(S.ptext[m.tkey] || "")}</textarea></div>
    ${m.opts.length ? `<div class="seeds">${m.opts.map((o) => { const l = o.label.replace(/\s*\(Recommended\)\s*$/i, ""); return `<button class="seed${seed === l ? " on" : ""}" data-act="qs-seed" data-chat="${c.id}" data-label="${esc(l)}">${seed === l ? ICON.check : ""}${esc(l)}</button>`; }).join("")}</div>` : ""}
    <button class="textrow" data-act="qs-untype" data-chat="${c.id}">${ICON.back}<span>Back to options</span></button></div>`;
}
function richPanel(c, p) {
  const m = qModel(c, p), busy = !!S.answering[c.id] || !!S.grace[c.id];
  const segs = m.tool && m.N > 1 ? `<div class="qseg">${m.qs.map((q, i) => `<button data-act="q-tab" data-chat="${c.id}" data-i="${i}" class="${i === m.i ? "on" : ""}${m.st.ans[i] && i !== m.i ? " done" : ""}" ${busy ? "disabled" : ""}>${m.st.ans[i] && i !== m.i ? ICON.check : ""}${esc(q.header || "Q" + (i + 1))}</button>`).join("")}<button data-act="q-tab" data-chat="${c.id}" data-i="${m.N}" class="${m.review ? "on" : ""}" ${busy ? "disabled" : ""}>Review</button></div>` : "";
  const title = m.tool && m.N > 1 ? (m.review ? "Review your answers" : `Question ${m.i + 1} of ${m.N}`) : m.header || (p.kind === "question" ? "Question" : "Claude is asking");
  let body, label = "", ready = false, kind = "send";
  if (m.review) {
    const show = (q, a) => !a ? "Not answered" : a.picks ? [...a.picks.map((n) => q.options[n - 1].label), ...((a.text || "").trim() ? [a.text.trim()] : [])].join(", ")
      : a.text != null ? a.text : q.options[a.pick - 1].label;
    const plain = (q, a) => show(q, a).replace(/\s*\(Recommended\)/gi, "");
    body = `${segs}<div class="review">${m.qs.map((q, i) => `<button data-act="q-tab" data-chat="${c.id}" data-i="${i}" ${busy ? "disabled" : ""}><span class="q">${esc(q.question)}</span><b>${esc(plain(q, m.st.ans[i]))}</b></button>`).join("")}</div>`;
    ready = m.qs.every((_, i) => m.st.ans[i]); kind = "submit"; label = "Submit answers";
  } else {
    const { num, ask, ctx } = splitAsk(m.text);
    const sect = `<div class="sect"><span>${m.multi ? "Choose any" : "Choose one"}</span><i>${m.typing ? "" : m.multi ? `${multiState(m.ans).n} chosen` : m.ans.pick != null ? "1 chosen" : "tap to read, then Send"}</i></div>`;
    body = `${segs}${num ? `<div class="qnum">${esc(num)}</div>` : ""}<h1 class="ask">${fmt(ask)}</h1>${ctxHtml(c.id, ctx, m.i)}
      ${m.typing ? composer(c, m) : `${sect}<div class="qgrp">${m.opts.map((o) => optCard(c, m, o, busy)).join("")}${m.multi && m.otherOk ? otherCard(c, m, busy) : ""}</div>`}`;
    const picked = m.opts.find((o) => o.k === m.ans.pick);
    const last = !m.tool || m.i === m.N - 1;
    if (m.typing) { ready = !!(S.ptext[m.tkey] || "").trim(); label = "your answer"; }
    else if (m.multi) { ({ ready, label } = multiState(m.ans)); }
    else if (picked) { ready = true; label = picked.label.replace(/\s*\(Recommended\)\s*$/i, ""); }
    if (!last) kind = "next";
    else if (m.tool && m.N > 1) kind = "toreview";
  }
  // Dock: failure / undo bar / alternatives + the one Send button.
  const g = S.grace[c.id], a = S.answering[c.id];
  let dock;
  if (S.failed[c.id]) dock = `<div class="qfail"><span>${ICON.offline || "!"}Didn't reach the chat</span><button data-act="answer-on-screen" data-chat="${c.id}">Open Screen</button><button class="go" data-act="retry-answer" data-chat="${c.id}">Retry</button></div>`;
  else if (g) dock = `<div class="grace"><i style="animation-delay:-${Date.now() - g.t0}ms"></i><div><b>Sending “${esc(g.label)}”</b><span>Typing it into ${esc(c.project || "the chat")} in a moment</span></div><button data-act="qs-undo" data-chat="${c.id}">Undo</button></div>`;
  else if (a) dock = `<button class="qsend on" disabled><span class="spin"></span>Sending to Claude…</button>`;
  else {
    const alt = !m.review && !m.typing && (m.typeOk || m.chat) ? `<div class="alt">${m.typeOk ? `<button data-act="qs-type" data-chat="${c.id}">${ICON.pencil}Type an answer</button>` : ""}${m.chat ? optBtn(c, m.chat, "", `${ICON.chat}Chat about this`) : ""}</div>` : "";
    const text = kind === "next" ? (ready ? `Next · ${m.i + 1} of ${m.N}` : "Choose to continue") : kind === "toreview" ? (ready ? "Review answers" : "Choose to continue")
      : kind === "submit" ? "Submit answers" : ready ? `Send · ${label}` : m.multi ? "Choose one or more" : "Choose an option";
    const back = m.tool && m.N > 1 && m.i > 0 ? `<button class="qback" data-act="q-tab" data-chat="${c.id}" data-i="${m.i - 1}" aria-label="Back">${ICON.back}</button>` : "";
    dock = `${alt}<div class="qrow">${back}<button id="qsend" class="qsend${ready ? " on" : ""}" data-act="qs-send" data-chat="${c.id}" data-kind="${kind}" data-ready="${esc(`Next · ${m.i + 1} of ${m.N}`)}" ${ready ? "" : "disabled"}>${esc(text)}</button></div>`;
  }
  return { rich: true, title, sub: c.project || "", body, actions: dock };
}

function panelFor(c) {
  const p = c.prompt; if (!p) return null;
  const sig = promptSig(p);
  if (S.psig[c.id] !== sig) { if (S.psig[c.id] !== undefined && !toolQuestions(p)) forgetQuestion(c.id); S.psig[c.id] = sig; }
  if (p.kind === "permission") return withCut(p, permPanel(c, p));
  if (p.kind === "plan") return withCut(p, planPanel(c, p));
  if (p.kind === "question") return questionPanel(c, p);
  return withCut(p, dialogPanel(c, p));
}
function panelKey(c) {
  const mine = (o) => Object.keys(o).filter((k) => k.startsWith(c.id + ":") && o[k]).map((k) => [k, o[k]]);
  return JSON.stringify([promptSig(c.prompt), S.qa[c.id], S.answering[c.id], S.failed[c.id], S.textOpt[c.id], c.prompt && c.prompt.tool ? 1 : 0,
    Object.keys(S.textOpt).filter((k) => k.startsWith(c.id + ":")), S.dsel[c.id], S.grace[c.id] && S.grace[c.id].t0, mine(S.qopen), mine(S.qseed)]);
}

// The sheet in the chat view
function renderSheet() {
  const el = $("#sheetwrap"); if (!el) return;
  const c = byId(S.cur);
  const show = S.mode === "chat" && c && c.state === "blocked" && c.prompt && S.hidden[c.id] !== promptSig(c.prompt);
  const key = show ? panelKey(c) : "";
  if (el.dataset.key === key) return;
  el.dataset.key = key;
  if (!show) { el.innerHTML = ""; return; }
  const pn = panelFor(c);
  const fresh = !el.querySelector(".sheet");
  const oldBody = el.querySelector(".sheet-body"), keep = oldBody ? oldBody.scrollTop : 0;
  if (pn.rich) {
    el.innerHTML = `<div class="dim${fresh ? " enter" : ""}" data-act="sheet-hide"></div>
    <section class="sheet q tall${fresh ? " enter" : ""}"><button class="grab" data-act="sheet-hide" aria-label="Hide"></button>
      <header class="qbar"><button class="qhide" data-act="sheet-hide" aria-label="Hide">${ICON.hide}</button>
        <div class="ttl"><b>${esc(pn.title)}</b><i><span class="lamp need"></span>${esc(pn.sub)}${pn.sub ? " · " : ""}Claude is asking</i></div></header>
      <div class="sheet-body">${pn.body}</div><div class="dock">${pn.actions}</div></section>`;
    if (!fresh) $(".sheet-body", el).scrollTop = keep;
    for (const b of el.querySelectorAll(".more.ifcut")) { const l = b.parentElement.querySelector(".lede"); b.hidden = !(l && l.scrollHeight > l.clientHeight + 2); }
    restoreText(); return;
  }
  el.innerHTML = `<div class="dim${fresh ? " enter" : ""}" data-act="sheet-hide"></div>
    <section class="sheet${pn.tall ? " tall" : ""}${fresh ? " enter" : ""}"><button class="grab" data-act="sheet-hide" aria-label="Hide"></button>
      <div class="from"><span class="lamp need"></span>${esc(c.project || "")}${pn.pg ? `<span class="pg">${esc(pn.pg)}</span>` : ""}</div>
      ${pn.tabs || ""}${pn.title ? `<h2>${esc(pn.title)}</h2>` : ""}<div class="sheet-body">${pn.body}</div>
      <div class="stack">${pn.actions}</div></section>`;
  restoreText();
}
function needBar(c) {
  return c && c.state === "blocked" && c.prompt && S.hidden[c.id] === promptSig(c.prompt)
    ? `<button class="needbar" data-act="sheet-show"><span class="lamp need"></span><span>Claude is waiting for your answer</span><b>Answer</b></button>` : "";
}
function restoreText() {
  for (const t of document.querySelectorAll("[data-ptext]")) {
    t.value = S.ptext[t.dataset.ptext] || "";
    if (S.ptextFocus === t.dataset.ptext) { t.focus(); t.setSelectionRange(t.value.length, t.value.length); }
  }
}
document.addEventListener("input", (e) => {
  const k = e.target.dataset && e.target.dataset.ptext;
  if (k && e.target.dataset.multi) {
    S.ptext[k] = e.target.value; S.ptextFocus = k;
    const c = byId(e.target.dataset.multi), m = c && c.prompt && qModel(c, c.prompt); if (!m) return;
    const a = { picks: m.ans.picks || [], text: e.target.value };
    if (m.tool) m.st.ans[m.i] = a; else S.dsel[c.id] = a;
    const { ready, label, n } = multiState(a), qsend = $("#qsend"), cnt = $(".sheet .sect i");
    if (cnt) cnt.textContent = `${n} chosen`;
    if (qsend && qsend.dataset.kind === "send") { qsend.disabled = !ready; qsend.classList.toggle("on", ready); qsend.textContent = ready ? `Send · ${label}` : "Choose one or more"; }
    else if (qsend) { qsend.disabled = !ready; qsend.classList.toggle("on", ready); qsend.textContent = ready ? qsend.dataset.ready : "Choose to continue"; }
    return;
  }
  if (k) {
    S.ptext[k] = e.target.value; S.ptextFocus = k;
    const qsend = e.target.closest(".compose") && $("#qsend");
    if (qsend) { const on = !!e.target.value.trim(); qsend.disabled = !on; qsend.classList.toggle("on", on); if (qsend.dataset.kind === "send") qsend.textContent = on ? "Send · your answer" : "Choose an option"; else if (qsend.dataset.kind === "next") qsend.textContent = on ? qsend.dataset.ready : "Choose to continue"; }
    const b = e.target.parentElement.querySelector("button"); if (b && b.dataset.act !== "q-text-done") b.disabled = !e.target.value.trim();
    if (k.includes(":q")) { const [cid, qi] = k.split(":q"); const st = S.qa[cid]; if (st) { st.ans[+qi] = { text: e.target.value }; const nb = $('[data-act="q-next"]'); if (nb) nb.disabled = !e.target.value.trim(); } }
  }
});
document.addEventListener("focusout", (e) => { if (e.target.dataset && e.target.dataset.ptext && S.ptextFocus === e.target.dataset.ptext) setTimeout(() => { if (!document.activeElement || !document.activeElement.dataset.ptext) S.ptextFocus = null; }, 0); });

function refreshPanels() {
  if (S.view === "chat") { renderSheet(); renderDock(); }
  else if (S.view === "inbox") render();
}
function answer(cid, payload, n) {
  const req = ++S.req;
  S.answering[cid] = { req, n }; S.failed[cid] = false; S.lastAnswer[cid] = payload;
  S.pending[req] = { answer: true, done: (m) => {
    delete S.answering[cid];
    if (m.ok) { S.lastAnsweredAt = Date.now(); S.qa[cid] = null; forgetQuestion(cid); delete S.textOpt[cid]; for (const k of Object.keys(S.ptext)) if (k.startsWith(cid + ":")) delete S.ptext[k]; toast("Answered"); }
    else if (m.error === "not_landed") S.failed[cid] = true;
    else if (m.error === "answered_elsewhere") toast("It was already answered on the Mac.");
    else if (m.error === "dialog_changed") toast("The prompt changed on the Mac. Here's the new one.", true);
    refreshPanels();
  } };
  if (!send({ t: "answer", req, id: cid, ...payload })) { delete S.pending[req]; delete S.answering[cid]; toast("Not connected to the Mac.", true); }
  refreshPanels();
}
function onPanelClick(t) {
  const cid = t.dataset.chat, c = byId(cid);
  switch (t.dataset.act) {
    case "pick": answer(cid, { choice: +t.dataset.n, label: t.dataset.label }, +t.dataset.n); return true;
    case "pick-text": S.textOpt[cid] = { n: +t.dataset.n, label: t.dataset.label }; S.ptextFocus = cid + ":t"; refreshPanels(); return true;
    case "send-text": { const text = (S.ptext[cid + ":t"] || "").trim(); if (text) answer(cid, { choice: +t.dataset.n, label: t.dataset.label, text }, +t.dataset.n); return true; }
    case "retry-answer": if (S.lastAnswer[cid]) answer(cid, S.lastAnswer[cid], S.lastAnswer[cid].choice); return true;
    case "answer-on-screen": S.mode = "screen"; S.failed[cid] = false; go("chat", cid); return true;
    case "sheet-hide": { const cc = byId(S.cur); if (cc) S.hidden[cc.id] = promptSig(cc.prompt); renderSheet(); renderDock(); return true; }
    case "sheet-show": modal(""); delete S.hidden[S.cur]; S.mode = "chat"; if (S.view !== "chat") go("chat", S.cur); else renderChat(); return true;
  }
  if (!c) return false;
  if (t.dataset.act && t.dataset.act.startsWith("qs-")) return onRichClick(t, cid, c);
  const qs = toolQuestions(c.prompt); if (!qs) return false;
  const st = qaState(c), q = qs[st.i];
  const advance = () => { st.i = Math.min(st.i + 1, qs.length); refreshPanels(); };
  switch (t.dataset.act) {
    case "q-tab": st.i = +t.dataset.i; refreshPanels(); return true;
    case "q-opt": {
      const k = +t.dataset.k;
      delete S.textOpt[cid + ":" + st.i];
      if (q.multiSelect) { const a = st.ans[st.i] || { picks: [] }; const set = new Set(a.picks || []); set.has(k) ? set.delete(k) : set.add(k); st.ans[st.i] = { picks: [...set].sort((x, y) => x - y) }; refreshPanels(); return true; }
      st.ans[st.i] = { pick: k };
      if (qs.length === 1) answer(cid, { answers: [{ pick: k }] }, "q"); else advance();
      return true;
    }
    case "q-other": S.textOpt[cid + ":" + st.i] = true; st.ans[st.i] = { text: S.ptext[cid + ":q" + st.i] || "" }; S.ptextFocus = cid + ":q" + st.i; refreshPanels(); return true;
    case "q-text-done": case "q-next": {
      const a = st.ans[st.i];
      if (!a || (a.text != null && !a.text.trim()) || (a.picks && !a.picks.length)) return true;
      if (qs.length === 1) answer(cid, { answers: [a] }, "q"); else advance();
      return true;
    }
    case "q-submit": answer(cid, { answers: qs.map((_, i) => st.ans[i]) }, "q"); return true;
  }
  return false;
}
function grace(cid, label, run) {
  S.grace[cid] = { t0: Date.now(), label, timer: setTimeout(() => { delete S.grace[cid]; run(); }, 3000) };
  refreshPanels();
}
function onRichClick(t, cid, c) {
  const p = c.prompt; if (!p) return true;
  const m = qModel(c, p), k = +t.dataset.k, st = m.st;
  const setAns = (v) => { if (m.tool) { if (v) st.ans[m.i] = v; else delete st.ans[m.i]; } else if (v) S.dsel[cid] = v; else delete S.dsel[cid]; };
  switch (t.dataset.act) {
    case "qs-pick": {
      if (m.multi) { const set = new Set(m.ans.picks || []); set.has(k) ? set.delete(k) : set.add(k); setAns({ picks: [...set].sort((x, y) => x - y), ...(m.ans.text != null ? { text: m.ans.text } : {}) }); break; }
      if (m.ans.pick === k) { setAns(null); break; }
      setAns({ pick: k });
      if (m.tool && m.N > 1 && m.i < m.N - 1) setTimeout(() => { if (st.i === m.i && st.ans[m.i] && st.ans[m.i].pick === k) { st.i++; refreshPanels(); } }, 450);
      break;
    }
    case "qs-more": { const key = cid + ":" + t.dataset.k; S.qopen[key] = !S.qopen[key]; break; }
    case "qs-other": {
      const a = { picks: m.ans.picks || [] };
      if (m.ans.text == null) { a.text = S.ptext[m.tkey] || ""; S.ptextFocus = m.tkey; } else S.ptextFocus = null;
      setAns(a); break;
    }
    case "qs-type":
      if (m.tool) { S.textOpt[cid + ":" + m.i] = true; setAns({ text: S.ptext[m.tkey] || "" }); } else S.textOpt[cid] = { n: m.textOpt.n, label: m.textOpt.label };
      S.ptextFocus = m.tkey; break;
    case "qs-untype":
      if (m.tool) { delete S.textOpt[cid + ":" + m.i]; if (m.ans.text != null) setAns(null); } else delete S.textOpt[cid];
      S.ptextFocus = null; break;
    case "qs-seed": {
      const l = t.dataset.label, prev = S.qseed[m.tkey]; let txt = S.ptext[m.tkey] || "";
      if (prev && txt.startsWith(prev + ", ")) txt = txt.slice(prev.length + 2);
      if (prev === l) delete S.qseed[m.tkey]; else { S.qseed[m.tkey] = l; txt = l + ", " + txt; }
      S.ptext[m.tkey] = txt; if (m.tool) setAns({ text: txt }); S.ptextFocus = m.tkey; break;
    }
    case "qs-undo": { const g = S.grace[cid]; if (g) { clearTimeout(g.timer); delete S.grace[cid]; } break; }
    case "qs-send": {
      const kind = t.dataset.kind, text = (S.ptext[m.tkey] || "").trim();
      if (kind === "next") { st.i = m.i + 1; break; }
      if (kind === "toreview") { st.i = m.N; break; }
      if (kind === "submit") { grace(cid, "your answers", () => answer(cid, { answers: m.qs.map((_, i) => st.ans[i]) }, "q")); return true; }
      if (m.tool) {
        const a = m.typing ? { text } : m.ans; if (m.typing && !text) return true;
        const lbl = m.typing ? "your answer" : a.picks ? [...a.picks.map((n) => m.opts[n - 1].label), ...((a.text || "").trim() ? [a.text.trim()] : [])].join(", ") : m.opts[a.pick - 1].label;
        grace(cid, lbl.replace(/\s*\(Recommended\)\s*$/i, ""), () => answer(cid, { answers: [a] }, "q")); return true;
      }
      if (m.multi) {
        const picks = m.ans.picks || [], txt = m.ans.text != null ? m.ans.text.trim() : null;
        if (!multiState(m.ans).ready) return true;
        const lbl = [...m.opts.filter((o) => picks.includes(o.k)).map((o) => o.label.replace(/\s*\(Recommended\)\s*$/i, "")), ...(txt ? [txt] : [])].join(", ");
        grace(cid, lbl, () => answer(cid, { picks, ...(txt ? { text: txt } : {}), head: p.head }, "q")); return true;
      }
      if (m.typing) { if (!text) return true; const o = m.textOpt; grace(cid, "your answer", () => answer(cid, { choice: o.n, label: o.label, text }, o.n)); return true; }
      const o = m.opts.find((x) => x.k === m.ans.pick); if (!o) return true;
      grace(cid, o.label.replace(/\s*\(Recommended\)\s*$/i, ""), () => answer(cid, { choice: o.k, label: o.label }, o.k)); return true;
    }
  }
  refreshPanels();
  return true;
}
// Panel buttons are handled before the general click handler.
document.addEventListener("click", (e) => {
  const t = e.target.closest("[data-act]");
  if (t && !t.disabled && onPanelClick(t)) { e.stopImmediatePropagation(); e.preventDefault(); }
}, true);

// ---------------------------------------------------------------- Mode picker + queue
const MODE_INFO = [
  ["default", "Manual", "Asks before each edit and command."],
  ["acceptEdits", "Accept edits", "Edits files without asking. Still asks before commands."],
  ["plan", "Plan", "Reads and plans only. Changes nothing until you approve the plan."],
  ["auto", "Auto", "Claude decides what's safe and keeps going. Risky actions are still blocked."],
];
function modeMenu() {
  const c = byId(S.cur) || {};
  modal(`<h2>Mode</h2><p>Same as Shift+Tab on the Mac. It applies to this chat now.</p>
    <div class="opts">${MODE_INFO.map(([id, name, d]) => `<button class="opt ${c.mode === id ? "sel" : ""}" data-act="set-mode" data-mode="${id}"><div><b>${name}</b><p>${d}</p></div></button>`).join("")}</div>
    <button class="btn line" data-act="close-modal">Cancel</button>`);
}
function setMode(id) {
  modal("");
  const c = byId(S.cur); if (!c || c.mode === id) return;
  const req = ++S.req, name = (MODE_INFO.find((m) => m[0] === id) || [])[1];
  toast(`Switching to ${name}…`);
  S.pending[req] = { done: (m) => { if (m.ok) toast(`${name} mode is on`); } };
  if (!send({ t: "mode", req, id: S.cur, mode: id })) { delete S.pending[req]; toast("Not connected to the Mac.", true); }
}
function queuedHtml() {
  const q = [];
  for (const e of S.ev[S.cur] || []) {
    if (e.k !== "queue") continue;
    if (e.op === "enqueue") q.push(e.text);
    else if (e.op === "dequeue" || e.op === "popAll") q.length = 0;
    else if (e.op === "remove") { const i = q.indexOf(e.text); if (i >= 0) q.splice(i, 1); else q.shift(); }
  }
  const c = byId(S.cur) || {};
  if (!q.length || c.state === "idle") return "";
  return q.map((x) => `<div class="queued"><span>Queued: ${esc(x)}</span><em>Claude reads it at its next step</em></div>`).join("");
}

// Swipe the answer sheet down to hide it (from its top area, so the options still scroll).
// iOS turns a downward drag into a page scroll and cancels the touch, so the drag stops page scrolling
// and a cancelled touch counts like a finished one.
let shY = null, shDy = 0;
document.addEventListener("touchstart", (e) => {
  const sh = e.target.closest && e.target.closest("#sheetwrap .sheet");
  shDy = 0;
  if (!sh) { shY = null; return; }
  const y = e.touches[0].clientY;
  shY = y - sh.getBoundingClientRect().top < 110 ? y : null;
}, { passive: true });
document.addEventListener("touchmove", (e) => {
  if (shY == null) return;
  e.preventDefault();
  shDy = e.touches[0].clientY - shY;
  const sh = $("#sheetwrap .sheet");
  if (sh) { sh.style.transition = "none"; sh.style.transform = shDy > 0 ? `translateY(${shDy}px)` : ""; }
}, { passive: false });
function endSheetDrag() {
  if (shY == null) return;
  shY = null;
  const sh = $("#sheetwrap .sheet");
  if (sh) { sh.style.transition = ""; sh.style.transform = ""; }
  if (shDy > 70) { const c = byId(S.cur); if (c && c.prompt) { S.hidden[c.id] = promptSig(c.prompt); renderSheet(); renderDock(); } }
  shDy = 0;
}
document.addEventListener("touchend", endSheetDrag, { passive: true });
document.addEventListener("touchcancel", endSheetDrag, { passive: true });

// ---------------------------------------------------------------- New chats, terminals, uploads
const termById = (id) => (S.terminals || []).find((x) => x.id === id);
function termGroup() {
  const ts = S.terminals || [];
  if (!ts.length) return "";
  return `<div class="group">Opened from the phone</div><div class="cells">${ts.map((x) => swipeWrap(x.id, `<button class="row" data-chat="${x.id}" data-screen="1"><span class="lamp idle"></span>
    <div class="main"><div class="t"><span>${x.kind === "claude" ? "Starting Claude" : "Terminal"}</span></div><div class="s"><span class="pj">${esc(x.project)}</span></div></div></button>`)).join("")}</div>`;
}
async function loadProjects() {
  try { const d = await (await api("/api/projects")).json(); S.projects = d.projects || []; } catch (_) { S.projects = S.projects || []; }
  if (S.view === "new") render();
}
function projRow(p) {
  return `<button class="proj" data-act="new-chat" data-id="${p.id}" ${S.opening ? "disabled" : ""}><div class="main">
    <div class="t"><span>${esc(p.name)}</span>${p.open ? `<span class="open-count">${p.open} open</span>` : ""}</div>
    <div class="s">${p.branch ? `<span class="branch">${ICON.branch}<span>${esc(p.branch)}</span></span>` : ""}<span class="p">${esc(p.short)}</span></div></div></button>`;
}
function projList() {
  const q = (S.projQ || "").toLowerCase().trim();
  const all = S.projects;
  if (!all) return `<div class="empty"><p>Loading your projects…</p></div>`;
  const list = all.filter((p) => !q || p.name.toLowerCase().includes(q) || p.short.toLowerCase().includes(q));
  if (!list.length) return q ? `<div class="empty"><b>No results</b><p>No project matches.</p></div>`
    : `<div class="empty"><b>No projects</b><p>Folders show up here once you've used Claude Code in them. You can also list them in ~/.helm/projects.txt on the Mac.</p></div>`;
  const recent = q ? [] : list.filter((p) => p.lastUsed).sort((a, b) => b.lastUsed - a.lastUsed).slice(0, 5);
  const cells = (arr) => `<div class="cells">${arr.map(projRow).join("")}</div>`;
  return recent.length ? `<div class="group">Recent</div>${cells(recent)}<div class="group">All projects</div>${cells(list)}` : cells(list);
}
function viewNew() {
  return `${navBar("New chat")}
    <div class="scroll"><h1 class="lt">New chat</h1>
      <div class="search">${ICON.search}<input id="projq" type="search" placeholder="Search projects" value="${esc(S.projQ || "")}" autocorrect="off" autocapitalize="off" spellcheck="false"></div>
      <div id="projlist">${projList()}</div><div style="height:16px"></div></div>
    <div class="dock"><p class="meta">Opens a new iTerm2 tab in that folder and starts <code>claude</code>. The first time in a folder, Claude asks you to trust it.</p>
      <button class="btn line" data-act="new-term" ${S.opening ? "disabled" : ""}>${ICON.term}Open a plain terminal instead</button></div>`;
}
document.addEventListener("input", (e) => {
  if (e.target.id === "code") {
    const raw = e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 8);
    const v = raw.length > 4 ? raw.slice(0, 4) + "-" + raw.slice(4) : raw;
    if (e.target.value !== v) { e.target.value = v; e.target.setSelectionRange(v.length, v.length); }
    if (raw.length === 8) doPair();
    return;
  }
  if (e.target.id === "chatq") { S.chatQ = e.target.value; const l = $("#chatlist"); if (l) l.innerHTML = chatList(); return; }
  if (e.target.id === "projq") { S.projQ = e.target.value; const l = $("#projlist"); if (l) l.innerHTML = projList(); }
});
// Tapping a project: start fresh, or pick up one of its recent chats (claude --resume). Then the window.
async function openProject(id) {
  if (S.opening) return;
  const p = (S.projects || []).find((x) => x.id === id) || { name: "Project" };
  S.pickFor = { project: id };
  const sheet = (inner) => `<h2>${esc(p.name)}</h2>
    <button class="btn go" data-act="new-fresh">${ICON.plus}Start a new chat</button>${inner}
    <button class="btn line" data-act="close-modal">Cancel</button>`;
  modal(sheet(`<p class="meta center">Looking for recent chats…</p>`));
  let rows = [];
  try { rows = (await (await api(`/api/projects/${encodeURIComponent(id)}/history`)).json()).history || []; } catch (_) {}
  if (!S.pickFor || S.pickFor.project !== id || S.pickFor.resume) return;   // closed or moved on meanwhile
  if (!rows.length) { modal(""); pickWindow({ project: id }); return; }
  modal(sheet(`<div class="group sheetgroup">Pick up a recent chat</div><div class="wlist hist">${rows.map((h) => `<div class="wrow"><button class="wpick" data-act="resume-chat" data-sid="${esc(h.id)}" data-title="${esc(h.title)}">${ICON.history}<div class="main">
      <div class="t"><span>${esc(h.title)}</span></div>
      <div class="s">${esc(fmtWhen(h.lastUsed * 1000))}${h.first && h.first !== h.title ? " · " + esc(h.first) : ""}</div></div></button></div>`).join("")}</div>`));
}
// Before opening a tab: which iTerm2 window should it go in? Each window shows its name and what's open in it,
// and can be named right here.
function pickWindow(body) {
  if (S.opening) return;
  S.pickFor = body;
  const wins = windowOrder(true), last = localStorage.getItem("helm.lastWin");
  const what = body.terminal ? "terminal" : "chat";
  const ask = body.resume ? `Pick up “${esc(body.title || "the chat")}” in which window?` : `Open the ${what} in which window?`;
  const row = (w) => `<div class="wrow"><button class="wpick" data-act="new-in" data-w="${esc(w.id)}">${ICON.win}<div class="main">
      <div class="t"><span>${esc(w.label || `Window ${w.n}`)}</span>${w.id === last ? `<span class="open-count">last used</span>` : ""}</div>
      <div class="s">${w.label ? `Window ${w.n} · ` : ""}${w.tabs} tab${w.tabs === 1 ? "" : "s"}${w.projects && w.projects.length ? " · " + esc(w.projects.slice(0, 4).join(", ")) + (w.projects.length > 4 ? "…" : "") : ""}</div></div></button>
      <button class="wren" data-act="win-label" data-w="${esc(w.id)}" aria-label="Name ${esc(w.label || `Window ${w.n}`)}">${ICON.pencil}</button></div>`;
  modal(`<h2>${ask}</h2>
    <div class="wlist">${wins.map(row).join("")}
      <div class="wrow"><button class="wpick" data-act="new-in" data-w="new">${ICON.plus}<div class="main"><div class="t"><span>New window</span></div><div class="s">Opens a new iTerm2 window</div></div></button></div></div>
    <button class="btn line" data-act="close-modal">Cancel</button>`);
}
function labelWindow(id) {
  const w = winById(id);
  modal(`<h2>Name ${esc(w.label || `Window ${w.n || ""}`)}</h2><p>A short name, like App or Backend. Leave it empty to go back to "Window ${w.n || ""}".</p>
    <input id="winname" class="input" maxlength="40" value="${esc(w.label || "")}" autocorrect="off" enterkeyhint="done">
    <button class="btn go" data-act="win-label-go" data-w="${esc(id)}">Save</button><button class="btn line" data-act="win-label-back">Cancel</button>`);
  setTimeout(() => { const f = $("#winname"); if (f) { f.focus(); f.select(); } }, 50);
}
async function saveWindowLabel(id) {
  const label = ($("#winname") || {}).value || "";
  try {
    const r = await api("/api/windows/label", { method: "POST", body: JSON.stringify({ id, label }) });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || "Couldn't save the name");
    const w = (S.windows || []).find((x) => x.id === id); if (w) w.label = d.label;   // the Mac's update follows
    const l = $("#chatlist"); if (l) l.innerHTML = chatList();
  } catch (err) { toast(err.message, true); }
  modal("");
  if (S.pickFor) pickWindow(S.pickFor);
}
document.addEventListener("keydown", (e) => { if (e.target.id === "winname" && e.key === "Enter") { e.preventDefault(); const b = $('[data-act="win-label-go"]'); if (b) saveWindowLabel(b.dataset.w); } });
async function newChat(body) {
  if (S.opening) return;
  S.opening = true; render();
  try {
    const r = await api("/api/new", { method: "POST", body: JSON.stringify(body) });
    const d = await r.json();
    if (!r.ok) throw new Error(d.detail || "Couldn't open a tab");
    if (d.open) { toast("That chat is already open"); S.mode = "chat"; go("chat", d.open, true); return; }
    S.autoChat = d.id; S.mode = "screen";
    go("chat", d.id, true);
  } catch (err) { toast(err.message, true); }
  finally { S.opening = false; if (S.view === "new") render(); }
}
function rawSend() {
  setPan(0, true);   // what you typed shows up at the bottom
  const f = $("#rawin"); if (!f || !f.value) return;
  const text = f.value, req = ++S.req;
  S.pending[req] = { done: (m) => { if (m.ok && f.value === text) f.value = ""; } };
  if (!send({ t: "send", req, id: S.cur, text })) { delete S.pending[req]; toast("Not connected to the Mac.", true); }
}
document.addEventListener("keydown", (e) => { if (e.target.id === "rawin" && e.key === "Enter") { e.preventDefault(); rawSend(); } });
// Photos are shrunk on the phone first: Claude scales images down to about 1568 px anyway (1600 px keeps that detail), and a full-size
// iPhone photo (3-8 MB) is slow to send over mobile data. Anything that isn't a decodable photo goes as it is.
const PHOTO_MAX = 1600;
async function shrinkPhoto(file) {
  const isImg = /^image\//.test(file.type) || /\.(heic|heif|jpe?g|png|webp)$/i.test(file.name || "");
  if (!isImg || /gif|svg/.test(file.type) || file.size < 400 * 1024) return file;
  try {
    const bmp = await createImageBitmap(file);
    const k = Math.min(1, PHOTO_MAX / Math.max(bmp.width, bmp.height));
    const c = document.createElement("canvas");
    c.width = Math.round(bmp.width * k); c.height = Math.round(bmp.height * k);
    c.getContext("2d").drawImage(bmp, 0, 0, c.width, c.height); bmp.close && bmp.close();
    const blob = await new Promise((res) => c.toBlob(res, "image/jpeg", 0.8));
    if (!blob || blob.size >= file.size) return file;
    const base = (file.name || "photo").replace(/\.[^.]+$/, "");
    return new File([blob], base + ".jpg", { type: "image/jpeg" });
  } catch (err) {
    reportErr("shrink", { msg: err.message, name: file.name, type: file.type, size: file.size });
    return file;
  }
}
function postFile(file, onProgress) {
  return new Promise((resolve, reject) => {
    const x = new XMLHttpRequest();
    x.open("POST", "/api/upload?chat=" + encodeURIComponent(S.cur));
    x.setRequestHeader("Authorization", "Bearer " + S.token);
    x.setRequestHeader("X-Filename", file.name || "photo.jpg");
    x.setRequestHeader("Content-Type", "application/octet-stream");
    x.upload.onprogress = (e) => { if (e.lengthComputable) onProgress(e.loaded / e.total); };
    x.onload = () => {
      let d = {}; try { d = JSON.parse(x.responseText); } catch (_) {}
      x.status >= 200 && x.status < 300 ? resolve(d) : reject(new Error(d.detail || `Upload failed (${x.status})`));
    };
    x.onerror = () => reject(new Error("The connection to the Mac dropped during the upload"));
    x.send(file);
  });
}
const mb = (n) => (n / 1048576).toFixed(n < 10485760 ? 1 : 0) + " MB";
async function uploadFiles(files) {
  const f = $("#msg");
  for (const orig of files) {
    toast(`Preparing ${orig.name}…`);
    const file = await shrinkPhoto(orig);
    try {
      // iOS reports 100% once the bytes are queued on the phone, not when the Mac has them: keep saying so until the Mac answers.
      const t0 = Date.now(); let pct = 0;
      const show = () => toast(pct < 1 ? `Uploading ${orig.name}: ${Math.round(pct * 100)}% of ${mb(file.size)}`
        : `Sending ${orig.name} to the Mac… ${Math.round((Date.now() - t0) / 1000)} s`);
      const tick = setInterval(show, 1000);
      let d;
      try { d = await postFile(file, (p) => { pct = p; show(); }); } finally { clearInterval(tick); }
      const g = $("#msg") || f;
      if (g) { g.value = (g.value && !/\s$/.test(g.value) ? g.value + " " : g.value) + "@" + d.path + " "; grow(g); sessionStorage.setItem("draft:" + S.cur, g.value); }
      toast(`Added ${orig.name}. Write your message and send.`);
    } catch (err) { toast(`${orig.name}: ${err.message}`, true); reportErr("upload", { msg: err.message, name: file.name, type: file.type, size: file.size }); }
  }
}

// ---------------------------------------------------------------- Accounts
async function loadAccounts() {
  if (!S.account) loadAccount();
  try { const r = await api("/api/accounts"); S.accounts = r.ok ? await r.json() : { accounts: [], error: r.status === 404 ? "Account switching is off on this Mac." : "Couldn't read the accounts" }; }
  catch (_) { S.accounts = { accounts: [], error: "Not connected to the Mac" }; }
  if (S.view === "accounts") render();
  loadUsage();
}
async function loadUsage(fresh) {
  try { const r = await api("/api/accounts/usage" + (fresh ? "?fresh=1" : "")); if (r.ok) S.usage = (await r.json()).usage; } catch (_) {}
  if (S.view === "accounts") render();
}
function fmtReset(iso) {
  if (!iso) return "";
  const d = new Date(iso), now = new Date(), h = (d - now) / 3600000;
  if (h < 0) return "resets soon";
  const time = d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  if (h < 20 && d.getDate() === now.getDate()) return `resets ${time}`;
  if (h < 24 * 6) return `resets ${d.toLocaleDateString([], { weekday: "short" })} ${time}`;
  return `resets ${d.toLocaleDateString([], { day: "numeric", month: "short" })}`;
}
function usageBars(u) {
  if (!u) return S.usage ? "" : `<div class="ubars"><div class="meta">Reading limits…</div></div>`;
  const rows = [["Session (5 hours)", u.session], ["Week, all models", u.week], ["Week, Sonnet", u.sonnet],
    ...(u.models || []).map((m) => [`Week, ${m.name}`, m])].filter((r) => r[1]);
  if (!rows.length) return "";
  const bar = ([name, l]) => { const p = Math.max(0, Math.min(100, Math.round(l.pct)));
    return `<div class="ubar"><div class="ul"><span>${esc(name)}</span><span><b>${p}%</b> <em>${esc(fmtReset(l.resetsAt))}</em></span></div>
      <div class="ut"><i class="${p >= 90 ? "hot" : p >= 70 ? "warm" : ""}" style="width:${p}%"></i></div></div>`; };
  return `<div class="ubars">${rows.map(bar).join("")}${u.old ? `<div class="meta">As of ${esc(fmtTime(u.at * 1000))}. Switch to this account to refresh.</div>` : ""}</div>`;
}

function loginCard(L) {
  if (!L) return "";
  const head = `<div class="h"><span class="lamp off" style="box-shadow:inset 0 0 0 2px var(--sig)"></span><div><div class="t">${esc(L.label)}</div><div class="s">Signing in</div></div></div>`;
  if (L.state === "starting") return `<section class="renew">${head}<p class="meta" style="margin-top:12px">Starting the sign-in on the Mac…</p></section>`;
  if (L.state === "saved") return `<section class="renew ok">${head.replace("Signing in", "Signed in")}<p style="margin:12px 0">Saved ${esc(L.label)} (${esc(L.email || "")})${L.daysLeft ? `, ${Math.floor(L.daysLeft)} days` : ""}. Your open chats weren't touched.</p><button class="btn go" data-act="acct-done">Done</button></section>`;
  if (L.state === "error") return `<section class="renew">${head}<p style="margin:12px 0;color:#FFC9C2">${esc(L.error || "The sign-in failed.")}</p><div class="pair"><button class="btn" data-act="acct-renew" data-label="${esc(L.label)}">Try again</button><button class="btn line" data-act="acct-done">Close</button></div></section>`;
  return `<section class="renew">${head}
    <div class="step"><span class="n">1</span><div class="main"><b>Open the Claude sign-in page</b><p class="meta">Sign in with the ${esc(L.label)} account. A private browser tab keeps it apart from any other claude.ai login.</p>
      <div class="url">${esc(L.url || "")}</div><div class="pair"><button class="btn" data-act="acct-copy">Copy link</button><button class="btn go" data-act="acct-open">Open</button></div></div></div>
    <div class="step"><span class="n">2</span><div class="main"><b>Paste the code it shows you</b>
      <div class="ptext" style="margin:8px 0"><input data-ptext="login-code" class="input" placeholder="Paste code" autocorrect="off" autocapitalize="off" spellcheck="false"></div>
      ${L.note ? `<p class="meta" style="color:#FFC9C2">${esc(L.note)}</p>` : ""}
      <button class="btn${L.state === "checking" ? " sending" : ""}" data-act="acct-code" ${L.state === "checking" ? "disabled" : ""}>${L.state === "checking" ? '<span class="spin"></span>Checking' : "Finish sign-in"}</button></div></div>
    <button class="textrow center" data-act="acct-cancel">Cancel this sign-in</button></section>`;
}
function viewAccounts() {
  const A = S.accounts;
  const card = (a) => {
    const dl = a.daysLeft == null ? 99 : a.daysLeft, d = Math.floor(dl);
    // "needs_signin": Anthropic refused the saved key when Helm last checked it, so switching to it would fail.
    const st = ((S.usage || {})[a.label] || {}).signin || a.signin, needs = !a.active && st === "needs_signin";
    return `<div class="cells"><section class="acard ${a.active ? "inuse" : ""}"><div class="h"><span class="av">${esc(a.label[0])}</span>
      <div class="main"><div class="t">${esc(a.label)}</div><div class="s">${esc(a.email || "")}</div></div>
      ${a.active ? `<span class="pill ok">In use</span>` : ""}
      ${!a.active && dl > 0 && !needs ? `<button class="btn quiet" data-act="acct-switch" data-label="${esc(a.label)}" ${S.switching ? "disabled" : ""}>${S.switching === a.label ? '<span class="spin"></span>' : "Switch"}</button>` : ""}</div>
      <div class="tags">${a.plan ? `<span class="pill">${esc(a.plan)}</span>` : ""}${needs ? `<span class="pill bad">Needs sign-in</span>`
        : a.daysLeft == null ? "" : `<span class="pill">${d <= 0 ? "Sign-in ended" : `Sign-in: ${d} day${d === 1 ? "" : "s"} left`}</span>`}${!a.active && st === "ok" ? `<span class="pill ok">Checked, works</span>` : ""}</div>
      ${needs ? `<p class="meta" style="margin-top:10px">Anthropic no longer accepts this account's saved sign-in, so Helm can't switch to it. Sign in again to use it.</p>` : usageBars((S.usage || {})[a.label])}</section>
      ${dl <= 7 || needs ? `<button class="cell action noicon" data-act="acct-renew" data-label="${esc(a.label)}"><span class="main">${needs ? `Sign in to ${esc(a.label)} again` : "Renew sign-in"}</span>${CHEV}</button>` : ""}</div>`;
  };
  const accts = A ? [...(A.accounts || [])].sort((x, y) => (y.active ? 1 : 0) - (x.active ? 1 : 0)) : [];
  return `${navBar("Accounts")}
    <div class="scroll"><h1 class="lt">Accounts</h1>
      ${A && A.error ? `<div class="strip"><span>${esc(A.error)}</span></div>` : ""}
      ${A && S.account && !S.account.active && S.account.email ? `<div class="cells"><section class="acard inuse"><div class="h"><span class="av">${esc(S.account.email[0].toUpperCase())}</span>
        <div class="main"><div class="t">Not saved</div><div class="s">${esc(S.account.email)}</div></div><span class="pill ok">In use</span></div>
        <p class="meta" style="margin-top:10px">The Mac is signed in to this account, but Helm hasn't saved it, so it can't switch away and back. Save it under a short name.</p></section>
        <button class="cell action noicon" data-act="acct-save"><span class="main">Save this login</span>${CHEV}</button></div>` : ""}
      ${!A ? `<div class="empty"><p>Loading…</p></div>` : accts.map(card).join("")}
      ${A ? loginCard(A.login) : ""}
      ${A && S.acctOn && !A.login ? `<div class="cells"><button class="cell action" data-act="acct-add"><span class="tile">${ICON.plus}</span><span class="main">Add an account</span></button></div>` : ""}
      <p class="note">Before switching, Helm checks with Anthropic that the saved sign-in still works; if it doesn't, nothing changes. Switching moves every open chat to the new account on its next message. No tab is closed. Sign-ins stay on this Mac; limits are read the same way Claude Code's /usage reads them.</p></div>`;
}
async function acctSwitch(label, force) {
  S.switching = label; render();
  try {
    const r = await api("/api/accounts/switch", { method: "POST", body: JSON.stringify({ label, force }) });
    const d = await r.json();
    if (!r.ok) {
      if (d.code === "needs_signin") modal(`<h2>${esc(label)} needs a new sign-in</h2><p>${esc(d.error)}</p><p>The Mac stays on the account it's using now.</p><button class="btn go" data-act="acct-renew-go" data-label="${esc(label)}">Sign in to ${esc(label)}</button><button class="btn line" data-act="close-modal">Cancel</button>`);
      else if (d.busy) modal(`<h2>A chat is mid-reply</h2><p>${esc(d.error)}</p><p>Switching now is safe; that reply may finish on the current account.</p><button class="btn go" data-act="acct-force" data-label="${esc(label)}">Switch anyway</button><button class="btn line" data-act="close-modal">Cancel</button>`);
      else toast(d.error || "Couldn't switch", true);
    } else { toast(`Switched to ${label}. Open chats use it from their next message.`); loadUsage(true); }
  } catch (_) { toast("Not connected to the Mac.", true); }
  S.switching = null; loadAccount(); loadAccounts();
}
async function acctSave(label) {
  try {
    const r = await api("/api/accounts/save", { method: "POST", body: JSON.stringify({ label }) });
    const d = await r.json();
    if (r.ok) toast(`Saved as ${label}.`); else toast(d.detail || "Couldn't save it", true);
  } catch (_) { toast("Not connected to the Mac.", true); }
  loadAccount(); loadAccounts();
}
async function acctLogin(label) {
  S.accounts = S.accounts || { accounts: [] };
  S.accounts.login = { label, state: "starting" }; render();
  try {
    const r = await api("/api/accounts/login", { method: "POST", body: JSON.stringify({ label }) });
    const d = await r.json();
    S.accounts.login = r.ok ? d : { label, state: "error", error: d.detail || "Couldn't start the sign-in" };
  } catch (_) { S.accounts.login = { label, state: "error", error: "Not connected to the Mac" }; }
  render();
}
async function acctCode() {
  const code = (S.ptext["login-code"] || "").trim();
  if (!code) { toast("Paste the code first", true); return; }
  S.accounts.login = { ...S.accounts.login, state: "checking", note: null }; render();
  try {
    const r = await api("/api/accounts/login/code", { method: "POST", body: JSON.stringify({ code }) });
    const d = await r.json();
    S.accounts.login = r.ok ? d : { ...S.accounts.login, state: "waiting", note: d.detail };
    if (r.ok && d.state === "saved") { delete S.ptext["login-code"]; loadAccount(); const L = d; await loadAccounts(); S.accounts.login = L; }
  } catch (_) { S.accounts.login = { ...S.accounts.login, state: "waiting", note: "Not connected to the Mac" }; }
  render();
}

// Back goes up one level (chat -> Chats, Accounts -> where you came from), never through Chat/Screen toggles.
function goBack() {
  go(upView());
}

// ---------------------------------------------------------------- start (keep last: everything above must be defined)
if ("serviceWorker" in navigator) navigator.serviceWorker.register("/sw.js", { scope: "/" });
if (S.token) connect();
route();
if (S.token) markOff(true);
