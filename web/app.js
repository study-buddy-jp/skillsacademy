"use strict";
const FULL_APP = ""; // optional: your Streamlit address, for lessons until they move here (set in catalog or leave empty)
const COLORS = [["#1E40AF","#3B82F6"],["#6D28D9","#A78BFA"],["#047857","#34D399"],["#B45309","#F59E0B"],["#BE185D","#F472B6"]];
const $ = s => document.querySelector(s);
const S = { token: null, me: null, cat: null, det: null, err: "", msg: "", f: {}, lt: {}, lerr: {}, load: {}, fb: {}, q: null, qerr: "", cp: {}, photo: null };
try { S.token = localStorage.getItem("sa_token"); } catch (e) {}
const esc = t => String(t == null ? "" : t).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const usd = v => "$" + (v === Math.floor(v) ? v : v.toFixed(2));
const kes = v => "KES " + Number(v).toLocaleString("en-US");
const store = (t) => { S.token = t; try { t ? localStorage.setItem("sa_token", t) : localStorage.removeItem("sa_token"); } catch (e) {} };

async function api(method, path, payload) {
  const o = { method, headers: { "Content-Type": "application/json", "X-Web-App": "1" } };
  if (method === "POST") o.body = JSON.stringify(Object.assign({}, payload || {}, S.token ? { token: S.token } : {}));
  try {
    const r = await fetch(path, o);
    const d = await r.json().catch(() => ({}));
    if (r.status === 401 && d.signed_out) { store(null); S.me = null; }
    return [r.status, d];
  } catch (e) { return [0, { error: "No connection. Check your internet and try again." }]; }
}
const own = n => !!(S.me && S.me.skills.includes(n));
const allSkills = () => S.cat.groups.flatMap(g => g.skills);
const findSkill = n => allSkills().find(s => s.name === n);
const gradient = i => `linear-gradient(135deg,${COLORS[i % 5][0]},${COLORS[i % 5][1]})`;
const flash = () => (S.err ? `<div class="err">${esc(S.err)}</div>` : "") + (S.msg ? `<div class="ok">${esc(S.msg)}</div>` : ""); // cleared on the next tap

// ---------- install button ----------
let deferred = null;
window.addEventListener("beforeinstallprompt", e => { e.preventDefault(); deferred = e; render(); });
const installBox = () => {
  if (matchMedia("(display-mode: standalone)").matches || navigator.standalone) return "";
  if (deferred) return `<button class="btn" data-act="install">📲 Install the app on your phone</button>`;
  if (/iphone|ipad/i.test(navigator.userAgent)) return `<div class="card mut">📲 To install: tap the Share button, then <b>Add to Home Screen</b>.</div>`;
  return "";
};

// ---------- views ----------
function home() {
  let h = `<h2>Learn skills that can earn you income</h2><p class="mut">Zero to pro lessons, assignments, quizzes and certificates. Pay once per skill with M-Pesa.</p>`;
  h += `<div class="trust"><div>✅ Zero to Pro lessons</div><div>📝 Assignments and quizzes</div><div>🏅 Certificate awarded when you finish</div></div>`;
  h += installBox();
  if (S.me && S.me.last) h += `<div class="card"><b>▶ Continue: ${esc(S.me.last.skill)}</b><button class="btn" data-act="open" data-s="${esc(S.me.last.skill)}">Continue learning</button></div>`;
  h += `<div class="grid">` + S.cat.groups.map((g, i) => `<button class="gbtn" style="background:${gradient(i)}" data-act="group" data-i="${i}">${esc(g.label)}</button>`).join("") + `</div>`;
  h += `<h3>🎁 Bundles and savings</h3>` + S.cat.bundles.map((b, i) =>
    `<div class="bundle" style="background:${gradient(i)}"><h3>${esc(b.key)}</h3><div>${b.count} skills · save ${kes(b.save)}</div><h3>${usd(b.usd)} / ${kes(b.kes)}</h3><button class="btn" data-act="bundle" data-k="${esc(b.key)}">View bundle</button></div>`).join("");
  return h;
}
function group(i) {
  const g = S.cat.groups[i];
  let h = `<button class="link" data-act="home">← Back</button><h2>${esc(g.label)}</h2><p class="mut">Each skill: ${usd(g.skills[0].usd)} / ${kes(g.skills[0].kes)}. One payment unlocks everything in that skill.</p>`;
  h += g.skills.map(s => `<div class="skill" data-act="skill" data-s="${esc(s.name)}"><span class="e">${s.emoji}</span><div><b>${esc(s.name)}</b>${own(s.name) ? " ✅" : ""}<br><small>${esc(s.tagline)}</small></div></div>`).join("");
  if (g.bundle) h += `<button class="btn" data-act="bundle" data-k="${esc(g.bundle.key)}">🎁 All ${g.skills.length} together: ${usd(g.bundle.usd)} / ${kes(g.bundle.kes)} (save ${kes(g.bundle.save)})</button>`;
  return h;
}
function payBox(label, item, price, usdAmt, kesAmt) {
  if (!S.me) return `<div class="card"><h3>${esc(label)} ${price}</h3><p class="mut">Create a free account or sign in to pay.</p><a class="btn" href="#/signin">Sign in or create account</a></div>`;
  return `<div class="card"><h3>Unlock ${esc(label)} for ${price}</h3>${flash()}<label>M-Pesa phone number<input type="tel" id="phone" placeholder="0712345678" autocomplete="tel"></label>
  <button class="btn" data-act="pay" data-item="${esc(item)}" id="paybtn">Pay with M-Pesa</button>${S.card ? `<p class="mut">Outside Kenya, or prefer a card? Visa or Mastercard.</p>` + (S.card === "BOTH" ? `<button class="btn alt" data-act="card" data-cur="KES" data-item="${esc(item)}">💳 Card · ${kes(kesAmt)}</button><button class="btn alt" data-act="card" data-cur="USD" data-item="${esc(item)}">💳 Card · ${usd(usdAmt)}</button>` : `<button class="btn alt" data-act="card" data-cur="${S.card}" data-item="${esc(item)}">💳 Pay with card</button>`) : ""}<div id="paystat" class="mut">You will get a prompt on your phone. Enter your M-Pesa PIN to finish.</div></div>`;
}
function skill(n) {
  const s = findSkill(n); if (!s) return "<p>Not found.</p>";
  let h = `<button class="link" data-act="home">← Back</button><h2>${s.emoji} ${esc(s.name)}</h2><p>${esc(s.tagline)}</p>`;
  if (own(n)) h += outline(n);
  else h += payBox(s.name, s.name, `${usd(s.usd)} / ${kes(s.kes)}`, s.usd, s.kes);
  return h;
}
function lessonsLink(n) {
  const done = ((S.me && S.me.progress[n]) || []).length;
  return `<div class="card"><b>${done} lessons done</b>` + (FULL_APP ? `<a class="btn" href="${esc(FULL_APP)}" target="_blank" rel="noopener">Open lessons</a>` : `<p class="mut">Lessons, quizzes and certificates are opening in this app step by step. For now open them in the main site.</p>`) + `</div>`;
}
function bundle(k) {
  const b = S.cat.bundles.find(x => x.key === k); if (!b) return "<p>Not found.</p>";
  return `<button class="link" data-act="home">← Back</button><h2>🎁 ${esc(b.key)}</h2><p>${b.count} skills together. You save ${kes(b.save)}.</p>` + payBox(b.key + " bundle", "BUNDLE:" + b.key, `${usd(b.usd)} / ${kes(b.kes)}`, b.usd, b.kes);
}
function achievements() {
  const t = S.me.stats; if (!t) return "";
  const pct = t.next_at ? Math.min(100, Math.round(100 * t.points / t.next_at)) : 100;
  return `<div class="card"><h3>🏆 My achievements</h3><div class="grid"><div><b>${t.points}</b><br><span class="mut">Points</span></div><div><b>${t.rank_emoji} ${esc(t.rank)}</b><br><span class="mut">Rank</span></div></div>
  <p>🔥 <b>${t.streak}</b> day streak</p>${t.next_rank ? `<div class="bar"><i style="width:${pct}%"></i></div><p class="mut">${t.next_at - t.points} more points to reach ${esc(t.next_rank)}. Lesson = 10, quiz level = 25, certificate = 100.</p>` : ""}
  <div class="badges">${t.badges.map(b => `<div class="badge ${b.earned ? "on" : ""}"><div>${b.earned ? b.emoji : "🔒"}</div><b>${esc(b.name)}</b><small>${esc(b.desc)}</small></div>`).join("")}</div></div>`;
}
function learning() {
  if (!S.me) return `<h2>My learning</h2><div class="card">Sign in to see your skills and progress.<a class="btn" href="#/signin">Sign in</a></div>`;
  const mine = allSkills().filter(s => own(s.name));
  let h = `<h2>My learning</h2>` + flash() + achievements();
  if (!mine.length) h += `<div class="card">You have not unlocked a skill yet.<a class="btn" href="#/">Browse skills</a></div>`;
  h += mine.map(s => { const d = (S.me.progress[s.name] || []).length, c = S.me.certs.find(x => x.skill === s.name);
    return `<div class="skill" data-act="skill" data-s="${esc(s.name)}"><span class="e">${s.emoji}</span><div><b>${esc(s.name)}</b><br><small>${d} lessons done${c ? " · 🏅 Certificate " + esc(c.id) : ""}</small></div></div>`; }).join("");
  if (S.me.receipts.length) h += `<h3>My receipts</h3>` + S.me.receipts.map(r => `<div class="card mut">${new Date(r.ts * 1000).toLocaleDateString()} · ${esc(r.skill)} · ${kes(r.amount)} · ${esc(r.receipt || "")}</div>`).join("");
  return h;
}
function signin() {
  const mode = S.mode || "in";
  if (mode === "forgot") return `<h2>Reset password</h2>${flash()}<label>Email<input type="email" id="f_email" value="${esc(S.fe || "")}"></label>
    <button class="btn alt" data-act="sendcode">Email me a code</button><label>Code from the email<input type="text" id="f_code" inputmode="numeric"></label>
    <label>New password (8+ characters)<input type="password" id="f_pw"></label><button class="btn" data-act="reset">Save new password</button><button class="link" data-act="mode" data-m="in">← Back to sign in</button>`;
  if (mode === "up") return `<h2>Create account</h2>${flash()}<label>Your name<input type="text" id="s_name" autocomplete="name" value="${esc(S.f.name)}"></label><label>Email<input type="email" id="s_email" autocomplete="email" value="${esc(S.f.email)}"></label>
    <label>Password (8+ characters)<input type="password" id="s_pw" autocomplete="new-password"></label><label><input type="checkbox" id="s_adult" ${S.f.adult ? "checked" : ""}> I am 18 or older</label>
    <label><input type="checkbox" id="s_alerts" checked> Email me new freelance job alerts</label><button class="btn" data-act="signup">Create account</button><button class="link" data-act="mode" data-m="in">I already have an account</button>`;
  return `<h2>Sign in</h2>${flash()}<label>Email<input type="email" id="l_email" autocomplete="email" value="${esc(S.f.email)}"></label><label>Password<input type="password" id="l_pw" autocomplete="current-password"></label>
    <button class="btn" data-act="login">Sign in</button><button class="link" data-act="mode" data-m="forgot">Forgot password?</button><button class="btn alt" data-act="mode" data-m="up">Create account</button>`;
}
function account() {
  if (!S.me) return signin();
  const m = S.me;
  return `<h2>Account</h2>${flash()}<div class="card"><b>${esc(m.name)}</b><br><span class="mut">${esc(m.email)}</span></div>
  <div class="card"><label><input type="checkbox" id="t_alerts" data-act="alerts" ${m.alerts ? "checked" : ""}> Email me new freelance job alerts</label>
  <label><input type="checkbox" id="t_rem" data-act="reminders" ${m.reminders ? "checked" : ""}> Email me study reminders</label></div>
  <div class="card"><b>📞 Incoming call alerts</b><p class="mut">Enable browser notifications so Skills Academy can alert this device when someone calls, even when the app is not open.</p>
  <button class="btn" data-act="enablepush">Enable call notifications</button><p class="mut" id="pushstatus">Notification permission: ${("Notification" in window) ? Notification.permission : "not supported"}</p></div>${installBox()}
  <button class="btn alt" data-act="signout">Sign out</button>`;
}


// ---------- course content: lessons, quizzes, certificate ----------
function md(t) {
  let out = "", ul = false, ol = false, code = false;
  const close = () => { if (ul) { out += "</ul>"; ul = false; } if (ol) { out += "</ol>"; ol = false; } };
  const inl = x => x.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/(^|[^*])\*([^*\s][^*]*?)\*/g, "$1<i>$2</i>").replace(/`([^`]+)`/g, "<code>$1</code>");
  for (const raw of esc(t).split("\n")) {
    const l = raw.trim(); let m;
    if (l.startsWith("```")) { close(); out += code ? "</pre>" : "<pre>"; code = !code; continue; }
    if (code) { out += raw + "\n"; continue; }
    if (!l) { close(); continue; }
    if ((m = l.match(/^#{1,4}\s+(.*)/))) { close(); out += `<h3>${inl(m[1])}</h3>`; }
    else if ((m = l.match(/^[-*]\s+\[[ xX]\]\s*(.*)/))) { if (!ul) { close(); out += '<ul class="chk">'; ul = true; } out += `<li>☐ ${inl(m[1])}</li>`; }
    else if ((m = l.match(/^[-*•]\s+(.*)/))) { if (!ul) { close(); out += "<ul>"; ul = true; } out += `<li>${inl(m[1])}</li>`; }
    else if ((m = l.match(/^\d+[.)]\s+(.*)/))) { if (!ol) { close(); out += "<ol>"; ol = true; } out += `<li>${inl(m[1])}</li>`; }
    else { close(); out += `<p>${inl(l)}</p>`; }
  }
  close(); return code ? out + "</pre>" : out;
}
const lid = (sk, li, ji) => { const lv = S.det[sk][li]; return `${lv.name} · ${lv.lessons[ji]}`; };
const allIds = sk => S.det[sk].flatMap((lv, li) => lv.lessons.map((_, ji) => lid(sk, li, ji)));
const doneSet = sk => new Set((S.me && S.me.progress[sk]) || []);
const qres = (sk, lvName) => ((S.me && S.me.quiz[sk]) || {})[lvName];

function outline(sk) {
  const done = doneSet(sk), ids = allIds(sk), nDone = ids.filter(i => done.has(i)).length;
  const lvls = S.det[sk], nPass = lvls.filter(l => (qres(sk, l.name) || {}).passed).length;
  const cert = S.me.certs.find(c => c.skill === sk);
  let h = `<div class="card"><b>${nDone} of ${ids.length} lessons done · ${nPass} of ${lvls.length} quizzes passed</b><div class="bar"><i style="width:${ids.length ? Math.round(100 * nDone / ids.length) : 0}%"></i></div></div>`;
  lvls.forEach((lv, li) => {
    const r = qres(sk, lv.name);
    h += `<h3>${esc(lv.name)}</h3>` + lv.lessons.map((it, ji) => `<div class="skill" data-act="lesson" data-s="${esc(sk)}" data-li="${li}" data-ji="${ji}"><span class="e">${done.has(lid(sk, li, ji)) ? "✅" : "📖"}</span><div>${esc(it)}</div></div>`).join("");
    h += `<button class="btn alt" data-act="quiz" data-s="${esc(sk)}" data-li="${li}">📝 ${r && r.passed ? "✅ " : ""}Quiz for this level${r ? ` (best ${r.score}/${r.total})` : ""}</button>`;
  });
  return h + `<button class="btn" data-act="cert" data-s="${esc(sk)}">🏅 ${cert ? "View my certificate" : "Certificate"}</button>`;
}
function lessonView(sk, li, ji) {
  const lv = S.det[sk] && S.det[sk][li]; if (!lv || !lv.lessons[ji]) return "<p>Not found.</p>";
  const id = lid(sk, li, ji), key = sk + "|" + id, back = `<button class="link" data-act="skill" data-s="${esc(sk)}">← ${esc(sk)}</button>`;
  if (!S.me || !own(sk)) return back + "<p>Unlock this skill first.</p>";
  if (!S.lt[key]) {
    if (S.lerr[key]) return back + `<div class="err">${esc(S.lerr[key])}</div><button class="btn" data-act="retrylesson" data-k="${esc(key)}">Try again</button>`;
    if (!S.load[key]) {
      S.load[key] = 1;
      api("POST", "/lesson/text", { skill: sk, lesson: id }).then(([c, d]) => { delete S.load[key]; if (c === 200) S.lt[key] = d.text; else S.lerr[key] = d.error || "Could not open the lesson."; render(); });
    }
    return back + `<div class="card">⏳ Preparing your lesson. The first time can take up to 30 seconds...</div>`;
  }
  const done = doneSet(sk).has(id);
  const nxt = ji + 1 < lv.lessons.length ? [li, ji + 1] : (S.det[sk][li + 1] ? [li + 1, 0] : null);
  const prv = ji > 0 ? [li, ji - 1] : (li > 0 ? [li - 1, S.det[sk][li - 1].lessons.length - 1] : null);
  return back + `<p class="mut">${esc(lv.name)}</p><h2>${esc(lv.lessons[ji])}</h2><div class="lesson">${md(S.lt[key])}</div>
  <button class="btn ${done ? "alt" : ""}" data-act="done" data-s="${esc(sk)}" data-l="${esc(id)}">${done ? "✅ Done (tap to undo)" : "Mark this lesson as done"}</button>
  <div class="card"><b>📝 Get feedback on your assignment</b><textarea id="work" rows="6" placeholder="Paste or type your assignment work here">${esc(S.fb[key + "#work"] || "")}</textarea>
  <button class="btn alt" data-act="fb" data-s="${esc(sk)}" data-l="${esc(id)}" data-k="${esc(key)}">Get feedback</button>${S.fb[key] ? `<div class="lesson">${md(S.fb[key])}</div>` : ""}</div>
  <div class="grid">${prv ? `<button class="btn alt" data-act="lesson" data-s="${esc(sk)}" data-li="${prv[0]}" data-ji="${prv[1]}">← Previous</button>` : "<span></span>"}${nxt ? `<button class="btn" data-act="lesson" data-s="${esc(sk)}" data-li="${nxt[0]}" data-ji="${nxt[1]}">Next →</button>` : "<span></span>"}</div>`;
}
function quizView(sk, li) {
  const lv = S.det[sk] && S.det[sk][li]; if (!lv) return "<p>Not found.</p>";
  const back = `<button class="link" data-act="skill" data-s="${esc(sk)}">← ${esc(sk)}</button>`;
  if (!S.me || !own(sk)) return back + "<p>Unlock this skill first.</p>";
  const q = S.q;
  if (!q || q.sk !== sk || q.li !== li) {
    S.q = { sk, li, qs: null, picks: [], res: null, loading: true }; S.qerr = "";
    api("POST", "/quiz/play", { skill: sk, level: lv.name }).then(([c, d]) => { if (c === 200) { S.q.qs = d.questions; S.q.picks = d.questions.map(() => -1); } else S.qerr = d.error || "Could not prepare the quiz."; S.q.loading = false; render(); });
    return back + `<div class="card">⏳ Getting your quiz ready...</div>`;
  }
  if (q.loading) return back + `<div class="card">⏳ Getting your quiz ready...</div>`;
  if (!q.qs) return back + `<div class="err">${esc(S.qerr)}</div><button class="btn" data-act="quiz" data-s="${esc(sk)}" data-li="${li}" data-retry="1">Try again</button>`;
  let h = back + `<h2>📝 ${esc(lv.name)}</h2><p class="mut">5 questions. You need 70% to pass. Retake it as often as you like.</p>${flash()}`;
  if (q.res) {
    h += `<div class="card ${q.res.passed ? "ok" : "err"}">You scored ${q.res.score} out of ${q.res.total}. ${q.res.passed ? "Passed! 🎉" : "You need 70% to pass. Review the lessons and try again."}</div>`;
    q.qs.forEach((x, i) => { const r = q.res.review[i], right = q.picks[i] === r.correct;
      h += `<div class="card"><b>${i + 1}. ${esc(x.q)}</b> ${right ? "✅" : "❌"}<br><span class="mut">Your answer: ${esc(x.options[q.picks[i]])}${right ? "" : " · Correct: " + esc(x.options[r.correct])}</span>${r.explanation ? `<br><span class="mut">${esc(r.explanation)}</span>` : ""}</div>`; });
    return h + `<button class="btn" data-act="quiz" data-s="${esc(sk)}" data-li="${li}" data-retry="1">Retake quiz</button>`;
  }
  q.qs.forEach((x, i) => { h += `<div class="card"><b>${i + 1}. ${esc(x.q)}</b>` + x.options.map((o, oi) => `<label class="opt"><input type="radio" name="q${i}" data-act="pick" data-i="${i}" data-o="${oi}" ${q.picks[i] === oi ? "checked" : ""}> ${esc(o)}</label>`).join("") + "</div>"; });
  return h + `<button class="btn" data-act="submitquiz" data-s="${esc(sk)}" data-li="${li}">Submit answers</button>`;
}
function certView(sk) {
  const back = `<button class="link" data-act="skill" data-s="${esc(sk)}">← ${esc(sk)}</button>`;
  if (!S.me || !own(sk)) return back + "<p>Unlock this skill first.</p>";
  const cert = S.me.certs.find(c => c.skill === sk);
  if (cert) {
    if (!S.cp[sk]) {
      if (!S.load["cp" + sk]) { S.load["cp" + sk] = 1; api("POST", "/cert/get", { skill: sk }).then(([c, d]) => { delete S.load["cp" + sk]; S.cp[sk] = c === 200 ? d.cert : { name: S.me.name }; render(); }); }
      return back + `<div class="card">⏳ Loading your certificate...</div>`;
    }
  }
  if (cert) return back + `<h2>🏅 Your certificate</h2>${flash()}${cert.has_photo ? "" : `<div class="card"><b>Your certificate needs your photo.</b>${photoBox()}<button class="btn" data-act="latephoto" data-s="${esc(sk)}">Save my photo</button></div>`}<div class="certbox">${certHtml(Object.assign({}, cert, S.cp[sk]))}</div>
    <button class="btn noprint" onclick="window.print()">🖨 Print or save as PDF</button>
    <div class="card noprint">Your certificate number is <b>${esc(cert.id)}</b>. Enter it on the Jobs tab on the main site to unlock freelance jobs. It works for your account only.</div>`;
  const done = doneSet(sk), ids = allIds(sk), nDone = ids.filter(i => done.has(i)).length, lv = S.det[sk], nPass = lv.filter(l => (qres(sk, l.name) || {}).passed).length;
  const ready = nDone === ids.length && nPass === lv.length;
  let h = back + `<h2>🏅 Certificate</h2>${flash()}<div class="card">✅ Lessons done: <b>${nDone} of ${ids.length}</b><br>✅ Level quizzes passed: <b>${nPass} of ${lv.length}</b></div>`;
  if (!ready) return h + `<p class="mut">Finish every lesson and pass every level quiz to earn your certificate.</p>`;
  return h + `<div class="card"><b>You did it! 🎉</b><p class="mut">Type your two or three legal names exactly as they are on your ID. They go on your certificate and cannot be changed later.</p>
    <input type="text" id="legal" placeholder="e.g. Joseph Kinyanjui Njoroge" value="${esc(S.f.legal || "")}">${photoBox()}
    <label><input type="checkbox" id="agree"> I agree that my photo and names are printed on my certificate and shown when someone checks my certificate number.</label><button class="btn" data-act="getcert" data-s="${esc(sk)}">Get my certificate</button></div>`;
}
const GOWN = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 122" width="96" height="98"><path d="M26 120 L36 78 Q60 92 84 78 L94 120 Z" fill="#1E3A8A"/><path d="M48 82 L60 108 L72 82 Q60 90 48 82Z" fill="#F59E0B"/><rect x="52" y="68" width="16" height="14" rx="6" fill="#E8B98E"/><circle cx="60" cy="58" r="17" fill="#F1C9A5"/><path d="M52 64 Q60 71 68 64" stroke="#8B4A2B" stroke-width="2.4" fill="none" stroke-linecap="round"/><circle cx="54" cy="58" r="2" fill="#3B2300"/><circle cx="66" cy="58" r="2" fill="#3B2300"/><path d="M43 43 v5 q17 8 34 0 v-5 l-17 6z" fill="#1F2937"/><polygon points="60,16 102,31 60,46 18,31" fill="#111827"/><path d="M60 31 L98 33 L98 54" stroke="#F59E0B" stroke-width="2.4" fill="none"/><rect x="95" y="52" width="6" height="12" rx="2" fill="#F59E0B"/><rect x="74" y="98" width="34" height="11" rx="5.5" fill="#FFF3B0" stroke="#B8860B" stroke-width="1.5"/><rect x="87" y="98" width="8" height="11" fill="#DC2626"/></svg>`;
function photoBox() {
  return `<p class="mut">Add a clear, recent photo of your own face (no hats or sunglasses). It is printed on your certificate.</p>
  <input type="file" id="pfile" accept="image/*"><img id="pprev" class="pprev" alt="" ${S.photo ? `src="${S.photo}"` : 'style="display:none"'}>`;
}
function shrinkPhoto(file) {
  return new Promise(res => {
    const img = new Image(), url = URL.createObjectURL(file);
    img.onload = () => {
      const side = Math.min(img.width, img.height), c = document.createElement("canvas"); c.width = c.height = 320;
      const sy = img.height > img.width ? (img.height - side) / 3 : 0;
      c.getContext("2d").drawImage(img, (img.width - side) / 2, sy, side, side, 0, 0, 320, 320);
      let q = 0.82, out = c.toDataURL("image/jpeg", q);
      while (out.length > 140000 && q > 0.4) { q -= 0.1; out = c.toDataURL("image/jpeg", q); }
      URL.revokeObjectURL(url); res(out);
    };
    img.onerror = () => res(null); img.src = url;
  });
}
function gradSvg(photo) {
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 130 172" width="118" height="156" style="display:block;margin:4px auto 0"><defs><clipPath id="gpc"><circle cx="65" cy="80" r="52"/></clipPath></defs>
<circle cx="65" cy="80" r="56" fill="#B8860B"/><image href="${photo}" x="13" y="28" width="104" height="104" preserveAspectRatio="xMidYMid slice" clip-path="url(#gpc)"/>
<path d="M6 172 Q10 126 40 116 Q65 134 90 116 Q120 126 124 172 Z" fill="#1E3A8A"/><path d="M52 118 L65 136 L78 118 Q65 126 52 118Z" fill="#FFFFFF"/>
<path d="M46 120 L65 172 L84 120 L78 118 L65 160 L52 118Z" fill="#F59E0B"/><path d="M30 33 Q65 52 100 33 L100 44 Q65 62 30 44Z" fill="#1F2937"/>
<polygon points="65,4 120,23 65,42 10,23" fill="#111827"/><path d="M65 23 L112 26 L112 60" stroke="#F59E0B" stroke-width="2.6" fill="none"/><rect x="108.5" y="58" width="7" height="14" rx="2" fill="#F59E0B"/></svg>`;
}
function certHtml(c) {
  const date = new Date(c.ts * 1000).toLocaleDateString("en-GB", { timeZone: "Africa/Nairobi", day: "2-digit", month: "long", year: "numeric" });
  return `<div class="cert"><div class="cs">✦ ✦ ✦</div><div>${c.photo ? gradSvg(c.photo) : GOWN}</div><div><img class="clogo" src="logo.png" alt="Skills Academy"></div><div class="ct">Certificate of Completion</div><div class="cl"></div>
  <div class="cg">🎉 Congratulations! 🎉</div><div class="cm">This certificate is proudly presented to</div><div class="cn">${esc(c.name)}</div>
  <div class="cm">for completing every lesson and passing every level quiz in</div><div class="cp">${esc(c.skill)}</div>
  <div class="cm small">Well done on your hard work, discipline and dedication. Keep learning and keep growing!</div>
  <div class="cd">${esc(date)}</div><div class="cm small">Certificate no. <b>${esc(c.id)}</b></div><div class="cs">✦ ✦ ✦</div></div>`;
}

// ---------- routing ----------
function render() {
  if (!S.cat) return;
  const r = (location.hash || "#/").slice(2).split("/"), a = decodeURIComponent(r[1] || "");
  let h;
  if (r[0] === "group") h = group(+a); else if (r[0] === "skill") h = skill(a);
  else if (r[0] === "lesson") h = lessonView(a, +r[2], +r[3]); else if (r[0] === "quiz") h = quizView(a, +r[2]); else if (r[0] === "cert") h = certView(a); else if (r[0] === "bundle") h = bundle(a);
  else if (r[0] === "learning") h = learning(); else if (r[0] === "account") h = account(); else if (r[0] === "signin") h = signin(); else h = home();
  $("#view").innerHTML = h;
  $("#who").textContent = S.me ? S.me.name : "";
  document.querySelectorAll("#nav a").forEach(x => x.classList.toggle("on", x.dataset.n === (r[0] || "home") || (r[0] === "signin" && x.dataset.n === "account")));
}
const nav = h => { location.hash = h; };
const val = id => ($("#" + id) || {}).value || "";
async function afterAuth(code, d) {
  if (code === 200 && d.token) { store(d.token); S.me = d.me; S.mode = "in"; S.f = {}; nav("#/learning"); render(); }
  else { S.err = d.error || "Something went wrong."; render(); }
}
async function poll(id, item) {
  const el = () => $("#paystat");
  for (let i = 0; i < 30; i++) {
    await new Promise(r => setTimeout(r, 3000));
    const [c, d] = await api("GET", "/status/" + id);
    if (c === 200 && d.status === "paid") {
      const [c2, me] = await api("POST", "/me"); if (c2 === 200) S.me = me;
      S.msg = "Payment received" + (d.receipt ? ". M-Pesa code " + d.receipt : "") + ". You can start learning now."; nav("#/learning"); render(); return;
    }
    if (c === 200 && d.status === "failed") { S.err = d.message || "The payment did not go through."; render(); return; }
    if (el()) el().textContent = "Waiting for your M-Pesa PIN... (" + (i + 1) * 3 + "s)";
  }
  S.err = "We did not get a confirmation yet. If money was taken, open Account later: it will appear, or contact support."; render();
}
document.addEventListener("click", async e => {
  const t = e.target.closest("[data-act]");
  if (e.target.closest("a, [data-act]")) { S.err = S.msg = ""; }
  if (!t) return;
  const a = t.dataset.act;
  if (a === "install" && deferred) { deferred.prompt(); await deferred.userChoice; deferred = null; render(); }
  else if (a === "enablepush") {
    if (!("serviceWorker" in navigator) || !("PushManager" in window) || !("Notification" in window)) { S.err = "This browser does not support push notifications. Update Chrome and try again."; render(); return; }
    if (!S.token) { S.err = "Please sign in first."; render(); return; }
    const permission = await Notification.requestPermission();
    if (permission !== "granted") { S.err = permission === "denied" ? "Notifications are blocked for this site. Allow them in Chrome site settings, then try again." : "Notification permission was not granted."; render(); return; }
    const [cfgCode, cfg] = await api("GET", "/community/push/config");
    if (cfgCode !== 200 || !cfg.public_key) { S.err = "Push notifications are not configured on the server yet."; render(); return; }
    try {
      const reg = await navigator.serviceWorker.ready;
      let sub = await reg.pushManager.getSubscription();
      if (!sub) { const raw = atob(cfg.public_key.replace(/-/g, "+").replace(/_/g, "/")); const key = Uint8Array.from(raw, ch => ch.charCodeAt(0)); sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key }); }
      const [code, result] = await api("POST", "/community/push/subscribe", { subscription: sub.toJSON() });
      if (code === 200 && result.ok) S.msg = "Call notifications enabled on this device."; else S.err = result.error || "Could not save this device for call notifications.";
    } catch (err) { S.err = "Could not enable notifications. Check Chrome site permissions and try again."; }
    render();
  }
  else if (a === "home") nav("#/");
  else if (a === "group") nav("#/group/" + t.dataset.i);
  else if (a === "skill" || a === "open") nav("#/skill/" + encodeURIComponent(t.dataset.s));
  else if (a === "bundle") nav("#/bundle/" + encodeURIComponent(t.dataset.k));
  else if (a === "mode") { S.mode = t.dataset.m; render(); }
  else if (a === "lesson") nav(`#/lesson/${encodeURIComponent(t.dataset.s)}/${t.dataset.li}/${t.dataset.ji}`);
  else if (a === "quiz") { if (t.dataset.retry) S.q = null; nav(`#/quiz/${encodeURIComponent(t.dataset.s)}/${t.dataset.li}`); render(); }
  else if (a === "cert") nav("#/cert/" + encodeURIComponent(t.dataset.s));
  else if (a === "retrylesson") { delete S.lerr[t.dataset.k]; render(); }
  else if (a === "pick") { S.q.picks[+t.dataset.i] = +t.dataset.o; }
  else if (a === "submitquiz") {
    if (S.q.picks.includes(-1)) { S.err = "Please answer every question."; render(); return; }
    t.disabled = true; const [c, d] = await api("POST", "/quiz/grade", { skill: t.dataset.s, level: S.det[t.dataset.s][+t.dataset.li].name, picks: S.q.picks });
    if (c === 200) { S.me = d.me; S.q.res = d; } else S.err = d.error || "Could not mark the quiz.";
    render();
  }
  else if (a === "done") { const l = t.dataset.l, isDone = doneSet(t.dataset.s).has(l); const [c, d] = await api("POST", "/progress", { skill: t.dataset.s, lesson: l, done: !isDone }); if (c === 200) S.me = d.me; render(); }
  else if (a === "fb") {
    const work = val("work"); S.fb[t.dataset.k + "#work"] = work; t.disabled = true; t.textContent = "Reading your work...";
    const [c, d] = await api("POST", "/lesson/feedback", { skill: t.dataset.s, lesson: t.dataset.l, work });
    if (c === 200) S.fb[t.dataset.k] = d.text; else S.fb[t.dataset.k] = "**" + (d.error || "Could not get feedback.") + "**";
    render();
  }
  else if (a === "latephoto") {
    if (!S.photo) { S.err = "Please choose your photo first."; render(); return; }
    const [c, d] = await api("POST", "/cert/photo", { skill: t.dataset.s, photo: S.photo });
    if (c === 200) { S.me = d.me; delete S.cp[t.dataset.s]; S.photo = null; S.msg = "Photo saved."; } else S.err = d.error || "Could not save the photo."; render();
  }
  else if (a === "getcert") {
    S.f.legal = val("legal");
    if (!S.photo) { S.err = "Please add your photo first. Certificates are published with a real photo of the student."; render(); return; }
    if (!$("#agree").checked) { S.err = "Please tick the box to agree."; render(); return; }
    t.disabled = true; const [c, d] = await api("POST", "/cert/issue", { skill: t.dataset.s, legal_name: S.f.legal, photo: S.photo }); if (c === 200) { S.me = d.me; S.photo = null; delete S.cp[t.dataset.s]; S.msg = "Congratulations! Your certificate is ready."; } else S.err = d.error || "Could not issue the certificate."; render(); }
  else if (a === "login") { t.disabled = true; S.f.email = val("l_email"); const [c, d] = await api("POST", "/login", { email: val("l_email"), password: val("l_pw") }); afterAuth(c, d); }
  else if (a === "signup") { t.disabled = true; S.f = { name: val("s_name"), email: val("s_email"), adult: $("#s_adult").checked }; const [c, d] = await api("POST", "/signup", { name: val("s_name"), email: val("s_email"), password: val("s_pw"), adult: $("#s_adult").checked, alerts: $("#s_alerts").checked }); afterAuth(c, d); }
  else if (a === "sendcode") { S.fe = val("f_email"); const [c, d] = await api("POST", "/forgot", { email: S.fe }); S.mode = "forgot"; if (c === 200) S.msg = d.message || "If that email has an account, a code was sent."; else S.err = d.error || "Could not send the code."; render(); }
  else if (a === "reset") { const [c, d] = await api("POST", "/reset", { email: val("f_email"), code: val("f_code"), password: val("f_pw") }); if (c === 200) { S.mode = "in"; S.msg = "Password changed. Please sign in."; } else S.err = d.error || "Could not reset the password."; render(); }
  else if (a === "signout") { await api("POST", "/logout"); store(null); S.me = null; nav("#/"); render(); }
  else if (a === "card") {
    t.disabled = true; $("#paystat").textContent = "Opening the secure card page...";
    const [c, d] = await api("POST", "/pay/card", { skill: t.dataset.item, back: "app", currency: t.dataset.cur });
    if (c === 200 && d.already_paid) { const [c2, me] = await api("POST", "/me"); if (c2 === 200) S.me = me; S.msg = "You already own this."; nav("#/learning"); render(); }
    else if (c === 200 && d.url) { try { localStorage.setItem("sa_ref", d.checkout_id); } catch (e) {} location.href = d.url; }
    else { S.err = d.error || "Could not start the card payment."; render(); }
  }
  else if (a === "pay") {
    t.disabled = true; $("#paystat").textContent = "Sending the M-Pesa prompt...";
    const [c, d] = await api("POST", "/pay", { skill: t.dataset.item, phone: val("phone") });
    if (c === 200 && d.already_paid) { const [c2, me] = await api("POST", "/me"); if (c2 === 200) S.me = me; S.msg = "You already own this."; nav("#/learning"); render(); }
    else if (c === 200 && d.checkout_id) { $("#paystat").textContent = "Check your phone and enter your M-Pesa PIN..."; poll(d.checkout_id); }
    else { S.err = d.error || "Could not start the payment."; render(); }
  }
});
document.addEventListener("change", async e => {
  const t = e.target;
  if (t.id === "pfile" && t.files && t.files[0]) { S.photo = await shrinkPhoto(t.files[0]); const pv = $("#pprev"); if (pv && S.photo) { pv.src = S.photo; pv.style.display = "block"; } else if (!S.photo) { S.err = "That picture could not be read. Try another photo."; render(); } return; } if (t.dataset.act !== "alerts" && t.dataset.act !== "reminders") return;
  if (t.dataset.act === "alerts") await api("POST", "/alerts", { alerts: t.checked });
  if (t.dataset.act === "reminders") await api("POST", "/reminders", { reminders: t.checked });
  const [c, me] = await api("POST", "/me"); if (c === 200) S.me = me;
});
document.addEventListener("contextmenu", e => e.preventDefault());
window.addEventListener("hashchange", render);
if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});

(async function start() {
  S.cat = await (await fetch("catalog.json")).json();
  S.det = await (await fetch("details.json")).json();
  if (S.token) { const [c, me] = await api("POST", "/me"); if (c === 200) S.me = me; else if (c === 401) store(null); }
  try { const h = await fetch("/health").then(r => r.json()); S.card = h.card_ready ? (h.card_currency || "KES") : ""; } catch (e) {}
  render();
  let ref = ""; try { ref = localStorage.getItem("sa_ref") || ""; } catch (e) {}
  if (ref && S.me) { try { localStorage.removeItem("sa_ref"); } catch (e) {} pollCard(ref); }
})();
async function pollCard(ref) {
  for (let i = 0; i < 20; i++) {
    const [c, d] = await api("GET", "/status/" + ref);
    if (c === 200 && d.status === "paid") { const [c2, me] = await api("POST", "/me"); if (c2 === 200) S.me = me; S.msg = "Payment received. You can start learning now."; nav("#/learning"); render(); return; }
    if (c === 200 && d.status === "failed") { S.err = d.message || "The card payment did not go through."; render(); return; }
    await new Promise(r => setTimeout(r, 3000));
  }
}
