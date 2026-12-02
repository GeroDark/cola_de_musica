/* Rocola de oficina — página del host.
 *
 * app.js ya dibuja "sonando ahora", la cola, las personas, la búsqueda y "mi lista".
 * Aquí va lo propio del host: el reproductor de YouTube (IFrame API), los controles,
 * la tarjeta "Comparte este link" y las confirmaciones (D-027).
 *
 * El servidor decide qué suena: manda `player_command` (load / play / pause / stop /
 * standby) y este archivo le avisa cuando una canción termina, falla o avanza.
 */
"use strict";

(() => {
  const R = window.Rocola;
  const { ICON, esc } = R;
  const $ = (sel, root = document) => root.querySelector(sel);
  const TOKEN = new URLSearchParams(location.search).get("token") || "";
  const PROGRESS_EVERY_MS = 2000;
  const AUTOPLAY_CHECK_MS = 6000;

  // ================================================================ estado del reproductor

  let player = null;          // YT.Player
  let playerReady = false;
  let apiFailed = false;
  let unlocked = false;       // ya hubo un clic: el navegador deja sonar con audio
  let standby = false;        // otra pestaña de host tiene el reproductor (D-026)
  let authError = false;
  let firstHello = true;      // la primera conexión de la pestaña toma el reproductor
  let current = null;         // { songId, videoId, title, thumbnail } en el reproductor
  let pendingLoad = null;     // "load" que llegó antes de que el reproductor estuviera listo
  let cued = false;           // cargada pero sin arrancar
  let cuedBecauseLocked = false; // cargada sin arrancar solo porque falta el clic
  let cueStart = 0;
  let endedSent = null;
  let errorSent = null;
  let autoplayTimer = null;
  let shareUrl = "";

  const S = { UNSTARTED: -1, ENDED: 0, PLAYING: 1, PAUSED: 2, BUFFERING: 3, CUED: 5 };

  // ================================================================ conexión con el servidor

  window.addEventListener("rocola:open", () => {
    R.send({ type: "host_hello", token: TOKEN, takeover: firstHello });
    firstHello = false;
  });

  window.addEventListener("rocola:message", (e) => {
    const msg = e.detail;
    switch (msg.type) {
      case "host_welcome":
        authError = false;
        break;
      case "player_command":
        onCommand(msg);
        break;
      case "state":
      case "progress":
      case "welcome":
      case "kicked":
        renderControls();
        break;
      case "error":
        if (msg.code === "bad_token") authError = true;
        break;
    }
    updateStage();
  });

  function onCommand(cmd) {
    switch (cmd.action) {
      case "load":
        standby = false;
        loadSong(cmd);
        break;
      case "play":
        if (playerReady && current) {
          cuedBecauseLocked = false;
          player.playVideo();
          if (!unlocked) watchAutoplay(current.songId);
        }
        break;
      case "pause":
        if (playerReady && current) player.pauseVideo();
        break;
      case "stop": // solo le llega a la pestaña que tiene el reproductor
        standby = false;
        stopPlayer();
        break;
      case "standby":
        standby = true;
        stopPlayer();
        break;
    }
  }

  // ================================================================ reproductor de YouTube

  function loadSong(cmd) {
    const same = current && current.songId === cmd.song_id;
    current = { songId: cmd.song_id, videoId: cmd.video_id, title: cmd.title || "", thumbnail: cmd.thumbnail || "" };
    if (!playerReady) { pendingLoad = cmd; return; }

    // Reconexión: la misma canción ya está en el reproductor. No se reinicia; se informa
    // cómo va de verdad (el reproductor manda sobre lo que el servidor creía).
    if (same && player.getVideoData?.().video_id === cmd.video_id) {
      reportProgress();
      return;
    }

    endedSent = errorSent = null;
    cueStart = Math.max(0, Number(cmd.start) || 0);
    const opts = { videoId: cmd.video_id, startSeconds: cueStart };
    if (unlocked && !cmd.paused) {
      cued = cuedBecauseLocked = false;
      player.loadVideoById(opts);
      watchAutoplay(cmd.song_id);
    } else {
      // sin clic previo el navegador bloquea el audio: se deja lista y se espera el clic
      cued = true;
      cuedBecauseLocked = !cmd.paused;
      player.cueVideoById(opts);
      reportProgress();
    }
  }

  function stopPlayer() {
    clearTimeout(autoplayTimer);
    current = pendingLoad = null;
    cued = cuedBecauseLocked = false;
    if (playerReady) player.stopVideo();
  }

  /** Si después de un rato la canción no arrancó, el navegador bloqueó el autoplay: se pide un clic. */
  function watchAutoplay(songId) {
    clearTimeout(autoplayTimer);
    autoplayTimer = setTimeout(() => {
      if (!playerReady || !current || current.songId !== songId) return;
      const st = player.getPlayerState();
      if (st === S.UNSTARTED || st === S.CUED) {
        unlocked = false;
        cued = cuedBecauseLocked = true;
        reportProgress();
        updateStage();
      }
    }, AUTOPLAY_CHECK_MS);
  }

  function unlock() {
    if (unlocked) return;
    unlocked = true;
    if (playerReady && current && cuedBecauseLocked) {
      cuedBecauseLocked = false;
      player.playVideo();
    }
    updateStage();
  }
  // cualquier clic o tecla en la página cuenta como el gesto que pide el navegador
  document.addEventListener("pointerdown", unlock, true);
  document.addEventListener("keydown", (e) => { if (e.key !== "Escape") unlock(); }, true);

  /** Si el navegador ya deja sonar sin clic (la ventana propia del host, D-032), no se pide el clic.
   *  Se prueba reproduciendo un instante de silencio; si el navegador lo bloquea, queda el botón. */
  function probeAutoplay() {
    const n = 800; // 0,1 s de silencio, WAV 8 kHz / 8 bits
    const v = new DataView(new ArrayBuffer(44 + n));
    const str = (at, s) => [...s].forEach((c, i) => v.setUint8(at + i, c.charCodeAt(0)));
    str(0, "RIFF"); v.setUint32(4, 36 + n, true); str(8, "WAVE");
    str(12, "fmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
    v.setUint32(24, 8000, true); v.setUint32(28, 8000, true); v.setUint16(32, 1, true); v.setUint16(34, 8, true);
    str(36, "data"); v.setUint32(40, n, true);
    for (let i = 0; i < n; i++) v.setUint8(44 + i, 128);
    // data: y no blob:, así no hay que revocar nada (revocarlo mientras carga ensucia la consola)
    const src = "data:audio/wav;base64," + btoa(String.fromCharCode(...new Uint8Array(v.buffer)));
    // sin muted ni volumen 0: con eso el navegador lo dejaría sonar siempre y la prueba no serviría
    const audio = new Audio(src);
    try {
      audio.play().then(() => { audio.pause(); unlock(); }, () => {});
    } catch { /* sin autoplay: queda el botón "Iniciar reproducción" */ }
  }
  probeAutoplay();

  function onPlayerReady() {
    playerReady = true;
    apiFailed = false;
    if (pendingLoad) {
      const cmd = pendingLoad;
      pendingLoad = null;
      current = null; // para que loadSong no lo tome como "la misma canción"
      loadSong(cmd);
    }
    updateStage();
  }

  function onPlayerState(e) {
    if (e.data === S.PLAYING) {
      unlocked = true; // si suena, el navegador ya lo permite
      cued = cuedBecauseLocked = false;
      clearTimeout(autoplayTimer);
    }
    if (e.data === S.ENDED && current && endedSent !== current.songId) {
      endedSent = current.songId;
      R.send({ type: "player_ended", song_id: current.songId }, true);
    }
    if (e.data === S.PLAYING || e.data === S.PAUSED) reportProgress();
    updateStage();
  }

  function onPlayerError(e) {
    if (!current || errorSent === current.songId) return;
    errorSent = current.songId;
    clearTimeout(autoplayTimer);
    R.send({ type: "player_error", song_id: current.songId, code: Number(e.data) }, true);
  }

  function reportProgress() {
    if (!playerReady || !current || standby) return;
    const st = player.getPlayerState();
    if (st === S.ENDED) return;
    const waiting = st === S.CUED || (st === S.UNSTARTED && cued);
    R.send({
      type: "player_progress",
      song_id: current.songId,
      position: waiting ? cueStart : player.getCurrentTime() || 0,
      duration: player.getDuration() || 0,
      paused: waiting || st === S.PAUSED,
    }, true);
  }
  setInterval(reportProgress, PROGRESS_EVERY_MS);

  window.onYouTubeIframeAPIReady = () => {
    player = new YT.Player("player", {
      width: "100%",
      height: "100%",
      playerVars: { autoplay: 0, controls: 1, rel: 0, playsinline: 1, iv_load_policy: 3, origin: location.origin },
      events: { onReady: onPlayerReady, onStateChange: onPlayerState, onError: onPlayerError },
    });
  };

  function loadYouTubeApi() {
    const tag = document.createElement("script");
    tag.src = "https://www.youtube.com/iframe_api";
    tag.onerror = () => { apiFailed = true; updateStage(); };
    document.head.appendChild(tag);
    setTimeout(() => { if (!playerReady) { apiFailed = true; updateStage(); } }, 20000);
  }

  // ================================================================ escenario (overlay sobre el video)

  function stageMode() {
    if (authError) return "auth";
    if (standby) return "standby";
    if (!playerReady) return apiFailed ? "error" : "loading";
    if (!unlocked) return "start";
    if (!current) return "idle";
    return "playing";
  }

  const PLAY_SVG = ICON.play;

  function overlayHTML(mode) {
    const bg = current?.thumbnail
      ? `<div class="stage-bg" style="background-image:url('https://i.ytimg.com/vi/${encodeURIComponent(current.videoId)}/hqdefault.jpg')"></div>`
      : "";
    switch (mode) {
      case "loading":
        return `<div class="stage-msg"><span class="spinner"></span><p>Preparando el reproductor…</p></div>`;
      case "error":
        return `<div class="stage-msg">
          <div class="stage-ico">${ICON.wifi}</div>
          <h2>No se pudo cargar YouTube</h2>
          <p>Revisa que esta PC tenga internet y vuelve a intentar.</p>
          <button class="btn btn-ghost" data-stage="reload" type="button">Reintentar</button></div>`;
      case "auth":
        return `<div class="stage-msg">
          <div class="stage-ico">🔒</div>
          <h2>El link del host no es válido</h2>
          <p>Ábrelo de nuevo desde la terminal o con «Iniciar Rocola».</p></div>`;
      case "standby":
        return `<div class="stage-msg">
          <div class="stage-ico">🔈</div>
          <h2>La música suena en otra pestaña</h2>
          <p>Solo una pestaña del host reproduce, para que no se escuche doble. Los controles de aquí siguen funcionando.</p>
          <button class="btn btn-primary" data-stage="take" type="button">Reproducir aquí</button></div>`;
      case "start":
        return `${bg}<div class="stage-msg">
          <button class="big-play" data-stage="start" type="button" aria-label="Iniciar reproducción">${PLAY_SVG}</button>
          <h2>Iniciar reproducción</h2>
          <p>${current
            ? `Lista para sonar: <b>${esc(current.title)}</b>`
            : "Haz clic una vez para que la música suene sola. Los navegadores lo piden antes de reproducir con sonido."}</p></div>`;
      case "idle":
        return `<div class="stage-msg">
          <span class="vinyl big"></span>
          <h2>Esperando canciones…</h2>
          <p>${shareUrl ? `Pide la primera desde <b>${esc(shareUrl.replace(/^https?:\/\//, ""))}</b> o escanea el QR.` : "Agrega una canción para empezar."}</p></div>`;
      default:
        return "";
    }
  }

  function updateStage() {
    const stage = $("#stage");
    const mode = stageMode();
    stage.dataset.mode = mode;
    R.setHTML($("#stageOverlay"), overlayHTML(mode));
  }

  // ================================================================ controles

  function renderControls() {
    const st = R.state;
    if (!st) return;
    const np = st.now_playing;
    const paused = !np || np.paused;
    const play = $("#playBtn");
    play.disabled = !np;
    R.setHTML(play, paused ? ICON.play : ICON.pause);
    play.setAttribute("aria-label", paused ? "Reproducir" : "Pausar");
    play.title = paused ? "Reproducir (barra espaciadora)" : "Pausar (barra espaciadora)";
    $("#skipBtn").disabled = !np;
    $("#clearQueueBtn").disabled = !st.queue.length;
    for (const b of document.querySelectorAll("[data-per-turn]")) {
      const on = Number(b.dataset.perTurn) === st.settings.per_turn;
      b.classList.toggle("on", on);
      b.setAttribute("aria-pressed", String(on));
    }
    $("#joinBtn").hidden = R.registered || !!localStorage.getItem("rocola.nick");
    renderAuto(st);
    const rocola = st.settings.name ? `Rocola · ${st.settings.name}` : "Rocola";
    document.title = np ? `${np.paused ? "❚❚" : "▶"} ${np.title} — ${rocola}` : `${rocola} — Host`;
  }

  // ================================================================ rocola automática (D-035)

  function renderAuto(st) {
    const a = st.auto;
    if (!a) return;
    const np = st.now_playing;
    const idle = !np && !st.queue.length;
    const sw = $("#autoSwitch");
    sw.setAttribute("aria-checked", String(a.enabled));
    sw.title = a.enabled ? "Apagar la rocola automática" : "Encender la rocola automática";
    $("#autoCard").classList.toggle("is-on", a.enabled && a.status === "ready");

    const hours = R.plural(a.idle_hours, "hora", "horas");
    const status = {
      off: "Apagada: cuando la cola se vacía, queda en silencio.",
      learning: `Aprendiendo lo que les gusta. Empieza a elegir cuando hayan pedido ${a.needed} canciones.`,
      paused: `En pausa: nadie pide canciones hace más de ${hours}. Vuelve sola cuando alguien pida una.`,
      failing: "Se detuvo: varias canciones seguidas no se pudieron reproducir. Vuelve cuando alguien pida una.",
      ready: np?.auto ? "Está sonando una que eligió ella. Si la saltas, aprende que esa no va."
        : idle && a.busy ? "Eligiendo una canción…"
        : "Si la cola se vacía, elige sola según lo que escucharon: más del mismo artista y a veces uno parecido.",
    }[a.status] || "";
    const el = $("#autoStatus");
    if (el.textContent !== status) el.textContent = status;
    el.classList.toggle("is-busy", a.status === "ready" && idle && a.busy);

    const learning = a.enabled && a.status === "learning";
    $("#autoLearn").hidden = !learning;
    if (learning) {
      $("#autoLearnFill").style.width = `${Math.min(100, (a.learned / a.needed) * 100)}%`;
      $("#autoLearnText").textContent = `${a.learned} de ${a.needed}`;
    }

    const artists = $("#autoArtists");
    artists.hidden = !a.top.length;
    const html = a.top.length
      ? `<span class="auto-artists-label">Lo más escuchado</span>${a.top.map((n) => `<span class="chip">${esc(n)}</span>`).join("")}`
      : "";
    R.setHTML(artists, html);

    $("#autoNowBtn").hidden = !(a.enabled && idle && !a.busy && ["ready", "paused", "failing"].includes(a.status));
    $("#autoClearBtn").hidden = !a.learned;
    $("#autoActions").hidden = $("#autoNowBtn").hidden && $("#autoClearBtn").hidden;
  }

  $("#autoSwitch").addEventListener("click", () => {
    const on = $("#autoSwitch").getAttribute("aria-checked") !== "true";
    R.send({ type: "host_set_auto", on });
  });
  $("#autoNowBtn").addEventListener("click", () => R.send({ type: "host_auto_now" }));
  $("#autoClearBtn").addEventListener("click", async () => {
    const n = R.state?.auto?.learned || 0;
    const ok = await confirmDialog({
      ico: "🧠", title: "¿Borrar la memoria de la rocola?",
      text: `Olvida ${n === 1 ? "la canción que aprendió" : `las ${n} canciones que aprendió`} y vuelve a aprender desde cero.`,
      ok: "Borrar memoria",
    });
    if (ok) R.send({ type: "host_clear_memory" });
  });

  function togglePlay() {
    const np = R.state?.now_playing;
    if (!np) return;
    R.send({ type: np.paused ? "host_play" : "host_pause" });
  }

  $("#playBtn").addEventListener("click", togglePlay);
  $("#skipBtn").addEventListener("click", () => R.send({ type: "host_skip" }));
  $("#joinBtn").addEventListener("click", () => R.openNick("join"));

  $("#clearQueueBtn").addEventListener("click", async () => {
    const n = R.state?.queue.length || 0;
    const ok = await confirmDialog({
      ico: "🧹", title: "¿Vaciar la cola?",
      text: `Se quitan ${R.plural(n, "canción", "canciones")} de todos. La que está sonando sigue.`,
      ok: "Vaciar cola",
    });
    if (ok) R.send({ type: "host_clear_queue" });
  });

  // barra espaciadora = play/pausa (salvo escribiendo o con un botón enfocado)
  document.addEventListener("keydown", (e) => {
    if (e.code !== "Space" || e.repeat || e.ctrlKey || e.altKey || e.metaKey) return;
    if (e.target.closest("input, textarea, select, button, [contenteditable]")) return;
    if (document.querySelector(".modal:not([hidden])")) return;
    e.preventDefault();
    togglePlay();
  });

  document.addEventListener("click", async (e) => {
    const t = e.target.closest("button");
    if (!t) return;

    if (t.dataset.perTurn) {
      R.send({ type: "host_set_per_turn", n: Number(t.dataset.perTurn) });
    } else if (t.dataset.hostRemove) {
      R.send({ type: "host_remove_song", song_id: t.dataset.hostRemove });
    } else if (t.dataset.clearUser) {
      const ok = await confirmDialog({
        ico: "🧹", title: `¿Vaciar la lista de ${t.dataset.nick}?`,
        text: "Se quitan todas sus canciones pendientes. Puede seguir agregando.", ok: "Vaciar su lista",
      });
      if (ok) R.send({ type: "host_clear_user", user_id: t.dataset.clearUser });
    } else if (t.dataset.kick) {
      const ok = await confirmDialog({
        ico: "🚪", title: `¿Expulsar a ${t.dataset.nick}?`,
        text: "Se quitan sus canciones y se le cierra la sesión. Podría volver a entrar con otro nick.", ok: "Expulsar",
      });
      if (ok) R.send({ type: "host_kick_user", user_id: t.dataset.kick });
    } else if (t.dataset.stage === "start") {
      unlock();
    } else if (t.dataset.stage === "take") {
      R.send({ type: "host_take_player" });
    } else if (t.dataset.stage === "reload") {
      location.reload();
    }
  });

  // ================================================================ confirmación

  function confirmDialog({ ico = "⚠️", title, text, ok = "Confirmar" }) {
    const modal = $("#confirmModal");
    $("#confirmIco").textContent = ico;
    $("#confirmTitle").textContent = title;
    $("#confirmText").textContent = text;
    $("#confirmOk").textContent = ok;
    modal.hidden = false;
    $("#confirmOk").focus();
    return new Promise((resolve) => {
      const done = (value) => {
        modal.hidden = true;
        $("#confirmOk").removeEventListener("click", onOk);
        $("#confirmCancel").removeEventListener("click", onCancel);
        modal.removeEventListener("click", onBackdrop);
        document.removeEventListener("keydown", onKey);
        resolve(value);
      };
      const onOk = () => done(true);
      const onCancel = () => done(false);
      const onBackdrop = (e) => { if (e.target === modal) done(false); };
      const onKey = (e) => { if (e.key === "Escape") done(false); };
      $("#confirmOk").addEventListener("click", onOk);
      $("#confirmCancel").addEventListener("click", onCancel);
      modal.addEventListener("click", onBackdrop);
      document.addEventListener("keydown", onKey);
    });
  }

  // ================================================================ comparte este link

  async function loadShare() {
    try {
      const res = await fetch("/api/share");
      if (!res.ok) throw new Error(String(res.status));
      const data = await res.json();
      shareUrl = data.share_url;
      const pretty = shareUrl.replace(/^https?:\/\//, "");
      $("#shareUrl").textContent = pretty;
      $("#qrBigUrl").textContent = pretty;
      $("#qrBox").innerHTML = data.qr_svg;
      $("#qrBig").innerHTML = data.qr_svg;
      updateStage();
    } catch {
      setTimeout(loadShare, 5000);
    }
  }

  /** navigator.clipboard solo existe en contextos seguros; por http://IP-local se usa el método viejo. */
  async function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      try { await navigator.clipboard.writeText(text); return true; } catch { /* sigue con el plan B */ }
    }
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.cssText = "position:fixed;top:0;left:0;opacity:0;pointer-events:none";
    document.body.appendChild(ta);
    ta.select();
    let ok = false;
    try { ok = document.execCommand("copy"); } catch { ok = false; }
    ta.remove();
    return ok;
  }

  let copyTimer = null;
  $("#copyBtn").addEventListener("click", async () => {
    if (!shareUrl) return;
    const btn = $("#copyBtn");
    if (await copyText(shareUrl)) {
      btn.classList.add("copied");
      btn.innerHTML = `${ICON.check}<span>¡Copiado!</span>`;
      clearTimeout(copyTimer);
      copyTimer = setTimeout(() => {
        btn.classList.remove("copied");
        btn.innerHTML = `${ICON.copy}<span>Copiar</span>`;
      }, 1800);
    } else {
      const range = document.createRange();
      range.selectNodeContents($("#shareUrl"));
      getSelection().removeAllRanges();
      getSelection().addRange(range);
      R.toast("No se pudo copiar solo: ya quedó seleccionado, usa Ctrl+C.", "error");
    }
  });

  const qrModal = $("#qrModal");
  const openQr = () => { if (shareUrl) qrModal.hidden = false; };
  $("#qrBox").addEventListener("click", openQr);
  $("#qrBigBtn").addEventListener("click", openQr);
  qrModal.addEventListener("click", () => { qrModal.hidden = true; });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") qrModal.hidden = true; });

  // ================================================================ arranque

  // Para pruebas y diagnóstico desde la consola del navegador.
  window.RocolaHost = {
    get player() { return player; },
    get mode() { return stageMode(); },
    simulateError: (code) => onPlayerError({ data: code }),
  };

  // por IP, YouTube rechaza muchos videos oficiales (D-028): se avisa y se ofrece localhost
  if (/^\d{1,3}(\.\d{1,3}){3}$/.test(location.hostname) || location.hostname.includes(":")) {
    $("#ipNotice").hidden = false;
    $("#localhostLink").href = `http://localhost:${location.port}${location.pathname}${location.search}`;
  }

  updateStage();
  loadShare();
  loadYouTubeApi();
})();
