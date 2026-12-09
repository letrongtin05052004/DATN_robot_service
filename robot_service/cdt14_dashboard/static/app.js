'use strict';
/* ============================================================================
   CDT14 Dashboard — Live Gateway Client (100% REST /api/* + WebSocket /ws)
   Zero local simulation, zero hardcoded credentials.
   ============================================================================ */
const $ = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const pad = (n, l = 2) => String(n).padStart(l, '0');
const deg = r => r * 180 / Math.PI;
const hms = (d = new Date()) => `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const css = n => getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const DPR = () => Math.min(window.devicePixelRatio || 1, 2);

function sizeCanvas(c) {
  const r = c.getBoundingClientRect(), d = DPR();
  const w = Math.max(1, Math.round(r.width * d)), h = Math.max(1, Math.round(r.height * d));
  if (c.width !== w || c.height !== h) { c.width = w; c.height = h; }
  const x = c.getContext('2d');
  x.setTransform(d, 0, 0, d, 0, 0);
  return { x, w: r.width, h: r.height };
}

function toast(msg, cls = 'info') {
  const el = document.createElement('div');
  el.className = 'toast ' + cls;
  el.textContent = msg;
  $('#toasts').appendChild(el);
  setTimeout(() => el.remove(), 3400);
}

/* ============================================================================
   Client State (populated exclusively by Gateway /api/* & /ws)
   ============================================================================ */
const PAGES = ['overview', 'control', 'camera', 'diag', 'ai', 'cost'];
const S = {
  user: null,
  role: null,
  tab: 'overview',
  mode: 'MANUAL',
  estop: false,
  estopConfirmed: false,
  estopConfirmedSeq: 0,
  estopTimer: null,
  gwStale: false,
  lease: { holder: null, lease_id: null, mine: false },
  backup8899: false,
  limits: { vx: [-0.15, 0.50], wz: [-1.20, 1.20] },
  vMax: 0.35,
  wMax: 0.80,
  keys: new Set(),
  layers: { scan: true, cost: true, path: true, trail: true },
  ov: { all: true, person: false, face: true, id: true, emo: true, gaze: true },
  camStream: true,
  faceOrient: false,
  tel: null,
  lastTelAt: 0,
  mapMeta: { resolution: 0.025, origin: [0, 0, 0], width: 280, height: 200 },
  mapImg: null,
  waypoints: {},
  navHistory: [],
  navPath: [],
  trail: [],
  turns: [],
  selTurn: null,
  cost: null,
  logs: [],
  logPaused: false,
  logPending: 0,
  logSrc: 'ALL',
  logLv: { INFO: true, WARN: true, ERR: true },
  logQ: '',
  bootAt: Date.now(),
  rttMs: null,
};

let GW_WS = null, GW_SEQ = 0, GW_PING_ID = 0, GW_PING_T0 = 0, GW_RECONNECT = null;

async function apiReq(method, url, body) {
  const opts = { method, credentials: 'same-origin', headers: {} };
  if (body !== undefined) {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(body);
  }
  const res = await fetch(url, opts);
  const data = await res.json().catch(() => ({ ok: false, error: { message: 'Lỗi phản hồi máy chủ' } }));
  if (!res.ok || data.ok === false) {
    throw Object.assign(
      new Error((data.error && data.error.message) || ('HTTP ' + res.status)),
      { status: res.status, code: data.error && data.error.code }
    );
  }
  return data;
}

/* ============================================================================
   Logs & Events
   ============================================================================ */
function pushLog(src, lv, msg, ts) {
  const e = { ts: ts || hms(), src, lv, msg };
  S.logs.push(e);
  if (S.logs.length > 2000) S.logs.shift();
  if (lv !== 'INFO' || src === 'SYS') {
    const E = $('#events');
    if (E) {
      E.insertAdjacentHTML('afterbegin', `<div class="ev"><span class="t">${esc(e.ts.slice(0, 8))}</span><span class="lv-${e.lv}">${e.lv === 'INFO' ? '·' : e.lv}</span><span>${esc(src === 'SYS' ? msg : src + ': ' + msg)}</span></div>`);
      while (E.childElementCount > 40) E.lastElementChild.remove();
    }
  }
  if (lv === 'ERR' && S.tab !== 'diag') {
    const b = $('#diagBadge');
    if (b) { b.textContent = String((+b.textContent || 0) + 1); b.classList.remove('hidden'); }
  }
  if (S.logPaused) {
    S.logPending++;
    const pn = $('#pausedNote');
    if (pn) { pn.textContent = `Tạm dừng (+${S.logPending} mới)`; pn.classList.remove('hidden'); }
    return;
  }
  if (matchLog(e)) appendLogRow(e);
  const lc = $('#logCount');
  if (lc) lc.textContent = `${S.logs.length} dòng`;
}

function matchLog(e) {
  if (S.logSrc !== 'ALL' && e.src !== S.logSrc) return false;
  if (!S.logLv[e.lv]) return false;
  if (!S.logQ) return true;
  if (S.logQ.startsWith('/') && S.logQ.endsWith('/') && S.logQ.length > 2) {
    try { return new RegExp(S.logQ.slice(1, -1), 'i').test(e.msg); } catch { return true; }
  }
  return e.msg.toLowerCase().includes(S.logQ.toLowerCase());
}

function logRowHtml(e) {
  return `<div class="lg ${e.lv}"><span class="t">${esc(e.ts)}</span><span class="lv-${e.lv}">${e.lv}</span><span class="s">${esc(e.src)}</span><span>${esc(e.msg)}</span></div>`;
}

function appendLogRow(e) {
  const L = $('#logList');
  if (!L) return;
  const atBot = L.scrollHeight - L.scrollTop - L.clientHeight < 30;
  L.insertAdjacentHTML('beforeend', logRowHtml(e));
  while (L.childElementCount > 800) L.firstElementChild.remove();
  if (atBot) L.scrollTop = L.scrollHeight;
}

function renderLogs() {
  const L = $('#logList');
  if (!L) return;
  L.innerHTML = S.logs.filter(matchLog).slice(-800).map(logRowHtml).join('');
  L.scrollTop = L.scrollHeight;
  S.logPending = 0;
  const pn = $('#pausedNote');
  if (pn) pn.classList.add('hidden');
}

/* ============================================================================
   Login, Session & Preflight
   ============================================================================ */
const PF = [
  ['Gateway HTTP', location.host + ' · FastAPI', 'OK'],
  ['WebSocket telemetry', '/ws · 10 Hz', 'OK'],
  ['Auth & Session', 'PBKDF2 · HttpOnly cookie', 'OK'],
  ['Safety Watchdog', '20 Hz · deadman 300 ms', 'OK'],
];

async function runPreflight() {
  $('#pfList').innerHTML = PF.map((p, i) => `<div class="pf-row"><span class="n">${p[0]}</span><span class="d">${p[1]}</span><span class="st stale" id="pf${i}">…</span></div>`).join('');
  $('#pfTime').textContent = hms();
  try {
    const h = await apiReq('GET', '/api/health');
    PF.forEach((p, i) => { const el = $('#pf' + i); if (el) { el.className = 'st ok'; el.textContent = p[2]; } });
    $('#pfFoot').innerHTML = `<span class="st ok">READY</span>&nbsp; CDT14 Gateway ${esc(h.version || '')} sẵn sàng · E-STOP phần mềm luôn khả dụng`;
  } catch {
    $('#pfFoot').innerHTML = `<span class="st fail">OFFLINE</span>&nbsp; Không kết nối được Gateway /api/health`;
  }
}

function setPwEye(show) {
  const b = $('#pwToggle');
  if (!b) return;
  b.setAttribute('aria-label', show ? 'Ẩn mật khẩu' : 'Hiện mật khẩu');
  b.title = show ? 'Ẩn mật khẩu' : 'Hiện mật khẩu';
  b.innerHTML = show
    ? '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M17.94 17.94A10.94 10.94 0 0 1 12 19c-6.5 0-10-7-10-7a21.8 21.8 0 0 1 5.06-5.94"/><path d="M9.9 4.24A10.94 10.94 0 0 1 12 5c6.5 0 10 7 10 7a21.8 21.8 0 0 1-3.17 4.49"/><path d="M14.12 14.12a3 3 0 1 1-4.24-4.24"/><line x1="2" y1="2" x2="22" y2="22"/></svg>'
    : '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/></svg>';
}

$('#pwToggle').addEventListener('click', () => {
  const p = $('#lgPass'), s = p.type === 'password';
  p.type = s ? 'text' : 'password';
  setPwEye(s);
  p.focus();
});

async function refreshInitialData() {
  try {
    const m = await apiReq('GET', '/api/nav/map');
    S.mapMeta = m;
    const img = new Image();
    img.onload = () => { S.mapImg = img; fitMap(); drawMap(); miniFit(); miniDraw(); };
    img.src = m.image + '?v=' + encodeURIComponent(m.sha256 || '');
  } catch {}
  try {
    const tp = await apiReq('GET', '/api/nav/teachpoints');
    S.waypoints = tp.waypoints || {};
    S.navHistory = tp.history || [];
    renderGoals();
    renderNavHist();
  } catch {}
  await refreshAI();
  await refreshCost();
}

async function enterSession(user, role, initialLease) {
  S.user = user;
  S.role = role;
  $('#login').classList.add('hidden');
  $('#app').classList.remove('hidden');
  $('#uName').textContent = role === 'VIEWER' ? `${user} (guest)` : user;
  $('#uRole').textContent = role + ' · session 8h';
  $$('.needs-op').forEach(b => b.disabled = role !== 'OPERATOR');
  $$('#dpad .key').forEach(b => b.disabled = role !== 'OPERATOR');

  if (role === 'OPERATOR') {
    if (initialLease && initialLease.mine) {
      S.lease = initialLease;
    } else {
      try {
        const lr = await apiReq('POST', '/api/control/lease', { action: 'acquire' });
        S.lease = { holder: lr.holder, lease_id: lr.lease_id, mine: true };
      } catch (e) {
        toast(e.message, 'warn');
      }
    }
  } else {
    S.lease = initialLease || { holder: null, lease_id: null, mine: false };
  }
  updateLeaseChip();
  connectGatewayWS();
  await refreshInitialData();
  setPage(S.tab || 'overview');
}

function updateLeaseChip() {
  const lc = $('#leaseChip');
  if (!lc) return;
  if (S.backup8899) {
    lc.className = 'lease view';
    lc.textContent = '8899 ĐANG CHẠY';
  } else if (S.role === 'OPERATOR' && S.lease.holder === S.user) {
    lc.className = 'lease have';
    lc.textContent = 'CONTROL: ' + S.user;
  } else if (S.lease.holder) {
    lc.className = 'lease view';
    lc.textContent = 'HELD BY: ' + S.lease.holder;
  } else {
    lc.className = 'lease view';
    lc.textContent = S.role === 'OPERATOR' ? 'CHƯA GIỮ LEASE' : 'VIEW ONLY · E-STOP khả dụng';
  }
}

$('#loginForm').addEventListener('submit', async e => {
  e.preventDefault();
  $('#lgErr').textContent = '';
  try {
    const res = await apiReq('POST', '/api/auth/login', { user: $('#lgUser').value.trim(), password: $('#lgPass').value });
    pushLog('SYS', 'INFO', `login ok user=${res.user} role=${res.role}`);
    await enterSession(res.user, res.role);
  } catch (err) {
    $('#lgErr').textContent = err.message || 'Sai tên đăng nhập hoặc mật khẩu';
  }
});

async function logout(skipApi = false) {
  releaseAll('logout');
  if (!skipApi) {
    try { await apiReq('POST', '/api/auth/logout'); } catch {}
  }
  if (GW_WS) { try { GW_WS.close(); } catch {} GW_WS = null; }
  clearTimeout(GW_RECONNECT);
  clearTimeout(S.estopTimer);
  S.user = null; S.role = null; S.estop = false; S.estopConfirmed = false;
  document.body.classList.remove('estop');
  $('#estopBanner').classList.add('hidden');
  if ($('#healBanner')) $('#healBanner').classList.add('hidden');
  $('#app').classList.add('hidden');
  $('#login').classList.remove('hidden');
  $('#lgPass').value = '';
  $('#lgPass').type = 'password';
  setPwEye(false);
  $('#lgErr').textContent = '';
  runPreflight();
}
$('#logoutBtn').addEventListener('click', () => logout(false));

/* ============================================================================
   WebSocket /ws Connection & Telemetry Ingestion
   ============================================================================ */
function connectGatewayWS() {
  if (GW_WS && GW_WS.readyState <= 1) return;
  const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
  const ws = new WebSocket(`${proto}//${location.host}/ws`);
  GW_WS = ws;
  ws.onopen = () => { S.lastTelAt = performance.now(); pushLog('SYS', 'INFO', 'WebSocket /ws connected'); clearTimeout(GW_RECONNECT); };
  ws.onmessage = ev => {
    let m; try { m = JSON.parse(ev.data); } catch { return; }
    if (m.t === 'hello') {
      if (m.limits) S.limits = m.limits;
      if (m.lease) { S.lease = m.lease; updateLeaseChip(); }
      if (m.mode) applyModeUI(m.mode);
      // C2: sync E-STOP state from server on connect/reconnect
      if (m.estop) {
        S.estopConfirmed = true;
        showEstopBanner('gateway', m.estop_robot_ack ? 'confirmed' : 'unacked');
      } else if (S.estop) {
        clearEstopBanner('gateway');
      }
    } else if (m.t === 'pong' && m.id === GW_PING_ID) {
      S.rttMs = Math.round(performance.now() - GW_PING_T0);
      $('#rttTxt').textContent = `RTT ${S.rttMs} ms`;
    } else if (m.t === 'telemetry') {
      onTelemetry(m);
    } else if (m.t === 'log' && Array.isArray(m.items)) {
      m.items.forEach(it => pushLog(it.src || 'SYS', it.lv || 'INFO', it.msg || '', it.ts));
    } else if (m.t === 'event') {
      onEvent(m);
    }
  };
  ws.onclose = ev => {
    GW_WS = null;
    if (ev.code === 4401 && S.user) {
      toast('Phiên đăng nhập đã hết hạn', 'warn');
      logout(true);
      return;
    }
    if (S.user) GW_RECONNECT = setTimeout(connectGatewayWS, 2000);
  };
}

function onEvent(m) {
  if (m.kind === 'estop') {
    S.estopConfirmed = true;
    S.estopConfirmedSeq = (S.tel && S.tel.seq) || 0;
    clearTimeout(S.estopTimer);
    showEstopBanner((m.data && m.data.by) || 'gateway', (m.data && m.data.robot_ack) ? 'confirmed' : 'unacked');
  } else if (m.kind === 'estop_reset') {
    clearEstopBanner((m.data && m.data.by) || S.user);
  } else if (m.kind === 'lease_changed' && m.data) {
    S.lease = { ...m.data, mine: m.data.holder === S.user && S.role === 'OPERATOR' };
    updateLeaseChip();
  } else if (m.kind === 'ai_turn' && m.data) {
    S.turns.unshift(m.data);
    S.turns = S.turns.slice(0, 200);
    renderTurns();
    refreshCost();
  } else if (m.kind === 'nav_result' && m.data) {
    const d = m.data;
    const res = d.result || d.state;
    const dur = d.elapsed_s != null ? d.elapsed_s : (d.t != null ? d.t : 0);
    const trav = d.traveled_m != null ? +d.traveled_m : null;
    if (d.goal && res) {
      S.navHistory.unshift({
        goal: d.goal,
        result: res,
        elapsed_s: +dur || 0,
        traveled_m: trav,
        err_cm: d.err_cm != null ? d.err_cm : null,
      });
      S.navHistory = S.navHistory.slice(0, 20);
      renderNavHist();
      const sTxt = trav != null ? `${trav.toFixed(2)} m · ` : '';
      const vTxt = (trav != null && (+dur || 0) > 0) ? ` · v=${(trav / (+dur)).toFixed(2)} m/s` : '';
      const errTxt = d.err_cm != null ? ` · sai số ${(+d.err_cm).toFixed(1)} cm` : '';
      toast(`${d.goal}: ${res} (${sTxt}${(+dur || 0).toFixed(1)} s${vTxt}${errTxt})`, res === 'SUCCEEDED' ? 'ok' : 'warn');
    }
  } else if (m.kind === 'toast' && m.data && m.data.message) {
    toast(m.data.message, 'warn');
  }
}

function setGatewayStale(isStale) {
  if (S.gwStale === isStale) return;
  S.gwStale = isStale;
  document.body.classList.toggle('gw-stale', isStale);
  const b = $('#gwBanner');
  if (b) b.classList.toggle('hidden', !isStale);
  if (isStale) releaseAll();
}

function onTelemetry(m) {
  if (m && m.heal) renderHealBanner(m.heal);
  if (m && m.nav && Array.isArray(m.nav.path)) {
    S.navPath = m.nav.path;
  } else if (m && m.nav && ['IDLE', 'SUCCEEDED', 'CANCELED', 'ABORTED', 'PAUSED_ESTOP'].includes(m.nav.state)) {
    S.navPath = [];
  }
  S.tel = m;
  S.lastTelAt = performance.now();
  if (S.gwStale) setGatewayStale(false);

  if (m.state) {
    S.backup8899 = Boolean(m.state.backup_8899);
    if (m.state.lease) {
      S.lease = { ...m.state.lease, mine: m.state.lease.holder === S.user && S.role === 'OPERATOR' };
      updateLeaseChip();
    }
    if (m.state.mode && m.state.mode !== S.mode) applyModeUI(m.state.mode);
    // C2: confirm E-STOP when server reports estop=true; only auto-clear if confirmed and seq > confirmedSeq + 5
    if (m.state.estop) {
      if (!S.estopConfirmed) S.estopConfirmedSeq = m.seq || 0;
      S.estopConfirmed = true;
      clearTimeout(S.estopTimer);
      showEstopBanner('gateway', m.state.estop_robot_ack ? 'confirmed' : 'unacked');
    } else if (S.estop && S.estopConfirmed && (m.seq || 0) > S.estopConfirmedSeq + 5) {
      clearEstopBanner('gateway');
    }
  }

  // Trail
  if (m.pose) {
    const last = S.trail[S.trail.length - 1];
    if (!last || Math.hypot(m.pose.x - last[0], m.pose.y - last[1]) > 0.08) {
      S.trail.push([m.pose.x, m.pose.y]);
      if (S.trail.length > 400) S.trail.shift();
    }
  }

  // Charts
  if (m.vel) chV.push([m.vel.v_cmd, m.vel.v_meas]);
  if (m.battery) chB.push([m.battery.v]);
  if (m.scan) chF.push([m.scan.front_min_m]);

  renderHeader(m);
  renderActivePage(m);
}

/* ============================================================================
   Header, Mode & Strict B2 E-STOP
   ============================================================================ */
const LINKS = ['ESP32', 'PI5', 'ROS2', 'MQTT', 'AI', 'TABLET'];
$('#links').innerHTML = LINKS.map(n => `<div class="link" id="ln-${n}"><span class="st stale">${n}</span><span class="v">--</span></div>`).join('');
function setLink(n, cls, val) {
  const el = $('#ln-' + n);
  if (!el) return;
  el.firstElementChild.className = 'st ' + cls;
  el.lastElementChild.textContent = val;
}

function applyModeUI(m) {
  S.mode = m;
  $$('#modeSeg button').forEach(b => b.classList.toggle('on', b.dataset.mode === m));
  $('#manualBox').classList.toggle('hidden', m !== 'MANUAL');
  $('#autoBox').classList.toggle('hidden', m !== 'AUTO');
  $('#ctrlMeta').textContent = m === 'MANUAL' ? 'MANUAL · /cmd_vel_smoothed' : 'AUTO · /navigate_to_pose';
  $('#mapHint').textContent = m === 'MANUAL' ? 'MANUAL · lái bằng WASD / mũi tên · cuộn để zoom' : 'AUTO · kéo chuột để đặt 2D Goal Pose · cuộn để zoom';
}

$$('#modeSeg button').forEach(b => b.addEventListener('click', async () => {
  const m = b.dataset.mode;
  if (m === S.mode) return;
  try {
    const r = await apiReq('POST', '/api/control/mode', { mode: m });
    if (m === 'AUTO') releaseAll('mode→AUTO');
    applyModeUI(m);
    pushLog('SYS', 'INFO', `mode → ${m}`);
    const ns = r && r.nav_stack;
    if (ns && ns.enabled) {
      if (ns.state === 'starting') toast('AUTO: Đang khởi động toàn bộ stack Nav2 (~5–8s)...', 'ok');
      else if (ns.state === 'active') toast('AUTO: Nav2 đã sẵn sàng nhận điểm đến', 'ok');
      else if (ns.state === 'stopped') toast('MANUAL: Đã tắt toàn bộ stack tự hành Nav2', 'ok');
      else if (ns.state === 'failed') toast(`Lỗi bật Nav2: ${ns.error || 'xem var/nav2_stack.log'}`, 'err');
    }
  } catch (e) {
    toast(e.message, 'warn');
  }
}));

function showEstopBanner(by, status) {
  S.estop = true;
  document.body.classList.add('estop');
  releaseAll();
  $('#estopBanner').classList.remove('hidden');
  if (status === 'pending') {
    $('#estopWhy').textContent = `Đang gửi E-STOP… (${by})`;
  } else if (status === 'confirmed') {
    $('#estopWhy').textContent = `${by} · ${hms()} · đã xác nhận`;
  } else {
    $('#estopWhy').textContent = 'E-STOP phần mềm chưa xác nhận từ robot — dùng nút E-STOP vật lý';
  }
}

function clearEstopBanner(by) {
  S.estop = false;
  S.estopConfirmed = false;
  S.estopConfirmedSeq = 0;
  clearTimeout(S.estopTimer);
  document.body.classList.remove('estop');
  $('#estopBanner').classList.add('hidden');
  if ($('#healBanner')) $('#healBanner').classList.add('hidden');
  pushLog('ESP32', 'INFO', `E-STOP reset by ${by || S.user}`);
}

async function engageEstop(source) {
  showEstopBanner(S.user || source, 'pending');
  S.estopConfirmed = false;
  const srcKey = source === 'phím SPACE' ? 'key' : 'button';

  if (GW_WS && GW_WS.readyState === 1) {
    try { GW_WS.send(JSON.stringify({ t: 'estop', source: srcKey })); } catch {}
  }

  clearTimeout(S.estopTimer);
  S.estopTimer = setTimeout(async () => {
    if (S.estopConfirmed) return;
    try {
      const res = await apiReq('POST', '/api/control/estop', { source: srcKey });
      S.estopConfirmed = true;
      S.estopConfirmedSeq = (S.tel && S.tel.seq) || 0;
      showEstopBanner(S.user || source, res.robot_ack ? 'confirmed' : 'unacked');
    } catch {
      showEstopBanner(S.user || source, 'unacked');
      toast('E-STOP chưa được xác nhận — dùng nút E-STOP vật lý!', 'err');
    }
  }, 300);
}

async function doResetEstop() {
  if (!S.estop) return;
  if (S.role !== 'OPERATOR') { toast('Chỉ tài khoản OPERATOR mới được reset E-STOP', 'warn'); return; }
  try {
    const res = await apiReq('POST', '/api/control/estop/reset', { hold_ms: 1000 });
    clearEstopBanner(S.user);
    if (res && res.recovery_msg) {
      toast(res.recovery_msg, res.recovery_warn ? 'warn' : 'ok');
    }
  } catch (e) {
    toast(e.message, 'err');
  }
}

$('#estopBtn').addEventListener('click', () => engageEstop('nút E-STOP'));
(function () {
  let t = null, st = 0;
  const b = $('#resetBtn'), f = $('#resetFill');
  const stop = () => { cancelAnimationFrame(t); t = null; f.style.width = '0'; };
  b.addEventListener('pointerdown', e => {
    e.preventDefault();
    st = performance.now();
    const step = () => {
      const p = (performance.now() - st) / 1000;
      f.style.width = Math.min(100, p * 100) + '%';
      if (p >= 1) { stop(); doResetEstop(); } else t = requestAnimationFrame(step);
    };
    t = requestAnimationFrame(step);
  });
  ['pointerup', 'pointerleave', 'pointercancel'].forEach(ev => b.addEventListener(ev, stop));
})();

/* ============================================================================
   Manual Teleop (10 Hz WS deadman + immediate zero on release/blur)
   ============================================================================ */
const KEYMAP = { ArrowUp: 'up', KeyW: 'up', ArrowDown: 'down', KeyS: 'down', ArrowLeft: 'left', KeyA: 'left', ArrowRight: 'right', KeyD: 'right' };
const canDriveManual = () => S.role === 'OPERATOR' && !S.estop && !S.gwStale && S.mode === 'MANUAL';

function sendTeleop(vx, wz) {
  if (!GW_WS || GW_WS.readyState !== 1) return;
  GW_SEQ++;
  try { GW_WS.send(JSON.stringify({ t: 'teleop_cmd', vx, wz, seq: GW_SEQ, ts: Date.now() })); } catch {}
}

function pressKey(k) {
  if (S.keys.has(k)) return;
  S.keys.add(k);
  const el = $(`#dpad [data-k="${k}"]`);
  if (el) { el.classList.add('on'); el.classList.toggle('ignored', !canDriveManual()); }
  if (canDriveManual()) {
    const vx = (S.keys.has('up') ? S.vMax : 0) - (S.keys.has('down') ? Math.min(0.15, S.vMax) : 0);
    const wz = (S.keys.has('left') ? S.wMax : 0) - (S.keys.has('right') ? S.wMax : 0);
    sendTeleop(vx, wz);
  }
}

function releaseKey(k) {
  S.keys.delete(k);
  const el = $(`#dpad [data-k="${k}"]`);
  if (el) el.classList.remove('on', 'ignored');
  if (S.keys.size === 0) sendTeleop(0, 0);
}

function releaseAll() {
  if (S.keys.size) { [...S.keys].forEach(releaseKey); sendTeleop(0, 0); }
}

const isTyping = e => ['input', 'textarea', 'select'].includes(((e.target && e.target.tagName) || '').toLowerCase());
document.addEventListener('keydown', e => {
  if (!S.user) return;
  const typing = isTyping(e);
  if (e.code === 'Space' && !typing) { e.preventDefault(); if (!e.repeat) engageEstop('phím SPACE'); return; }
  if (e.code === 'Escape') { closeModal(); closeChartModal(); $('#help').classList.add('hidden'); if (typing) e.target.blur(); return; }
  if (typing) return;
  const k = KEYMAP[e.code];
  if (k) { e.preventDefault(); pressKey(k); return; }
  if (e.repeat) return;
  if (e.code === 'KeyM') $$('#modeSeg button').find(b => b.dataset.mode !== S.mode)?.click();
  else if (/^Digit[1-6]$/.test(e.code)) setPage(PAGES[+e.code.slice(5) - 1]);
  else if (e.code === 'KeyC') openModal();
  else if (e.key === '?') $('#help').classList.toggle('hidden');
});
document.addEventListener('keyup', e => { const k = KEYMAP[e.code]; if (k) releaseKey(k); });
window.addEventListener('blur', releaseAll);
document.addEventListener('visibilitychange', () => { if (document.hidden) releaseAll(); });

$$('#dpad .key').forEach(b => {
  const k = b.dataset.k;
  b.addEventListener('pointerdown', e => { e.preventDefault(); b.setPointerCapture(e.pointerId); pressKey(k); });
  ['pointerup', 'pointercancel', 'lostpointercapture'].forEach(ev => b.addEventListener(ev, () => releaseKey(k)));
});

$('#vmax')?.addEventListener('input', e => { S.vMax = Math.min(0.50, +e.target.value); $('#vmaxTxt').textContent = S.vMax.toFixed(2) + ' m/s'; });
$('#wmax')?.addEventListener('input', e => { S.wMax = Math.min(1.20, +e.target.value); $('#wmaxTxt').textContent = S.wMax.toFixed(2) + ' rad/s'; });

// C1: Gateway disconnect STALE watchdog (250 ms check, > 1500 ms -> lock UI & D-pad)
setInterval(() => {
  if (!S.user || !S.lastTelAt) return;
  const age = performance.now() - S.lastTelAt;
  if (age > 1500) setGatewayStale(true);
}, 250);

setInterval(() => {
  if (S.user && GW_WS && GW_WS.readyState === 1 && S.keys.size > 0 && canDriveManual()) {
    const vx = (S.keys.has('up') ? S.vMax : 0) - (S.keys.has('down') ? Math.min(0.15, S.vMax) : 0);
    const wz = (S.keys.has('left') ? S.wMax : 0) - (S.keys.has('right') ? S.wMax : 0);
    sendTeleop(vx, wz);
  }
}, 100);

setInterval(() => {
  $('#clock').textContent = hms();
  if (GW_WS && GW_WS.readyState === 1) {
    GW_PING_ID++; GW_PING_T0 = performance.now();
    try { GW_WS.send(JSON.stringify({ t: 'ping', id: GW_PING_ID })); } catch {}
  }
}, 2000);

/* ============================================================================
   Navigation (AUTO) REST Controls
   ============================================================================ */
function renderGoals() {
  const N = (S.tel && S.tel.nav) || { state: 'IDLE', goal: null };
  const active = ['NAVIGATING', 'PLANNING', 'FINAL_PI5', 'REFINE_PI5'].includes(N.state);
  $('#goalList').innerHTML = Object.entries(S.waypoints).map(([n, t]) => {
    const p = t.pose || [0, 0, 0];
    const on = active && N.goal === n;
    let desc = String(t.name || n);
    if (desc.startsWith(n + ' (')) desc = desc.slice(n.length + 2).replace(/\)$/, '');
    else if (desc === n) desc = n === 'home' ? 'Điểm xuất phát (Home)' : '';
    const coord = n === 'home'
      ? `(${p[0].toFixed(2)}, ${p[1].toFixed(2)}, ${deg(p[2]).toFixed(0)}°)`
      : `(${p[0].toFixed(2)}, ${p[1].toFixed(2)})`;
    const sub = desc ? `${desc} · ${coord}` : coord;
    return `<div class="goal ${on ? 'active' : ''}"><div><div class="nm">${esc(n)}</div><div class="lb">${esc(sub)}</div></div><span class="ds" data-dist="${esc(n)}">—</span><button class="btn sm ${on ? '' : 'primary'} needs-op" data-go="${esc(n)}" ${S.role !== 'OPERATOR' || on ? 'disabled' : ''}>${on ? 'ĐANG CHẠY' : active ? 'ĐỔI ĐÍCH' : 'GO'}</button></div>`;
  }).join('');
  $$('[data-go]').forEach(b => b.addEventListener('click', async () => {
    try { await apiReq('POST', '/api/nav/goto', { name: b.dataset.go }); toast('Đã gửi lệnh đi ' + b.dataset.go, 'ok'); }
    catch (e) { toast(e.message, 'err'); }
  }));
}

function renderNavHist() {
  const cls = { SUCCEEDED: 'ok', CANCELED: 'warn', ABORTED: 'fail' };
  $('#navHist').innerHTML = S.navHistory.length
    ? S.navHistory.map(h => {
        const dur = h.elapsed_s != null ? +h.elapsed_s : (+h.t || 0);
        const trav = h.traveled_m != null ? +h.traveled_m : null;
        const res = h.result || h.state || '—';
        const vTitle = (trav != null && dur > 0) ? ` title="v = s/t = ${(trav / dur).toFixed(2)} m/s"` : '';
        return `<tr${vTitle}><td class="mono">${esc(h.goal)}</td><td><span class="st ${cls[res] || 'info'}">${esc(res)}</span></td><td class="r mono">${trav != null ? trav.toFixed(2) : '—'}</td><td class="r mono">${dur.toFixed(1)}</td><td class="r mono">${h.err_cm != null ? (+h.err_cm).toFixed(1) + ' cm' : '—'}</td></tr>`;
      }).join('')
    : '<tr><td colspan="5" class="dim3">chưa có</td></tr>';
}

$('#cancelBtn').addEventListener('click', async () => {
  try { await apiReq('POST', '/api/nav/cancel'); toast('Đã hủy hành trình Nav2', 'warn'); }
  catch (e) { toast(e.message, 'err'); }
});
$('#btnConfirmHome')?.addEventListener('click', async () => {
  try {
    await apiReq('POST', '/api/nav/confirm_pose', { pose: [0.0, 0.0, 0.0] });
    toast('Đã xác nhận Robot ở Home (0, 0, 0) & hội tụ AMCL — bấm GO được ngay!', 'ok');
  } catch (e) { toast(e.message, 'warn'); }
});
$('#btnConfirmAmcl')?.addEventListener('click', async () => {
  const btn = $('#btnConfirmAmcl');
  try {
    if (btn) { btn.disabled = true; btn.textContent = 'Đang dò vị trí...'; }
    toast('Đang xoay quét LiDAR 360° & đối khớp toàn bản đồ (~5s)...', 'info');
    const res = await apiReq('POST', '/api/nav/global_localize');
    const p = res.pose || [0, 0, 0];
    const deg = (p[2] * 180 / Math.PI).toFixed(1);
    const sc = typeof res.score === 'number' ? ` · khớp ${(res.score * 100).toFixed(0)}%` : '';
    toast(`Đã định vị tại (${p[0].toFixed(2)}, ${p[1].toFixed(2)}, ${deg}°${sc}) — bấm GO được ngay!`, res.localized ? 'ok' : 'warn');
  } catch (e) { toast(e.message, 'warn'); }
  finally {
    if (btn) { btn.disabled = false; btn.textContent = 'Tự dò vị trí (AMCL)'; }
  }
});
$('#resumeBtn').addEventListener('click', async () => {
  try { await apiReq('POST', '/api/nav/resume'); toast('Đang tiếp tục hành trình', 'ok'); }
  catch (e) { toast(e.message, 'err'); }
});
$('#tpSave').addEventListener('click', async () => {
  const n = $('#tpName').value.trim();
  const finishSave = async () => {
    toast('Đã lưu teachpoint ' + n, 'ok');
    $('#tpName').value = '';
    const tp = await apiReq('GET', '/api/nav/teachpoints');
    S.waypoints = tp.waypoints || {};
    renderGoals();
  };
  try {
    await apiReq('POST', '/api/nav/teachpoints', { name: n, overwrite: false });
    await finishSave();
  } catch (e) {
    if (e.code === 'TEACHPOINT_EXISTS' && confirm(`${e.message}\n\nBạn có chắc chắn muốn ghi đè điểm "${n}" không?`)) {
      try {
        await apiReq('POST', '/api/nav/teachpoints', { name: n, overwrite: true });
        await finishSave();
      } catch (e2) { toast(e2.message, 'err'); }
      return;
    }
    toast(e.message, 'err');
  }
});

/* ============================================================================
   2D Map + Zoom/Pan (30%–400% + Follow Robot) for Page 2 & Page 1 Mini Map
   ============================================================================ */
let mapC = $('#map');
let MV = { s: 60, baseS: 60, ox: 0, oy: 0, w: 0, h: 0, zoom: 1, panX: 0, panY: 0, follow: false };
const MINI = { c: $('#mapMini'), V: { s: 60, baseS: 60, ox: 0, oy: 0, w: 0, h: 0, zoom: 1, panX: 0, panY: 0, follow: false }, pan: null };
let dragGoal = null, mapPan = null;

const mapOrigX = () => Number(S.mapMeta.origin?.[0] || 0);
const mapOrigY = () => Number(S.mapMeta.origin?.[1] || 0);
const mapWorldW = () => (S.mapMeta.width || 280) * (S.mapMeta.resolution || 0.025);
const mapWorldH = () => (S.mapMeta.height || 200) * (S.mapMeta.resolution || 0.025);
const w2c = (x, y) => [MV.ox + (x - mapOrigX()) * MV.s, MV.oy - (y - mapOrigY()) * MV.s];
const c2w = (px, py) => [(px - MV.ox) / MV.s + mapOrigX(), (MV.oy - py) / MV.s + mapOrigY()];

function applyMapView() {
  if (!MV.w || !MV.h) return;
  MV.s = MV.baseS * MV.zoom;
  const pose = S.tel && S.tel.pose;
  if (MV.follow && pose && pose.x != null && pose.y != null) {
    MV.ox = MV.w / 2 - (pose.x - mapOrigX()) * MV.s;
    MV.oy = MV.h / 2 + (pose.y - mapOrigY()) * MV.s;
  } else {
    MV.ox = (MV.w - mapWorldW() * MV.s) / 2 + MV.panX;
    MV.oy = (MV.h + mapWorldH() * MV.s) / 2 + MV.panY;
  }
  const zv = mapC && mapC.id === 'mapMini' ? $('#mMapZVal') : $('#mapZVal');
  if (zv) zv.textContent = Math.round(MV.zoom * 100) + '%';
  if (!mapC || mapC.id === 'map') { const fb = $('#mapFollow'); if (fb) fb.classList.toggle('on', MV.follow); }
}

function fitMap() {
  if (!mapC || !mapC.clientWidth || !mapC.clientHeight) return;
  const { w, h } = sizeCanvas(mapC);
  MV.w = w; MV.h = h;
  MV.baseS = Math.min((w - 36) / mapWorldW(), (h - 36) / mapWorldH());
  applyMapView();
}

function setMapZoom(nz, ax, ay) {
  const z = clamp(nz, 0.3, 4.0);
  const cx = ax != null ? ax : MV.w / 2, cy = ay != null ? ay : MV.h / 2;
  const [wx, wy] = c2w(cx, cy);
  MV.zoom = z; MV.s = MV.baseS * MV.zoom;
  if (!MV.follow) {
    MV.panX = (cx - (wx - mapOrigX()) * MV.s) - (MV.w - mapWorldW() * MV.s) / 2;
    MV.panY = (cy + (wy - mapOrigY()) * MV.s) - (MV.h + mapWorldH() * MV.s) / 2;
  }
  applyMapView();
  drawMap();
}

function resetMapZoom() { MV.zoom = 1; MV.panX = 0; MV.panY = 0; MV.follow = false; applyMapView(); drawMap(); }
function withMini(fn) { const a = mapC, b = MV; mapC = MINI.c; MV = MINI.V; try { fn(); } finally { mapC = a; MV = b; } }
function miniFit() { withMini(fitMap); }
function miniDraw() { if (!MINI.c || !MINI.c.clientWidth || !MINI.c.clientHeight) return; if (!MINI.V.w) miniFit(); withMini(drawMap); }

function drawArrow(x, px, py, a, len, col, lw = 2) {
  x.strokeStyle = col; x.fillStyle = col; x.lineWidth = lw;
  const ex = px + Math.cos(a) * len, ey = py - Math.sin(a) * len;
  x.beginPath(); x.moveTo(px, py); x.lineTo(ex, ey); x.stroke();
  x.beginPath(); x.moveTo(ex, ey);
  x.lineTo(ex - Math.cos(a - 0.45) * 7, ey + Math.sin(a - 0.45) * 7);
  x.lineTo(ex - Math.cos(a + 0.45) * 7, ey + Math.sin(a + 0.45) * 7);
  x.closePath(); x.fill();
}

function drawMap() {
  if (!mapC || !mapC.clientWidth || !mapC.clientHeight) return;
  if (!MV.w || !MV.h) fitMap();
  if (MV.follow) applyMapView();
  const { x, w, h } = sizeCanvas(mapC);
  const ox = mapOrigX(), oy = mapOrigY(), ww = mapWorldW(), wh = mapWorldH(), s = MV.s;
  x.fillStyle = '#E7ECF3'; x.fillRect(0, 0, w, h);
  const [ax, ay] = w2c(ox, oy + wh);
  if (S.mapImg) {
    x.imageSmoothingEnabled = false;
    x.drawImage(S.mapImg, ax, ay, ww * s, wh * s);
    x.imageSmoothingEnabled = true;
  } else {
    x.fillStyle = '#F8FAFC'; x.fillRect(ax, ay, ww * s, wh * s);
  }
  // 1-meter world grid aligned with map origin (ox, oy)
  for (let gx = Math.ceil(ox); gx <= ox + ww + 1e-6; gx += 1) {
    const [px] = w2c(gx, oy);
    x.strokeStyle = gx === 0 ? 'rgba(21,62,144,.22)' : 'rgba(148,163,184,.16)';
    x.lineWidth = gx === 0 ? 1.2 : 0.8;
    x.beginPath(); x.moveTo(px, ay); x.lineTo(px, ay + wh * s); x.stroke();
  }
  for (let gy = Math.ceil(oy); gy <= oy + wh + 1e-6; gy += 1) {
    const [, py] = w2c(ox, gy);
    x.strokeStyle = gy === 0 ? 'rgba(21,62,144,.22)' : 'rgba(148,163,184,.16)';
    x.lineWidth = gy === 0 ? 1.2 : 0.8;
    x.beginPath(); x.moveTo(ax, py); x.lineTo(ax + ww * s, py); x.stroke();
  }
  x.strokeStyle = '#334155'; x.lineWidth = 1.6; x.strokeRect(ax, ay, ww * s, wh * s);

  const m = S.tel;
  if (m) {
    const R = m.pose;
    if (S.layers.trail && S.trail.length > 1) {
      x.strokeStyle = '#94A3B8'; x.lineWidth = 1.5; x.setLineDash([3, 3]); x.beginPath();
      S.trail.forEach((p, i) => { const [a, b] = w2c(p[0], p[1]); i ? x.lineTo(a, b) : x.moveTo(a, b); });
      x.stroke(); x.setLineDash([]);
    }
    const navPath = (m.nav && Array.isArray(m.nav.path)) ? m.nav.path : S.navPath;
    if (S.layers.path && Array.isArray(navPath) && navPath.length > 1) {
      x.save();
      x.lineCap = 'round';
      x.lineJoin = 'round';
      x.strokeStyle = 'rgba(255,255,255,0.85)';
      x.lineWidth = 5.4;
      x.beginPath();
      navPath.forEach((p, i) => { const [a, b] = w2c(p[0], p[1]); i ? x.lineTo(a, b) : x.moveTo(a, b); });
      x.stroke();
      x.strokeStyle = '#16A34A';
      x.lineWidth = 3.2;
      x.beginPath();
      navPath.forEach((p, i) => { const [a, b] = w2c(p[0], p[1]); i ? x.lineTo(a, b) : x.moveTo(a, b); });
      x.stroke();
      const endPt = navPath[navPath.length - 1];
      const [ex, ey] = w2c(endPt[0], endPt[1]);
      x.fillStyle = '#22C55E';
      x.strokeStyle = '#FFFFFF';
      x.lineWidth = 1.8;
      x.beginPath(); x.arc(ex, ey, 4.5, 0, Math.PI * 2); x.fill(); x.stroke();
      x.restore();
    }
    if (S.layers.scan && m.scan && Array.isArray(m.scan.r_cm)) {
      x.fillStyle = '#DB2777';
      const a0 = m.scan.angle_min || -Math.PI, inc = m.scan.inc || (2 * Math.PI / 180);
      const cY = Math.cos(R.yaw), sY = Math.sin(R.yaw);
      const lx = R.x + 0.165 * cY - 0.020 * sY;
      const ly = R.y + 0.165 * sY + 0.020 * cY;
      for (let i = 0; i < m.scan.r_cm.length; i++) {
        const cm = m.scan.r_cm[i];
        if (!cm || cm >= 790) continue;
        const d0 = cm / 100.0, ang = R.yaw + a0 + i * inc;
        const [px, py] = w2c(lx + Math.cos(ang) * d0, ly + Math.sin(ang) * d0);
        x.fillRect(px - 1.3, py - 1.3, 2.6, 2.6);
      }
    }
    // Teachpoints — styled pins + crisp pill badges with anti-overlap layout
    const isMini = mapC && mapC.id === 'mapMini';
    const fontPx = isMini ? 10 : 11.5;
    x.font = `600 ${fontPx}px ` + css('--sans');
    const padX = isMini ? 4 : 6, pillH = isMini ? 14 : 17, rad = 4;
    const placed = [];
    const overlaps = (b) => placed.some(o => !(b.x + b.w + 2 < o.x || o.x + o.w + 2 < b.x || b.y + b.h + 2 < o.y || o.y + o.h + 2 < b.y));
    const drawPill = (bx, by, bw, bh, bg, brd) => {
      x.beginPath();
      x.moveTo(bx + rad, by);
      x.lineTo(bx + bw - rad, by);
      x.quadraticCurveTo(bx + bw, by, bx + bw, by + rad);
      x.lineTo(bx + bw, by + bh - rad);
      x.quadraticCurveTo(bx + bw, by + bh, bx + bw - rad, by + bh);
      x.lineTo(bx + rad, by + bh);
      x.quadraticCurveTo(bx, by + bh, bx, by + bh - rad);
      x.lineTo(bx, by + rad);
      x.quadraticCurveTo(bx, by, bx + rad, by);
      x.closePath();
      x.fillStyle = bg; x.fill();
      x.strokeStyle = brd; x.lineWidth = 1; x.stroke();
    };
    const wpEntries = Object.entries(S.waypoints);
    // Draw pin markers first so pills always render crisply on top
    const wpMeta = wpEntries.map(([n, t]) => {
      const p = t.pose || [0, 0, 0];
      const [px, py] = w2c(p[0], p[1]);
      const isHome = n.toLowerCase() === 'home';
      const act = m.nav && m.nav.goal === n && ['NAVIGATING', 'PLANNING', 'FINAL_PI5', 'REFINE_PI5'].includes(m.nav.state);
      const fill = act ? '#F59E0B' : (isHome ? '#059669' : '#1D4ED8');
      const ring = act ? '#0E2A63' : '#FFFFFF';
      const rDot = act ? (isMini ? 5.5 : 6.5) : (isMini ? 3.8 : 4.6);
      if (act) {
        x.fillStyle = 'rgba(245,158,11,.28)';
        x.beginPath(); x.arc(px, py, rDot + 5, 0, 7); x.fill();
      }
      // Subtle heading arrow
      const arrLen = isMini ? 10 : 13;
      drawArrow(x, px, py, p[2], arrLen, act ? '#B45309' : (isHome ? '#047857' : '#64748B'), 1.3);
      // Pin dot with white halo
      x.fillStyle = ring; x.beginPath(); x.arc(px, py, rDot + 1.4, 0, 7); x.fill();
      x.fillStyle = fill; x.beginPath(); x.arc(px, py, rDot, 0, 7); x.fill();
      return { n, p, px, py, isHome, act, fill };
    });
    // Place pill labels with smart collision avoidance
    for (const wp of wpMeta) {
      const { n, p, px, py, isHome, act } = wp;
      const label = isHome ? 'HOME' : n;
      const tw = x.measureText(label).width;
      const bw = tw + padX * 2, bh = pillH;
      // Smart corridor-aware preferred direction (keep labels outside corridor)
      const off = isMini ? 7 : 10;
      const rightSide = (p[0] > 0.5 && p[1] > 1.0) || isHome;
      const topWall = p[1] > 13.0 || (p[1] > 4.6 && p[1] < 8.0);
      const posTop = [px - bw / 2, py - off - bh];
      const posBot = [px - bw / 2, py + off];
      const posRight = [px + off, py - bh / 2];
      const posLeft = [px - off - bw, py - bh / 2];
      const cands = rightSide
        ? [posRight, posLeft, posTop, posBot, [px + off, py - off - bh], [px + off, py + off]]
        : topWall
          ? [posTop, posBot, posRight, posLeft, [px + off, py - off - bh], [px - off - bw, py - off - bh]]
          : [posBot, posTop, posRight, posLeft, [px + off, py + off], [px - off - bw, py + off]];
      let chosen = { x: cands[0][0], y: cands[0][1], w: bw, h: bh };
      for (const [cx, cy] of cands) {
        const box = { x: cx, y: cy, w: bw, h: bh };
        if (!overlaps(box)) { chosen = box; break; }
      }
      placed.push(chosen);
      const bg = act ? '#FEF3C7' : (isHome ? '#ECFDF5' : 'rgba(255,255,255,0.93)');
      const brd = act ? '#D97706' : (isHome ? '#059669' : '#93C5FD');
      const txtCol = act ? '#92400E' : (isHome ? '#065F46' : '#0F172A');
      drawPill(chosen.x, chosen.y, chosen.w, chosen.h, bg, brd);
      x.fillStyle = txtCol;
      x.textAlign = 'center';
      x.textBaseline = 'middle';
      x.fillText(label, chosen.x + chosen.w / 2, chosen.y + chosen.h / 2 + 0.5);
    }
    // Robot
    const [rx, ry] = w2c(R.x, R.y);
    const rr = Math.max(7, 0.22 * s);
    if (m.collision && m.collision.state !== 'none') {
      x.setLineDash([4, 3]); x.lineWidth = 1.5;
      x.strokeStyle = m.collision.state === 'stop' ? '#DC2626' : '#B45309';
      x.beginPath(); x.arc(rx, ry, (m.collision.state === 'stop' ? 0.33 : 0.60) * s, 0, 7); x.stroke(); x.setLineDash([]);
    }
    x.fillStyle = S.estop ? 'rgba(220,38,38,.88)' : 'rgba(21,62,144,.90)';
    x.strokeStyle = S.estop ? '#DC2626' : '#0E2A63';
    x.lineWidth = 2; x.beginPath(); x.arc(rx, ry, rr, 0, 7); x.fill(); x.stroke();
    x.strokeStyle = '#F5A800'; x.lineWidth = 3; x.lineCap = 'round';
    x.beginPath(); x.moveTo(rx, ry); x.lineTo(rx + Math.cos(R.yaw) * rr * 0.9, ry - Math.sin(R.yaw) * rr * 0.9); x.stroke(); x.lineCap = 'butt';
  }
  if (dragGoal && mapC.id === 'map') {
    const [a, b] = w2c(dragGoal.x, dragGoal.y);
    const yaw = Math.atan2(dragGoal.cy - dragGoal.y, dragGoal.cx - dragGoal.x);
    drawArrow(x, a, b, dragGoal.moved ? yaw : 0, 26, '#153E90', 2);
  }
  const scM = s > 180 ? 0.5 : s < 25 ? 5 : s < 45 ? 2 : 1, scPx = scM * s, sx = 14, sy = h - 14;
  x.strokeStyle = '#334155'; x.lineWidth = 1.5;
  x.beginPath(); x.moveTo(sx, sy - 4); x.lineTo(sx, sy); x.lineTo(sx + scPx, sy); x.lineTo(sx + scPx, sy - 4); x.stroke();
  x.fillStyle = '#334155'; x.font = '12px ' + css('--sans'); x.textAlign = 'left'; x.textBaseline = 'bottom';
  x.fillText(scM + ' m', sx + scPx + 6, sy + 2);
}

mapC.addEventListener('wheel', e => { e.preventDefault(); const r = mapC.getBoundingClientRect(); setMapZoom(MV.zoom * (e.deltaY < 0 ? 1.15 : 1 / 1.15), e.clientX - r.left, e.clientY - r.top); }, { passive: false });
mapC.addEventListener('pointerdown', e => {
  const r = mapC.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
  if (e.button === 1 || e.shiftKey || S.mode !== 'AUTO') {
    e.preventDefault(); mapC.setPointerCapture(e.pointerId);
    mapPan = { sx: mx, sy: my, ox: MV.panX, oy: MV.panY }; mapC.style.cursor = 'grabbing'; return;
  }
  if (S.role !== 'OPERATOR') return;
  const [wx, wy] = c2w(mx, my);
  mapC.setPointerCapture(e.pointerId);
  dragGoal = { x: wx, y: wy, cx: wx, cy: wy, moved: false };
});
mapC.addEventListener('pointermove', e => {
  const r = mapC.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
  if (mapPan) { MV.follow = false; MV.panX = mapPan.ox + (mx - mapPan.sx); MV.panY = mapPan.oy + (my - mapPan.sy); applyMapView(); drawMap(); return; }
  const [wx, wy] = c2w(mx, my);
  $('#fCur').textContent = `${wx.toFixed(2)}, ${wy.toFixed(2)} m`;
  if (dragGoal) { dragGoal.cx = wx; dragGoal.cy = wy; if (Math.hypot(wx - dragGoal.x, wy - dragGoal.y) > 0.08) dragGoal.moved = true; drawMap(); }
});
mapC.addEventListener('pointerup', async () => {
  if (mapPan) { mapPan = null; mapC.style.cursor = ''; return; }
  if (!dragGoal) return;
  const g = dragGoal; dragGoal = null;
  const yaw = g.moved ? Math.atan2(g.cy - g.y, g.cx - g.x) : 0;
  try { await apiReq('POST', '/api/nav/goto', { pose: [g.x, g.y, yaw], frame: 'map' }); toast('Đã gửi 2D Goal Pose', 'ok'); }
  catch (e) { toast(e.message, 'err'); }
});
$('#mapZIn').addEventListener('click', () => setMapZoom(MV.zoom * 1.25));
$('#mapZOut').addEventListener('click', () => setMapZoom(MV.zoom / 1.25));
$('#mapZVal').addEventListener('click', resetMapZoom);
$('#mapZFit').addEventListener('click', resetMapZoom);
$('#mapFollow').addEventListener('click', () => { MV.follow = !MV.follow; if (MV.follow && MV.zoom < 1.4) MV.zoom = 1.6; applyMapView(); drawMap(); });

MINI.c.addEventListener('wheel', e => { e.preventDefault(); const r = MINI.c.getBoundingClientRect(); withMini(() => setMapZoom(MV.zoom * (e.deltaY < 0 ? 1.15 : 1 / 1.15), e.clientX - r.left, e.clientY - r.top)); }, { passive: false });
MINI.c.addEventListener('pointerdown', e => { e.preventDefault(); MINI.c.setPointerCapture(e.pointerId); const r = MINI.c.getBoundingClientRect(); MINI.pan = { sx: e.clientX - r.left, sy: e.clientY - r.top, ox: MINI.V.panX, oy: MINI.V.panY }; MINI.c.style.cursor = 'grabbing'; });
MINI.c.addEventListener('pointermove', e => { if (!MINI.pan) return; const r = MINI.c.getBoundingClientRect(); MINI.V.panX = MINI.pan.ox + ((e.clientX - r.left) - MINI.pan.sx); MINI.V.panY = MINI.pan.oy + ((e.clientY - r.top) - MINI.pan.sy); withMini(() => { applyMapView(); drawMap(); }); });
MINI.c.addEventListener('pointerup', () => { if (MINI.pan) { MINI.pan = null; MINI.c.style.cursor = ''; } });
$('#mMapZIn').addEventListener('click', () => withMini(() => setMapZoom(MV.zoom * 1.25)));
$('#mMapZOut').addEventListener('click', () => withMini(() => setMapZoom(MV.zoom / 1.25)));
$('#mMapZVal').addEventListener('click', () => withMini(resetMapZoom));
$('#mMapZFit').addEventListener('click', () => withMini(resetMapZoom));
$$('[data-layer]').forEach(c => c.addEventListener('change', () => { S.layers[c.dataset.layer] = c.checked; drawMap(); miniDraw(); }));

/* ============================================================================
   Telemetry Charts — IEEE / ISO 80000 Publication-Grade XY Plots + Expand Modal
   ============================================================================ */
function niceStep(range, targetTicks) {
  if (!isFinite(range) || range <= 0) return 1;
  const rough = range / Math.max(1, targetTicks);
  const exp = Math.floor(Math.log10(rough));
  const pow = Math.pow(10, exp);
  const frac = rough / pow;
  const nice = frac <= 1.2 ? 1 : frac <= 2.4 ? 2 : frac <= 3.5 ? 2.5 : frac <= 7 ? 5 : 10;
  return nice * pow;
}

class Chart {
  constructor(c, o) {
    this.c = c;
    this.o = o;
    this.s = o.series.map(s => ({ ...s, d: [] }));
    this.n = 150; // 150 samples @ 10 Hz = 15 s
    this.hz = 10;
  }
  push(vals) {
    this.s.forEach((s, i) => {
      s.d.push(vals[i]);
      if (s.d.length > this.n) s.d.shift();
    });
  }
  _range(forceZero = false, targetTicks = 4) {
    let lo = this.o.min, hi = this.o.max;
    if (lo == null || hi == null) {
      let a = Infinity, b = -Infinity;
      this.s.forEach(s => s.d.forEach(v => {
        if (v != null && isFinite(v)) { a = Math.min(a, v); b = Math.max(b, v); }
      }));
      if (!isFinite(a)) { a = 0; b = this.o.defaultMax ?? 1; }
      if (forceZero) { a = Math.min(a, 0); b = Math.max(b, 0); }
      if (Math.abs(b - a) < 1e-6) {
        if (a === 0 && this.o.defaultMax) { lo = 0; hi = this.o.defaultMax; }
        else { lo = a - 0.5; hi = b + 0.5; }
      } else {
        const pdd = Math.max((b - a) * 0.1, 0.05);
        lo = lo ?? (forceZero && a >= 0 ? 0 : a - pdd);
        hi = hi ?? b + pdd;
      }
    } else if (forceZero) {
      lo = Math.min(lo, 0);
      hi = Math.max(hi, 0);
    }
    const step = niceStep(hi - lo, targetTicks);
    const nLo = Math.floor(lo / step + 1e-9) * step;
    const nHi = Math.ceil(hi / step - 1e-9) * step;
    return [nLo, nHi, step];
  }
  drawTo(canvas, opts = {}) {
    if (!canvas || !canvas.clientWidth || !canvas.clientHeight) return null;
    const expanded = Boolean(opts.expanded);
    const forceZero = Boolean(opts.forceZero);
    const hover = opts.hover || null;
    const { x, w, h } = sizeCanvas(canvas);
    x.fillStyle = '#FFFFFF';
    x.fillRect(0, 0, w, h);

    const L = expanded ? 76 : 52;
    const Rr = expanded ? 24 : 14;
    const T = expanded ? 22 : 10;
    const B = expanded ? 48 : 24;
    const pw = Math.max(24, w - L - Rr);
    const ph = Math.max(24, h - T - B);
    const targetYTicks = expanded ? 6 : 3;
    const [lo, hi, yStep] = this._range(forceZero, targetYTicks);
    const dec = yStep < 0.1 ? 2 : yStep < 1 ? 1 : 0;
    const spanS = (this.n - 1) / this.hz;
    const Y = v => T + ph - ((v - lo) / (hi - lo)) * ph;
    const X = i => L + pw * (i / (this.n - 1));
    const Xt = sec => L + pw * (1 + sec / spanS);

    // 1. Major & minor Y gridlines + inward ticks (IEEE / ISO 80000 style)
    const tickMajor = expanded ? 6 : 4;
    const tickMinor = expanded ? 3 : 2;
    x.font = `${expanded ? 11.5 : 10}px ` + css('--mono');
    x.textAlign = 'right';
    x.textBaseline = 'middle';
    const yCount = Math.round((hi - lo) / yStep);
    for (let k = 0; k <= yCount; k++) {
      const v = lo + k * yStep;
      const py = Y(v);
      const isZero = Math.abs(v) < yStep * 1e-4;
      // Major horizontal gridline
      if (k > 0 && k < yCount) {
        x.strokeStyle = isZero ? '#94A3B8' : '#E2E8F0';
        x.lineWidth = isZero ? 1.1 : 0.8;
        x.beginPath(); x.moveTo(L, py); x.lineTo(L + pw, py); x.stroke();
      }
      // Inward major tick on left & right frame
      x.strokeStyle = '#1E293B';
      x.lineWidth = 1;
      x.beginPath(); x.moveTo(L, py); x.lineTo(L + tickMajor, py); x.stroke();
      if (expanded) {
        x.beginPath(); x.moveTo(L + pw, py); x.lineTo(L + pw - tickMajor, py); x.stroke();
      }
      // Label
      x.fillStyle = isZero ? '#0F172A' : '#334155';
      x.font = `${isZero ? 700 : 400} ${expanded ? 11.5 : 10}px ` + css('--mono');
      x.fillText((isZero ? 0 : v).toFixed(dec), L - 7, py);

      // Minor midpoint tick & subtle grid
      if (k < yCount) {
        const pyMid = Y(v + yStep * 0.5);
        if (expanded) {
          x.strokeStyle = '#F1F5F9';
          x.lineWidth = 0.7;
          x.beginPath(); x.moveTo(L, pyMid); x.lineTo(L + pw, pyMid); x.stroke();
        }
        x.strokeStyle = '#475569';
        x.lineWidth = 0.8;
        x.beginPath(); x.moveTo(L, pyMid); x.lineTo(L + tickMinor, pyMid); x.stroke();
        if (expanded) {
          x.beginPath(); x.moveTo(L + pw, pyMid); x.lineTo(L + pw - tickMinor, pyMid); x.stroke();
        }
      }
    }

    // 2. Major & minor X gridlines (nice time intervals: 3s expanded, 5s compact)
    const tStep = expanded ? 3 : 5;
    x.textAlign = 'center';
    x.textBaseline = 'top';
    for (let sec = -Math.floor(spanS / tStep) * tStep; sec <= 0.001; sec += tStep) {
      const px = Xt(sec);
      const isZero = Math.abs(sec) < 1e-4;
      if (!isZero && px > L + 1) {
        x.strokeStyle = '#E2E8F0';
        x.lineWidth = 0.8;
        x.beginPath(); x.moveTo(px, T); x.lineTo(px, T + ph); x.stroke();
      }
      x.strokeStyle = '#1E293B';
      x.lineWidth = 1;
      x.beginPath(); x.moveTo(px, T + ph); x.lineTo(px, T + ph - tickMajor); x.stroke();
      if (expanded) {
        x.beginPath(); x.moveTo(px, T); x.lineTo(px, T + tickMajor); x.stroke();
      }
      x.fillStyle = isZero ? '#0F172A' : '#334155';
      x.font = `${isZero ? 700 : 400} ${expanded ? 11.5 : 10}px ` + css('--mono');
      x.fillText(isZero ? '0' : `${sec}`, px, T + ph + 5);

      // Minor X tick
      const midSec = sec + tStep * 0.5;
      if (midSec < 0) {
        const pxMid = Xt(midSec);
        x.strokeStyle = '#475569';
        x.lineWidth = 0.8;
        x.beginPath(); x.moveTo(pxMid, T + ph); x.lineTo(pxMid, T + ph - tickMinor); x.stroke();
        if (expanded) {
          x.beginPath(); x.moveTo(pxMid, T); x.lineTo(pxMid, T + tickMinor); x.stroke();
        }
      }
    }

    // 3. Engineering threshold reference lines (e.g. STOP/SLOWDOWN/Low-Bat)
    if (Array.isArray(this.o.refs)) {
      for (const ref of this.o.refs) {
        if (ref.y < lo || ref.y > hi) continue;
        const ry = Y(ref.y);
        x.save();
        x.strokeStyle = ref.color;
        x.lineWidth = 1.1;
        x.setLineDash([4, 3]);
        x.beginPath(); x.moveTo(L, ry); x.lineTo(L + pw, ry); x.stroke();
        x.restore();
        if (expanded && ref.label) {
          x.fillStyle = ref.color;
          x.font = '600 10.5px ' + css('--sans');
          x.textAlign = 'left';
          x.textBaseline = 'bottom';
          x.fillText(ref.label, L + 8, ry - 3);
        }
      }
    }

    // 4. Coordinate zero line y = 0
    if (lo <= 0 && hi >= 0) {
      const y0 = Y(0);
      x.save();
      x.strokeStyle = '#1E293B';
      x.lineWidth = expanded ? 1.4 : 1.0;
      x.setLineDash([6, 4]);
      x.beginPath(); x.moveTo(L, y0); x.lineTo(L + pw, y0); x.stroke();
      x.restore();
    }

    // 5. Data series (clipped strictly inside plot frame, IEEE Okabe-Ito palette + dash style)
    x.save();
    x.beginPath();
    x.rect(L, T, pw, ph);
    x.clip();
    const off = this.n - this.s[0].d.length;
    this.s.forEach(s => {
      if (s.d.length < 2) return;
      x.save();
      x.strokeStyle = s.color;
      x.lineWidth = expanded ? 2.2 : 1.8;
      x.lineJoin = 'round';
      x.lineCap = 'round';
      if (s.dash) x.setLineDash(s.dash);
      x.beginPath();
      let started = false;
      s.d.forEach((v, i) => {
        if (v == null || !isFinite(v)) { started = false; return; }
        const px = X(i + off), py = Y(v);
        if (!started) { x.moveTo(px, py); started = true; } else { x.lineTo(px, py); }
      });
      x.stroke();
      x.restore();
    });
    x.restore();

    // 6. Closed 4-sided IEEE/ISO scientific border frame
    x.strokeStyle = '#1E293B';
    x.lineWidth = expanded ? 1.3 : 1.1;
    x.strokeRect(L, T, pw, ph);

    // 7. ISO 80000 Axis Titles ("Quantity [SI unit]") + In-plot Legend Box (expanded)
    if (expanded) {
      x.fillStyle = '#0F172A';
      x.font = '600 12.5px ' + css('--sans');
      x.textAlign = 'center';
      x.textBaseline = 'bottom';
      x.fillText('Thời gian, t [s]', L + pw / 2, h - 6);
      x.save();
      x.translate(18, T + ph / 2);
      x.rotate(-Math.PI / 2);
      x.textAlign = 'center';
      x.textBaseline = 'top';
      const yLbl = this.o.axisY || (this.o.unit ? `${this.o.title} [${this.o.unit}]` : this.o.title);
      x.fillText(yLbl, 0, 0);
      x.restore();

      // Publication-style boxed legend inside upper-right corner
      const legPad = 8, rowH = 18, lineW = 20;
      x.font = '500 11.5px ' + css('--sans');
      const maxTw = Math.max(...this.s.map(s => x.measureText(s.label || s.name).width));
      const boxW = legPad * 2 + lineW + 8 + maxTw;
      const boxH = legPad * 2 + this.s.length * rowH - 4;
      const bx = L + pw - boxW - 10, by = T + 10;
      x.fillStyle = 'rgba(255,255,255,0.94)';
      x.fillRect(bx, by, boxW, boxH);
      x.strokeStyle = '#94A3B8';
      x.lineWidth = 1;
      x.strokeRect(bx, by, boxW, boxH);
      this.s.forEach((s, i) => {
        const cy = by + legPad + i * rowH + 6;
        x.save();
        x.strokeStyle = s.color;
        x.lineWidth = 2.2;
        if (s.dash) x.setLineDash(s.dash);
        x.beginPath(); x.moveTo(bx + legPad, cy); x.lineTo(bx + legPad + lineW, cy); x.stroke();
        x.restore();
        x.fillStyle = '#0F172A';
        x.textAlign = 'left';
        x.textBaseline = 'middle';
        x.fillText(s.label || s.name, bx + legPad + lineW + 8, cy);
      });
    }

    // 8. Interactive hover crosshair in expanded view
    if (expanded && hover && hover.x >= L && hover.x <= L + pw && hover.y >= T && hover.y <= T + ph) {
      const idx = clamp(Math.round(((hover.x - L) / pw) * (this.n - 1)), 0, this.n - 1);
      const px = X(idx);
      const tSec = -spanS * (1 - idx / (this.n - 1));
      x.save();
      x.strokeStyle = 'rgba(0,114,178,0.45)';
      x.lineWidth = 1;
      x.setLineDash([3, 3]);
      x.beginPath(); x.moveTo(px, T); x.lineTo(px, T + ph); x.stroke();
      x.beginPath(); x.moveTo(L, hover.y); x.lineTo(L + pw, hover.y); x.stroke();
      x.restore();
      const vals = this.s.map(s => {
        const di = idx - off;
        const v = (di >= 0 && di < s.d.length) ? s.d[di] : null;
        if (v != null && isFinite(v)) {
          const py = Y(clamp(v, lo, hi));
          x.fillStyle = s.color;
          x.beginPath(); x.arc(px, py, 4.5, 0, Math.PI * 2); x.fill();
          x.strokeStyle = '#FFFFFF'; x.lineWidth = 1.5; x.stroke();
        }
        return { name: s.label || s.name, color: s.color, v };
      });
      return { tSec, vals, lo, hi };
    }
    return { tSec: null, vals: [], lo, hi };
  }
  draw() {
    this.drawTo(this.c, { expanded: false, forceZero: false });
  }
}

const chV = new Chart($('#chV'), {
  title: 'Vận tốc tuyến tính',
  axisY: 'Vận tốc tuyến tính, v [m/s]',
  unit: 'm/s',
  series: [
    { name: 'lệnh', label: 'Vận tốc lệnh (v_cmd)', color: '#0072B2', dash: [6, 4] },
    { name: 'đo', label: 'Vận tốc thực đo (v_meas)', color: '#D55E00' },
  ],
  min: -0.2,
  max: 0.6,
  dec: 2,
});
const chB = new Chart($('#chB'), {
  title: 'Điện áp pin',
  axisY: 'Điện áp pin, V_bat [V]',
  unit: 'V',
  defaultMax: 25,
  refs: [{ y: 21.6, color: '#DC2626', label: 'Ngưỡng pin yếu (21.6 V)' }],
  series: [{ name: 'v_bat', label: 'Điện áp đo (V_bat)', color: '#0072B2' }],
  dec: 2,
});
const chF = new Chart($('#chF'), {
  title: 'Khoảng trống phía trước (±30°)',
  axisY: 'Khoảng trống phía trước, d_min [m]',
  unit: 'm',
  refs: [
    { y: 0.33, color: '#DC2626', label: 'Vùng STOP (0.33 m)' },
    { y: 0.60, color: '#D97706', label: 'Vùng giảm tốc (0.60 m)' },
  ],
  series: [{ name: 'min range', label: 'Khoảng cách nhỏ nhất (d_min)', color: '#0072B2' }],
  min: 0,
  max: 3,
  dec: 2,
});
const CHART_MAP = { V: chV, B: chB, F: chF };
const CHART_MODAL = { key: null, hover: null };

function renderExpandedChart() {
  if (!CHART_MODAL.key || $('#chartModal').classList.contains('hidden')) return;
  const ch = CHART_MAP[CHART_MODAL.key];
  if (!ch) return;
  const forceZero = Boolean($('#chartZeroChk')?.checked);
  const info = ch.drawTo($('#chartBig'), { expanded: true, forceZero, hover: CHART_MODAL.hover });
  const foot = $('#chartModalFoot');
  if (!foot) return;
  const unit = ch.o.unit ? ` ${ch.o.unit}` : '';
  const dec = ch.o.dec ?? 2;
  if (info && info.tSec != null) {
    const parts = info.vals.map(s => `<span><i class="sw" style="display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:4px;background:${s.color}"></i>${esc(s.name)}: <b>${s.v != null ? s.v.toFixed(dec) + unit : '—'}</b></span>`);
    foot.innerHTML = `<span>t = <b>${info.tSec.toFixed(1)} s</b></span>` + parts.join('');
  } else {
    const summary = ch.s.map(s => {
      const valid = s.d.filter(v => v != null && isFinite(v));
      const cur = valid.length ? valid[valid.length - 1] : null;
      const mn = valid.length ? Math.min(...valid) : null;
      const mx = valid.length ? Math.max(...valid) : null;
      return `<span><i class="sw" style="display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:4px;background:${s.color}"></i>${esc(s.name)}: <b>${cur != null ? cur.toFixed(dec) + unit : '—'}</b> (min ${mn != null ? mn.toFixed(dec) : '—'} · max ${mx != null ? mx.toFixed(dec) : '—'})</span>`;
    }).join('');
    foot.innerHTML = summary + `<span class="dim3" style="margin-left:auto">Chuẩn IEEE / ISO 80000 · Di chuột soi tọa độ (t, y)</span>`;
  }
}

function openChartModal(key) {
  const ch = CHART_MAP[key];
  if (!ch) return;
  CHART_MODAL.key = key;
  CHART_MODAL.hover = null;
  $('#chartModalTitle').textContent = ch.o.title || 'Biểu đồ';
  $('#chartModalUnit').textContent = ch.o.unit ? `[${ch.o.unit}]` : '';
  $('#chartModalLegend').innerHTML = ch.s.map(s => `<span><i class="sw" style="background:${s.color}"></i>${esc(s.name)}</span>`).join('');
  $('#chartModal').classList.remove('hidden');
  requestAnimationFrame(renderExpandedChart);
}
function closeChartModal() {
  CHART_MODAL.key = null;
  CHART_MODAL.hover = null;
  $('#chartModal')?.classList.add('hidden');
}
$$('[data-expand-chart]').forEach(el => el.addEventListener('click', (e) => {
  e.stopPropagation();
  openChartModal(el.dataset.expandChart);
}));
$('#chartClose')?.addEventListener('click', closeChartModal);
$('#chartModal')?.addEventListener('click', e => { if (e.target.id === 'chartModal') closeChartModal(); });
$('#chartZeroChk')?.addEventListener('change', renderExpandedChart);
$('#chartExportBtn')?.addEventListener('click', () => {
  if (!CHART_MODAL.key) return;
  const ch = CHART_MAP[CHART_MODAL.key];
  const prevHover = CHART_MODAL.hover;
  CHART_MODAL.hover = null;
  ch.drawTo($('#chartBig'), { expanded: true, forceZero: Boolean($('#chartZeroChk')?.checked), hover: null });
  const a = document.createElement('a');
  a.download = `adam_plot_${CHART_MODAL.key.toLowerCase()}_${new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-')}.png`;
  a.href = $('#chartBig').toDataURL('image/png');
  a.click();
  CHART_MODAL.hover = prevHover;
});
$('#chartBig')?.addEventListener('pointermove', e => {
  const r = $('#chartBig').getBoundingClientRect();
  CHART_MODAL.hover = { x: e.clientX - r.left, y: e.clientY - r.top };
  renderExpandedChart();
});
$('#chartBig')?.addEventListener('pointerleave', () => { CHART_MODAL.hover = null; renderExpandedChart(); });
window.addEventListener('resize', renderExpandedChart);

/* ============================================================================
   Camera 4:3 Canvas + Client-side Vision Overlays + Zoom/Pan (0.5x–4.0x)
   ============================================================================ */
const CAMZ = { z: 1, px: 0, py: 0, drag: null, moved: false };
const MINICAMZ = { z: 1, px: 0, py: 0, drag: null, moved: false };
const CAM_LIVE = { activeEl: null, ready: false, failedAt: 0 };

function syncNativeCamStream() {
  const modalOpen = !$('#camModal').classList.contains('hidden');
  const wantId = (!S.user || !S.camStream)
    ? null
    : (modalOpen ? 'camBigImg' : (S.tab === 'camera' ? 'camImg' : (S.tab === 'overview' ? 'camMiniImg' : null)));
  const wantEl = wantId ? $('#' + wantId) : null;
  if (CAM_LIVE.activeEl && CAM_LIVE.activeEl !== wantEl) {
    CAM_LIVE.activeEl.src = '';
    CAM_LIVE.activeEl.classList.add('hidden');
    CAM_LIVE.activeEl = null;
    CAM_LIVE.ready = false;
  }
  if (!wantEl) return;
  if (CAM_LIVE.activeEl === wantEl) return;
  if (Date.now() - CAM_LIVE.failedAt < 3000) return;

  CAM_LIVE.activeEl = wantEl;
  CAM_LIVE.ready = false;
  wantEl.onload = () => {
    if (CAM_LIVE.activeEl === wantEl) {
      CAM_LIVE.ready = true;
      wantEl.classList.remove('hidden');
    }
  };
  wantEl.onerror = () => {
    if (CAM_LIVE.activeEl === wantEl) {
      CAM_LIVE.ready = false;
      CAM_LIVE.activeEl = null;
      CAM_LIVE.failedAt = Date.now();
      wantEl.src = '';
      wantEl.classList.add('hidden');
    }
  };
  wantEl.classList.remove('hidden');
  wantEl.src = '/api/media/camera.mjpg?t=' + Date.now();
}

function ensureLiveCamImg() { syncNativeCamStream(); }
function stopLiveCamImg() {
  if (CAM_LIVE.activeEl) {
    CAM_LIVE.activeEl.src = '';
    CAM_LIVE.activeEl.classList.add('hidden');
    CAM_LIVE.activeEl = null;
  }
  CAM_LIVE.ready = false;
}
function clampCamPan(Z, w, h) { const mx = Math.max(0, (w * Math.max(0, Z.z - 1)) / 2), my = Math.max(0, (h * Math.max(0, Z.z - 1)) / 2); Z.px = clamp(Z.px, -mx, mx); Z.py = clamp(Z.py, -my, my); }
function setCamZoomFor(Z, cSel, vSel, tabName, nz) {
  Z.z = clamp(Math.round(nz * 20) / 20, 0.5, 4.0);
  const c = $(cSel); if (c) { const r = c.getBoundingClientRect(); clampCamPan(Z, r.width || 640, r.height || 480); c.style.cursor = Z.z > 1.001 ? 'grab' : 'zoom-in'; }
  const zv = $(vSel); if (zv) zv.textContent = Z.z.toFixed(2).replace(/0$/, '') + '×';
  if (S.tab === tabName && c) drawCam(c, false);
}

function drawCam(c, big) {
  if (!c || !c.clientWidth || !c.clientHeight) return;
  const { x, w, h } = sizeCanvas(c);
  const vis = (S.tel && S.tel.vision) || { persons: [], faces: [], fps: 0, age_ms: null };
  ensureLiveCamImg();
  const imgEl = c.id === 'cam' ? $('#camImg') : (c.id === 'camMini' ? $('#camMiniImg') : (c.id === 'camBig' ? $('#camBigImg') : null));
  const hasLiveNative = Boolean(S.camStream && imgEl && CAM_LIVE.activeEl === imgEl && CAM_LIVE.ready);
  if (hasLiveNative) {
    x.clearRect(0, 0, w, h);
  } else {
    x.fillStyle = '#050607'; x.fillRect(0, 0, w, h);
  }
  if (!S.camStream) {
    x.fillStyle = '#94A3B8'; x.font = '14px ' + css('--sans'); x.textAlign = 'center'; x.textBaseline = 'middle';
    x.fillText('CAMERA STREAM OFF', w / 2, h / 2 - 8);
    x.font = '12.5px ' + css('--sans');
    x.fillText('Picamera2 vẫn giữ cho vision pipeline', w / 2, h / 2 + 12);
    return;
  }
  const fs = big ? 15 : 12.5, hudH = fs + 10, availH = Math.max(60, h - hudH * 2), aspect = 4 / 3;
  let fw = w, fh = availH;
  if (w / availH > aspect) { fh = availH; fw = fh * aspect; } else { fw = w; fh = fw / aspect; }
  const fx = (w - fw) / 2, fy = hudH + (availH - fh) / 2;
  const Z = c.id === 'cam' ? CAMZ : (c.id === 'camMini' ? MINICAMZ : null);
  const useZ = Z && Math.abs(Z.z - 1) > 0.001;
  if (Z) clampCamPan(Z, fw, fh);
  if (imgEl) {
    imgEl.style.transform = useZ ? `translate(${Z.px}px, ${Z.py}px) scale(${Z.z})` : '';
  }

  x.save();
  if (useZ) { x.translate(w / 2 + Z.px, h / 2 + Z.py); x.scale(Z.z, Z.z); x.translate(-w / 2, -h / 2); }
  x.beginPath(); x.rect(fx, fy, fw, fh); x.clip();
  x.translate(fx, fy);

  if (!hasLiveNative) {
    x.fillStyle = '#181C22'; x.fillRect(0, 0, fw, fh * 0.48);
    x.fillStyle = '#111418'; x.fillRect(0, fh * 0.48, fw, fh * 0.52);
    x.strokeStyle = 'rgba(148,163,184,.12)'; x.lineWidth = 1;
    for (let i = 1; i < 4; i++) { x.beginPath(); x.moveTo(fw * i / 4, 0); x.lineTo(fw * i / 4, fh); x.stroke(); }
  }

  const stale = vis.age_ms == null || vis.age_ms > 3000;
  x.font = `600 ${fs}px ${css('--sans')}`;
  const label = (tx, ty, txt, col, borderCol = 'rgba(34,197,94,.65)') => {
    const padX = 8, hBox = fs + 8;
    const tw = x.measureText(txt).width + padX * 2;
    const lx = clamp(tx, 4, Math.max(4, fw - tw - 4));
    const ly = clamp(ty, hBox + 4, fh - 4);
    const rx = lx, ry = ly - hBox, r = 5;
    x.save();
    x.beginPath();
    x.roundRect(rx, ry, tw, hBox, r);
    x.fillStyle = 'rgba(11,17,30,.88)';
    x.fill();
    x.strokeStyle = borderCol;
    x.lineWidth = 1.2;
    x.stroke();
    x.fillStyle = col;
    x.textAlign = 'left';
    x.textBaseline = 'middle';
    x.fillText(txt, rx + padX, ry + hBox / 2 + 0.5);
    x.restore();
  };

  const drawSharpFaceBox = (rx, ry, rw, rh, isStale) => {
    const col = isStale ? '#94A3B8' : '#22C55E';
    const clen = Math.max(10, Math.min(24, Math.min(rw, rh) * 0.24));
    x.save();
    // Crisp subtle full frame
    x.strokeStyle = isStale ? 'rgba(148,163,184,.45)' : 'rgba(34,197,94,.45)';
    x.lineWidth = 1.2;
    x.strokeRect(Math.round(rx) + 0.5, Math.round(ry) + 0.5, Math.round(rw), Math.round(rh));
    // High-contrast 4-corner AI brackets
    x.lineCap = 'round';
    x.lineJoin = 'round';
    x.strokeStyle = col;
    x.lineWidth = 2.8;
    x.shadowColor = isStale ? 'transparent' : 'rgba(34,197,94,.55)';
    x.shadowBlur = isStale ? 0 : 6;
    x.beginPath();
    // Top-left
    x.moveTo(rx, ry + clen); x.lineTo(rx, ry); x.lineTo(rx + clen, ry);
    // Top-right
    x.moveTo(rx + rw - clen, ry); x.lineTo(rx + rw, ry); x.lineTo(rx + rw, ry + clen);
    // Bottom-right
    x.moveTo(rx + rw, ry + rh - clen); x.lineTo(rx + rw, ry + rh); x.lineTo(rx + rw - clen, ry + rh);
    // Bottom-left
    x.moveTo(rx + clen, ry + rh); x.lineTo(rx, ry + rh); x.lineTo(rx, ry + rh - clen);
    x.stroke();
    x.restore();
  };

  if (S.ov.all) {
    if (stale) x.setLineDash([4, 4]);
    (vis.faces || []).forEach(f => {
      if (!S.ov.face) return;
      const parts = [];
      if (S.ov.id && f.identity) parts.push(`${f.identity}`);
      if (S.ov.emo && f.emotion) parts.push(`${f.emotion} ${Math.round((f.emo_score || 0) * 100)}%`);
      if (Array.isArray(f.bbox) && f.bbox.length === 4) {
        const [bx, by, bw, bh] = f.bbox;
        const rx = bx * fw, ry = by * fh, rw = bw * fw, rh = bh * fh;
        drawSharpFaceBox(rx, ry, rw, rh, stale);
        if (parts.length) label(rx, ry - 4, parts.join(' · '), stale ? '#CBD5E1' : '#ECFDF5', stale ? '#64748B' : '#22C55E');
        if (S.ov.gaze && f.gaze) label(rx, ry + rh + fs + 12, 'Gaze: ' + f.gaze, stale ? '#94A3B8' : '#FDE68A', 'rgba(245,168,0,.65)');
      } else if (Array.isArray(f.point) && f.point.length === 2) {
        // Real emotion_detection.py normalized center (face_x, face_y in [-1, 1] or [0, 1])
        const px = (f.point[0] >= 0 && f.point[0] <= 1 ? f.point[0] : (f.point[0] + 1) / 2) * fw;
        const py = (f.point[1] >= 0 && f.point[1] <= 1 ? f.point[1] : (f.point[1] + 1) / 2) * fh;
        x.strokeStyle = stale ? '#64748B' : '#2FB171'; x.lineWidth = 1.8;
        x.beginPath(); x.arc(px, py, 14, 0, 7); x.moveTo(px - 20, py); x.lineTo(px + 20, py); x.moveTo(px, py - 20); x.lineTo(px, py + 20); x.stroke();
        if (parts.length) label(px + 16, py + fs, parts.join(' · '), stale ? '#94A3B8' : '#8FD9B3');
      }
    });
    x.setLineDash([]);
    if (stale) label(8, fh - 8, 'DETECTIONS STALE', '#FF9C9F');
  }
  x.strokeStyle = 'rgba(148,163,184,.35)'; x.lineWidth = 1; x.strokeRect(0.5, 0.5, fw - 1, fh - 1);
  x.restore();

  // HUD
  x.font = `${fs}px ${css('--sans')}`;
  x.textAlign = 'left'; x.textBaseline = 'top'; x.fillStyle = 'rgba(11,13,15,.8)'; x.fillRect(0, 0, w, hudH);
  x.fillStyle = '#D8DCE0'; x.fillText(`CAM0 IMX500 · 640×480 (4:3) · ${(vis.fps || 0).toFixed(1)} fps${useZ ? ' · ZOOM ' + Z.z.toFixed(2).replace(/0$/, '') + '×' : ''}`, 8, 5);
  x.textAlign = 'right'; x.fillStyle = '#FF6B6B'; x.fillText('● LIVE', w - 8, 5);
  x.textAlign = 'left'; x.textBaseline = 'bottom'; x.fillStyle = 'rgba(11,13,15,.8)'; x.fillRect(0, h - hudH, w, hudH);
  x.fillStyle = '#9AA3AC'; x.fillText(`det age ${vis.age_ms ?? '--'} ms · persons ${(vis.persons || []).length} · faces ${(vis.faces || []).length}`, 8, h - 4);
  x.textAlign = 'right'; x.fillText('MJPEG :8090', w - 8, h - 4);
}

function wireCamZoom(sel, Z, setter, resetter, inSel, outSel, valSel, rstSel, allowModal) {
  const el = $(sel);
  el.addEventListener('wheel', e => { e.preventDefault(); setter(Z.z * (e.deltaY < 0 ? 1.18 : 1 / 1.18)); }, { passive: false });
  el.addEventListener('pointerdown', e => { if (Z.z <= 1.001) return; el.setPointerCapture(e.pointerId); Z.drag = { sx: e.clientX, sy: e.clientY, ox: Z.px, oy: Z.py }; Z.moved = false; el.style.cursor = 'grabbing'; });
  el.addEventListener('pointermove', e => { if (!Z.drag) return; const dx = e.clientX - Z.drag.sx, dy = e.clientY - Z.drag.sy; if (Math.hypot(dx, dy) > 4) Z.moved = true; Z.px = Z.drag.ox + dx; Z.py = Z.drag.oy + dy; const r = el.getBoundingClientRect(); clampCamPan(Z, r.width, r.height); drawCam(el, false); });
  el.addEventListener('pointerup', () => { if (Z.drag) { Z.drag = null; el.style.cursor = Z.z > 1.001 ? 'grab' : 'zoom-in'; } });
  if (allowModal) el.addEventListener('click', () => { if (Z.moved) { Z.moved = false; return; } if (Z.z <= 1.001) openModal(); });
  $(inSel).addEventListener('click', () => setter(Z.z + 0.25));
  $(outSel).addEventListener('click', () => setter(Z.z - 0.25));
  $(valSel).addEventListener('click', resetter);
  $(rstSel).addEventListener('click', resetter);
}
wireCamZoom('#cam', CAMZ, z => setCamZoomFor(CAMZ, '#cam', '#camZVal', 'camera', z), () => { CAMZ.z = 1; CAMZ.px = 0; CAMZ.py = 0; setCamZoomFor(CAMZ, '#cam', '#camZVal', 'camera', 1); }, '#camZIn', '#camZOut', '#camZVal', '#camZReset', true);
wireCamZoom('#camMini', MINICAMZ, z => setCamZoomFor(MINICAMZ, '#camMini', '#mCamZVal', 'overview', z), () => { MINICAMZ.z = 1; MINICAMZ.px = 0; MINICAMZ.py = 0; setCamZoomFor(MINICAMZ, '#camMini', '#mCamZVal', 'overview', 1); }, '#mCamZIn', '#mCamZOut', '#mCamZVal', '#mCamZReset', false);

function openModal() { if (!S.user) return; $('#camModal').classList.remove('hidden'); syncNativeCamStream(); requestAnimationFrame(() => drawCam($('#camBig'), true)); }
function closeModal() { $('#camModal').classList.add('hidden'); syncNativeCamStream(); }
$('#camExpand').addEventListener('click', openModal);
$('#camClose').addEventListener('click', closeModal);
$('#camModal').addEventListener('click', e => { if (e.target.id === 'camModal') closeModal(); });
$('#snapBtn').addEventListener('click', () => {
  const c = $('#camBig'), imgEl = $('#camBigImg');
  const out = document.createElement('canvas');
  out.width = c.width; out.height = c.height;
  const ox = out.getContext('2d');
  ox.fillStyle = '#050607'; ox.fillRect(0, 0, out.width, out.height);
  if (imgEl && !imgEl.classList.contains('hidden') && imgEl.naturalWidth > 0) {
    const rC = c.getBoundingClientRect(), rI = imgEl.getBoundingClientRect();
    const sx = out.width / (rC.width || 1), sy = out.height / (rC.height || 1);
    try { ox.drawImage(imgEl, (rI.left - rC.left) * sx, (rI.top - rC.top) * sy, rI.width * sx, rI.height * sy); } catch {}
  }
  ox.drawImage(c, 0, 0);
  const a = document.createElement('a');
  a.href = out.toDataURL('image/png');
  a.download = `cdt14_cam_${Date.now()}.png`;
  a.click();
});
$('#ovrBox2').innerHTML = $('#ovrBox').innerHTML;
$$('[data-ov]').forEach(c => c.addEventListener('change', () => { S.ov[c.dataset.ov] = c.checked; $$('[data-ov]').forEach(x => { x.checked = S.ov[x.dataset.ov]; if (x.dataset.ov !== 'all') x.disabled = !S.ov.all; }); }));

/* ============================================================================
   Media Controls (Mic, Speaker, Volume, VAD, Camera, TTS)
   ============================================================================ */
$('#micM').innerHTML = '<i></i>'.repeat(24);
$('#spkM').innerHTML = '<i></i>'.repeat(24);
function drawMeter(sel, level) {
  const n = Math.round(clamp(level || 0, 0, 1) * 24);
  $$(`${sel} i`).forEach((el, i) => { el.className = i < n ? (i > 19 ? 'h' : i > 14 ? 'm' : 'l') : ''; });
}

$('#micT').addEventListener('click', async () => {
  const next = !(S.tel && S.tel.audio && S.tel.audio.mic);
  try { await apiReq('POST', '/api/media/mic', { enabled: next }); } catch (e) { toast(e.message, 'err'); }
});
$('#spkT').addEventListener('click', async () => {
  const next = !(S.tel && S.tel.audio && S.tel.audio.speaker);
  try { await apiReq('POST', '/api/media/speaker', { enabled: next }); } catch (e) { toast(e.message, 'err'); }
});
$('#vol')?.addEventListener('change', async e => {
  try { await apiReq('POST', '/api/media/speaker', { volume: +e.target.value }); } catch (err) { toast(err.message, 'err'); }
});
$('#vadTh').addEventListener('change', async e => {
  try { await apiReq('POST', '/api/media/vad', { threshold_dbfs: +e.target.value }); } catch (err) { toast(err.message, 'err'); }
});
$('#camT').addEventListener('click', async () => {
  const next = !S.camStream;
  try {
    await apiReq('POST', '/api/media/camera', { stream: next });
    S.camStream = next;
    if (next) ensureLiveCamImg(); else stopLiveCamImg();
    $('#camT').classList.toggle('on', next);
    $('#camSt').className = 'st ' + (next ? 'ok' : 'stale');
    $('#camSt').textContent = next ? 'STREAMING' : 'OFF';
    drawCam($('#cam'), false);
  } catch (e) { toast(e.message, 'err'); }
});
$('#faceOrientT')?.addEventListener('click', async () => {
  const next = !S.faceOrient;
  try {
    const res = await apiReq('POST', '/api/media/face_orient', { enabled: next });
    const enabled = Boolean(res && res.enabled != null ? res.enabled : next);
    S.faceOrient = enabled;
    $('#faceOrientT').classList.toggle('on', enabled);
    $('#faceOrientSt').className = 'st ' + (enabled ? 'ok' : 'stale');
    $('#faceOrientSt').textContent = enabled ? 'ACTIVE' : 'OFF';
    toast(enabled ? 'Đã bật xoay theo khuôn mặt' : 'Đã tắt xoay theo khuôn mặt', 'ok');
  } catch (e) { toast(e.message, 'err'); }
});
$('#ttsBtn').addEventListener('click', async () => {
  const text = $('#ttsIn').value.trim();
  if (!text) return;
  try { await apiReq('POST', '/api/media/tts', { text }); toast('Đã gửi lệnh phát thử TTS', 'ok'); }
  catch (e) { toast(e.message, 'err'); }
});

/* ============================================================================
   Diagnostics, Log Filter & AI / DeepSeek Cost Controls
   ============================================================================ */
const ACT_MAP = { ping: 'ping_esp32', costmap: 'reset_costmap', tts: 'test_tts', mqtt: 'reconnect_mqtt', imu: 'calibrate_imu' };
$$('[data-act]').forEach(b => b.addEventListener('click', async () => {
  const k = b.dataset.act;
  if (k === 'bundle') {
    try {
      const data = await apiReq('GET', '/api/diag/bundle');
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = `cdt14_bundle_${Date.now()}.json`; a.click();
      $('#actOut').textContent = 'Đã tải xuống diagnostic bundle JSON.';
    } catch (e) { toast(e.message, 'err'); }
    return;
  }
  try {
    const res = await apiReq('POST', '/api/diag/action', { action: ACT_MAP[k] });
    $('#actOut').textContent = res.output;
  } catch (e) { toast(e.message, 'err'); }
}));

$('#srcSeg').innerHTML = ['ALL', 'ESP32', 'ROS2', 'VISION', 'AUDIO', 'AI', 'SYS'].map(s => `<button data-src="${s}" class="${s === 'ALL' ? 'on' : ''}">${s}</button>`).join('');
$$('#srcSeg button').forEach(b => b.addEventListener('click', () => { S.logSrc = b.dataset.src; $$('#srcSeg button').forEach(x => x.classList.toggle('on', x === b)); renderLogs(); }));
$$('[data-lv]').forEach(c => c.addEventListener('change', () => { S.logLv[c.dataset.lv] = c.checked; renderLogs(); }));
$('#logQ').addEventListener('input', e => { S.logQ = e.target.value; renderLogs(); });
$('#logPause').addEventListener('click', () => { S.logPaused = !S.logPaused; $('#logPause').textContent = S.logPaused ? 'Tiếp tục' : 'Tạm dừng'; if (!S.logPaused) renderLogs(); });
$('#logClear').addEventListener('click', () => { S.logs = []; renderLogs(); });
$('#logDl').addEventListener('click', () => { const blob = new Blob([S.logs.map(e => `${e.ts} [${e.lv}] ${e.src}: ${e.msg}`).join('\n')], { type: 'text/plain' }); const a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = `cdt14_${Date.now()}.log`; a.click(); });

async function refreshAI() {
  try {
    const res = await apiReq('GET', '/api/ai/turns');
    S.turns = res.turns || [];
    renderTurns();
  } catch {}
}

function renderTurns() {
  const dsCount = S.turns.filter(t => t.route && t.route.provider === 'deepseek').length;
  $('#aiTiles').innerHTML = [
    ['Tổng lượt ghi nhận', S.turns.length, 'lượt', 'ring buffer 200'],
    ['LLM Qwen P50', S.tel ? S.tel.health.ai.qwen_p50_ms : '--', 'ms', 'Ollama local'],
    ['DeepSeek P50', S.tel ? S.tel.health.ai.deepseek_p50_ms : '--', 'ms', 'cloud API'],
    ['Tỉ lệ gọi DeepSeek', S.turns.length ? Math.round(dsCount / S.turns.length * 100) : 0, '%', `${dsCount}/${S.turns.length} lượt`],
    ['Chế độ routing', S.cost ? S.cost.mode : 'local_first', '', S.cost && S.cost.locked ? 'đang khóa ngân sách' : 'bình thường'],
  ].map(t => `<div class="tile"><div class="l">${t[0]}</div><div class="n">${esc(t[1])}<small>${t[2]}</small></div><div class="d">${esc(t[3])}</div></div>`).join('');

  $('#turnBody').innerHTML = S.turns.map(t => {
    const tot = ((t.stt?.ms || 0) + (t.llm?.ms || 0) + (t.tts?.ms || 0)) / 1000;
    const isDs = t.route && t.route.provider === 'deepseek';
    const tokTxt = isDs && t.usage ? `${((t.usage.hit + t.usage.miss + t.usage.out) / 1000).toFixed(1)}k · $${(+t.cost_usd).toFixed(5)}` : 'local · $0';
    return `<tr data-tid="${t.id}" class="${S.selTurn === t.id ? 'sel' : ''}"><td class="mono">${esc((t.ts || '').slice(11, 19))}</td><td class="utt">${esc(t.text)}</td><td><span class="pill">${esc(t.intent)}</span></td><td class="dim">${esc((t.rag && t.rag[0] && t.rag[0].via) || '—')}</td><td><span class="pill ${isDs ? 'ds' : 'loc'}">${isDs ? 'DeepSeek' : 'Qwen 3B'}</span></td><td class="tokcell">${tokTxt}</td><td class="r">${tot.toFixed(2)} s</td><td><div class="wf"><i style="width:${Math.min(40, (t.stt?.ms || 0) / 50)}%;background:var(--s1)"></i><i style="width:${Math.min(60, (t.llm?.ms || 0) / 50)}%;background:var(--s3)"></i><i style="width:${Math.min(30, (t.tts?.ms || 0) / 50)}%;background:var(--s4)"></i></div></td></tr>`;
  }).join('');
  $$('#turnBody tr').forEach(tr => tr.addEventListener('click', () => { S.selTurn = +tr.dataset.tid; renderTurns(); renderTurnDetail(); }));
  renderTurnDetail();
}

function renderTurnDetail() {
  const t = S.turns.find(x => x.id === S.selTurn) || S.turns[0];
  if (!t) return;
  $('#detId').textContent = `turn #${t.id}`;
  $('#detail').innerHTML = `<h4>Câu nói</h4><div class="quote">${esc(t.text)}</div><h4>Phản hồi</h4><div class="quote">${esc(t.reply)}</div><h4>Định tuyến LLM & Chi phí</h4><dl class="kv"><dt>mode</dt><dd>${esc(t.route?.mode)}</dd><dt>provider</dt><dd>${esc(t.llm?.model)}</dd><dt>lý do</dt><dd>${esc(t.route?.reason)}</dd><dt>chi phí</dt><dd>$${(+t.cost_usd || 0).toFixed(6)}</dd></dl>`;
}

$('#injBtn').addEventListener('click', async () => {
  const txt = $('#injIn').value.trim();
  if (!txt) return;
  try {
    const res = await apiReq('POST', '/api/ai/inject', { text: txt });
    $('#injIn').value = '';
    S.selTurn = res.turn.id;
    await refreshAI();
    await refreshCost();
  } catch (e) { toast(e.message, 'err'); }
});

async function refreshCost() {
  try {
    S.cost = await apiReq('GET', '/api/ai/cost');
    renderCost();
  } catch {}
}

function renderCost() {
  const C = S.cost;
  if (!C) return;
  const rate = C.prices?.usd_vnd_rate || 25400;
  $('#cBal').textContent = `$${C.balance_usd.toFixed(2)}`;
  $('#cBalT').textContent = `~${Math.round(C.balance_usd * rate).toLocaleString('vi-VN')} ₫ · /user/balance`;
  $('#cToday').textContent = `$${C.today_usd.toFixed(4)}`;
  $('#cTodayV').textContent = `~${(C.today_vnd || 0).toLocaleString('vi-VN')} ₫ · ${C.ds_calls_today} lượt`;
  $('#cMonth').textContent = `$${C.month_usd.toFixed(3)}`;
  $('#cMonthV').textContent = `~${Math.round(C.month_usd * rate).toLocaleString('vi-VN')} ₫`;
  const saved = C.local_turns_today * 0.00055;
  $('#cSave').textContent = `$${saved.toFixed(3)}`;
  $('#cSaveV').textContent = `${C.local_turns_today} lượt Qwen local ($0)`;

  const pct = C.cap_usd > 0 ? C.today_usd / C.cap_usd : 0;
  $('#capIn').value = C.cap_usd;
  $('#cBudFill').style.width = Math.min(100, pct * 100) + '%';
  $('#cBudFill').style.background = pct >= 1 ? 'var(--crit)' : pct >= 0.7 ? 'var(--warn)' : 'var(--ok)';
  $('#cBudSt').className = 'st ' + (pct >= 1 ? 'fail' : pct >= 0.7 ? 'warn' : 'ok');
  $('#cBudSt').textContent = pct >= 1 ? 'VƯỢT HẠN MỨC' : pct >= 0.7 ? 'GẦN HẠN MỨC' : 'TRONG HẠN MỨC';
  $('#cBudTxt').textContent = `${Math.round(pct * 100)}% hạn mức ($${C.today_usd.toFixed(4)} / $${C.cap_usd.toFixed(3)})`;
  $$('#llmSeg button').forEach(b => b.classList.toggle('on', b.dataset.llm === C.mode));
  $('#guardT').classList.toggle('on', C.auto_fallback);
  const ln = $('#lockNote');
  if (C.locked) { ln.className = 'lock-note'; ln.textContent = 'ĐANG KHÓA CLOUD: chạm hạn mức ngày → tự chuyển local_only (Qwen local)'; }
  else ln.className = 'lock-note hidden';

  const T = C.tokens || { hit: 0, miss: 0, out: 0 }, P = C.prices || { hit_per_m: 0.028, miss_per_m: 0.28, out_per_m: 0.42 };
  $('#tokBody').innerHTML = [
    ['Prompt cache hit', T.hit, P.hit_per_m, T.hit * P.hit_per_m / 1e6],
    ['Prompt cache miss', T.miss, P.miss_per_m, T.miss * P.miss_per_m / 1e6],
    ['Output tokens', T.out, P.out_per_m, T.out * P.out_per_m / 1e6],
  ].map(r => `<tr><td>${r[0]}</td><td>${r[1].toLocaleString('vi-VN')}</td><td>$${r[2]}</td><td>$${r[3].toFixed(5)}</td></tr>`).join('')
    + `<tr class="sum"><td>Tổng</td><td>${(T.hit + T.miss + T.out).toLocaleString('vi-VN')}</td><td>—</td><td>$${C.today_usd.toFixed(5)}</td></tr>`;

  const maxV = Math.max(C.cap_usd * 1.15, ...(C.days7 || []).map(d => d.usd), 0.01);
  $('#cBars').innerHTML = `<div class="capline" style="bottom:${Math.min(98, C.cap_usd / maxV * 100)}%"><em>hạn mức $${C.cap_usd.toFixed(3)}</em></div>`
    + (C.days7 || []).map((d, i, arr) => `<div class="b ${i === arr.length - 1 ? 'today' : ''}" style="height:${Math.max(3, d.usd / maxV * 100)}%"><span>$${d.usd.toFixed(4)}</span></div>`).join('');
  $('#cDays').innerHTML = (C.days7 || []).map((d, i, arr) => `<span class="${i === arr.length - 1 ? 'today' : ''}">${d.date.slice(5)}</span>`).join('');
  $('#ledgerCount').textContent = `${(C.ledger || []).length} lượt`;
  $('#ledgerBody').innerHTML = (C.ledger || []).map(r => `<tr><td>${esc((r.timestamp || '').slice(11, 19))}</td><td class="r">#${r.turn_id}</td><td class="why">${esc(r.reason)}</td><td class="r">${r.prompt_cache_hit_tokens}</td><td class="r">${r.prompt_cache_miss_tokens}</td><td class="r">${r.completion_tokens}</td><td class="r">$${(+r.cost_usd).toFixed(5)}</td></tr>`).join('');
}

$$('#llmSeg button').forEach(b => b.addEventListener('click', async () => {
  try { await apiReq('POST', '/api/ai/routing', { mode: b.dataset.llm }); await refreshCost(); } catch (e) { toast(e.message, 'err'); }
}));
$('#capIn').addEventListener('change', async e => {
  try { S.cost = await apiReq('POST', '/api/ai/cost/budget', { daily_budget_usd: +e.target.value, auto_fallback_local_only: Boolean(S.cost?.auto_fallback) }); renderCost(); } catch (err) { toast(err.message, 'err'); }
});
$('#guardT').addEventListener('click', async () => {
  try { S.cost = await apiReq('POST', '/api/ai/cost/budget', { daily_budget_usd: S.cost?.cap_usd || 0.045, auto_fallback_local_only: !S.cost?.auto_fallback }); renderCost(); } catch (e) { toast(e.message, 'err'); }
});
$('#balBtn').addEventListener('click', async () => {
  try { await apiReq('POST', '/api/ai/balance/refresh'); await refreshCost(); toast('Đã đồng bộ /user/balance', 'ok'); } catch (e) { toast(e.message, 'err'); }
});
$('#resetDayBtn').addEventListener('click', async () => {
  try { S.cost = await apiReq('POST', '/api/ai/cost/reset_day', { confirm: true }); renderCost(); toast('Đã reset bộ đếm ngày', 'ok'); } catch (e) { toast(e.message, 'err'); }
});
$('#csvBtn').addEventListener('click', () => { location.href = '/api/ai/cost/export.csv'; });

/* ============================================================================
   Live Renderers per Telemetry Tick
   ============================================================================ */
const fmt = (v, d = 2) => (v == null || !isFinite(v)) ? '—' : Number(v).toFixed(d);
function renderHeader(m) {
  const H = m.health;
  setLink('ESP32', H.esp32.status, H.esp32.t_rate_hz != null ? `${fmt(H.esp32.t_rate_hz, 1)} Hz` : '—');
  setLink('PI5', H.pi5.status, H.pi5.cpu_pct != null ? `${H.pi5.cpu_pct}% · ${fmt(H.pi5.temp_c, 1)}°C` : '—');
  setLink('ROS2', H.ros.status, H.ros.nav2_active ? 'Nav2 active' : (H.ros.status === 'ok' ? 'TF ok' : 'stale'));
  setLink('MQTT', H.mqtt.status, H.mqtt.connected ? `${H.mqtt.msg_s} msg/s` : 'offline');
  setLink('AI', H.ai.status, H.ai.qwen_p50_ms != null ? `${H.ai.qwen_p50_ms} ms` : (H.ai.status === 'ok' ? 'online' : '—'));
  setLink('TABLET', H.tablet.status, H.tablet.clients != null ? `WS · ${H.tablet.clients}` : '—');

  const B = m.battery;
  const batPctVal = B.pct != null ? B.pct : null;
  const batSettling = B.status !== 'stale' && B.percent_state === 'settling' && batPctVal == null;
  const batWarn = B.warning != null ? B.warning : (batPctVal != null ? (batPctVal <= 10 ? 2 : (batPctVal <= 20 ? 1 : 0)) : 0);
  const batStateCls = B.status === 'stale' ? ' stale' : (B.charging === true ? ' charging' : (batWarn === 2 ? ' crit' : (batWarn === 1 ? ' low' : '')));
  $('#bat').className = 'hsec bat' + batStateCls;
  $('#batFill').style.width = batPctVal != null ? clamp(batPctVal, 0, 100) + '%' : '0%';
  $('#batPct').textContent = B.status === 'stale' ? '--%' : (batSettling ? '…' : (batPctVal == null ? '--%' : `${batPctVal}%`));
  const chgTag = B.charging === true ? (B.charging_basis ? ` · Sạc (${B.charging_basis})` : ' · Đang sạc') : '';
  $('#batSub').textContent = `${B.v != null ? fmt(B.v, 2) : '--.--'} V${chgTag}`;

  const up = Math.floor((Date.now() - S.bootAt) / 1000);
  $('#statusbar').innerHTML = `<span>gateway <b>${esc(location.host)}/ws</b></span><span>uptime <b>${pad(Math.floor(up / 3600))}:${pad(Math.floor(up % 3600 / 60))}:${pad(up % 60)}</b></span><span>seq <b>${m.seq}</b></span><span>logs <b>${S.logs.length}</b></span><span style="margin-left:auto">${m.state?.read_only_p2 ? 'CDT14 Gateway · P2 Chỉ đọc' : 'CDT14 Gateway · Live'}</span>`;
}

function renderActivePage(m) {
  const p = S.tab;
  if (p === 'overview') {
    $('#ovPose').textContent = m.pose.x != null ? `${fmt(m.pose.x)}, ${fmt(m.pose.y)} m` : '—';
    $('#ovPoseSub').textContent = m.pose.yaw != null ? `yaw ${fmt(deg(m.pose.yaw), 1)}° · v ${fmt(m.vel.v_meas)} m/s` : 'chưa có pose';
    $('#ovStateSt').className = 'st ' + (S.estop ? 'fail' : m.nav.state === 'NAVIGATING' ? 'info' : 'ok');
    $('#ovStateSt').textContent = S.estop ? 'E-STOP' : m.nav.state;
    const bPct = m.battery.pct;
    const bSettling = m.battery.status !== 'stale' && m.battery.percent_state === 'settling' && bPct == null;
    const bWarn = m.battery.warning != null ? m.battery.warning : (bPct != null ? (bPct <= 10 ? 2 : (bPct <= 20 ? 1 : 0)) : 0);
    const bBasis = m.battery.charging_basis ? ` · ${m.battery.charging_basis}` : '';
    const chgText = m.battery.charging === true
      ? (m.battery.charging_source === 'heuristic' ? `đang sạc (ước tính áp${bBasis})` : 'đang sạc')
      : (m.battery.percent_state === 'held' ? 'đang giữ (di chuyển)' : (m.battery.percent_state === 'settling' ? 'đang ổn định %' : (m.battery.percent_state === 'live' ? 'đang đo nghỉ' : (m.battery.charging === false ? 'đang xả' : 'ổn định'))));
    $('#ovBat').textContent = bSettling ? '…' : (bPct != null ? `${bPct} %` : '—');
    $('#ovBatSub').textContent = m.battery.v != null ? `${fmt(m.battery.v)} V · ${chgText}` : 'chưa có dữ liệu pin';
    $('#ovBatSt').className = 'st ' + (m.battery.charging === true ? 'ok' : (bWarn === 2 ? 'fail' : (bWarn === 1 ? 'warn' : m.battery.status)));
    $('#ovBatSt').textContent = m.battery.charging === true ? 'ĐANG SẠC' : (bWarn === 2 ? 'PIN RẤT YẾU' : (bWarn === 1 ? 'PIN YẾU' : m.battery.status.toUpperCase()));
    const ovPill = $('#ovBatPill');
    if (ovPill) {
      ovPill.className = 'ov-bat-pill' + (m.battery.charging === true ? ' charging' : (bWarn === 2 ? ' crit' : (bWarn === 1 ? ' low' : '')));
      $('#ovBatFill').style.width = bPct != null ? clamp(bPct, 0, 100) + '%' : '0%';
    }
    $('#ovMode').textContent = S.mode;
    $('#ovModeSub').textContent = m.nav.goal ? `Đích: ${m.nav.goal} · còn ${fmt(m.nav.remaining_m)} m` : (m.state?.read_only_p2 ? 'P2 chỉ đọc' : 'Đang chờ lệnh');
    $('#ovNavSt').className = 'st ' + (m.nav.state === 'NAVIGATING' ? 'info' : 'ok');
    $('#ovNavSt').textContent = m.nav.state;
    $('#ovCost').textContent = m.cost.today_usd != null ? `$${fmt(m.cost.today_usd, 4)}` : '—';
    $('#ovCostSub').textContent = m.cost.pct != null ? `${Math.round(m.cost.pct * 100)}% hạn mức · ${m.cost.mode}` : 'chưa đồng bộ :8008';
    $('#ovCostSt').className = 'st ' + (m.cost.locked ? 'fail' : (m.cost.pct || 0) >= 0.7 ? 'warn' : (m.cost.today_usd != null ? 'ok' : 'stale'));
    $('#ovCostSt').textContent = m.cost.locked ? 'KHÓA CLOUD' : (m.cost.today_usd != null ? 'OK' : 'SYNC');
    $('#ovCostBar').style.width = m.cost.pct != null ? Math.min(100, m.cost.pct * 100) + '%' : '0%';

    const H = m.health;
    const cards = [
      ['ESP32', 'DUAL-C8-A1 · /adam/telemetry', H.esp32.status, [['telem', H.esp32.t_rate_hz != null ? `${fmt(H.esp32.t_rate_hz, 1)} Hz` : '—'], ['odom', H.esp32.odom_hz != null ? `${fmt(H.esp32.odom_hz, 1)} Hz` : '—'], ['fault', H.esp32.esp_fault != null ? '0x' + H.esp32.esp_fault.toString(16) : '—']]],
      ['Pi 5', 'adam_spine · audio · vision', H.pi5.status, [['CPU', H.pi5.cpu_pct != null ? H.pi5.cpu_pct + '%' : '—'], ['Temp', H.pi5.temp_c != null ? fmt(H.pi5.temp_c, 1) + '°C' : '—'], ['FPS', m.vision.fps != null ? fmt(m.vision.fps, 1) : '—']]],
      ['ROS 2', 'Nav2 RPP · AMCL', H.ros.status, [['Nav2', m.nav.state], ['TF age', H.ros.tf_age_ms != null ? H.ros.tf_age_ms + ' ms' : '—'], ['AMCL σ', m.pose.cov_xy != null ? fmt(m.pose.cov_xy, 3) + ' m' : '—']]],
      ['MQTT', 'mosquitto :1883', H.mqtt.status, [['msg/s', H.mqtt.msg_s], ['bat age', (m.battery.age_ms ?? '—') + ' ms'], ['vis age', (m.vision.age_ms ?? '—') + ' ms']]],
      ['AI Core', 'robot_backend :8008', H.ai.status, [['Qwen', H.ai.qwen_p50_ms != null ? H.ai.qwen_p50_ms + ' ms' : '—'], ['DeepSeek', H.ai.deepseek_p50_ms != null ? H.ai.deepseek_p50_ms + ' ms' : '—'], ['Mode', m.cost.mode || '—']]],
      ['Tablet', 'Flutter · WS :8765', H.tablet.status, [['clients', H.tablet.clients ?? '—'], ['pin', m.battery.pct != null ? m.battery.pct + '%' : '—'], ['mode', S.mode]]],
    ];
    $('#subGrid').innerHTML = cards.map(c => `<div class="subc" data-goto="diag"><div class="subh"><b>${c[0]}</b><span class="st ${c[2]}">${c[2].toUpperCase()}</span></div><div class="subt">${c[1]}</div><dl class="kv">${c[3].map(r => `<dt>${r[0]}</dt><dd>${r[1]}</dd>`).join('')}</dl></div>`).join('');
    $('#mmPose').textContent = m.pose.x != null ? `${fmt(m.pose.x)}, ${fmt(m.pose.y)}, ${fmt(deg(m.pose.yaw), 0)}°` : '—';
    $('#mmNav').textContent = m.nav.state;
    $('#mcPer').textContent = (m.vision.persons || []).length;
    $('#mcFace').textContent = (m.vision.faces || []).length;
    $('#mcFps').textContent = m.vision.fps != null ? fmt(m.vision.fps, 1) : '—';
    miniDraw();
    drawCam($('#camMini'), false);
  } else if (p === 'control') {
    $('#gvTxt').textContent = `${fmt(m.vel.v_meas)} / ${fmt(m.vel.v_cmd)}`;
    $('#gwTxt').textContent = `${fmt(m.vel.w_meas)} / ${fmt(m.vel.w_cmd)}`;
    const gvF = $('#gvFill'), gvC = $('#gvCmd'), gwF = $('#gwFill'), gwC = $('#gwCmd');
    if (gvF) gvF.style.width = `${clamp(Math.abs(m.vel.v_meas || 0) / 0.50 * 100, 0, 100)}%`;
    if (gvC) gvC.style.left = `${clamp(Math.abs(m.vel.v_cmd || 0) / 0.50 * 100, 0, 100)}%`;
    if (gwF) gwF.style.width = `${clamp(Math.abs(m.vel.w_meas || 0) / 1.20 * 100, 0, 100)}%`;
    if (gwC) gwC.style.left = `${clamp(Math.abs(m.vel.w_cmd || 0) / 1.20 * 100, 0, 100)}%`;
    $('#wL').textContent = m.vel.v_l_mmps != null ? `${m.vel.v_l_mmps} mm/s` : '—';
    $('#wR').textContent = m.vel.v_r_mmps != null ? `${m.vel.v_r_mmps} mm/s` : '—';
    $('#fPose').textContent = m.pose.x != null ? `${fmt(m.pose.x, 3)}, ${fmt(m.pose.y, 3)}, ${fmt(deg(m.pose.yaw), 1)}°` : '—';
    $('#fCov').textContent = m.pose.cov_xy != null ? `${fmt(m.pose.cov_xy, 3)} m` : '—';
    $('#fMin').textContent = m.scan.front_min_m != null ? `${fmt(m.scan.front_min_m)} m` : '—';
    const pcBox = $('#poseConfirmBox');
    if (pcBox) pcBox.classList.toggle('hidden', m.nav.pose_confirmed === true || S.mode !== 'AUTO');
    $('#navSt').textContent = m.nav.state;
    $('#navGoal').textContent = m.nav.goal || '—';
    $('#nRem').textContent = m.nav.remaining_m != null ? `${fmt(m.nav.remaining_m)} m` : '—';
    $('#nTrav').textContent = m.nav.traveled_m != null ? `${fmt(m.nav.traveled_m)} m` : '—';
    $('#nTime').textContent = m.nav.elapsed_s != null ? `${fmt(m.nav.elapsed_s, 1)} s` : '—';
    $('#nRec').textContent = `${m.nav.recoveries} / 0`;
    $('#cancelBtn').disabled = S.role !== 'OPERATOR' || !['NAVIGATING', 'PLANNING'].includes(m.nav.state);
    $('#resumeBtn').classList.toggle('hidden', m.nav.state !== 'PAUSED_ESTOP');
    drawMap();
    chV.draw(); chB.draw(); chF.draw();
    renderExpandedChart();
  } else if (p === 'camera') {
    $('#camMeta').textContent = m.vision.fps != null ? `${fmt(m.vision.fps, 1)} fps` : '—';
    $('#ciFps').textContent = m.vision.fps != null ? fmt(m.vision.fps, 1) : '—';
    $('#ciPer').textContent = (m.vision.persons || []).length;
    $('#ciFace').textContent = (m.vision.faces || []).length;
    $('#ciAge').textContent = `${m.vision.age_ms ?? '—'} ms`;
    $('#faceBody').innerHTML = (m.vision.faces || []).length
      ? m.vision.faces.map((f, i) => `<tr><td>${i + 1}</td><td>${esc(f.identity || 'unknown')} ${fmt(f.id_score)}</td><td>${esc(f.emotion || '—')}</td><td class="r">—</td><td class="r">${esc(f.gaze || '—')}</td></tr>`).join('')
      : '<tr><td colspan="5" class="dim3">Không có khuôn mặt trong khung hình</td></tr>';
    $('#micT').classList.toggle('on', Boolean(m.audio.mic));
    $('#micSt').className = 'st ' + (m.audio.mic ? 'ok' : 'stale');
    $('#micSt').textContent = (m.audio.vad_state || (m.audio.mic ? 'LISTENING' : 'UNKNOWN')).toUpperCase();
    $('#spkT').classList.toggle('on', Boolean(m.audio.speaker));
    $('#spkSt').className = 'st ' + (m.audio.speaker ? 'ok' : 'stale');
    $('#spkSt').textContent = m.audio.speaker === true ? 'READY' : (m.audio.speaker === false ? 'MUTED' : 'UNKNOWN');
    if (m.audio.volume != null) { $('#vol').value = m.audio.volume; $('#volTxt').textContent = m.audio.volume + '%'; }
    if (m.audio.vad_threshold_dbfs != null) { $('#vadTh').value = m.audio.vad_threshold_dbfs; $('#vadTxt').textContent = m.audio.vad_threshold_dbfs + ' dBFS'; }
    if (m.vision && m.vision.face_orient_enabled != null) {
      S.faceOrient = Boolean(m.vision.face_orient_enabled);
      $('#faceOrientT')?.classList.toggle('on', S.faceOrient);
      if ($('#faceOrientSt')) {
        $('#faceOrientSt').className = 'st ' + (S.faceOrient ? 'ok' : 'stale');
        $('#faceOrientSt').textContent = S.faceOrient ? 'ACTIVE' : 'OFF';
      }
    }
    drawMeter('#micM', m.audio.mic ? m.audio.mic_level : 0);
    drawMeter('#spkM', m.audio.speaker ? m.audio.spk_level : 0);
    if ($('#micDb')) {
      $('#micDb').textContent = (m.audio.mic && m.audio.mic_dbfs != null) ? `${fmt(m.audio.mic_dbfs, 1)} dBFS` : '−∞ dB';
    }
    if ($('#micSub') && m.audio.floor_dbfs != null) {
      $('#micSub').textContent = `VAD adaptive · floor ${fmt(m.audio.floor_dbfs, 0)} dBFS`;
    }
    drawCam($('#cam'), false);
    if (!$('#camModal').classList.contains('hidden')) drawCam($('#camBig'), true);
  } else if (p === 'diag') {
    const H = m.health;
    const rows = [
      ['ESP32 /adam/telemetry', H.esp32.t_rate_hz != null ? `${fmt(H.esp32.t_rate_hz, 1)} Hz` : '—', '≈ 5 Hz (STALE > 0.6s)', H.esp32.status],
      ['Odom rate', H.esp32.odom_hz != null ? `${fmt(H.esp32.odom_hz, 1)} Hz` : '—', '≥ 45 Hz', H.esp32.odom_hz != null ? 'ok' : 'stale'],
      ['ESP32 fault', H.esp32.esp_fault != null ? `0x${H.esp32.esp_fault.toString(16)}` : '—', '0x00', H.esp32.esp_fault === 0 ? 'ok' : (H.esp32.esp_fault == null ? 'stale' : 'fail')],
      ['LiDAR min range', m.scan.front_min_m != null ? `${fmt(m.scan.front_min_m)} m` : '—', '> 0.33 m', m.scan.front_min_m == null ? 'stale' : (m.scan.front_min_m > 0.33 ? 'ok' : 'warn')],
      ['ROS TF age', H.ros.tf_age_ms != null ? `${H.ros.tf_age_ms} ms` : '—', '< 500 ms', H.ros.status],
      ['Battery', m.battery.v != null ? `${fmt(m.battery.v)} V (${m.battery.pct ?? '—'}%)` : '—', '> 21.0 V', m.battery.status],
      ['Pi 5 CPU / Temp', H.pi5.cpu_pct != null ? `${H.pi5.cpu_pct}% / ${fmt(H.pi5.temp_c, 1)}°C` : '—', '< 80°C', H.pi5.status],
      ['MQTT throughput', `${H.mqtt.msg_s} msg/s`, 'connected', H.mqtt.status],
      ['AI Core', H.ai.qwen_p50_ms != null ? `${H.ai.qwen_p50_ms} ms` : H.ai.status, '< 2500 ms', H.ai.status],
    ];
    $('#healthBody').innerHTML = rows.map(r => `<tr><td>${r[0]}</td><td class="v">${r[1]}</td><td class="th">${r[2]}</td><td><span class="st ${r[3]}">${r[3].toUpperCase()}</span></td><td class="dim3">live</td></tr>`).join('');
  }
}

/* ============================================================================
   Multi-page Navigation & Resize
   ============================================================================ */
function renderHealBanner(heal) {
  const banner = $('#healBanner');
  if (!banner) return;
  if (!heal || heal.status === 'stale') {
    banner.classList.add('hidden');
    return;
  }
  const breakers = heal.breakers || {};
  const openKeys = Object.keys(breakers).filter(k => breakers[k] && breakers[k].st === 'OPEN');
  const needsHuman = openKeys.length > 0 || heal.heal_state === 'NEEDS_HUMAN' || heal.heal_state === 'HARD_STOP';
  if (!needsHuman) {
    banner.classList.add('hidden');
    return;
  }
  const whyEl = $('#healBannerWhy');
  if (whyEl) {
    const details = openKeys.map(k => `${k}${breakers[k].why ? ' (' + breakers[k].why + ')' : ''}`).join(', ');
    whyEl.textContent = details || heal.heal_state || 'OPEN';
  }
  banner.classList.remove('hidden');
}

const _healAckBtn = $('#healAckBtn');
if (_healAckBtn) {
  _healAckBtn.addEventListener('click', async () => {
    try {
      const r = await apiReq('POST', '/api/heal/ack', { key: '*' });
      if (r && r.ok) $('#healBanner').classList.add('hidden');
    } catch (err) {
      alert('ACK thất bại: ' + (err && err.message ? err.message : String(err)));
    }
  });
}

function setPage(p) {
  if (!PAGES.includes(p)) return;
  S.tab = p;
  $$('.nav-item').forEach(b => b.classList.toggle('on', b.dataset.page === p));
  $$('.page').forEach(s => s.classList.toggle('hidden', s.id !== 'pg-' + p));
  if (p === 'diag') { $('#diagBadge').textContent = '0'; $('#diagBadge').classList.add('hidden'); renderLogs(); }
  if (p === 'ai') refreshAI();
  if (p === 'cost') refreshCost();
  requestAnimationFrame(() => {
    if (p === 'control') { fitMap(); drawMap(); chV.draw(); chB.draw(); chF.draw(); }
    else if (p === 'camera') drawCam($('#cam'), false);
    else if (p === 'overview') { miniFit(); miniDraw(); drawCam($('#camMini'), false); }
    if (S.tel) renderActivePage(S.tel);
  });
}

$$('.nav-item').forEach(b => b.addEventListener('click', () => setPage(b.dataset.page)));
document.addEventListener('click', e => { const g = e.target.closest && e.target.closest('[data-goto]'); if (g && S.user) setPage(g.dataset.goto); });
$('#sideToggle').addEventListener('click', () => { const sd = $('#side'); sd.classList.toggle('collapsed'); $('#sideToggle .lbl').textContent = sd.classList.contains('collapsed') ? 'Mở rộng' : 'Thu gọn'; setTimeout(() => setPage(S.tab), 220); });
$('#helpBtn').addEventListener('click', () => $('#help').classList.toggle('hidden'));
window.addEventListener('resize', () => { if (S.user) setPage(S.tab); });

// Boot: run preflight and auto-restore active cookie session if present
runPreflight();
(async () => {
  try {
    const me = await apiReq('GET', '/api/auth/me');
    if (me && me.user) await enterSession(me.user, me.role, me.lease);
  } catch {}
})();
