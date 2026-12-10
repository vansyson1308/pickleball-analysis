// Live state player + overlay canvas (SPEC v2.30, WP3).
// Exposes window.pba = { ready, marks(frame), world(frame), events(t0, t1), setTrusted(bool), openReplay(rally_id) }
(() => {
  const stage = document.getElementById("state-stage");
  const hasState = stage && stage.dataset.hasState === "1";
  const video = document.getElementById("match-video");
  const canvas = document.getElementById("overlay-canvas");
  const wrap = stage ? stage.querySelector(".stage-wrap") : null;
  const trustedBtn = document.getElementById("trusted-only");
  const overlayBtn = document.getElementById("sp-overlay-toggle");
  const mapBtn = document.getElementById("sp-map-toggle");
  const playBtn = document.getElementById("sp-play");
  const speedBtn = document.getElementById("sp-speed");
  const fsBtn = document.getElementById("sp-fs");
  const rallySel = document.getElementById("sp-rally");
  const statusEl = stage ? stage.querySelector(".sp-status") : null;
  const evbarEl = stage ? stage.querySelector(".sp-evbar") : null;

  let state = null;
  let trustedOnly = true;
  let showOverlay = true;
  let showMinimap = true;
  let speedIdx = 1;
  const SPEEDS = [0.5, 1, 2];
  let lastDrawnFrame = -1;
  let rallyStopAt = null;
  let replayHandler = null;

  const TEAM_COLOR = { A: "#1e96ff", B: "#ff8c1e" };
  const EVENT_VI = {
    hit: "Chạm bóng",
    bounce: "Bóng nảy",
    rally_end: "Kết thúc pha",
    serve: "Giao bóng",
  };

  function lowerBound(arr, target) {
    let lo = 0;
    let hi = arr.length;
    while (lo < hi) {
      const mid = (lo + hi) >>> 1;
      if (arr[mid] < target) lo = mid + 1;
      else hi = mid;
    }
    return lo;
  }

  function findExact(arr, frame) {
    if (!arr || !arr.length) return -1;
    const i = lowerBound(arr, frame);
    return i < arr.length && arr[i] === frame ? i : -1;
  }

  function findNearest(arr, frame, maxDist) {
    if (!arr || !arr.length) return -1;
    const i = lowerBound(arr, frame);
    let best = -1;
    let bestD = maxDist + 1;
    for (const k of [i - 1, i]) {
      if (k >= 0 && k < arr.length) {
        const d = Math.abs(arr[k] - frame);
        if (d < bestD) {
          bestD = d;
          best = k;
        }
      }
    }
    return best;
  }

  function loadState() {
    if (window.__PBA_STATE__) return Promise.resolve(window.__PBA_STATE__);
    if (!hasState && location.protocol === "file:") return Promise.resolve(null);
    const loadScript = () =>
      new Promise((resolve) => {
        const s = document.createElement("script");
        s.src = "game_state.js";
        s.async = true;
        s.onload = () => resolve(window.__PBA_STATE__ || null);
        s.onerror = () => resolve(null);
        document.head.appendChild(s);
      });
    if (location.protocol === "file:") return loadScript();
    return fetch("game_state.json")
      .then((r) => (r.ok ? r.json() : null))
      .catch(() => null)
      .then((doc) => doc || loadScript());
  }

  function marks(frame) {
    const f = Math.round(Number(frame));
    if (!state) return [];
    const out = [];
    const tracks = state.tracks || {};
    for (const pid of Object.keys(tracks)) {
      const tr = tracks[pid];
      const idx = findExact(tr.frame, f);
      if (idx >= 0 && tr.u[idx] !== null && tr.v[idx] !== null) {
        out.push({ kind: "player", id: pid, u: tr.u[idx], v: tr.v[idx], mark: tr.mark[idx] });
      }
    }
    const ball = state.ball;
    if (ball && ball.frame) {
      const idx = findExact(ball.frame, f);
      if (idx >= 0 && ball.u[idx] !== null && ball.v[idx] !== null) {
        out.push({ kind: "ball", id: null, u: ball.u[idx], v: ball.v[idx], mark: ball.mark[idx] });
      }
    }
    return out;
  }

  function world(frame) {
    const f = Math.round(Number(frame));
    const res = { players: {}, ball: null };
    if (!state) return res;
    const tracks = state.tracks || {};
    for (const pid of Object.keys(tracks)) {
      const tr = tracks[pid];
      const idx = findExact(tr.frame, f);
      if (idx >= 0 && tr.x[idx] !== null && tr.y[idx] !== null) {
        res.players[pid] = [tr.x[idx], tr.y[idx]];
      }
    }
    const ball = state.ball;
    if (ball && ball.frame) {
      const idx = findExact(ball.frame, f);
      if (idx >= 0 && ball.x[idx] !== null && ball.y[idx] !== null && ball.z[idx] !== null) {
        res.ball = [ball.x[idx], ball.y[idx], ball.z[idx]];
      }
    }
    return res;
  }

  function events(t0, t1) {
    if (!state || !state.events) return [];
    const a = Number(t0);
    const b = Number(t1);
    const trustP = Number(state.trust_p ?? 0.8);
    const out = [];
    for (const e of state.events) {
      if (e.t < a || e.t > b) continue;
      if (trustedOnly && e.p !== null && e.p < trustP) continue;
      out.push(e);
    }
    return out;
  }

  function setTrusted(flag) {
    trustedOnly = Boolean(flag);
    if (trustedBtn) trustedBtn.setAttribute("aria-pressed", String(trustedOnly));
    if (lastDrawnFrame >= 0 && canvas) drawFrame(lastDrawnFrame, canvas, video);
  }

  function playerTeam(pid) {
    if (!state || !state.players) return pid ? pid[0] : null;
    const found = state.players.find((p) => p.id === pid);
    return found ? found.team : pid ? pid[0] : null;
  }

  function playerName(pid) {
    if (!state || !state.players) return pid;
    const found = state.players.find((p) => p.id === pid);
    return found && found.name ? `${pid} · ${found.name}` : pid;
  }

  function rallyAt(t) {
    if (!state || !state.rallies) return null;
    for (const r of state.rallies) {
      if (t >= r.t_start - 1.0 && t <= r.t_end + 1.0) return r;
    }
    return null;
  }

  function contentRect(el, srcW, srcH) {
    const cw = el.clientWidth || srcW;
    const ch = el.clientHeight || srcH;
    const srcRatio = srcW / Math.max(1, srcH);
    const boxRatio = cw / Math.max(1, ch);
    if (boxRatio > srcRatio) {
      const h = ch;
      const w = h * srcRatio;
      return { x: (cw - w) / 2, y: 0, w, h };
    }
    const w = cw;
    const h = w / srcRatio;
    return { x: 0, y: (ch - h) / 2, w, h };
  }

  function drawMinimap(ctx, box, f, rally, peopleWorld, ballWorld) {
    const court = state.court || { width_m: 6.096, length_m: 13.4112, net_y_m: 6.7056, nvz_y_m: [4.572, 8.8392] };
    const x0 = -1.5;
    const x1 = court.width_m + 1.5;
    const y0 = -3.0;
    const y1 = court.length_m + 3.0;
    const mh = Math.max(84, Math.round(box.h * 0.34));
    const k = mh / (y1 - y0);
    const mw = Math.round((x1 - x0) * k);
    const margin = Math.max(8, Math.round(box.h / 60));
    const left = box.x + box.w - mw - margin;
    const top = box.y + margin;

    const px = (wx, wy) => [left + (wx - x0) * k, top + (y1 - wy) * k];

    ctx.save();
    ctx.fillStyle = "rgba(40, 90, 50, 0.78)";
    ctx.fillRect(left, top, mw, mh);

    ctx.strokeStyle = "rgba(235, 235, 235, 0.92)";
    ctx.lineWidth = 1;
    const lines = [
      [0, 0, court.width_m, 0],
      [0, court.length_m, court.width_m, court.length_m],
      [0, 0, 0, court.length_m],
      [court.width_m, 0, court.width_m, court.length_m],
      [0, court.nvz_y_m[0], court.width_m, court.nvz_y_m[0]],
      [0, court.nvz_y_m[1], court.width_m, court.nvz_y_m[1]],
      [court.width_m / 2, 0, court.width_m / 2, court.nvz_y_m[0]],
      [court.width_m / 2, court.nvz_y_m[1], court.width_m / 2, court.length_m],
    ];
    for (const [ax, ay, bx, by] of lines) {
      const [u1, v1] = px(ax, ay);
      const [u2, v2] = px(bx, by);
      ctx.beginPath();
      ctx.moveTo(u1, v1);
      ctx.lineTo(u2, v2);
      ctx.stroke();
    }
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = 2;
    const [n1x, n1y] = px(-0.3, court.net_y_m);
    const [n2x, n2y] = px(court.width_m + 0.3, court.net_y_m);
    ctx.beginPath();
    ctx.moveTo(n1x, n1y);
    ctx.lineTo(n2x, n2y);
    ctx.stroke();

    const r = Math.max(3, 0.25 * k);
    if (rally) {
      const bEvs = events(rally.t_start - 1.0, Math.min(rally.t_end + 1.0, f / state.fps));
      ctx.strokeStyle = "#ffeb00";
      ctx.lineWidth = 1.8;
      for (const e of bEvs) {
        if (e.type === "bounce" && e.x !== null && e.y !== null) {
          const [bx, by] = px(e.x, e.y);
          ctx.beginPath();
          ctx.moveTo(bx - r, by - r);
          ctx.lineTo(bx + r, by + r);
          ctx.moveTo(bx + r, by - r);
          ctx.lineTo(bx - r, by + r);
          ctx.stroke();
        }
      }
    }

    ctx.font = `700 ${Math.max(9, Math.round(0.32 * k))}px sans-serif`;
    for (const [pid, xy] of Object.entries(peopleWorld)) {
      const [ux, vy] = px(xy[0], xy[1]);
      ctx.fillStyle = TEAM_COLOR[playerTeam(pid)] || "#cbd5e1";
      ctx.beginPath();
      ctx.arc(ux, vy, r + 1, 0, Math.PI * 2);
      ctx.fill();
      ctx.fillStyle = "#ffffff";
      ctx.fillText(pid, ux + r + 2, vy + r * 0.7);
    }

    if (ballWorld) {
      const [bx, by] = px(ballWorld[0], ballWorld[1]);
      ctx.fillStyle = "#ff3c3c";
      ctx.beginPath();
      ctx.arc(bx, by, Math.max(2.5, r * 0.65), 0, Math.PI * 2);
      ctx.fill();
    }

    if (rally) {
      const label = `Pha ${rally.id}`;
      ctx.font = `700 ${Math.max(11, Math.round(box.h * 0.022))}px sans-serif`;
      const tw = ctx.measureText(label).width;
      const pw = tw + 16;
      const ph = Math.max(22, Math.round(box.h * 0.036));
      const py = top + mh + Math.max(6, Math.round(box.h / 80));
      const px0 = left + mw - pw;
      ctx.fillStyle = "rgba(20, 24, 32, 0.82)";
      ctx.fillRect(px0, py, pw, ph);
      ctx.fillStyle = "#ffffff";
      ctx.fillText(label, px0 + 8, py + ph - 6);
    }
    ctx.restore();
  }

  function drawFrame(frame, targetCanvas = canvas, refEl = video) {
    if (!targetCanvas || !state) return;
    const f = Math.round(Number(frame));
    if (targetCanvas === canvas) lastDrawnFrame = f;

    const srcW = (state.image_size && state.image_size[0]) || 1920;
    const srcH = (state.image_size && state.image_size[1]) || 1080;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const cw = Math.max(1, Math.round((targetCanvas.clientWidth || srcW) * dpr));
    const ch = Math.max(1, Math.round((targetCanvas.clientHeight || srcH) * dpr));
    if (targetCanvas.width !== cw || targetCanvas.height !== ch) {
      targetCanvas.width = cw;
      targetCanvas.height = ch;
    }

    const ctx = targetCanvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, cw, ch);
    if (!showOverlay && targetCanvas === canvas) return;

    ctx.scale(dpr, dpr);
    const box = contentRect(refEl || targetCanvas, srcW, srcH);
    const sx = box.w / srcW;
    const sy = box.h / srcH;
    const toPx = (u, v) => [box.x + u * sx, box.y + v * sy];
    const fps = state.fps || 30;
    const t = f / fps;
    const rally = rallyAt(t);

    // 1. Players (exact frame, or nearest within 0.1 s as overlay.py)
    const maxGapP = Math.max(1, Math.round(0.1 * fps));
    const peopleWorld = {};
    const tracks = state.tracks || {};
    for (const pid of Object.keys(tracks)) {
      const tr = tracks[pid];
      const idx = findNearest(tr.frame, f, maxGapP);
      if (idx < 0) continue;
      const u = tr.u[idx];
      const v = tr.v[idx];
      const mark = tr.mark[idx];
      if (tr.x[idx] !== null && tr.y[idx] !== null) peopleWorld[pid] = [tr.x[idx], tr.y[idx]];
      if (u === null || v === null) continue;
      const [px, py] = toPx(u, v);
      const col = TEAM_COLOR[playerTeam(pid)] || "#cbd5e1";
      const depthScale = 0.75 + 0.9 * Math.min(1, Math.max(0, v / srcH));
      const rx = Math.max(14, 28 * depthScale * sx);
      const ry = Math.max(6, 11 * depthScale * sy);

      ctx.save();
      ctx.strokeStyle = col;
      ctx.lineWidth = mark === "o" ? 2.5 : 1.6;
      if (mark === "i") ctx.setLineDash([4, 4]);
      ctx.beginPath();
      ctx.ellipse(px, py, rx, ry, 0, 0, Math.PI * 2);
      ctx.stroke();

      const tag = pid;
      ctx.font = `700 ${Math.max(11, Math.round(14 * Math.min(sx, sy) * 1.15))}px sans-serif`;
      const tw = ctx.measureText(tag).width;
      const lx = Math.min(Math.max(px - tw / 2 - 4, box.x + 2), box.x + box.w - tw - 10);
      const ly = py + ry + 16 > box.y + box.h - 4 ? py - ry - 6 : py + ry + 15;
      ctx.fillStyle = "rgba(11, 17, 29, 0.78)";
      ctx.fillRect(lx - 2, ly - 12, tw + 8, 16);
      ctx.fillStyle = col;
      ctx.fillText(tag, lx + 2, ly);
      ctx.restore();
    }

    // 2. Ball trail (last 0.6 s, breaking on > 3 frame gap or > 150 px jump; skip interp without 3-D x)
    const ball = state.ball;
    let ballWorld = null;
    if (ball && ball.frame && ball.frame.length) {
      const fStart = f - Math.round(0.6 * fps);
      let lo = lowerBound(ball.frame, fStart);
      const pts = [];
      for (; lo < ball.frame.length && ball.frame[lo] <= f; lo++) {
        const bf = ball.frame[lo];
        const bu = ball.u[lo];
        const bv = ball.v[lo];
        const bm = ball.mark[lo];
        if (bu === null || bv === null) continue;
        if (bm === "i" && ball.x[lo] === null) continue;
        pts.push({ f: bf, u: bu, v: bv, m: bm, idx: lo });
      }
      ctx.save();
      for (let i = 1; i < pts.length; i++) {
        const a = pts[i - 1];
        const b = pts[i];
        if (b.f - a.f > 3) continue;
        if (Math.hypot(b.u - a.u, b.v - a.v) > 150) continue;
        const age = 1 - (f - b.f) / Math.max(1, 0.6 * fps);
        const [x1, y1] = toPx(a.u, a.v);
        const [x2, y2] = toPx(b.u, b.v);
        ctx.strokeStyle = b.m === "p" ? `rgba(245, 158, 11, ${0.3 + 0.65 * age})` : `rgba(239, 68, 68, ${0.3 + 0.7 * age})`;
        ctx.lineWidth = Math.max(2, 4 * age);
        ctx.setLineDash(b.m === "p" ? [5, 4] : []);
        ctx.beginPath();
        ctx.moveTo(x1, y1);
        ctx.lineTo(x2, y2);
        ctx.stroke();
      }
      ctx.restore();

      const bIdx = findExact(ball.frame, f);
      if (bIdx >= 0) {
        if (ball.x[bIdx] !== null && ball.y[bIdx] !== null && ball.z[bIdx] !== null) {
          ballWorld = [ball.x[bIdx], ball.y[bIdx], ball.z[bIdx]];
        }
        const bu = ball.u[bIdx];
        const bv = ball.v[bIdx];
        const bm = ball.mark[bIdx];
        if (bu !== null && bv !== null) {
          const [bx, by] = toPx(bu, bv);
          const br = Math.max(5, 7 * Math.min(sx, sy) * 1.2);
          ctx.save();
          if (bm === "o") {
            ctx.fillStyle = "#ef4444";
            ctx.strokeStyle = "#ffffff";
            ctx.lineWidth = 2;
            ctx.beginPath();
            ctx.arc(bx, by, br, 0, Math.PI * 2);
            ctx.fill();
            ctx.stroke();
          } else if (bm === "p") {
            ctx.fillStyle = "rgba(245, 158, 11, 0.35)";
            ctx.strokeStyle = "#f59e0b";
            ctx.lineWidth = 2;
            ctx.setLineDash([4, 3]);
            ctx.beginPath();
            ctx.arc(bx, by, br + 1, 0, Math.PI * 2);
            ctx.stroke();
            ctx.fill();
          } else {
            ctx.strokeStyle = "#94a3b8";
            ctx.lineWidth = 1.8;
            ctx.setLineDash([2, 3]);
            ctx.beginPath();
            ctx.arc(bx, by, br, 0, Math.PI * 2);
            ctx.stroke();
          }
          ctx.restore();
        }
      }
    }

    // 3. Active events around current frame (honouring trustedOnly)
    const active = events(t - 0.35, t + 0.15);
    if (active.length) {
      const latest = active[active.length - 1];
      const tag = `${EVENT_VI[latest.type] || latest.type}${latest.player_id ? " · " + latest.player_id : ""}${latest.why ? " (" + latest.why + ")" : ""}`;
      ctx.save();
      ctx.font = `600 ${Math.max(12, Math.round(box.h * 0.024))}px sans-serif`;
      const tw = ctx.measureText(tag).width;
      const px0 = box.x + 12;
      const py0 = box.y + box.h - 34;
      ctx.fillStyle = latest.type === "bounce" ? "rgba(217, 119, 6, 0.88)" : "rgba(27, 60, 188, 0.88)";
      ctx.fillRect(px0, py0, tw + 16, 24);
      ctx.fillStyle = "#ffffff";
      ctx.fillText(tag, px0 + 8, py0 + 17);
      ctx.restore();
      if (targetCanvas === canvas && evbarEl) {
        const pTxt = latest.p === null ? "—" : `${Math.round(latest.p * 100)} %`;
        evbarEl.textContent = `Sự kiện: ${tag} · độ tin cậy ${pTxt}`;
      }
    } else if (targetCanvas === canvas && evbarEl) {
      evbarEl.textContent = rally ? `Đang ở Pha ${rally.id} (${rally.n_shots} cú · ${rally.why || rally.end_reason || ""})` : "Ngoài pha bóng";
    }

    // 4. Minimap
    if (showMinimap && !targetCanvas.classList.contains("review-ov")) {
      drawMinimap(ctx, box, f, rally, peopleWorld, ballWorld);
    }

    // 5. Status readout
    if (targetCanvas === canvas && statusEl) {
      const mm = Math.floor(t / 60);
      const ss = String(Math.floor(t % 60)).padStart(2, "0");
      statusEl.textContent = `${mm}:${ss} · khung #${f}${rally ? ` · Pha ${rally.id}` : ""}`;
    }
  }

  function seekTo(t, endT = null) {
    if (!video || !stage) return;
    rallyStopAt = Number.isFinite(endT) ? endT : null;
    stage.scrollIntoView({ behavior: "smooth", block: "nearest" });
    const go = () => {
      video.currentTime = Math.max(0, Number(t));
      if (state) drawFrame(Math.round(video.currentTime * (state.fps || 30)), canvas, video);
      const p = video.play();
      if (p) p.catch(() => {});
    };
    if (video.readyState >= 1) go();
    else {
      video.addEventListener("loadedmetadata", go, { once: true });
      video.load();
    }
  }

  function bindVideoLoop() {
    if (!video || !canvas || !state) return;
    const fps = state.fps || 30;
    const onTime = (mediaTime) => {
      const f = Math.round(mediaTime * fps);
      drawFrame(f, canvas, video);
      if (rallyStopAt !== null && mediaTime >= rallyStopAt) {
        rallyStopAt = null;
        video.pause();
      }
    };
    if (typeof video.requestVideoFrameCallback === "function") {
      const tick = (_now, meta) => {
        onTime(meta.mediaTime);
        video.requestVideoFrameCallback(tick);
      };
      video.requestVideoFrameCallback(tick);
    } else {
      const raf = () => {
        if (!video.paused && !video.ended) onTime(video.currentTime);
        requestAnimationFrame(raf);
      };
      requestAnimationFrame(raf);
    }
    video.addEventListener("seeked", () => onTime(video.currentTime));
    video.addEventListener("timeupdate", () => {
      if (video.paused) onTime(video.currentTime);
    });
    video.addEventListener("play", () => {
      if (playBtn) playBtn.textContent = "❚❚ Tạm dừng";
    });
    video.addEventListener("pause", () => {
      if (playBtn) playBtn.textContent = "▶ Phát";
    });
    window.addEventListener("resize", () => {
      if (lastDrawnFrame >= 0) drawFrame(lastDrawnFrame, canvas, video);
    });
  }

  function populateUI() {
    if (!stage || !state) return;
    stage.removeAttribute("data-empty");
    if (rallySel && state.rallies) {
      rallySel.innerHTML = '<option value="">Chọn pha bóng…</option>';
      for (const r of state.rallies) {
        const opt = document.createElement("option");
        opt.value = String(r.id);
        opt.textContent = `Pha ${r.id} (${Math.floor(r.t_start / 60)}:${String(Math.floor(r.t_start % 60)).padStart(2, "0")} · ${r.n_shots} cú)`;
        rallySel.appendChild(opt);
      }
      rallySel.addEventListener("change", () => {
        const rid = Number(rallySel.value);
        const r = (state.rallies || []).find((x) => x.id === rid);
        if (r) seekTo(Math.max(0, r.t_start - 1.0), r.t_end + 1.0);
      });
    }
    if (trustedBtn) {
      trustedBtn.setAttribute("aria-pressed", String(trustedOnly));
      trustedBtn.addEventListener("click", () => setTrusted(!trustedOnly));
    }
    if (overlayBtn) {
      overlayBtn.addEventListener("click", () => {
        showOverlay = !showOverlay;
        overlayBtn.setAttribute("aria-pressed", String(showOverlay));
        if (lastDrawnFrame >= 0) drawFrame(lastDrawnFrame, canvas, video);
      });
    }
    if (mapBtn) {
      mapBtn.addEventListener("click", () => {
        showMinimap = !showMinimap;
        mapBtn.setAttribute("aria-pressed", String(showMinimap));
        if (lastDrawnFrame >= 0) drawFrame(lastDrawnFrame, canvas, video);
      });
    }
    if (playBtn && video) {
      playBtn.addEventListener("click", () => {
        if (video.paused) {
          const p = video.play();
          if (p) p.catch(() => {});
        } else video.pause();
      });
    }
    const backBtn = document.getElementById("sp-back");
    const fwdBtn = document.getElementById("sp-fwd");
    if (backBtn && video) backBtn.addEventListener("click", () => { video.currentTime = Math.max(0, video.currentTime - 5); });
    if (fwdBtn && video) fwdBtn.addEventListener("click", () => { video.currentTime = Math.min(video.duration || 1e9, video.currentTime + 5); });
    if (speedBtn && video) {
      speedBtn.addEventListener("click", () => {
        speedIdx = (speedIdx + 1) % SPEEDS.length;
        const r = SPEEDS[speedIdx];
        video.playbackRate = r;
        speedBtn.textContent = `Tốc độ ${String(r).replace(".", ",")}×`;
      });
    }
    if (fsBtn && wrap) {
      const togglePseudoFs = () => {
        const on = wrap.classList.toggle("is-fs");
        fsBtn.setAttribute("aria-pressed", String(on));
        if (lastDrawnFrame >= 0) setTimeout(() => drawFrame(lastDrawnFrame, canvas, video), 50);
      };
      fsBtn.addEventListener("click", () => {
        if (document.fullscreenElement) {
          document.exitFullscreen().catch(() => {});
        } else if (wrap.classList.contains("is-fs")) {
          togglePseudoFs();
        } else if (wrap.requestFullscreen) {
          wrap.requestFullscreen().catch(() => togglePseudoFs());
        } else if (wrap.webkitRequestFullscreen) {
          wrap.webkitRequestFullscreen();
        } else {
          togglePseudoFs();
        }
      });
      document.addEventListener("fullscreenchange", () => {
        if (lastDrawnFrame >= 0) setTimeout(() => drawFrame(lastDrawnFrame, canvas, video), 50);
      });
    }

    // Delegate seek clicks (rally links, moment chips, rally strip)
    document.addEventListener("click", (e) => {
      const target = e.target.closest("[data-seek-t], .strip [data-t-start]");
      if (!target) return;
      if (target.tagName === "A") e.preventDefault();
      const t = Number(target.dataset.seekT ?? target.dataset.tStart);
      const endT = target.dataset.seekEnd !== undefined ? Number(target.dataset.seekEnd) : (target.dataset.tEnd !== undefined ? Number(target.dataset.tEnd) + 1.0 : null);
      if (Number.isFinite(t)) seekTo(t, endT);
    });

    bindVideoLoop();
    const firstFrame = state.rallies && state.rallies.length ? Math.round(state.rallies[0].t_start * (state.fps || 30)) : 0;
    drawFrame(firstFrame, canvas, video);
  }

  const ready = loadState().then((doc) => {
    state = doc;
    if (state) populateUI();
    return Boolean(state);
  });

  window.pba = {
    ready,
    get state() {
      return state;
    },
    marks,
    world,
    events,
    setTrusted,
    drawFrame,
    seek: seekTo,
    openReplay(rallyId) {
      if (typeof replayHandler === "function") return replayHandler(rallyId);
      return null;
    },
    _registerReplay(fn) {
      replayHandler = fn;
    },
  };
})();
