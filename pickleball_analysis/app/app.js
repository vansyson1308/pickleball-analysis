// `pba app` (SPEC v2.24): the library, a new match (video, court on one frame, names, start), the run's progress.
(() => {
  const $ = (id) => document.getElementById(id);
  const STAGE_VI = { analyze: "Nhận diện người, bóng, sân (lâu nhất)", tables: "Lập bảng số liệu", pose: "Tư thế",
    reanalyze: "Phân tích kỹ thuật", keyframes: "Ảnh kỹ thuật", clips: "Clip từng pha", reel: "Phim cả trận",
    report: "Báo cáo", qc: "Kiểm tra", share: "Clip chia sẻ" };
  const STATUS_VI = { queued: "đang chờ", running: "đang chạy", done: "xong", failed: "lỗi", needs_court: "cần bấm lại sân" };
  const state = { video: null, t: 10, duration: 0, fps: 30, id: null, frameURL: null, size: null, watching: null };
  const file = (p) => `/files/${p.split("/").map(encodeURIComponent).join("/")}`;  // opened by the page's cookie (v2.26)
  const clock = (s) => (Number.isFinite(s) ? `${Math.floor(s / 3600) ? Math.floor(s / 3600) + " giờ " : ""}${Math.floor((s % 3600) / 60)} phút` : "—");

  async function api(path, body) {
    const opts = { headers: { "X-PBA-Token": PBA.token } };
    if (body !== undefined) Object.assign(opts, { method: "POST", body: JSON.stringify(body) }, { headers: { ...opts.headers, "Content-Type": "application/json" } });
    const r = await fetch(path, opts);
    const doc = (r.headers.get("Content-Type") || "").includes("json") ? await r.json() : null;
    if (!r.ok) throw Error(doc?.message || `Lỗi ${r.status}`);
    return doc;
  }
  function status(msg, err = false) {
    $("status").textContent = msg || "";
    $("status").classList.toggle("error", !!err);
  }
  function show(view) {
    for (const v of ["library", "new", "run"]) $(`view-${v}`).hidden = v !== view;
    if (view === "library") library();
  }
  function button(text, onclick, cls = "") {
    const b = document.createElement("button");
    b.textContent = text;
    b.className = cls;
    b.onclick = onclick;
    return b;
  }
  function link(text, href) {
    const a = document.createElement("a");
    a.textContent = text;
    a.href = href;
    a.target = "_blank";
    a.className = "button";
    return a;
  }
  function outputs(m, box) {
    if (m.report) box.append(link("Mở báo cáo", file(m.report)));
    if (m.film) box.append(link("Xem cả trận", file(m.film)));
    if (m.share_link) box.append(link("Liên kết riêng", m.share_link));
    if (m.expires) box.append(Object.assign(document.createElement("span"), { className: "note", textContent: `Hết hạn: ${m.expires}` }));
    if (m.share.length) box.append(Object.assign(document.createElement("span"), { className: "note", textContent: "Clip chia sẻ:" }), ...m.share.map((p, i) => link(String(i + 1), file(p))));
    box.append(button("Mở thư mục", () => api("/api/open", { id: m.id }).catch((e) => alert(e.message))));
    if (["needs_court", "failed"].includes(m.status) && m.video)  // a court stop: click it again in this match's folder
      box.append(button("Tiếp tục", () => (m.status === "needs_court" ? reclick(m) : resume(m)), "primary"));
  }
  const reclick = (m) => { show("new"); openVideo(m.video).then(() => (state.id = m.id)); };
  async function resume(m) {
    try {
      await api("/api/run", { id: m.id, video: m.video });
      watch(m.id);
    } catch (e) {
      alert(e.message);
    }
  }

  async function library() {
    let doc;
    try {
      doc = await api("/api/matches");
    } catch (e) {
      $("matches").textContent = e.message;
      return;
    }
    $("matches").replaceChildren();
    if (!doc.matches.length) $("matches").innerHTML = '<p class="note">Chưa có trận nào. Bấm «Trận mới».</p>';
    for (const m of doc.matches) {
      const row = document.createElement("div"), head = document.createElement("div"), box = document.createElement("div");
      row.className = `match ${m.status}`;
      head.innerHTML = `<b></b> <span class="badge"></span> <span class="note"></span>`;
      head.querySelector("b").textContent = m.id;
      head.querySelector(".badge").textContent = STATUS_VI[m.status] || m.status || "—";
      head.querySelector(".note").textContent = `${(m.video || "").split(/[\\/]/).pop()} · ${clock(m.elapsed_s)}`;
      box.className = "row";
      if (["running", "queued"].includes(m.status)) box.append(button("Xem tiến độ", () => watch(m.id)));
      outputs(m, box);
      row.append(head, box);
      $("matches").append(row);
    }
    if (doc.matches.some((m) => ["running", "queued"].includes(m.status)) && !$("view-library").hidden) setTimeout(library, 5000);
  }

  async function openVideo(path) {
    state.video = path.trim().replace(/^"|"$/g, "");
    state.id = null;  // a new video is a new match: its own folder
    $("step-names").hidden = true;
    $("video-path").value = state.video;
    try {
      await frame(10);
      $("frame-slider").max = String(Math.max(0, state.duration - 0.5));
      $("video-info").textContent = `${state.size[0]} × ${state.size[1]} · ${clock(state.duration)} · ${state.fps.toFixed(2)} khung/giây`;
      $("step-court").hidden = false;
      mount();
    } catch (e) {
      status(e.message, true);
    }
  }
  async function frame(t) {
    const r = await fetch(`/api/frame?video=${encodeURIComponent(state.video)}&t=${t}`, { headers: { "X-PBA-Token": PBA.token } });
    if (!r.ok) throw Error((await r.json()).message);
    state.duration = Number(r.headers.get("X-Duration")) || 0;
    state.fps = Number(r.headers.get("X-Fps")) || 30;
    if (state.frameURL) URL.revokeObjectURL(state.frameURL);
    state.frameURL = URL.createObjectURL(await r.blob());
    state.t = t;
    const img = new Image();
    img.src = state.frameURL;
    await img.decode();
    state.size = [img.naturalWidth, img.naturalHeight];
    state.image = img;
  }
  function mount() {  // the review page's court clicker on the chosen frame (report/court.js, in the app's words: page.py;
    // app.css hides its review-only parts)
    const f = Math.round(state.t * state.fps);
    const calibration = { ...PBA.court, frames: [{ frame: f, image: state.frameURL, lines: [], auto_points: [] }],
      initial: f, points: [], projection_frames: [{ frame: f, lines: [] }], status: "failed", camera_result: null, near_baseline: 0 };
    $("court-section").classList.remove("hidden");
    $("court-result").hidden = true;
    mountCourt({ size: state.size, fps: state.fps, calibration }, { status, download: solve, showTab() {} });
    $("court-state").textContent = "Bấm ít nhất 6 điểm ở nhiều phía sân, gồm đỉnh cột lưới nếu thấy.";
  }
  async function solve(_, doc) {
    status("Đang giải sân…");
    $("step-names").hidden = $("use-court").disabled = true;  // a court solved again is chosen again
    let res;
    try {
      res = await api("/api/court", { id: state.id, video: state.video, t: state.t, image_size: doc.image_size, points: doc.points });
    } catch (e) {
      return status(e.message, true);
    }
    state.id = res.id;
    const c = $("result-canvas"), ctx = c.getContext("2d");
    [c.width, c.height] = state.size;
    ctx.drawImage(state.image, 0, 0);
    ctx.strokeStyle = "#ffd278";
    ctx.lineWidth = Math.max(2, state.size[0] / 600);
    for (const l of res.lines) {
      ctx.beginPath();
      l.forEach(([u, v], i) => (i ? ctx.lineTo(u, v) : ctx.moveTo(u, v)));
      ctx.stroke();
    }
    $("court-result").hidden = false;
    $("result-text").textContent = `Đường sân vẽ lại từ camera đã giải: sai số trung bình ${res.mean_px.toFixed(2)} px, lớn nhất ${res.max_px.toFixed(2)} px, ${res.n} điểm. ` +
      (res.ok ? "Nếu các vạch vàng trùng vạch sân, bấm «Dùng sân này»." : `Cần ít nhất ${PBA.court.min_points} điểm và sai số trung bình ≤ ${PBA.max_mean_px} px: sửa điểm rồi giải lại.`) +
      (res.warnings.length ? ` Lưu ý: ${res.warnings.join(" ")}` : "");
    $("result-text").classList.toggle("error", !res.ok);
    $("use-court").disabled = !res.ok;
    status("");
    $("court-result").scrollIntoView({ behavior: "smooth" });
  }
  async function start() {
    const roster = {};
    document.querySelectorAll("#step-names input").forEach((i) => { if (i.value.trim()) roster[i.dataset.player] = i.value.trim(); });
    try {
      const { id } = await api("/api/run", { id: state.id, video: state.video, roster });
      state.id = null;  // started: the next match gets its own folder
      watch(id);
    } catch (e) {
      status(e.message, true);
    }
  }

  async function watch(id) {
    state.watching = id;
    show("run");
    $("run-id").textContent = id;
    let doc;
    try {
      doc = await api("/api/matches");
    } catch (e) {
      $("run-message").textContent = e.message;
      return setTimeout(() => watch(id), 5000);
    }
    const m = doc.matches.find((x) => x.id === id) || { status: "running", done: [], share: [] };
    const est = doc.rate && m.video_s ? doc.rate * m.video_s : null;
    $("run-time").textContent = `Đã chạy ${clock(m.elapsed_s)}` + (est ? ` · ước tính cả lần chạy khoảng ${clock(est)} (theo lần chạy trước trên máy này)` : "");
    $("run-stages").replaceChildren(...PBA.stages.map((s) => {
      const li = document.createElement("li"), done = (m.done || []).includes(s), now = m.status === "running" && m.stage === s && !done;
      li.textContent = `${done ? "✓" : now ? "▶" : "·"} ${STAGE_VI[s] || s}`;
      li.className = done ? "done" : now ? "now" : "wait";
      return li;
    }));
    $("run-message").textContent = { done: "Xong.", running: "", queued: "Đang chờ lượt phân tích…", needs_court: "Phần mềm chưa nhận ra sân: bấm «Tiếp tục» để bấm lại các điểm sân trên một khung hình.",
      failed: `${m.message || "Lần chạy dừng giữa chừng."} (Chi tiết trong run.log ở thư mục của trận; bấm «Tiếp tục» để chạy tiếp.)` }[m.status] ?? "";
    $("run-message").classList.toggle("error", ["failed", "needs_court"].includes(m.status));
    $("run-actions").replaceChildren();
    if (!["running", "queued"].includes(m.status)) outputs(m, $("run-actions"));
    if (["running", "queued"].includes(m.status) && state.watching === id && !$("view-run").hidden) setTimeout(() => watch(id), 3000);
  }

  document.querySelectorAll("nav [data-view]").forEach((b) => (b.onclick = () => show(b.dataset.view)));
  $("pick").onclick = async () => {
    status("Đang mở hộp chọn tệp…");
    try {
      const { video } = await api("/api/pick-video", {});
      status(video ? "" : "Chưa chọn video. (Hộp chọn tệp không hiện? Dán đường dẫn của video rồi bấm «Mở».)");
      if (video) openVideo(video);
    } catch (e) {
      status(e.message, true);
    }
  };
  $("video-open").onclick = () => openVideo($("video-path").value);
  $("frame-slider").oninput = () => ($("frame-t").textContent = `${Number($("frame-slider").value).toFixed(1)} s`);
  $("take-frame").onclick = async () => {
    try {
      await frame(Number($("frame-slider").value));
      mount();
    } catch (e) {
      status(e.message, true);
    }
  };
  $("use-court").onclick = () => {
    $("step-names").hidden = false;
    $("step-names").scrollIntoView({ behavior: "smooth" });
  };
  $("start").onclick = start;
  $("lib-path").textContent = PBA.library;
  $("version").textContent = `pba ${PBA.version}`;
  library();
})();
