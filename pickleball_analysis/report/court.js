/* Offline calibration geometry and UI. No network, dependencies or pinhole solver. */
const CourtGeometry = (() => {
  function solve(A, b) {
    const m = A.map((r, i) => [...r, b[i]]),
      n = b.length;
    for (let k = 0; k < n; k++) {
      let p = k;
      for (let i = k + 1; i < n; i++)
        if (Math.abs(m[i][k]) > Math.abs(m[p][k])) p = i;
      if (Math.abs(m[p][k]) < Number.EPSILON * 100) return null;
      [m[k], m[p]] = [m[p], m[k]];
      const v = m[k][k];
      for (let j = k; j <= n; j++) m[k][j] /= v;
      for (let i = 0; i < n; i++)
        if (i !== k) {
          const c = m[i][k];
          for (let j = k; j <= n; j++) m[i][j] -= c * m[k][j];
        }
    }
    return m.map((r) => r[n]);
  }
  function project(H, xyz) {
    const [x, y] = xyz,
      d = H[6] * x + H[7] * y + H[8];
    return [(H[0] * x + H[1] * y + H[2]) / d, (H[3] * x + H[4] * y + H[5]) / d];
  }
  function fit(points, definitions, size) {
    const ground = points.filter((p) => definitions[p.name]?.xyz[2] === 0);
    if (ground.length < 4) return null;
    const rows = [],
      rhs = [],
      scale = 13.4112;
    for (const p of ground) {
      const [X, Y] = definitions[p.name].xyz,
        x = X / scale,
        y = Y / scale,
        u = p.u / size[0],
        v = p.v / size[1];
      rows.push(
        [x, y, 1, 0, 0, 0, -u * x, -u * y],
        [0, 0, 0, x, y, 1, -v * x, -v * y],
      );
      rhs.push(u, v);
    }
    const A = Array.from({ length: 8 }, () => Array(8).fill(0)),
      b = Array(8).fill(0);
    rows.forEach((r, i) =>
      r.forEach((v, j) => {
        b[j] += v * rhs[i];
        r.forEach((w, k) => (A[j][k] += v * w));
      }),
    );
    const h = solve(A, b);
    if (!h) return null;
    const H = [
      (h[0] * size[0]) / scale,
      (h[1] * size[0]) / scale,
      h[2] * size[0],
      (h[3] * size[1]) / scale,
      (h[4] * size[1]) / scale,
      h[5] * size[1],
      h[6] / scale,
      h[7] / scale,
      1,
    ];
    const det =
      H[0] * (H[4] * H[8] - H[5] * H[7]) -
      H[1] * (H[3] * H[8] - H[5] * H[6]) +
      H[2] * (H[3] * H[7] - H[4] * H[6]);
    const xyz = ground.map((p) => definitions[p.name].xyz),
      x = xyz.reduce((s, p) => s + p[0], 0) / xyz.length,
      y = xyz.reduce((s, p) => s + p[1], 0) / xyz.length;
    const mirrored = det / (H[6] * x + H[7] * y + 1) ** 3 > 0;
    const residuals = Object.fromEntries(
      ground.map((p) => {
        const q = project(H, definitions[p.name].xyz);
        return [p.name, Math.hypot(q[0] - p.u, q[1] - p.v)];
      }),
    );
    return { H, mirrored, residuals };
  }
  function sourcePoint(client, rect, size) {
    return [
      ((client[0] - rect.left) * size[0]) / rect.width,
      ((client[1] - rect.top) * size[1]) / rect.height,
    ];
  }
  function loupePoint(client, rect, center, zoom) {
    const q = sourcePoint(client, rect, [256, 256]);
    return [center[0] + (q[0] - 128) / zoom, center[1] + (q[1] - 128) / zoom];
  }
  function rotateNames(points, names) {
    return points.map((p) => {
      const xyz = names.find((n) => n.name === p.name).xyz;
      const other = names.find(
        (n) =>
          Math.abs(n.xyz[0] - (6.096 - xyz[0])) < 1e-6 &&
          Math.abs(n.xyz[1] - (13.4112 - xyz[1])) < 1e-6 &&
          n.xyz[2] === xyz[2],
      );
      return { ...p, name: other.name, residual_px: undefined };
    });
  }
  function diagramPoint(xyz, reverse = false) {
    let [x, y, z] = xyz;
    if (x < 0) x -= 1.5;
    if (x > 6.096) x += 1.5;
    return [
      reverse ? 6.096 - x : x,
      (reverse ? y : 13.4112 - y) - (z > 0 ? 1.8 : 0),
    ];
  }
  return { fit, project, sourcePoint, loupePoint, rotateNames, diagramPoint };
})();
if (typeof module !== "undefined") module.exports = CourtGeometry;

function mountCourt(data, api) {
  const $ = (id) => document.getElementById(id),
    c = data.calibration,
    [w, h] = data.size;
  const defs = Object.fromEntries(c.names.map((n) => [n.name, n]));
  const priority = [
    "outer_bl",
    "outer_br",
    "nvz_left_bottom",
    "nvz_right_bottom",
    "nvz_left_top",
    "nvz_right_top",
    "post_top_left",
    "post_top_right",
  ];
  const names = [
    ...priority,
    ...c.names.map((n) => n.name).filter((n) => !priority.includes(n)),
  ];
  const canvas = $("court-canvas"),
    ctx = canvas.getContext("2d"),
    loupe = $("court-loupe"),
    lc = loupe.getContext("2d"),
    img = new Image();
  canvas.width = w;
  canvas.height = h;
  const buffers = new Map(),
    history = [];
  let current = c.initial,
    points = structuredClone(c.points || []),
    selected = names[0],
    center = [w / 2, h / 2],
    dirty = false,
    model = null,
    video = null,
    videoURL = null,
    imageReady = false;
  const clone = (x) => JSON.parse(JSON.stringify(x));
  const activeFrame = () => c.frames.find((f) => f.frame === current);
  const currentLines = () =>
    activeFrame()?.lines ||
    (
      c.projection_frames.findLast((f) => f.frame <= current) ||
      c.projection_frames[0]
    )?.lines ||
    [];
  const zoom = () => Number($("court-zoom").value);
  function remember() {
    history.push({
      current,
      points: clone(points),
      dirty,
      end: $("court-end").value,
    });
  }
  function next() {
    const i = names.indexOf(selected);
    selected =
      names
        .slice(i + 1)
        .concat(names.slice(0, i + 1))
        .find((n) => !points.some((p) => p.name === n)) ||
      names[(i + 1) % names.length];
  }
  function line(context, coords, color, width, dashed = false) {
    if (!coords.length || coords.some((p) => !p.every(Number.isFinite))) return;
    context.beginPath();
    context.strokeStyle = color;
    context.lineWidth = width;
    context.setLineDash(dashed ? [12, 8] : []);
    coords.forEach((p, i) => (i ? context.lineTo(...p) : context.moveTo(...p)));
    context.stroke();
    context.setLineDash([]);
  }
  function paint() {
    ctx.clearRect(0, 0, w, h);
    if (imageReady) ctx.drawImage(img, 0, 0, w, h);
    for (const coords of currentLines())
      line(ctx, coords, "#58e6e6", Math.max(2, w / 600));
    if (dirty && model && !model.mirrored)
      for (const l of c.lines)
        line(
          ctx,
          l.map((p) => CourtGeometry.project(model.H, p)),
          "#ffd278",
          Math.max(2, w / 600),
          true,
        );
    ctx.font = `${Math.max(16, w / 75)}px system-ui`;
    for (const p of points) {
      ctx.beginPath();
      ctx.fillStyle = p.name === selected ? "#ffae9b" : "#d6ed83";
      ctx.arc(p.u, p.v, Math.max(4, w / 300), 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = "#08100a";
      ctx.lineWidth = 4;
      ctx.strokeText(defs[p.name].label, p.u + 9, p.v - 9);
      ctx.fillText(defs[p.name].label, p.u + 9, p.v - 9);
    }
    const half = 128 / zoom();
    ctx.strokeStyle = "#fff";
    ctx.lineWidth = 2;
    ctx.strokeRect(center[0] - half, center[1] - half, 2 * half, 2 * half);
    lc.fillStyle = "#080c09";
    lc.fillRect(0, 0, 256, 256);
    lc.imageSmoothingEnabled = false;
    if (imageReady)
      lc.drawImage(
        img,
        center[0] - half,
        center[1] - half,
        2 * half,
        2 * half,
        0,
        0,
        256,
        256,
      );
    lc.strokeStyle = "#d6ed83";
    lc.lineWidth = 1;
    lc.beginPath();
    lc.moveTo(128, 116);
    lc.lineTo(128, 140);
    lc.moveTo(116, 128);
    lc.lineTo(140, 128);
    lc.stroke();
  }
  function diagram() {
    const reverse = $("court-end").value === "1";
    const xy = (p) => (reverse ? [6.096 - p[0], p[1]] : [p[0], 13.4112 - p[1]]);
    let svg = c.lines
      .map((l) => {
        const a = xy(l[0]),
          b = xy(l[1]);
        return `<line x1="${a[0]}" y1="${a[1]}" x2="${b[0]}" y2="${b[1]}" stroke="#809889" stroke-width=".06"/>`;
      })
      .join("");
    svg += `<text x="3.048" y="${reverse ? -0.7 : 14.3}" text-anchor="middle" fill="#d6ed83" font-size=".55">GẦN MÁY</text>`;
    c.names.forEach((n) => {
      const [x, y] = CourtGeometry.diagramPoint(n.xyz, reverse),
        active = n.name === selected;
      const base = xy(n.xyz);
      if (x !== base[0] || y !== base[1])
        svg += `<line x1="${base[0]}" y1="${base[1]}" x2="${x}" y2="${y}" stroke="#718075" stroke-width=".04" stroke-dasharray=".12 .1"/>`;
      svg += `<circle tabindex="0" role="button" data-court-action data-point="${n.name}" aria-label="${n.label}" cx="${x}" cy="${y}" r="${active ? 0.23 : 0.13}" fill="${active ? "#ffae9b" : points.some((p) => p.name === n.name) ? "#d6ed83" : "#718075"}"><title>${n.label}</title></circle>`;
    });
    $("court-diagram").innerHTML = svg;
    $("court-diagram")
      .querySelectorAll("[data-point]")
      .forEach((el) => {
        const pick = () => {
          selected = el.dataset.point;
          render();
        };
        el.onclick = pick;
        el.onkeydown = (e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            pick();
          }
        };
      });
  }
  function render() {
    model = CourtGeometry.fit(points, defs, [w, h]);
    $("court-point").value = selected;
    $("court-next-point").textContent =
      `Đặt: ${defs[selected].label} · ${points.length}/${c.min_points} điểm tối thiểu`;
    const mirrored = model?.mirrored;
    $("court-fit").textContent = mirrored
      ? "Tên điểm bị phản chiếu. Kiểm tra trái/phải và đầu sân gần máy; không thể lưu."
      : model
        ? `Xem trước mặt sân: sai số TB ${(Object.values(model.residuals).reduce((s, x) => s + x, 0) / Object.keys(model.residuals).length).toFixed(2)} px. Camera được giải khi chạy lại.`
        : "Đặt ít nhất 4 điểm mặt sân không thẳng hàng để xem đường sân.";
    $("court-fit").classList.toggle("error", !!mirrored);
    $("save-points").disabled = points.length < c.min_points || !!mirrored;
    $("court-remove").disabled = !points.some((p) => p.name === selected);
    $("court-undo").disabled = !history.length;
    $("court-auto").disabled = !activeFrame()?.auto_points?.length;
    $("court-point-list").replaceChildren();
    points.forEach((p) => {
      const b = document.createElement("button"),
        res = !dirty ? p.residual_px : model?.residuals[p.name];
      b.textContent = `${defs[p.name].label} · ${Number.isFinite(res) ? res.toFixed(2) + " px" : "sau giải camera"}`;
      if (Number.isFinite(res) && res > c.point_warn_px)
        b.style.color = "var(--danger)";
      b.onclick = () => {
        selected = p.name;
        center = [p.u, p.v];
        render();
      };
      $("court-point-list").append(b);
    });
    diagram();
    paint();
  }
  function place(q) {
    if (!imageReady) return api.status("Chưa có ảnh nguồn.", true);
    if (q[0] < 0 || q[0] >= w || q[1] < 0 || q[1] >= h)
      return api.status(
        "Điểm nằm ngoài ảnh; hãy bỏ qua và chọn điểm nhìn thấy.",
        true,
      );
    remember();
    points = points.filter((p) => p.name !== selected);
    points.push({ name: selected, u: +q[0].toFixed(3), v: +q[1].toFixed(3) });
    dirty = true;
    next();
    render();
  }
  function chooseFrame(number, uri) {
    buffers.set(current, {
      points: clone(points),
      dirty,
      end: $("court-end").value,
      uri: img.src,
    });
    current = number;
    const saved = buffers.get(number);
    points = saved?.points || [];
    dirty = saved?.dirty || false;
    $("court-end").value = saved?.end || "0";
    $("court-frame-number").value = number;
    imageReady = false;
    img.src = uri || saved?.uri || activeFrame()?.image || "";
    render();
  }
  img.onload = () => {
    imageReady = true;
    render();
  };
  img.onerror = () => {
    imageReady = false;
    api.status("Không đọc được ảnh. Mở video gốc để chọn khung.", true);
  };
  $("court-frame").innerHTML = c.frames
    .map(
      (f) =>
        `<option value="${f.frame}">Khung ${f.frame} · ${(f.frame / data.fps).toFixed(2)} s</option>`,
    )
    .join("");
  $("court-frame").value = current;
  $("court-frame-number").value = current;
  $("court-end").value = String(c.near_baseline || 0);
  $("court-frame").onchange = () => chooseFrame(Number($("court-frame").value));
  $("court-point").innerHTML = names
    .map((n) => `<option value="${n}">${defs[n].label}</option>`)
    .join("");
  $("court-point").onchange = () => {
    selected = $("court-point").value;
    render();
  };
  canvas.onclick = (e) => {
    center = CourtGeometry.sourcePoint(
      [e.clientX, e.clientY],
      canvas.getBoundingClientRect(),
      [w, h],
    );
    paint();
  };
  loupe.onclick = (e) =>
    place(
      CourtGeometry.loupePoint(
        [e.clientX, e.clientY],
        loupe.getBoundingClientRect(),
        center,
        zoom(),
      ),
    );
  loupe.onkeydown = (e) => {
    const move = {
      ArrowLeft: [-1, 0],
      ArrowRight: [1, 0],
      ArrowUp: [0, -1],
      ArrowDown: [0, 1],
    }[e.key];
    if (move) {
      e.preventDefault();
      center = center.map((v, i) => v + move[i]);
      paint();
    } else if (e.key === "Enter") {
      e.preventDefault();
      place(center);
    }
  };
  $("court-zoom").onchange = paint;
  $("court-skip").onclick = () => {
    const i = names.indexOf(selected);
    selected = names[(i + 1) % names.length];
    render();
  };
  $("court-next-point-button").onclick = () => {
    next();
    render();
  };
  $("court-remove").onclick = () => {
    remember();
    points = points.filter((p) => p.name !== selected);
    dirty = true;
    render();
  };
  $("court-undo").onclick = () => {
    const prev = history.pop();
    if (!prev) return;
    if (prev.current !== current) chooseFrame(prev.current);
    points = prev.points;
    dirty = prev.dirty;
    $("court-end").value = prev.end;
    render();
  };
  $("court-end").onchange = () => {
    const end = $("court-end").value;
    $("court-end").value = end === "1" ? "0" : "1";
    remember();
    $("court-end").value = end;
    points = CourtGeometry.rotateNames(points, c.names);
    dirty = true;
    render();
  };
  $("court-auto").onclick = () => {
    remember();
    points = clone(activeFrame()?.auto_points || []);
    dirty = true;
    render();
    api.status("Đây là đề xuất chưa xác nhận. Kiểm tra từng vạch và tên điểm.");
  };
  $("save-points").onclick = () => {
    if (points.length < c.min_points || model?.mirrored) return;
    api.download("points.json", {
      image_size: [w, h],
      frame: current,
      near_baseline: $("court-end").value,
      points: points.map(({ name, u, v }) => ({ name, u, v })),
    });
  };
  $("court-import").onchange = async (e) => {
    try {
      const doc = JSON.parse(await e.target.files[0].text()),
        list = Array.isArray(doc) ? doc : doc.points;
      if (
        doc.image_size &&
        (doc.image_size[0] !== w || doc.image_size[1] !== h)
      )
        throw Error("Độ phân giải điểm khác ảnh nguồn.");
      if (
        !Array.isArray(list) ||
        list.some(
          (p) =>
            !defs[p.name] || !Number.isFinite(p.u) || !Number.isFinite(p.v),
        ) ||
        new Set(list.map((p) => p.name)).size !== list.length
      )
        throw Error("Tên điểm hoặc tọa độ không hợp lệ.");
      if (doc.frame !== undefined && doc.frame !== current) {
        if (!c.frames.some((f) => f.frame === doc.frame))
          throw Error("Chọn đúng khung từ video gốc trước khi mở tệp này.");
        chooseFrame(doc.frame);
      }
      remember();
      points = clone(list);
      dirty = true;
      $("court-end").value = String(doc.near_baseline || 0);
      render();
    } catch (err) {
      api.status(err.message, true);
    }
    e.target.value = "";
  };
  $("court-video").onchange = (e) => {
    const file = e.target.files[0];
    if (!file) return;
    if (videoURL) URL.revokeObjectURL(videoURL);
    videoURL = URL.createObjectURL(file);
    video = document.createElement("video");
    video.preload = "auto";
    video.src = videoURL;
    video.onloadedmetadata = () => {
      if (video.videoWidth !== w || video.videoHeight !== h) {
        api.status("Video phải đúng độ phân giải của lần phân tích.", true);
        video = null;
        return;
      }
      for (const id of ["court-seek", "court-prev", "court-next"])
        $(id).disabled = false;
    };
    video.onerror = () =>
      api.status(
        "Trình duyệt không đọc được video này; dùng các khung có sẵn.",
        true,
      );
    video.onseeked = () => {
      const scratch = document.createElement("canvas");
      scratch.width = w;
      scratch.height = h;
      scratch.getContext("2d").drawImage(video, 0, 0);
      chooseFrame(
        Math.round(video.currentTime * data.fps),
        scratch.toDataURL("image/png"),
      );
    };
  };
  function seek(delta = 0) {
    if (!video) return;
    const f = Math.round(Number($("court-frame-number").value) + delta);
    if (!Number.isFinite(f)) return;
    video.currentTime = Math.max(
      0,
      Math.min(f / data.fps, video.duration - 1 / data.fps),
    );
  }
  $("court-seek").onclick = () => seek();
  $("court-prev").onclick = () => seek(-1);
  $("court-next").onclick = () => seek(1);
  const labels = {
    failed: "Chưa có sân hợp lệ — cần đặt điểm trước khi phân tích.",
    unlocked: "Có khớp sân nhưng chưa khóa camera — kiểm tra hoặc đặt điểm.",
    locked: "Camera tự động đã khóa — kiểm tra đường sân.",
    manual: "Đang dùng camera hiệu chỉnh thủ công — kiểm tra đường sân.",
  };
  $("court-state").textContent = labels[c.status];
  const result = c.camera_result;
  const px = (v) => (Number.isFinite(v) ? v.toFixed(2) : "—");
  $("court-camera-summary").textContent = result
    ? `Camera đang dùng: TB ${px(result.mean_px)} / lớn nhất ${px(result.max_px)} px`
    : "Chưa có camera được giải";
  if (result) {
    const pp = document.createElement("p");
    pp.className = "note";
    pp.textContent = `Tâm ảnh quang học (${result.principal_point.map(px).join(", ")}) px. Sai số dưới đây thuộc camera đã dùng để phân tích.`;
    $("court-camera-residuals").append(pp);
    for (const p of result.points) {
      const row = document.createElement("div");
      row.textContent = `${defs[p.name]?.label || p.name}: ${px(p.residual_px)} px`;
      $("court-camera-residuals").append(row);
    }
  }
  img.src = activeFrame()?.image || "";
  render();
  if (c.status === "failed" || c.status === "unlocked") api.showTab("court");
}
