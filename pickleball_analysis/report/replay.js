// 2-D and 3-D rally replay from game_state.json alone (SPEC v2.30, WP4).
// 2-D canvas always; 3-D Three.js (MIT, local three.min.js) loaded dynamically ONLY on open when WebGL exists.
(() => {
  const dlg = document.getElementById("replay");
  if (!dlg) return;

  const c2d = document.getElementById("replay-2d");
  const c3d = document.getElementById("replay-3d");
  const titleEl = dlg.querySelector(".rp-title");
  const scrub = document.getElementById("rp-scrub");
  const timeEl = dlg.querySelector(".rp-time");
  const captionEl = dlg.querySelector(".rp-caption");
  const playBtn = document.getElementById("rp-play");
  const view2dBtn = document.getElementById("rp-view-2d");
  const view3dBtn = document.getElementById("rp-view-3d");
  const closeBtn = document.getElementById("rp-close");
  const speedBtns = [...dlg.querySelectorAll("[data-rp-speed]")];
  const camBtns = [...dlg.querySelectorAll("[data-rp-cam]")];

  const TEAM_COL = { A: "#2346d8", B: "#e8701a" };
  const TEAM_HEX = { A: 0x2346d8, B: 0xe8701a };
  const EVENT_VI = { hit: "Chạm bóng", bounce: "Bóng nảy", rally_end: "Kết thúc pha", serve: "Giao bóng" };

  let curRally = null;
  let fStart = 0;
  let fEnd = 0;
  let curFrame = 0;
  let playing = false;
  let speed = 1.0;
  let viewMode = "2d";
  let camPreset = "near";
  let lastTs = 0;
  let rafId = null;

  // Lazy Three.js 3-D state
  let threePromise = null;
  let gl = null; // { renderer, scene, camera, players: {id: Mesh}, ball: Mesh, shadow: Mesh, trailLine, contactRing }

  function hasWebGL() {
    try {
      const test = document.createElement("canvas");
      return Boolean(test.getContext("webgl2") || test.getContext("webgl"));
    } catch {
      return false;
    }
  }

  function loadThree() {
    if (window.THREE) return Promise.resolve(window.THREE);
    if (threePromise) return threePromise;
    threePromise = new Promise((resolve) => {
      const s = document.createElement("script");
      s.src = "three.min.js";
      s.async = true;
      s.onload = () => resolve(window.THREE || null);
      s.onerror = () => resolve(null);
      document.head.appendChild(s);
    });
    return threePromise;
  }

  function courtGeom() {
    const st = window.pba && window.pba.state;
    return (st && st.court) || { width_m: 6.096, length_m: 13.4112, net_y_m: 6.7056, nvz_y_m: [4.572, 8.8392] };
  }

  function teamOf(pid) {
    const st = window.pba && window.pba.state;
    const found = st && st.players ? st.players.find((p) => p.id === pid) : null;
    return found ? found.team : pid ? pid[0] : "A";
  }

  function draw2D(frame) {
    if (!c2d || !window.pba || !window.pba.state) return;
    const st = window.pba.state;
    const court = courtGeom();
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const cssW = Math.max(240, c2d.clientWidth || 640);
    const cssH = Math.max(240, c2d.clientHeight || 380);
    const cw = Math.round(cssW * dpr);
    const ch = Math.round(cssH * dpr);
    if (c2d.width !== cw || c2d.height !== ch) {
      c2d.width = cw;
      c2d.height = ch;
    }
    const ctx = c2d.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    // Outer apron background
    ctx.fillStyle = "#173c28";
    ctx.fillRect(0, 0, cssW, cssH);

    // Coordinate transform: court length along X when landscape, along Y when portrait
    const landscape = cssW >= cssH;
    const xMin = -2.0;
    const xMax = court.width_m + 2.0;
    const yMin = -2.8;
    const yMax = court.length_m + 2.8;
    const spanW = landscape ? yMax - yMin : xMax - xMin;
    const spanH = landscape ? xMax - xMin : yMax - yMin;
    const pad = 16;
    const k = Math.min((cssW - 2 * pad) / spanW, (cssH - 2 * pad) / spanH);
    const ox = (cssW - spanW * k) / 2;
    const oy = (cssH - spanH * k) / 2;
    const pt = (wx, wy) =>
      landscape ? [ox + (wy - yMin) * k, oy + (wx - xMin) * k] : [ox + (wx - xMin) * k, oy + (yMax - wy) * k];

    // Court playing surface (blue) + NVZ (darker teal-blue)
    const [c0x, c0y] = pt(0, 0);
    const [c1x, c1y] = pt(court.width_m, court.length_m);
    ctx.fillStyle = "#1d4f91";
    ctx.fillRect(Math.min(c0x, c1x), Math.min(c0y, c1y), Math.abs(c1x - c0x), Math.abs(c1y - c0y));

    const [k0x, k0y] = pt(0, court.nvz_y_m[0]);
    const [k1x, k1y] = pt(court.width_m, court.nvz_y_m[1]);
    ctx.fillStyle = "#163d73";
    ctx.fillRect(Math.min(k0x, k1x), Math.min(k0y, k1y), Math.abs(k1x - k0x), Math.abs(k1y - k0y));

    // Court lines
    ctx.strokeStyle = "#f8fafc";
    ctx.lineWidth = 2;
    const segs = [
      [0, 0, court.width_m, 0],
      [0, court.length_m, court.width_m, court.length_m],
      [0, 0, 0, court.length_m],
      [court.width_m, 0, court.width_m, court.length_m],
      [0, court.nvz_y_m[0], court.width_m, court.nvz_y_m[0]],
      [0, court.nvz_y_m[1], court.width_m, court.nvz_y_m[1]],
      [court.width_m / 2, 0, court.width_m / 2, court.nvz_y_m[0]],
      [court.width_m / 2, court.nvz_y_m[1], court.width_m / 2, court.length_m],
    ];
    for (const [ax, ay, bx, by] of segs) {
      const [u1, v1] = pt(ax, ay);
      const [u2, v2] = pt(bx, by);
      ctx.beginPath();
      ctx.moveTo(u1, v1);
      ctx.lineTo(u2, v2);
      ctx.stroke();
    }
    // Net
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = 3.5;
    const [n1x, n1y] = pt(-0.35, court.net_y_m);
    const [n2x, n2y] = pt(court.width_m + 0.35, court.net_y_m);
    ctx.beginPath();
    ctx.moveTo(n1x, n1y);
    ctx.lineTo(n2x, n2y);
    ctx.stroke();

    // Rally bounces + events up to current frame
    const fps = st.fps || 30;
    const tNow = frame / fps;
    const evs = window.pba.events(fStart / fps, tNow);
    for (const e of evs) {
      if (e.x === null || e.y === null) continue;
      const [ex, ey] = pt(e.x, e.y);
      const recent = Math.abs(tNow - e.t) <= 0.35;
      if (e.type === "bounce") {
        ctx.strokeStyle = recent ? "#fde047" : "rgba(253, 224, 71, 0.55)";
        ctx.lineWidth = recent ? 2.8 : 1.8;
        ctx.beginPath();
        ctx.arc(ex, ey, Math.max(4, (recent ? 0.28 : 0.18) * k), 0, Math.PI * 2);
        ctx.stroke();
      } else if (e.type === "hit" && recent) {
        ctx.strokeStyle = "#ffffff";
        ctx.lineWidth = 2.5;
        ctx.beginPath();
        ctx.arc(ex, ey, Math.max(6, 0.38 * k), 0, Math.PI * 2);
        ctx.stroke();
      }
    }

    // Ball 3-D flight path across the rally up to current frame
    const ball = st.ball;
    if (ball && ball.frame) {
      ctx.save();
      let prev = null;
      for (let i = 0; i < ball.frame.length; i++) {
        const bf = ball.frame[i];
        if (bf < fStart) continue;
        if (bf > frame) break;
        const bx = ball.x[i];
        const by = ball.y[i];
        const bz = ball.z[i];
        if (bx === null || by === null) {
          prev = null;
          continue;
        }
        const [ux, vy] = pt(bx, by);
        if (prev && bf - prev.f <= 4) {
          const age = 1 - Math.min(1, (frame - bf) / Math.max(1, 1.5 * fps));
          ctx.strokeStyle = `rgba(255, 220, 40, ${0.22 + 0.75 * age})`;
          ctx.lineWidth = 1.5 + Math.min(3, (bz || 0) * 1.1);
          ctx.beginPath();
          ctx.moveTo(prev.ux, prev.vy);
          ctx.lineTo(ux, vy);
          ctx.stroke();
        }
        prev = { f: bf, ux, vy };
      }
      ctx.restore();
    }

    // Players at exact frame via window.pba.world(frame)
    const w = window.pba.world(frame);
    const pr = Math.max(8, 0.34 * k);
    ctx.font = `700 ${Math.max(11, Math.round(0.32 * k))}px sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    for (const [pid, xy] of Object.entries(w.players || {})) {
      const [ux, vy] = pt(xy[0], xy[1]);
      ctx.fillStyle = TEAM_COL[teamOf(pid)] || "#94a3b8";
      ctx.strokeStyle = "#ffffff";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(ux, vy, pr, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = "#ffffff";
      ctx.fillText(pid, ux, vy);
    }

    // Current ball + height ring (z)
    if (w.ball) {
      const [bx, by] = pt(w.ball[0], w.ball[1]);
      const z = Math.max(0, w.ball[2] || 0);
      // Shadow on floor
      ctx.fillStyle = "rgba(0, 0, 0, 0.35)";
      ctx.beginPath();
      ctx.arc(bx + z * 3, by + z * 3, Math.max(3.5, 0.14 * k), 0, Math.PI * 2);
      ctx.fill();
      // Ball scaled slightly with height z
      const br = Math.max(4.5, (0.14 + Math.min(0.22, z * 0.06)) * k);
      ctx.fillStyle = "#facc15";
      ctx.strokeStyle = "#dc2626";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.arc(bx, by, br, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
    }
  }

  function init3D(THREE) {
    if (gl || !c3d) return gl;
    const court = courtGeom();
    const renderer = new THREE.WebGLRenderer({ canvas: c3d, antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x0f2017);

    const camera = new THREE.PerspectiveCamera(48, 16 / 9, 0.1, 120);
    scene.add(new THREE.AmbientLight(0xffffff, 0.72));
    const sun = new THREE.DirectionalLight(0xffffff, 0.78);
    sun.position.set(8, 14, 10);
    scene.add(sun);

    // Three.js coords: X = court X (0..6.096), Y = height Z (up), Z = court length Y (0..13.4112)
    const cx = court.width_m / 2;
    const cy = court.length_m / 2;

    const apron = new THREE.Mesh(
      new THREE.PlaneGeometry(court.width_m + 6, court.length_m + 8),
      new THREE.MeshLambertMaterial({ color: 0x1b4d33 })
    );
    apron.rotation.x = -Math.PI / 2;
    apron.position.set(cx, -0.01, cy);
    scene.add(apron);

    const surface = new THREE.Mesh(
      new THREE.PlaneGeometry(court.width_m, court.length_m),
      new THREE.MeshLambertMaterial({ color: 0x1d4f91 })
    );
    surface.rotation.x = -Math.PI / 2;
    surface.position.set(cx, 0, cy);
    scene.add(surface);

    const nvz = new THREE.Mesh(
      new THREE.PlaneGeometry(court.width_m, court.nvz_y_m[1] - court.nvz_y_m[0]),
      new THREE.MeshLambertMaterial({ color: 0x163d73 })
    );
    nvz.rotation.x = -Math.PI / 2;
    nvz.position.set(cx, 0.005, court.net_y_m);
    scene.add(nvz);

    // Lines
    const lineMat = new THREE.LineBasicMaterial({ color: 0xffffff });
    const addLine = (a, b) => {
      const geo = new THREE.BufferGeometry().setFromPoints([
        new THREE.Vector3(a[0], a[1], a[2]),
        new THREE.Vector3(b[0], b[1], b[2]),
      ]);
      scene.add(new THREE.Line(geo, lineMat));
    };
    const w = court.width_m;
    const l = court.length_m;
    const y0 = 0.015;
    addLine([0, y0, 0], [w, y0, 0]);
    addLine([0, y0, l], [w, y0, l]);
    addLine([0, y0, 0], [0, y0, l]);
    addLine([w, y0, 0], [w, y0, l]);
    addLine([0, y0, court.nvz_y_m[0]], [w, y0, court.nvz_y_m[0]]);
    addLine([0, y0, court.nvz_y_m[1]], [w, y0, court.nvz_y_m[1]]);
    addLine([cx, y0, 0], [cx, y0, court.nvz_y_m[0]]);
    addLine([cx, y0, court.nvz_y_m[1]], [cx, y0, l]);

    // Net (0.914 m at posts, 0.864 m center -> flat 0.914 m tape + mesh)
    const netMesh = new THREE.Mesh(
      new THREE.PlaneGeometry(w + 0.6, 0.914),
      new THREE.MeshBasicMaterial({ color: 0x111827, transparent: true, opacity: 0.55, side: THREE.DoubleSide })
    );
    netMesh.position.set(cx, 0.457, court.net_y_m);
    scene.add(netMesh);
    const tape = new THREE.Mesh(
      new THREE.BoxGeometry(w + 0.6, 0.05, 0.03),
      new THREE.MeshBasicMaterial({ color: 0xffffff })
    );
    tape.position.set(cx, 0.914, court.net_y_m);
    scene.add(tape);

    // Ball + shadow + flight arc line
    const ballMesh = new THREE.Mesh(
      new THREE.SphereGeometry(0.11, 16, 16),
      new THREE.MeshPhongMaterial({ color: 0xfacc15, emissive: 0x443300 })
    );
    ballMesh.visible = false;
    scene.add(ballMesh);

    const shadow = new THREE.Mesh(
      new THREE.CircleGeometry(0.12, 16),
      new THREE.MeshBasicMaterial({ color: 0x000000, transparent: true, opacity: 0.4 })
    );
    shadow.rotation.x = -Math.PI / 2;
    shadow.position.y = 0.02;
    shadow.visible = false;
    scene.add(shadow);

    const trailMat = new THREE.LineBasicMaterial({ color: 0xfde047 });
    const trailLine = new THREE.Line(new THREE.BufferGeometry(), trailMat);
    scene.add(trailLine);

    const contactRing = new THREE.Mesh(
      new THREE.RingGeometry(0.16, 0.28, 24),
      new THREE.MeshBasicMaterial({ color: 0xfde047, side: THREE.DoubleSide })
    );
    contactRing.rotation.x = -Math.PI / 2;
    contactRing.position.y = 0.03;
    contactRing.visible = false;
    scene.add(contactRing);

    gl = { THREE, renderer, scene, camera, players: {}, ball: ballMesh, shadow, trailLine, contactRing };
    applyCamera3D();
    return gl;
  }

  function applyCamera3D() {
    if (!gl) return;
    const court = courtGeom();
    const cx = court.width_m / 2;
    const cy = court.length_m / 2;
    const cam = gl.camera;
    if (camPreset === "near") {
      cam.position.set(cx, 4.4, -5.8);
      cam.up.set(0, 1, 0);
      cam.lookAt(cx, 0.6, cy + 1.0);
    } else if (camPreset === "far") {
      cam.position.set(cx, 4.4, court.length_m + 5.8);
      cam.up.set(0, 1, 0);
      cam.lookAt(cx, 0.6, cy - 1.0);
    } else {
      cam.position.set(cx, 18.5, cy + 0.01);
      cam.up.set(0, 0, -1);
      cam.lookAt(cx, 0, cy);
    }
  }

  function draw3D(frame) {
    if (!gl || !window.pba || !window.pba.state) return;
    const { THREE, renderer, scene, camera, players, ball, shadow, trailLine, contactRing } = gl;
    const cssW = Math.max(240, c3d.clientWidth || 640);
    const cssH = Math.max(240, c3d.clientHeight || 380);
    renderer.setSize(cssW, cssH, false);
    camera.aspect = cssW / Math.max(1, cssH);
    camera.updateProjectionMatrix();

    const w = window.pba.world(frame);
    const seen = new Set();
    for (const [pid, xy] of Object.entries(w.players || {})) {
      seen.add(pid);
      if (!players[pid]) {
        const cyl = new THREE.Mesh(
          new THREE.CylinderGeometry(0.24, 0.28, 1.65, 16),
          new THREE.MeshLambertMaterial({ color: TEAM_HEX[teamOf(pid)] || 0x94a3b8 })
        );
        scene.add(cyl);
        players[pid] = cyl;
      }
      players[pid].visible = true;
      players[pid].position.set(xy[0], 0.825, xy[1]);
    }
    for (const [pid, mesh] of Object.entries(players)) {
      if (!seen.has(pid)) mesh.visible = false;
    }

    if (w.ball) {
      ball.visible = true;
      ball.position.set(w.ball[0], Math.max(0.05, w.ball[2]), w.ball[1]);
      shadow.visible = true;
      shadow.position.set(w.ball[0], 0.02, w.ball[1]);
    } else {
      ball.visible = false;
      shadow.visible = false;
    }

    // 3-D flight arc up to current frame
    const st = window.pba.state;
    const pts = [];
    if (st.ball && st.ball.frame) {
      for (let i = 0; i < st.ball.frame.length; i++) {
        const bf = st.ball.frame[i];
        if (bf < fStart) continue;
        if (bf > frame) break;
        const bx = st.ball.x[i];
        const by = st.ball.y[i];
        const bz = st.ball.z[i];
        if (bx !== null && by !== null && bz !== null) {
          pts.push(new THREE.Vector3(bx, Math.max(0.04, bz), by));
        }
      }
    }
    trailLine.geometry.dispose();
    trailLine.geometry = new THREE.BufferGeometry().setFromPoints(pts);

    // Highlight active contact/bounce
    const fps = st.fps || 30;
    const tNow = frame / fps;
    const evs = window.pba.events(tNow - 0.3, tNow + 0.05);
    const active = evs.length ? evs[evs.length - 1] : null;
    if (active && active.x !== null && active.y !== null) {
      contactRing.visible = true;
      contactRing.position.set(active.x, 0.03, active.y);
    } else {
      contactRing.visible = false;
    }

    renderer.render(scene, camera);
  }

  function renderFrame(frame) {
    curFrame = Math.min(Math.max(Math.round(frame), fStart), fEnd);
    if (scrub) scrub.value = String(curFrame);
    const st = window.pba && window.pba.state;
    const fps = (st && st.fps) || 30;
    const t = curFrame / fps;
    if (timeEl) {
      const dt = Math.max(0, t - fStart / fps);
      const dur = Math.max(0, (fEnd - fStart) / fps);
      timeEl.textContent = `${dt.toFixed(1).replace(".", ",")} / ${dur.toFixed(1).replace(".", ",")} s · #${curFrame}`;
    }
    if (captionEl && st) {
      const evs = window.pba.events(t - 0.35, t + 0.15);
      if (evs.length) {
        const e = evs[evs.length - 1];
        captionEl.textContent = `${EVENT_VI[e.type] || e.type}${e.player_id ? " · " + e.player_id : ""}${e.why ? " (" + e.why + ")" : ""}`;
      } else {
        const w = window.pba.world(curFrame);
        const zTxt = w.ball ? ` · cao bóng ${w.ball[2].toFixed(2).replace(".", ",")} m` : "";
        captionEl.textContent = `Pha ${curRally ? curRally.id : ""}${zTxt}`;
      }
    }
    if (viewMode === "3d" && gl) draw3D(curFrame);
    else draw2D(curFrame);
  }

  function tick(ts) {
    if (!playing || !dlg.open) {
      rafId = null;
      return;
    }
    const st = window.pba && window.pba.state;
    const fps = (st && st.fps) || 30;
    const dt = lastTs ? Math.min(0.1, (ts - lastTs) / 1000) : 0;
    lastTs = ts;
    const nextF = curFrame + dt * fps * speed;
    if (nextF >= fEnd) {
      renderFrame(fEnd);
      playing = false;
      if (playBtn) playBtn.textContent = "▶ Phát lại";
      rafId = null;
      return;
    }
    renderFrame(nextF);
    rafId = requestAnimationFrame(tick);
  }

  function setPlaying(flag) {
    playing = Boolean(flag);
    if (playBtn) playBtn.textContent = playing ? "❚❚ Tạm dừng" : "▶ Phát";
    if (playing) {
      if (curFrame >= fEnd) curFrame = fStart;
      lastTs = 0;
      if (!rafId) rafId = requestAnimationFrame(tick);
    }
  }

  function setView(mode) {
    if (mode === "3d" && !hasWebGL()) mode = "2d";
    viewMode = mode;
    dlg.dataset.view = mode;
    if (view2dBtn) view2dBtn.setAttribute("aria-pressed", String(mode === "2d"));
    if (view3dBtn) view3dBtn.setAttribute("aria-pressed", String(mode === "3d"));
    if (mode === "3d") {
      loadThree().then((THREE) => {
        if (!THREE) {
          setView("2d");
          return;
        }
        init3D(THREE);
        applyCamera3D();
        renderFrame(curFrame);
      });
    } else {
      renderFrame(curFrame);
    }
  }

  function openReplay(rallyId) {
    const st = window.pba && window.pba.state;
    if (!st || !st.rallies || !st.rallies.length) return false;
    const rid = Number(rallyId);
    curRally = st.rallies.find((r) => r.id === rid) || st.rallies[0];
    const fps = st.fps || 30;
    fStart = Math.max(0, Math.round(curRally.t_start * fps));
    fEnd = Math.max(fStart + 1, Math.round(curRally.t_end * fps));
    if (scrub) {
      scrub.min = String(fStart);
      scrub.max = String(fEnd);
      scrub.value = String(fStart);
    }
    if (titleEl) {
      const win = curRally.winner_team ? ` · thắng Đội ${curRally.winner_team}` : "";
      titleEl.textContent = `Phát lại Pha ${curRally.id} (${curRally.n_shots} cú${win})`;
    }
    if (view3dBtn) view3dBtn.disabled = !hasWebGL();
    if (!dlg.open) dlg.showModal();
    setView("2d");
    // Draw at a frame inside the rally with visible state immediately
    renderFrame(fStart);
    setPlaying(false);
    return true;
  }

  if (playBtn) playBtn.addEventListener("click", () => setPlaying(!playing));
  if (closeBtn) closeBtn.addEventListener("click", () => dlg.close());
  if (view2dBtn) view2dBtn.addEventListener("click", () => setView("2d"));
  if (view3dBtn) view3dBtn.addEventListener("click", () => setView("3d"));
  if (scrub) {
    scrub.addEventListener("input", () => {
      setPlaying(false);
      renderFrame(Number(scrub.value));
    });
  }
  for (const b of speedBtns) {
    b.addEventListener("click", () => {
      speed = Number(b.dataset.rpSpeed) || 1;
      for (const other of speedBtns) other.setAttribute("aria-pressed", String(other === b));
    });
  }
  for (const b of camBtns) {
    b.addEventListener("click", () => {
      camPreset = b.dataset.rpCam || "near";
      for (const other of camBtns) other.setAttribute("aria-pressed", String(other === b));
      applyCamera3D();
      if (viewMode === "3d") renderFrame(curFrame);
    });
  }
  dlg.addEventListener("close", () => setPlaying(false));
  window.addEventListener("resize", () => {
    if (dlg.open) renderFrame(curFrame);
  });

  // Delegate clicks on replay buttons
  document.addEventListener("click", (e) => {
    const btn = e.target.closest("button.replay-btn[data-rally]");
    if (btn) openReplay(Number(btn.dataset.rally));
  });

  if (window.pba && typeof window.pba._registerReplay === "function") {
    window.pba._registerReplay(openReplay);
  }
})();
