/* Rocola de oficina — página de usuario (y base de la página del host).
 * El servidor tiene la última palabra: aquí solo se muestra el estado que llega por
 * WebSocket y se envían acciones (D-012). JS vanilla, sin build.
 *
 * En /host (body[data-role="host"]) este mismo archivo dibuja los paneles con los
 * botones extra del host, y host.js se engancha con los eventos "rocola:open" y
 * "rocola:message" y con window.Rocola (D-027).
 */
"use strict";

(() => {
  // ================================================================ utilidades

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
  const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ESC[c]);

  function fmtTime(sec) {
    sec = Math.max(0, Math.floor(sec || 0));
    const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    return h ? `${h}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}` : `${m}:${String(s).padStart(2, "0")}`;
  }

  function fmtWait(sec) {
    const min = Math.round(sec / 60);
    if (min < 1) return "menos de 1 min";
    if (min < 60) return `${min} min`;
    const h = Math.floor(min / 60), m = min % 60;
    return m ? `${h} h ${m} min` : `${h} h`;
  }

  function relTime(ts) {
    const d = Math.max(0, Date.now() / 1000 - ts);
    if (d < 45) return "ahora";
    if (d < 3600) return `hace ${Math.round(d / 60)} min`;
    if (d < 86400) return `hace ${Math.round(d / 3600)} h`;
    return `hace ${Math.round(d / 86400)} d`;
  }

  /** Reemplaza el HTML solo si cambió: evita parpadeos y animaciones repetidas en cada actualización. */
  function setHTML(el, html) {
    if (el._html === html) return;
    el._html = html;
    el.innerHTML = html;
  }
  /** Envoltorio para escribir `area.innerHTML = ...` y que pase por setHTML. */
  const target = (el) => ({ set innerHTML(html) { setHTML(el, html); } });

  const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;

  function hue(str) {
    let h = 0;
    for (const ch of String(str)) h = (h * 31 + ch.codePointAt(0)) >>> 0;
    return h % 360;
  }

  function avatar(nick, id, cls = "", online = false) {
    const initial = [...String(nick || "?").trim()][0] || "?";
    return `<span class="avatar ${cls}" style="--h:${hue(id || nick)}">${esc(initial)}${online ? '<span class="online"></span>' : ""}</span>`;
  }

  // crypto.randomUUID() solo existe en contextos seguros (https/localhost) y la rocola
  // se usa por http://IP-local, así que el UUID se arma a mano.
  function makeId() {
    const b = crypto.getRandomValues(new Uint8Array(16));
    b[6] = (b[6] & 0x0f) | 0x40;
    b[8] = (b[8] & 0x3f) | 0x80;
    const h = [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
    return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
  }

  const ICON = {
    plus: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>',
    check: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>',
    up: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="m6 15 6-6 6 6"/></svg>',
    down: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="m6 9 6 6 6-6"/></svg>',
    trash: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6M10 11v6M14 11v6"/></svg>',
    note: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>',
    search: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>',
    queue: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M3 6h13M3 12h13M3 18h9"/><path d="m17 15 4 3-4 3z" fill="currentColor"/></svg>',
    users: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/></svg>',
    userX: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="m17 8 5 5M22 8l-5 5"/></svg>',
    listX: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h12M3 12h8M3 18h6"/><path d="m15 14 6 6M21 14l-6 6"/></svg>',
    play: '<svg viewBox="0 0 24 24"><path d="M8 5.2v13.6a1 1 0 0 0 1.5.86l11-6.8a1 1 0 0 0 0-1.72l-11-6.8A1 1 0 0 0 8 5.2Z" fill="currentColor"/></svg>',
    pause: '<svg viewBox="0 0 24 24"><rect x="6" y="4.5" width="4.4" height="15" rx="1.3" fill="currentColor"/><rect x="13.6" y="4.5" width="4.4" height="15" rx="1.3" fill="currentColor"/></svg>',
    skip: '<svg viewBox="0 0 24 24"><path d="M4.5 5.6v12.8a1 1 0 0 0 1.55.83l9.4-6.4a1 1 0 0 0 0-1.66l-9.4-6.4a1 1 0 0 0-1.55.83Z" fill="currentColor"/><rect x="17" y="5" width="2.8" height="14" rx="1.2" fill="currentColor"/></svg>',
    copy: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="12" height="12" rx="2.5"/><path d="M5 15H4a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h10a1 1 0 0 1 1 1v1"/></svg>',
    expand: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M15 3h6v6M9 21H3v-6M21 3l-7 7M3 21l7-7"/></svg>',
    wifi: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M5 12.5a10 10 0 0 1 14 0M8.5 16a5 5 0 0 1 7 0M2 9a15 15 0 0 1 20 0"/><circle cx="12" cy="19.5" r="1" fill="currentColor"/></svg>',
  };

  const FEED_ICON = {
    join: "👋", nick: "✏️", add: "➕", remove: "➖", play: "🎵", skip: "⏭️",
    error: "⚠️", kick: "🚪", settings: "⚙️", vote: "🗳️", info: "•",
  };

  // ================================================================ estado del cliente

  const IS_HOST = document.body.dataset.role === "host";
  const emit = (name, detail) => window.dispatchEvent(new CustomEvent(name, { detail }));

  const LS_ID = "rocola.client_id";
  const LS_NICK = "rocola.nick";
  const SS_TAB = "rocola.tab";

  const clientId = localStorage.getItem(LS_ID) || (() => {
    const id = makeId();
    localStorage.setItem(LS_ID, id);
    return id;
  })();

  const me = { id: null, nick: localStorage.getItem(LS_NICK) || null };
  let state = null;
  let ws = null;
  let retry = 0;
  let retryTimer = null;
  let registered = false;
  let nickMode = "join"; // "join" | "change"
  let lastNowPlayingId = null;

  // progreso de la canción actual (interpolado entre los avisos del host)
  const prog = { songId: null, pos: 0, dur: 0, paused: true, at: 0 };

  // búsqueda
  let search = { status: "idle", query: "", results: [], error: "" };
  const pendingAdds = new Set(); // video_ids enviados y aún sin confirmar

  // ================================================================ WebSocket

  function connect() {
    clearTimeout(retryTimer);
    const proto = location.protocol === "https:" ? "wss" : "ws";
    ws = new WebSocket(`${proto}://${location.host}/ws`);

    ws.onopen = () => {
      retry = 0;
      setConnected(true);
      emit("rocola:open");
      if (me.nick) send({ type: "hello", client_id: clientId, nick: me.nick });
      else if (!IS_HOST) openNick("join"); // el host elige nick recién cuando quiere pedir algo
    };

    ws.onmessage = (ev) => {
      let msg;
      try { msg = JSON.parse(ev.data); } catch { return; }
      handle(msg);
      emit("rocola:message", msg);
    };

    ws.onclose = () => {
      registered = false;
      setConnected(false);
      const delay = Math.min(1000 * 2 ** retry, 10000);
      retry += 1;
      retryTimer = setTimeout(connect, delay);
    };
  }

  function send(obj, quiet = false) {
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify(obj));
      return true;
    }
    if (!quiet) toast("Sin conexión con la rocola. Reintentando…", "error");
    return false;
  }

  // al volver a la pestaña en el celular, reconectar enseguida en vez de esperar el backoff
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && ws && ws.readyState === WebSocket.CLOSED) {
      retry = 0;
      connect();
    }
  });

  function setConnected(ok) {
    $("#connBanner").classList.toggle("show", !ok);
    $("#connDot").classList.toggle("off", !ok);
  }

  // ================================================================ mensajes del servidor

  function handle(msg) {
    switch (msg.type) {
      case "state":
        state = msg;
        syncProgress(msg.now_playing);
        for (const vid of [...pendingAdds]) if (isQueued(vid)) pendingAdds.delete(vid);
        notifyMyTurn();
        render();
        break;

      case "progress":
        if (state?.now_playing?.song_id === msg.song_id) {
          Object.assign(prog, { pos: msg.position, dur: msg.duration, paused: msg.paused, at: performance.now() });
          if (state.now_playing.paused !== msg.paused) {
            state.now_playing.paused = msg.paused;
            renderHero();
          }
        }
        break;

      case "welcome": {
        const wasRegistered = registered;
        const changed = me.nick && me.nick !== msg.nick && wasRegistered;
        me.id = msg.id;
        me.nick = msg.nick;
        registered = true;
        localStorage.setItem(LS_NICK, msg.nick);
        closeNick();
        if (changed) toast(`Ahora eres ${msg.nick}`, "ok");
        render();
        break;
      }

      case "nick_taken":
        openNick(registered ? "change" : "join", msg.nick);
        showNickError(`«${esc(msg.nick)}» ya está en uso.`, msg.suggestion);
        break;

      case "kicked":
        registered = false;
        me.id = null;
        me.nick = null;
        localStorage.removeItem(LS_NICK);
        closeNick();
        $("#kickedText").textContent = msg.message || "El host te sacó de la rocola.";
        $("#kickedModal").hidden = false;
        render();
        break;

      case "error":
        handleError(msg);
        break;
    }
  }

  function handleError(msg) {
    if (msg.code === "bad_token") return; // lo muestra host.js
    if (pendingAdds.size) {
      pendingAdds.clear();
      renderSearch();
    }
    if (msg.code === "not_registered") {
      registered = false;
      openNick("join");
      return;
    }
    if (msg.code === "bad_nick" && !$("#nickModal").hidden) {
      showNickError(esc(msg.message));
      return;
    }
    toast(msg.message || "Algo salió mal.", "error");
  }

  function syncProgress(np) {
    if (!np) {
      Object.assign(prog, { songId: null, pos: 0, dur: 0, paused: true, at: performance.now() });
      return;
    }
    Object.assign(prog, { songId: np.song_id, pos: np.position, dur: np.duration, paused: np.paused, at: performance.now() });
  }

  function currentPos() {
    if (!prog.songId) return 0;
    const extra = prog.paused ? 0 : (performance.now() - prog.at) / 1000;
    return Math.min(prog.pos + extra, prog.dur || Infinity);
  }

  function notifyMyTurn() {
    const np = state.now_playing;
    const id = np?.song_id || null;
    if (id && id !== lastNowPlayingId && lastNowPlayingId !== null && np.owner === me.id) {
      toast("🎶 ¡Está sonando tu canción!", "ok");
    }
    lastNowPlayingId = id ?? "";
  }

  // ================================================================ derivados del estado

  const myQueue = () => (state?.queue || []).filter((s) => s.owner === me.id);
  const isQueued = (vid) =>
    !!state && (state.now_playing?.video_id === vid || state.queue.some((s) => s.video_id === vid));

  /** Minutos que faltan para poder volver a pedir un video que sonó hace poco (0 si se puede). */
  function recentWait(vid) {
    if (!state?.recent) return 0;
    const hit = state.recent.filter((h) => h.video_id === vid).map((h) => h.played_at);
    if (!hit.length) return 0;
    const left = state.settings.repeat_window_min * 60 - (Date.now() / 1000 - Math.max(...hit));
    return left > 0 ? Math.max(1, Math.round(left / 60)) : 0;
  }

  /** Segundos que faltan para que empiece la canción en la posición `index` de la cola. */
  function waitBefore(index) {
    const np = state.now_playing;
    let total = np ? Math.max(0, (prog.dur || np.duration) - currentPos()) : 0;
    for (let i = 0; i < index; i++) total += state.queue[i].duration || 0;
    return total;
  }

  // ================================================================ render

  function render() {
    renderMe();
    renderHero();
    renderVote();
    renderTurn();
    renderSearch();
    renderMine();
    renderQueue();
    renderPeople();
    renderFeed();
    renderBadges();
  }

  function renderMe() {
    const chip = $("#meChip");
    chip.hidden = !registered;
    if (!registered) return;
    $("#meNick").textContent = me.nick;
    const av = $("#meAvatar");
    av.style.setProperty("--h", hue(me.id || me.nick));
    av.textContent = [...me.nick][0] || "?";
  }

  let heroKey = "";
  function renderHero() {
    const hero = $("#hero");
    const np = state?.now_playing;
    const ambient = $("#ambient");
    $("#brandVinyl").classList.toggle("paused", !np || np.paused);

    if (!np) {
      if (heroKey === "idle") return;
      heroKey = "idle";
      hero.className = "hero is-idle";
      ambient.classList.remove("on");
      hero.innerHTML = IS_HOST ? `
        <div class="hero-idle-text">
          <div class="eyebrow" style="color:var(--muted)">Nada sonando</div>
          <h1>La cola está vacía</h1>
          <p>Apenas alguien agregue una canción, empieza a sonar sola.</p>
        </div>` : `
        <span class="vinyl big paused"></span>
        <div class="hero-idle-text">
          <div class="eyebrow" style="color:var(--muted)">La rocola está en silencio</div>
          <h1>Esperando canciones…</h1>
          <p>Busca un tema y agrégalo: el primero que llegue empieza a sonar.</p>
        </div>`;
      return;
    }

    const mine = np.owner === me.id;
    hero.className = `hero${np.paused ? " is-paused" : ""}`;
    const label = $("#heroLabel", hero);
    if (label) label.textContent = np.paused ? "En pausa" : "Sonando ahora";
    const key = `${np.song_id}|${np.owner_nick}|${mine}`;
    if (key === heroKey) return;
    const songChanged = !heroKey.startsWith(np.song_id + "|");
    heroKey = key;

    if (songChanged) {
      ambient.style.backgroundImage = `url("${np.thumbnail}")`;
      ambient.classList.add("on");
    }
    // hqdefault (480x360) existe siempre; con object-fit: cover el recorte 16:9 quita las franjas negras
    const hi = `https://i.ytimg.com/vi/${encodeURIComponent(np.video_id)}/hqdefault.jpg`;
    hero.innerHTML = `
      <div class="hero-art">
        <img src="${esc(hi)}" alt="" data-fallback="${esc(np.thumbnail)}">
        <div class="eq" aria-hidden="true"><i></i><i></i><i></i><i></i></div>
      </div>
      <div class="hero-body">
        <div class="eyebrow"><span class="live-dot"></span><span id="heroLabel">${np.paused ? "En pausa" : "Sonando ahora"}</span></div>
        <h1 class="hero-title" title="${esc(np.title)}">${esc(np.title)}</h1>
        ${np.channel ? `<div class="hero-meta">${esc(np.channel)}</div>` : ""}
        <div class="hero-owner">${avatar(np.owner_nick, np.owner, "sm")}<span>Pedida por <b>${esc(np.owner_nick)}</b>${mine ? " · ¡tú!" : ""}</span></div>
        <div class="progress">
          <div class="bar"><div class="fill" id="pFill"></div></div>
          <div class="times"><span id="pCur">0:00</span><span id="pDur">${fmtTime(np.duration)}</span></div>
        </div>
        <div class="hero-vote" id="heroVote"></div>
      </div>`;
    const img = $("img", hero);
    img.addEventListener("error", () => { if (img.dataset.fallback) { img.src = img.dataset.fallback; img.dataset.fallback = ""; } }, { once: true });
    renderVote();
    tick();
  }

  /** Botón "Votar para saltar" (D-007). En la página del host no hace falta: tiene "Saltar". */
  function renderVote() {
    const box = $("#heroVote");
    if (!box) return;
    const np = state?.now_playing;
    if (!np || IS_HOST) { setHTML(box, ""); return; }
    const { votes, needed, voters } = state.skip;
    const voted = !!me.id && voters.includes(me.id);
    const pct = Math.min(100, (votes / needed) * 100);
    const [long, short] = !registered ? ["Elige un nick para votar", "Votar"]
      : voted ? ["Votaste para saltar", "Votaste"] : ["Votar para saltar", "Saltar"];
    const label = `<span class="lbl-long">${long}</span><span class="lbl-short">${short}</span>`;
    setHTML(box, `
      <button class="vote-btn${voted ? " voted" : ""}" id="voteBtn" type="button" data-vote="${voted ? "0" : "1"}"
        ${registered ? "" : "disabled"} aria-pressed="${voted}" title="${voted ? "Toca para quitar tu voto" : `Se salta con ${needed} ${needed === 1 ? "voto" : "votos"}`}">
        ${ICON.skip}<span>${label}</span>
        <span class="vote-count"><span class="vote-meter"><i style="width:${pct}%"></i></span>${votes}/${needed}</span>
      </button>`);
  }

  function tick() {
    const fill = $("#pFill");
    if (!fill || !prog.songId) return;
    const pos = currentPos();
    const dur = prog.dur || 0;
    fill.style.width = dur ? `${Math.min(100, (pos / dur) * 100)}%` : "0%";
    $("#pCur").textContent = fmtTime(pos);
    $("#pDur").textContent = fmtTime(dur);
  }
  setInterval(tick, 500);

  function renderTurn() {
    const pill = $("#turnPill");
    if (!state || !registered) { pill.hidden = true; return; }
    const np = state.now_playing;
    const idx = state.queue.findIndex((s) => s.owner === me.id);
    pill.hidden = false;
    pill.className = "turn-pill";
    if (np && np.owner === me.id) {
      pill.classList.add("hot");
      pill.innerHTML = `<span class="ico">🎶</span><span>¡Está sonando <b>tu canción</b>!</span>`;
    } else if (idx === 0) {
      pill.classList.add("hot");
      pill.innerHTML = `<span class="ico">🔥</span><span><b>Tu canción es la siguiente</b>${np ? ` · en ~${esc(fmtWait(waitBefore(0)))}` : ""}</span>`;
    } else if (idx > 0) {
      pill.innerHTML = `<span class="ico">⏳</span><span>Te toca en <b>${plural(idx, "canción", "canciones")}</b> · ~${esc(fmtWait(waitBefore(idx)))}</span>`;
    } else {
      pill.classList.add("quiet");
      pill.innerHTML = `<span class="ico">💡</span><span>Agrega una canción para entrar en la ronda.</span>`;
    }
  }

  // ---------------------------------------------------------------- búsqueda

  function renderSearch() {
    const area = target($("#searchArea"));
    if (search.status === "idle") {
      area.innerHTML = emptyState(ICON.search, "¿Qué suena ahora?",
        "Busca por canción o artista, o pega un link de YouTube, YouTube Music o youtu.be.");
      return;
    }
    if (search.status === "loading") {
      area.innerHTML = `<p class="results-label">Buscando <b>${esc(search.query)}</b>…</p>
        <ul class="list">${Array.from({ length: 5 }, () => `
          <li class="row skeleton"><div class="thumb"></div><div class="row-main"><div class="sk-line"></div><div class="sk-line"></div></div></li>`).join("")}</ul>`;
      return;
    }
    if (search.status === "error") {
      area.innerHTML = emptyState(ICON.wifi, "No se pudo buscar", esc(search.error));
      return;
    }
    if (!search.results.length) {
      area.innerHTML = emptyState(ICON.search, "Sin resultados", `No encontramos nada para «${esc(search.query)}». Prueba con otras palabras.`);
      return;
    }

    const settings = state?.settings;
    const full = settings ? myQueue().length >= settings.max_pending : false;
    area.innerHTML = `<p class="results-label">Resultados para <b>${esc(search.query)}</b></p>
      <ul class="list${search.fresh ? " fresh" : ""}">${search.results.map((r, i) => {
        let tag = "", disabled = false, cls = "", icon = ICON.plus, title = "Agregar a mi lista";
        if (pendingAdds.has(r.video_id)) { cls = "loading"; disabled = true; title = "Agregando…"; }
        else if (isQueued(r.video_id)) { cls = "added"; disabled = true; icon = ICON.check; title = "Ya está en la cola"; }
        else if (r.is_live) { tag = '<span class="tag live">En vivo</span>'; disabled = true; title = "No se pueden agregar transmisiones en vivo"; }
        else if (recentWait(r.video_id)) {
          tag = '<span class="tag warn">Sonó hace poco</span>'; disabled = true;
          title = `Se puede pedir de nuevo en ${recentWait(r.video_id)} min`;
        }
        else if (settings && r.duration && r.duration > settings.max_duration) {
          tag = '<span class="tag warn">Muy larga</span>'; disabled = true;
          title = `Máximo ${Math.round(settings.max_duration / 60)} minutos`;
        } else if (full) { disabled = true; title = "Tu lista está llena"; }
        else if (!registered) { disabled = true; title = "Primero elige un nick"; }
        return `
          <li class="row" style="animation-delay:${i * 30}ms">
            <img class="thumb" src="${esc(r.thumbnail)}" alt="" loading="lazy">
            <div class="row-main">
              <div class="row-title" title="${esc(r.title)}">${esc(r.title)}</div>
              <div class="row-sub"><span class="ellipsis">${esc(r.channel || "YouTube")}</span>${r.duration ? `<span class="sep">·</span><span>${fmtTime(r.duration)}</span>` : ""}</div>
            </div>
            <div class="row-side">${tag}
              <button class="add-btn ${cls}" data-add="${esc(r.video_id)}" ${disabled ? "disabled" : ""} title="${esc(title)}" aria-label="${esc(title)}">${icon}</button>
            </div>
          </li>`;
      }).join("")}</ul>
      ${full ? `<p class="results-label" style="text-align:center">Tu lista está llena (${settings.max_pending}/${settings.max_pending}). Espera a que suene alguna.</p>` : ""}`;
    search.fresh = false;
  }

  async function doSearch(q) {
    q = q.trim();
    if (!q) return;
    search = { status: "loading", query: q, results: [], error: "" };
    renderSearch();
    try {
      const res = await fetch(`/api/search?q=${encodeURIComponent(q)}`);
      const data = await res.json().catch(() => ({}));
      if (search.query !== q) return; // llegó tarde: ya se hizo otra búsqueda
      if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : "La búsqueda falló. Intenta de nuevo.");
      search = { status: "done", query: q, results: data.results || [], error: "", fresh: true };
    } catch (err) {
      if (search.query !== q) return;
      search = { status: "error", query: q, results: [], error: err.message || "Revisa la conexión." };
    }
    renderSearch();
  }

  // ---------------------------------------------------------------- mi lista

  function renderMine() {
    const area = target($("#mineArea"));
    const counter = $("#mineCounter");
    if (!state) { area.innerHTML = ""; counter.textContent = ""; return; }
    const mine = myQueue();
    const max = state.settings.max_pending;
    counter.textContent = `${mine.length}/${max}`;
    counter.classList.toggle("full", mine.length >= max);

    if (!mine.length) {
      area.innerHTML = emptyState(ICON.note, "Tu lista está vacía",
        "Las canciones que agregues aparecen aquí. Puedes ordenarlas como quieras.",
        `<button class="btn btn-ghost" data-goto="search" type="button">${ICON.search} Buscar canciones</button>`);
      return;
    }
    area.innerHTML = `<ul class="list">${mine.map((s, i) => {
      const qIndex = state.queue.findIndex((q) => q.song_id === s.song_id);
      return `
        <li class="row" style="animation-delay:${i * 25}ms">
          <img class="thumb" src="${esc(s.thumbnail)}" alt="" loading="lazy">
          <div class="row-main">
            <div class="row-title" title="${esc(s.title)}">${esc(s.title)}</div>
            <div class="row-sub"><span>${fmtTime(s.duration)}</span><span class="sep">·</span><span class="ellipsis">en ~${esc(fmtWait(waitBefore(qIndex)))}</span></div>
          </div>
          <div class="row-side">
            <button class="icon-btn" data-move="${esc(s.song_id)}" data-dir="-1" ${i === 0 ? "disabled" : ""} aria-label="Subir">${ICON.up}</button>
            <button class="icon-btn" data-move="${esc(s.song_id)}" data-dir="1" ${i === mine.length - 1 ? "disabled" : ""} aria-label="Bajar">${ICON.down}</button>
            <button class="icon-btn danger" data-remove="${esc(s.song_id)}" aria-label="Quitar">${ICON.trash}</button>
          </div>
        </li>`;
    }).join("")}</ul>`;
  }

  function moveSong(songId, dir) {
    const ids = myQueue().map((s) => s.song_id);
    const i = ids.indexOf(songId), j = i + dir;
    if (i < 0 || j < 0 || j >= ids.length) return;
    [ids[i], ids[j]] = [ids[j], ids[i]];
    send({ type: "reorder", song_ids: ids });
  }

  // ---------------------------------------------------------------- cola

  function renderQueue() {
    const area = target($("#queueArea"));
    const meta = $("#queueMeta");
    if (!state) { area.innerHTML = ""; meta.textContent = ""; return; }
    const q = state.queue;
    const total = q.reduce((acc, s) => acc + (s.duration || 0), 0);
    meta.textContent = q.length ? `${plural(q.length, "canción", "canciones")} · ${fmtWait(total)}` : "";

    if (!q.length) {
      area.innerHTML = emptyState(ICON.queue, "La cola está vacía",
        "Las canciones se turnan entre personas: nadie acapara la rocola.");
      return;
    }
    area.innerHTML = `<ul class="list">${q.map((s, i) => {
      const mine = s.owner === me.id;
      return `
        <li class="row${mine ? " is-mine" : ""}" style="animation-delay:${Math.min(i, 12) * 20}ms">
          <span class="pos">${i + 1}</span>
          <img class="thumb" src="${esc(s.thumbnail)}" alt="" loading="lazy">
          <div class="row-main">
            <div class="row-title" title="${esc(s.title)}">${esc(s.title)}</div>
            <div class="row-sub">${avatar(s.owner_nick, s.owner, "sm")}<span class="ellipsis">${esc(s.owner_nick)}</span><span class="sep">·</span><span>${fmtTime(s.duration)}</span></div>
          </div>
          <div class="row-side">${mine ? '<span class="tag me">Tú</span>' : `<span class="eta">~${esc(fmtWait(waitBefore(i)))}</span>`}${IS_HOST
            ? `<button class="icon-btn danger" data-host-remove="${esc(s.song_id)}" title="Quitar de la cola" aria-label="Quitar de la cola">${ICON.trash}</button>` : ""}</div>
        </li>`;
    }).join("")}</ul>`;
  }

  // ---------------------------------------------------------------- personas y actividad

  function renderPeople() {
    const area = target($("#peopleArea"));
    const meta = $("#peopleMeta");
    if (!state) { area.innerHTML = ""; return; }
    const users = state.users;
    const online = users.filter((u) => u.online).length;
    meta.textContent = `${plural(online, "conectada", "conectadas")}`;
    if (!users.length) {
      area.innerHTML = emptyState(ICON.users, "Nadie todavía", "Comparte el link para que se sumen.");
      return;
    }
    area.innerHTML = `<ul class="list">${users.map((u) => {
      const isMe = u.id === me.id;
      const sub = u.online
        ? (u.pending ? `${plural(u.pending, "canción", "canciones")} en cola` : "Sin canciones en cola")
        : `Desconectado · ${plural(u.pending, "canción", "canciones")}`;
      return `
        <li class="row person${u.online ? "" : " offline"}">
          ${avatar(u.nick, u.id, "", u.online)}
          <div class="row-main">
            <div class="row-title">${esc(u.nick)}</div>
            <div class="row-sub">${esc(sub)}</div>
          </div>
          ${isMe ? '<span class="tag me">Tú</span>' : ""}
          ${IS_HOST ? `<div class="row-side host-actions">
            <button class="icon-btn" data-clear-user="${esc(u.id)}" data-nick="${esc(u.nick)}" ${u.pending ? "" : "disabled"} title="Vaciar su lista" aria-label="Vaciar la lista de ${esc(u.nick)}">${ICON.listX}</button>
            ${isMe ? "" : `<button class="icon-btn danger" data-kick="${esc(u.id)}" data-nick="${esc(u.nick)}" title="Expulsar" aria-label="Expulsar a ${esc(u.nick)}">${ICON.userX}</button>`}
          </div>` : ""}
        </li>`;
    }).join("")}</ul>`;
  }

  function renderFeed() {
    const area = target($("#feedArea"));
    if (!state) return;
    const items = state.feed.slice(-30).reverse();
    if (!items.length) {
      area.innerHTML = `<p class="results-label">Aquí aparece lo que va pasando.</p>`;
      return;
    }
    area.innerHTML = `<ul class="feed">${items.map((e) => `
      <li><span class="f-ico">${FEED_ICON[e.kind] || FEED_ICON.info}</span>
      <span class="f-text">${esc(e.text)}</span><span class="f-time">${relTime(e.ts)}</span></li>`).join("")}</ul>`;
  }
  setInterval(() => { if (state) renderFeed(); }, 30000);

  function renderBadges() {
    const mine = state ? myQueue().length : 0;
    const total = state ? state.queue.length : 0;
    const bm = $("#badgeMine"), bq = $("#badgeQueue");
    bm.hidden = !mine; bm.textContent = mine;
    bq.hidden = !total; bq.textContent = total;
  }

  function emptyState(icon, title, text, extra = "") {
    return `<div class="empty"><div class="empty-ico">${icon}</div><h3>${title}</h3><p>${text}</p>${extra}</div>`;
  }

  // ================================================================ pestañas

  function setTab(tab, scroll = true) {
    document.body.dataset.tab = tab;
    $$(".tab").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
    sessionStorage.setItem(SS_TAB, tab);
    if (scroll && window.matchMedia("(max-width: 899px)").matches) {
      const top = $(".panels").getBoundingClientRect().top + window.scrollY - 76;
      if (window.scrollY > top) window.scrollTo({ top, behavior: "smooth" });
    }
  }

  // ================================================================ toasts

  function toast(text, kind = "") {
    const box = $("#toasts");
    const el = document.createElement("div");
    el.className = `toast ${kind}`;
    const ico = kind === "error" ? "⚠" : kind === "ok" ? "✓" : "•";
    el.innerHTML = `<span class="t-ico">${ico}</span><span>${esc(text)}</span>`;
    box.appendChild(el);
    while (box.children.length > 3) box.firstElementChild.remove();
    setTimeout(() => {
      el.classList.add("leaving");
      el.addEventListener("animationend", () => el.remove(), { once: true });
    }, 3200);
  }

  // ================================================================ modal de nick

  function openNick(mode, prefill) {
    nickMode = mode;
    const modal = $("#nickModal");
    const input = $("#nickInput");
    $("#nickTitle").textContent = mode === "change" ? "Cambiar nick" : IS_HOST ? "Pide canciones tú también" : "¡Bienvenido a la Rocola!";
    $("#nickLead").textContent = mode === "change"
      ? "Todos verán tu nuevo nick al instante."
      : IS_HOST ? "Elige un nick: tus canciones entran en la ronda como las de cualquiera."
      : "Elige un nick para pedir canciones. Así sabrán quién puso cada tema.";
    $("#nickSubmit").textContent = mode === "join" ? "Entrar" : "Guardar";
    $("#nickClose").hidden = mode === "join" && !IS_HOST;
    $("#nickError").hidden = true;
    $("#kickedModal").hidden = true;
    if (prefill !== undefined) input.value = prefill;
    else if (modal.hidden) input.value = mode === "change" ? me.nick || "" : "";
    updateNickCount();
    modal.hidden = false;
    setTimeout(() => { input.focus(); input.select(); }, 50);
  }

  function closeNick() {
    $("#nickModal").hidden = true;
    $("#nickSubmit").disabled = false;
  }

  function showNickError(html, suggestion) {
    const box = $("#nickError");
    box.innerHTML = html + (suggestion
      ? ` ¿Qué tal <button type="button" class="suggestion" data-suggest="${esc(suggestion)}">${esc(suggestion)}</button>?`
      : "");
    box.hidden = false;
    $("#nickSubmit").disabled = false;
  }

  function updateNickCount() {
    $("#nickCount").textContent = `${$("#nickInput").value.length}/20`;
  }

  function submitNick(raw) {
    const nick = raw.trim().replace(/\s+/g, " ");
    if (nick.length < 2 || nick.length > 20) {
      showNickError("El nick debe tener entre 2 y 20 caracteres.");
      return;
    }
    if (nickMode === "change" && registered && nick === me.nick) { closeNick(); return; }
    const msg = nickMode === "change" && registered
      ? { type: "set_nick", nick }
      : { type: "hello", client_id: clientId, nick };
    if (msg.type === "hello") me.nick = nick; // se reenvía al reconectar
    if (send(msg)) $("#nickSubmit").disabled = true;
  }

  // ================================================================ eventos

  $("#searchForm").addEventListener("submit", (e) => {
    e.preventDefault();
    const input = $("#searchInput");
    input.blur(); // cierra el teclado en el celular
    doSearch(input.value);
  });

  $("#searchInput").addEventListener("input", (e) => {
    $("#searchClear").hidden = !e.target.value;
  });

  // pegar un link busca al instante
  $("#searchInput").addEventListener("paste", () => {
    setTimeout(() => {
      const v = $("#searchInput").value.trim();
      $("#searchClear").hidden = !v;
      if (/^(https?:\/\/)?(www\.|m\.|music\.)?(youtube\.com|youtu\.be)\//i.test(v)) doSearch(v);
    }, 0);
  });

  $("#searchClear").addEventListener("click", () => {
    const input = $("#searchInput");
    input.value = "";
    $("#searchClear").hidden = true;
    search = { status: "idle", query: "", results: [], error: "" };
    renderSearch();
    input.focus();
  });

  document.addEventListener("click", (e) => {
    const t = e.target.closest("button");
    if (!t) return;

    if (t.dataset.add) {
      if (!registered) { openNick("join"); return; }
      if (send({ type: "add_song", video_id: t.dataset.add })) {
        pendingAdds.add(t.dataset.add);
        renderSearch();
      }
    } else if (t.dataset.vote) {
      const np = state?.now_playing;
      if (np) send({ type: "vote_skip", song_id: np.song_id, vote: t.dataset.vote === "1" });
    } else if (t.dataset.move) {
      moveSong(t.dataset.move, Number(t.dataset.dir));
    } else if (t.dataset.remove) {
      send({ type: "remove_song", song_id: t.dataset.remove });
    } else if (t.dataset.goto) {
      setTab(t.dataset.goto);
      $("#searchInput").focus();
    } else if (t.dataset.suggest) {
      $("#nickInput").value = t.dataset.suggest;
      updateNickCount();
      submitNick(t.dataset.suggest);
    } else if (t.classList.contains("tab")) {
      setTab(t.dataset.tab);
    }
  });

  $("#meChip").addEventListener("click", () => openNick("change"));
  $("#nickClose").addEventListener("click", closeNick);
  $("#nickInput").addEventListener("input", () => { updateNickCount(); $("#nickError").hidden = true; });
  $("#nickForm").addEventListener("submit", (e) => { e.preventDefault(); submitNick($("#nickInput").value); });
  $("#kickedBack").addEventListener("click", () => openNick("join"));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && (nickMode === "change" || IS_HOST) && !$("#nickModal").hidden) closeNick();
  });

  // ================================================================ API para host.js

  window.Rocola = {
    IS_HOST, ICON, esc, fmtTime, plural, setHTML, toast, send, openNick,
    get state() { return state; },
    get registered() { return registered; },
  };

  // ================================================================ arranque

  setTab(sessionStorage.getItem(SS_TAB) || (IS_HOST ? "queue" : "search"), false);
  renderSearch();
  // se conecta cuando ya corrieron todos los scripts (host.js escucha "rocola:open")
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", connect, { once: true });
  else connect();
})();
