const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs"),
  vm = require("node:vm"),
  path = require("node:path");
const g = vm.runInNewContext(
  fs.readFileSync(
    path.join(__dirname, "../../pickleball_analysis/report/court.js"),
    "utf8",
  ) + "\nCourtGeometry",
);
const names = [
  ["a", [0, 0, 0]],
  ["b", [6.096, 0, 0]],
  ["c", [0, 4.572, 0]],
  ["d", [6.096, 4.572, 0]],
  ["e", [0, 8.8392, 0]],
  ["f", [6.096, 8.8392, 0]],
  ["top", [6.4, 6.7, 0.9144]],
].map(([name, xyz]) => ({ name, xyz }));
const defs = Object.fromEntries(names.map((p) => [p.name, p]));
const H = [50, 12, 300, 5, -55, 900, 0, 0.01, 1];
const points = names.map((n) => {
  const [u, v] = g.project(H, n.xyz);
  return { name: n.name, u, v };
});
test("six ground points with both far corners absent recover the whole court", () => {
  const fit = g.fit(points, defs, [1920, 1080]);
  assert.ok(fit && !fit.mirrored);
  for (const xy of [
    [0, 13.4112],
    [6.096, 13.4112],
    [3, 7],
  ]) {
    const a = g.project(H, xy),
      b = g.project(fit.H, xy);
    assert.ok(Math.hypot(a[0] - b[0], a[1] - b[1]) < 1e-6);
  }
  assert.ok(Object.values(fit.residuals).every((v) => v < 1e-6));
  assert.equal(fit.residuals.top, undefined);
});
test("a left/right reflection is rejected even though a homography fits", () => {
  assert.equal(
    g.fit(
      points.map((p) => ({ ...p, u: 1920 - p.u })),
      defs,
      [1920, 1080],
    ).mirrored,
    true,
  );
});
test("magnifier mapping preserves subpixel source accuracy at desktop and mobile sizes", () => {
  for (const width of [256, 212])
    for (const zoom of [4, 8, 12]) {
      const rect = { left: 37, top: 103, width, height: width },
        center = [1000.2, 607.4],
        target = [1009.725, 601.875];
      const click = target.map(
        (v, i) =>
          (i ? rect.top : rect.left) +
          ((128 + (v - center[i]) * zoom) * width) / 256,
      );
      const got = g.loupePoint(click, rect, center, zoom);
      assert.ok(Math.hypot(got[0] - target[0], got[1] - target[1]) < 1e-9);
    }
});
test("insufficient or collinear points give no misleading preview", () => {
  assert.equal(g.fit(points.slice(0, 3), defs, [1920, 1080]), null);
  const line = Object.fromEntries(
    [0, 1, 2, 3].map((i) => [String(i), { xyz: [i, 0, 0] }]),
  );
  assert.equal(
    g.fit(
      [0, 1, 2, 3].map((i) => ({ name: String(i), u: i * 10, v: 30 })),
      line,
      [1920, 1080],
    ),
    null,
  );
});

test("diagram separates net and post tops from their ground twins in either orientation", () => {
  const xyz = [-0.3048, 0, 3.048, 6.096, 6.4008].flatMap((x) =>
    [0, 0.9144].map((z) => [x, 6.7056, z]),
  );
  for (const reverse of [false, true]) {
    const display = xyz.map((p) => g.diagramPoint(p, reverse));
    for (let i = 0; i < display.length; i++)
      for (let j = i + 1; j < display.length; j++)
        assert.ok(
          Math.hypot(
            display[i][0] - display[j][0],
            display[i][1] - display[j][1],
          ) >= 1.7,
        );
  }
});
