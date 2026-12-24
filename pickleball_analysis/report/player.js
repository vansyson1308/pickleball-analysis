// «Xem lỗi» (SPEC v2.23): a fix's moments, each from LEAD s before it to LEAD s after it, that window twice, then the
// next; it stops after the last. One <video> — a moment's overlay clip when it has one (v2.24: the ids show who is who);
// its speed (0.5x / 1x) is kept across moments and clips. The .title names the fix as its card does.
(() => {
  const dlg = document.getElementById("review-player");
  const doc = document.getElementById("moments");
  if (!dlg || !doc) return;
  const LEAD = Number(dlg.dataset.leadS) || 1.5;  // player.py's LEAD_S
  const fixes = JSON.parse(doc.textContent).fixes || [];
  const video = dlg.querySelector("video");
  const ovCanvas = dlg.querySelector("canvas.review-ov");
  const caption = dlg.querySelector(".caption");
  const title = dlg.querySelector(".title");
  const slow = dlg.querySelector("button.slow");
  let list = [], i = 0, pass = 0, rate = 1, done = false;

  const span = () => [Math.max(0, list[i].s - LEAD), list[i].s + LEAD];

  function play() {
    if (!dlg.open) return;  // a clip that finishes loading after the close stays still
    video.playbackRate = rate;
    const p = video.play();
    if (p) p.catch(() => {});
  }

  function begin() {  // the moment's window from its start, at the kept speed
    if (!list.length) return;
    video.currentTime = span()[0];
    play();
  }

  function show(k) {
    if (!list.length) return;
    i = Math.min(Math.max(k, 0), list.length - 1);
    pass = 0;
    done = false;
    const m = list[i];
    const src = m.overlay || m.clip;  // the overlay clip spans the plain one's frames: the same offset
    caption.textContent = `${i + 1} / ${list.length} · ${m.caption}`;
    if (video.getAttribute("src") !== src) {
      video.defaultPlaybackRate = rate;  // a new source resets the speed to this
      video.src = src;
      video.currentTime = span()[0];  // before its metadata: where the new clip starts
      video.addEventListener("loadedmetadata", begin, { once: true });
      play();
    } else {
      begin();
    }
  }

  function next() {  // the window's end: again once, then the next moment, or stop after the last
    if (!list.length || done) return;
    if (pass === 0) {
      pass = 1;
      begin();
    } else if (i + 1 < list.length) {
      show(i + 1);
    } else {
      done = true;
      video.pause();
    }
  }

  function toggle() {
    if (done) show(i);
    else if (video.paused) play();
    else video.pause();
  }

  function setRate(r) {
    rate = r;
    video.defaultPlaybackRate = r;
    video.playbackRate = r;
    slow.setAttribute("aria-pressed", String(r !== 1));
    slow.textContent = r === 1 ? "Chậm 0,5×" : "Tốc độ 1×";
  }

  function open(fix, li) {
    list = (fix && fix.moments) || [];
    if (!list.length) return;
    // the card's name (as it shows it: innerText, the card's case) and its words
    const who = (li.querySelector(".who")?.innerText || fix.player).split(" · ")[0].trim();
    title.textContent = `${who} · ${li.querySelector(".what")?.textContent || ""}`;
    if (!dlg.open) dlg.showModal();
    show(0);
  }

  function drawOv() {
    if (!ovCanvas || !list.length) return;
    const m = list[i];
    if (m && m.state_overlay && window.pba && window.pba.state) {
      ovCanvas.style.display = "block";
      const fps = window.pba.state.fps || 30;
      window.pba.drawFrame(Math.round(video.currentTime * fps), ovCanvas, video);
    } else {
      ovCanvas.style.display = "none";
    }
  }

  video.addEventListener("timeupdate", () => {
    drawOv();
    // at the clip's end its last timeupdate and `ended` come together: `ended` alone counts there
    if (list.length && !done && !video.ended && video.currentTime >= span()[1]) next();
  });
  video.addEventListener("seeked", drawOv);
  if (typeof video.requestVideoFrameCallback === "function") {
    const tick = () => {
      if (dlg.open) drawOv();
      video.requestVideoFrameCallback(tick);
    };
    video.requestVideoFrameCallback(tick);
  }
  video.addEventListener("ended", next);
  dlg.addEventListener("close", () => {
    if (dlg.open) return;  // opened again before this event came
    list = [];
    video.pause();
  });
  dlg.querySelector("button.prev").addEventListener("click", () => show(i - 1));
  dlg.querySelector("button.next").addEventListener("click", () => show(i + 1));
  dlg.querySelector("button.close").addEventListener("click", () => dlg.close());
  slow.addEventListener("click", () => setRate(rate === 1 ? 0.5 : 1));

  document.addEventListener("keydown", (e) => {
    if (!dlg.open) return;
    const act = { ArrowRight: () => show(i + 1), ArrowLeft: () => show(i - 1), " ": toggle,
                  Escape: () => dlg.close() }[e.key];
    if (act) {
      e.preventDefault();
      act();
    }
  });

  document.querySelectorAll("#can-sua li.fix").forEach((li) => {
    const b = li.querySelector("button.review");
    const fix = fixes.find((f) => f.player === li.dataset.player && f.kpi === li.dataset.kpi);
    if (b) b.addEventListener("click", () => open(fix, li));
  });
})();
