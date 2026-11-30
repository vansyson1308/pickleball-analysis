# M7 round 1 — evidence (builder, 2026-11-28)

Two parts, two commits, each measured on its own: **A0** (`a8a3946`) SPEC v2.18's depth bound, M6's carry; **A**
(`4e6e918`) rally clips with their overlay variants, `clips/index.json` and the report's links (AC-7.0, SPEC §5.10,
API_CONTRACT `write_clips`). Final runs: `runs/m7r1/final/<clip>` (`pba reanalyze` on fresh copies of the frozen D-PUB runs,
then `pba keyframes`, then `pba clips`), kept with their clips for QC.

## A0 — the depth bound (SPEC v2.18, Answers 62–64)

**Hypothesis.** A reading that needs depth from height is honest only where the camera looks down at the point steeply
enough; below `technique.depth_tan_min` it is `uncertain`. That makes QC's low-camera scene (whose truth now follows the same
rule) pass and leaves no undecidable knee verdict on D-PUB, while nothing else moves.

**What was built.** `technique.depth_tan_min: 0.4` (config, the 14th `technique:` key). `body.depression(cam, xy, z)` is the
tan of the ray from the calibration's camera centre down to the point; `checks.deep` compares it with the key. Below it:
- knee_vs_waist_bend's `ok` → `uncertain` (the knee at `KNEE_Z_M` = 0.5 m over the player's measured foot point); a `flag`
  (a straight leg) stands at any depression;
- ready_position's knee part is unseen when it would pass (the verdict then follows the wrist: `flag` if the wrist is down,
  else `uncertain`); a knee outside the ready range stands (Question 68);
- contact_in_front → `uncertain` both ways, read at the paddle wrist's own point: its ray met at the fitted contact height
  (the point `in_front` measures, which it now also returns; Question 67).
Value and band are kept in every case. Files (`git show --stat a8a3946`): `technique/body.py` +6, `technique/checks.py`
+25 / −9 (the module docstring included), `config/default.yaml` +1, `tests/unit/test_technique.py` +63 / −5 (four new tests;
`match()` takes a camera, the ready knee and the wrist height). `keys.py`: technique 773 / 800 lines, 14 / 14 keys.

**QC's scenes** (`runs/m7r1/sim_scores.py`: `test_m6.py`'s own `_score` on the same simulator runs; before = `6d1bfff` in a
worktree, after = A0):

| scene · check (gate) | before | after | truth ok / flag / uncertain | product rows decided before → after |
|---|---|---|---|---|
| low · ready_position (.85) | .576 (34/59) | **.983 (58/59)** | 6 / 22 / 31 | .42 → .21 |
| low · contact_in_front (.85) | .318 (7/22) | **.909 (20/22)** | 2 / 3 / 17 | .48 → .11 |
| low · knee_vs_waist_bend (.85) | .556 (10/18) | **.889 (16/18)** | 3 / 8 / 7 | .52 → .33 |
| low · the five other checks | .900–1.000 | the same | — | the same |
| low · confident wrong (≤ .05) | 4/250 = .016 | 4/250 = .016 | | |
| high · all eight (.90) | .905–1.000 | the same (ready .966, contact .972, knee .964) | `uncertain` truth only for serve_legality (4) | contact .51 → .50 |
| high · confident wrong | 3/429 = .007 | 3/429 = .007 | | |

`test_m6.py` + `test_metrics.py` on W: before 71 passed, 3 failed (the three above), 1 skipped; after **74 passed, 1 skipped
(AC-6.3)**. QC's baseline on L was the same three failures.

**D-PUB** (`pba reanalyze` as round 3: LOCO scorers, the same frozen pose, one clip after another on an idle machine;
made from the working tree with A0's code and A's report code in progress, which no analysis table reads;
`runs/m7r1/tech_ab.md`, `runs/m7r1/final.log`): events, contacts, players, rallies, shots, ball **byte-identical** to round 3;
metrics.json differs only in K22 (24 / 40 / 16 leaves; K20, K23 unchanged); every probe log identical. Verdicts
ok / flag / uncertain (decided share) per clip, Orlando · Daytona · women:

| check | before (round 3) | after |
|---|---|---|
| ready_position | 13/65/397 (.16) · 14/59/458 (.14) · 5/12/152 (.10) | 0/65/410 (.14) · 0/59/472 (.11) · 0/12/157 (.07) |
| contact_in_front | 34/12/180 (.20) · 35/18/220 (.19) · 8/5/76 (.15) | 0/1/225 (.00) · 0/0/273 (.00) · 0/0/89 (.00) |
| knee_vs_waist_bend | 2/1/99 (.03) · 0/0/123 (0) · 0/0/24 (0) | 0/1/101 (.01) · 0/0/123 (0) · 0/0/24 (0) |
| set_at_opponent_contact, early_prep, stationary_at_contact, backpedal, serve_legality | — | identical row for row |

- **Knee verdicts** 3 / 0 / 0 → **1 / 0 / 0**. Orlando #27 and #107 (`ok`, 112 ± 22 / 20°) are `uncertain` (tan 0.29 at the
  knee); #150's `flag` (180 ± 28°, a straight leg, tan 0.16) stands. Against QC's round-3 frame readings: **0 wrong, 1 of 1
  covered**. The keyframe of #27 now reads `112 ± 22 deg — chưa rõ`.
- **ready_position**: no `ok` is left on any clip (every one was read below tan 0.4); its 65 / 59 / 12 flags are unchanged.
- **contact_in_front**: one verdict is left on D-PUB, Orlando #187 `flag` (−0.03 m, tan 0.41 on the wrist's ray). It stands
  on a foot point the camera does not show: A2's feet are below the frame there (Question 66).
- Serve FAULTs 0 / 0 / 0. Keyframes for 150 / 151, 156 / 158, 64 / 65 near-side shots (`pba keyframes`: 820 / 551 / 375 s).
- Stage: women ball + events 75.8 s (round 3 79.5 s; ≤ 132 s); technique 22.2 / 18.9 / 7.4 s.

**Review** (diff-reviewer, before the commit): nothing blocking. The tests left two halves of the rule unchecked
(contact_in_front's `flag` going below the bound; ready's flags that must stand); both are now tested, with the key's
boundary (±1e-9 around the exact tan). Three mutants (contact's flag kept, ready's flags suppressed, the bound moved; `runs/m7r1/mutants_a0.log`) fail the
tests. The reviewer's two SPEC readings are Questions 67 and 68.

## A — clips (AC-7.0)

**What was built.**
- `report/clips.py` (`write_clips`, API_CONTRACT): per rally of rallies.parquet, in its order, its span on the frame grid
  (round((t ± 1 s)·fps), clamped to the video; frames numbered from the video stream's first, as the analysis numbers
  them), cut by ffmpeg stream copy (`-ss` before `-i`, `-c copy`, video and audio).
  - ffmpeg seeks in the container's time, so the video stream's own start offset (ffprobe) is added. A video that
    starts after its audio, common on phones, would otherwise be cut frames early; the unit test makes one 0.2 s late. A
    variable frame rate is warned about, since the analysis numbers frames at a constant rate.
  - The mp4's edit list starts playback at the cut, and the keyframe before only decodes it. A reader that honours it
    (OpenCV's FFmpeg in the unit test) shows exactly the span's frames. `-avoid_negative_ts make_zero` instead made a
    Daytona clip 5.3 s longer (`runs/m7r1/explore`).
- `clips/index.json` has the contract's fields (`shots` comes from the shots table where a rally row has no count) and is
  written last:
  - ffmpeg is looked for before anything is touched, and the old index is removed first;
  - a rally whose cut or overlay fails leaves no file (`ClipsError` carries ffmpeg's own message);
  - clips of rally ids no longer in the table are removed only after every rally is cut;
  - run.json gets the stage's seconds (`clips_seconds`) and a digest of the values of the five tables the clips are drawn
    from (`clips_tables`; values, not file bytes, which carry the pandas / pyarrow versions).
- `report/overlay.py`: the overlay variant decodes from the same seek and passes frames through one for one, so on a
  constant-rate video it holds exactly the span's source frames. It encodes H.264 at CRF 23 `veryfast` at the source size
  and copies the source's audio. It draws from the tables only:
  - the ball table's image track over the last 0.6 s (segments up to 0.15 s apart);
  - each bounce event's floor point (a ring through the camera, or through the ground homography a run without a pinhole
    camera falls back to), from its frame to the clip's end;
  - each player's ring on his ground point with his id under it (over it for a player at the lens, whose ring reaches
    the frame's bottom; the id always inside the frame), team-coloured, thinner for an interpolated row; on a frame
    without a players row, the nearest row within 0.1 s (a run with a stride);
  - the rally's `score_before`, then `score_after` and the winner after `t_end`, in Vietnamese PIL text under the minimap
    (the broadcasts' own scoreboards sit top left on Daytona and top centre on Orlando, a board on the back wall, and on
    women);
  - a minimap: a top view of the court with the players, the landing marks and the fitted ball's ground point.
  These are presentation constants only, with no config key.
- `report/html.py`: the rally list's "Video" column links `gốc` / `có lớp phủ`. A link appears only while run.json's
  `clips_tables` matches the current tables' digest and the entry has the rally's own start and end: a reanalysis that
  changed any value of those tables links nothing until `pba clips` runs again.
- `cli.py`:
  - `pba clips DIR [--video V] [--no-overlay]` takes the video from run.json by default, then rewrites report.html; a
    `ClipsError` prints `pba clips: …` (exit 1);
  - `pba analyze` runs it unless `--no-video` (SPEC §8); when ffmpeg is missing or fails, analyze warns and its tables
    and report stand. `main()`'s own exception list is unchanged.
- `tests/unit/test_clips.py` (15 tests):
  - span and index entry;
  - the overlay's drawing on a plain image: the ball and its trail, a player's ring, the nearest row within 0.1 s and none
    beyond, a landing mark from its frame on, the score panel switching after the rally's end, the foot pixel without a
    camera, the rings and marks through a ground homography, a player's id kept inside the frame;
  - on a synthetic video whose frames carry their index in a binary code: both clips (one clamped at the video's start,
    one at its end) hold exactly source frames k0..k1, plain and overlay;
  - the same with the video stream starting 0.2 s after its container, a case that fails without the offset (rally 2's
    overlay 4 frames early, rally 1's plain clip 4 frames short: `runs/m7r1/mutant_offset.log`);
  - stale clips removed; `--no-overlay`; no rallies;
  - a failed run leaves no index and no partial file; analyze survives a clips failure;
  - the report drops the links when the tables change; the CLI.
- Lines: `report/clips.py` 192 + `report/overlay.py` 291 = 483, with no config key; `report/html.py` is 107
  lines (Question 65 proposes the cap).

**D-PUB** (`runs/m7r1/clips_all.log`, `runs/m7r1/clips_check.log`; `pba clips` from the working tree holding `4e6e918`'s files, just before the commit, one clip after another
on an idle machine):

| | Orlando | Daytona | women |
|---|---|---|---|
| rallies (rallies.parquet) · index entries · clip + overlay pairs | 60 · 60 · 60 | 52 · 52 · 52 | 35 · 35 · 35 |
| clip duration − (t_end − t_start + 2 s) | +0.022 … +0.042 s (median +0.029) | +0.022 … +0.041 s (median +0.030) | +0.043 … +0.058 s (median +0.046) |
| the source's largest GOP · within one GOP | 6.01 s · 60 / 60 | 7.01 s · 52 / 52 | 5.01 s · 35 / 35 |
| overlay frames − the span's frames | 0 for 60 / 60 | 0 for 52 / 52 | 0 for 35 / 35 |
| index fields and values against the contract and the rallies table | none wrong | none wrong | none wrong |
| report.html's rally list: rallies linked to both clips | 60 / 60 | 52 / 52 | 35 / 35 |
| **AC-7.4: the stage's seconds per rally** (cut · overlay) | **6.6** (0.09 · 6.5); 398 s for 60 | **8.5** (0.09 · 8.4); 441 s for 52 | **3.3** (0.09 · 3.2); 114 s for 35 |
| clips on disk | 225 MB | 317 MB | 168 MB |

Clip durations sit +0.02 to +0.06 s over the rally + 2 s. The video stream is within a few ms of the frame-rounded span; the
rest is the AAC audio outlasting the video's last frame (e.g. Daytona #3: video 8.396 s, audio 8.409 s, span 8.392 s). No
span is clamped by the video's ends on these clips. The tables are untouched: after `pba clips` every table equals the
A0 run's (only `run.json`, `report.html` and `clips/` change). The D-PUB videos are constant-rate AV1 whose video stream
starts with the container, so the offset is 0 there.

**By eye** (frames extracted from the final overlays in `runs/m7r1/final/<clip>/clips`, saved under
`runs/m7r1/explore`, never committed):
- Orlando #40 (mid-rally): rings and ids for A1, A2 and B2 (B1 is out of the picture there); A2 stands at the lens, so
  his id is over his ring (the first cut wrote it below the frame); a lob's trail; the panel `Pha 40 · Tỉ số 0-0-2`
  (the rally has no server in the table).
- Daytona #20 (mid-rally): the rings and ids sit under the four players, the trail follows a lob, and three landing marks
  match the minimap's crosses; the broadcast's scoreboard (top left) is clear.
- Daytona #3 after its end: the panel reads `Tỉ số 0-1-2 · đội A thắng`, as the table has it.
- Women #12 (mid-rally): the trail comes down onto its landing ring and rises from it. The near hitter has no ring: the
  players table has no row for her at that frame (she is at the lens), and the overlay shows the table.
- Women #5 (a trial render): the first version's panel (top centre) covered that broadcast's scoreboard, which is why it
  moved under the minimap. Its `2-2` against the broadcast's 3–4 is the table's own score (the known women's score
  carry).

**Review** (diff-reviewer, two passes before the commit; neither found anything blocking the D-PUB gates). Fixed after the
first pass:
- an ffmpeg failure ended `pba analyze` with a traceback and no report;
- a failed run left the old index pointing at deleted or partial files;
- overlays went stale after a reanalysis that kept the rally times (now the tables' digest);
- the trail's gap was counted in frames, and a run with a stride drew no ids;
- pipe and error handling: the encoder's stderr was dropped, `-shortest` could abort a run, and an ffmpeg message with
  non-ASCII text could not be decoded;
- tests that would pass with the drawing or the plain clip broken.

Fixed after the second pass:
- the seek ignored the video stream's own start;
- the digest hashed library-version metadata, so a pandas upgrade or QC's pandas 3 would have dropped every link;
- a run without a pinhole camera drew no rings or landing marks through its ground homography;
- `main()` had been widened to every RuntimeError (now a `ClipsError` caught only by the clips commands);
- a file a player holds open could mask ffmpeg's message;
- the evidence's scoreboard positions, duration explanation and by-eye frames.

Fixed after the docs review: a player at the lens had his ring but his id was written below the frame (Orlando #40's
A2). In the final clips the id goes over the ring on 7.7 / 5.9 / 4.0 % of the players rows of the clips' spans, in
47 / 40 / 21 rallies (`runs/m7r1/label_over.log`); the clips were cut again.

## Guards
- AC-4.1 (`test_score.py`): passes. Every test that passed before still passes, plus A0's three (`test_m6.py`).
- AC-4.7 and the D-PUB carry: unchanged, `test_m4.py` fails the same five tests with the same values (rally count 42/43,
  the winner test stopping at the pairing, two-bounce .889, finals [T, F, F], parity .167), as in round 3's log.
- D-PUB events, contacts, players, rallies, shots, ball byte-identical; players.parquet sha256 unchanged
  (`458ae1e7…`, `f764a1ce…`, `04a318c5…`).
- `pub_score` Daytona .878 / .879, winner 21 of 41; dev 173/216, 22/81, 13/52.
- Budgets: technique 773 / 800 lines, 14 / 14 keys; the clips' cap is proposed (Question 65). Women stage 75.8 s idle (≤ 132).

## Tests
- `ruff check .`, `ruff format --check .`: clean.
- Unit (`tests/unit`): 622 passed (603 + A0's 4 + the clips' 15; 891 s); the CLI acceptance files `test_m0.py`, `test_m1.py`, `test_m3.py` re-run on A's final code: 84 passed, 3 skipped (671 s).
- Acceptance (`-n 6 --dist loadfile`, 1,998 s): 329 passed, 5 failed (the carried `test_m4.py` set, values identical to
  round 3's log), 8 skipped.

## Questions (CURRENT › Questions 65–69)
- **65.** A cap for the clips code (483 lines, no key).
- **66.** Foot points from boxes cut by the frame's bottom edge (F-v2-25): 57 / 24 / 2 decided technique rows stand on
  them, Orlando #187's contact `flag` among them.
- **67.** Where contact_in_front's tan θ is read: the wrist's ray (built) or QC's truth's foot point (7 of 112 D-PUB rows
  differ).
- **68.** ready_position's "too deep" flags below the bound: 15 / 32 / 1.
- **69.** `rallies.clip_path` stays null (filling it would break the rallies guard).

## Not verified
- **QC's review.** QC has not looked at these verdicts, keyframes or overlays. The overlays I looked at by eye are the
  five listed above.
- **Browsers.** Not checked whether every browser honours the plain clips' edit list; one that ignores it shows the
  keyframe pre-roll, up to one GOP early.
- **Calibration-timeline path.** `run_camera`'s timeline branch (a run without a manual camera) is on no D-PUB clip. The
  reviewer ran it read-only on all three with their manual cameras masked: it completes (6.3 s on women, the reviewer's measurement, not saved) and gives the
  ground homography there. The rings and marks through a homography are unit-tested; no full clip was rendered that way.
- **Variable frame rate.** A variable rate is only warned about; the clips of such a video may sit frames off the
  analysis's frames (the reviewer measured 2 frames on a synthetic one; not saved). The D-PUB sources are constant-rate.
- **Linux and ffmpeg versions.** Not run on Linux. QC's ffmpeg on L may lack `-fps_mode`; the decoder uses
  `-vsync passthrough`, which ffmpeg 7.1 accepts as deprecated and older builds as current. Whether ffmpeg 8 still
  accepts `-vsync` is not checked. The clips need ffprobe for the video's start offset (without it they assume 0 and
  log it).
