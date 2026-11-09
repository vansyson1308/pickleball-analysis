// Pure roster presentation tests: no browser, page execution, or network access.
const { test } = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");

const template = fs.readFileSync(
  path.join(__dirname, "../../pickleball_analysis/report/review.html"),
  "utf8",
);
const source = template.slice(
  template.indexOf("function rosterItems("),
  template.indexOf("function stage("),
);

test("manual boxes and foot anchors stay editable without changing their coordinates", () => {
  const boxes = [
    [0, 0, 10, 20],
    [30, 0, 40, 20],
  ];
  const entries = [
    { player_id: "A1", frame: 7, box: [...boxes[0]] },
    { player_id: "A2", frame: 7, box: [29, 1, 42, 22], name: "Sơn" },
    { player_id: "B1", frame: 7, foot_uv: [80, 90] },
    { player_id: "B2", frame: 8, box: [...boxes[1]] },
  ];
  const before = JSON.stringify(entries);
  const context = vm.createContext({
    data: { frames: { 7: { boxes } } },
    entries,
  });
  vm.runInContext(source, context);
  const items = vm.runInContext("rosterItems(7)", context);
  assert.equal(items.length, 4);
  assert.equal(items[0].entry, entries[0]);
  assert.equal(items[1].entry, undefined);
  assert.equal(items[2].entry, entries[1]);
  assert.equal(items[3].entry, entries[2]);
  assert.equal(items[2].manual, true);
  assert.equal(items[3].box, undefined);
  assert.equal(JSON.stringify(entries), before);
});

test("exact proposal boxes need no extra shapes and survive an empty detection frame", () => {
  const entries = ["A1", "A2", "B1", "B2"].map((player_id, i) => ({
    player_id,
    frame: 3,
    box: [i * 10, 0, i * 10 + 5, 20],
  }));
  const data = { frames: { 3: { boxes: entries.map((e) => e.box) } } };
  const context = vm.createContext({ data, entries });
  vm.runInContext(source, context);
  const items = vm.runInContext("rosterItems(3)", context);
  assert.equal(items.length, 4);
  assert.ok(
    items.every((item, i) => item.entry === entries[i] && !item.manual),
  );
  data.frames[3].boxes = [];
  const anchors = vm.runInContext("rosterItems(3)", context);
  assert.equal(anchors.length, 4);
  assert.ok(anchors.every((item) => item.manual));
});
