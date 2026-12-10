"""QC probe: complexity budget of the ball stage (ACCEPTANCE P6, re-set with M3 on 2026-11-11).

Counts the keys under `ball:`, `hits:` and `bounces:` in config/default.yaml (budget 28 from round 4, 24 before;
`ball:` <= 14) and the non-blank, non-comment lines of the ball/event code: pickleball_analysis/track/ball*.py,
pickleball_analysis/physics/, pickleball_analysis/events/{hits,bounces,contact}*.py (cap 1,350 for the whole of M3 from
round 5 — 1,200 until 2026-11-16, +150 for the contact evidence/typing of round 5 and nothing else; the 2-D tracker of
round 1 <= 350). From round 6 (2026-11-19): cap 1,500 (+150 for the pose evidence); the rally decoder events/rally*.py
<= 450 lines, `rally:` <= 6 keys, `pose:` <= 6 keys, counted apart. From round 8 (2026-11-20): the point segmentation
(events/point*.py) and the decoder (events/rally*.py) together <= 520 lines, `rally:` <= 8 keys (the round removes the
resume / pickup machinery of round 7). Exit code 1 when a budget is exceeded.

    python qc/probes/m3/keys.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
KEY_BUDGET, BALL_KEY_BUDGET = 28, 14  # 24 until 2026-11-13; +4 for the 3-D fit of round 4, nothing else
LINE_BUDGET, TRACK_LINE_BUDGET = (
    1750,
    350,
)  # 1200 until 2026-11-16, 1350 until 2026-11-19 (round 6: +150 for pose evidence), 1500 until 2026-11-25 (M4 Answer 41:
# events/shot_types*.py joins the group, +250, so the typing can reuse reconstruct's fits)
DECODER_LINES, RALLY_KEYS, POSE_KEYS = (
    560,
    12,
    6,
)  # round 8: events/{rally,point}*.py, `rally:`; 520 until 2026-11-25 (D25); R2 (D50): 12 keys (`rally.decoder` and
# the soft decoder's); the soft decoder's own files (events/soft*.py) carry no line budget (D48), the rules' files keep theirs
SCORER_LINES, SCORER_KEYS = (
    250,
    8,
)  # round 10 (DECISIONS D23): events/scorer*.py, `scorer:` keys; the model JSON is data, not code
OUTCOME_LINES, RULES_KEYS = (
    560,
    5,
)  # M4 round 2: events/outcome*.py (the point's end, winner, score inference), `rules:` keys; 450 / 4 until 2026-11-26
# (M5 round 3, DECISIONS D27: the out / net end from ground evidence and the inferred point's own formation); 520 until
# 2026-11-27 (M6 round 1, DECISIONS D28: Answer 52's ray bound for out ends)
TECHNIQUE_LINES, TECHNIQUE_KEYS = (
    800,
    15,
)  # 15 keys from 2026-11-28 (M7 round 3, DECISIONS D33, Answer 71: `technique.edge_cut_frac`); M6 (DECISIONS D28): technique/*.py, `technique:` keys (5 at M5's close); 700 / 8 until 2026-11-27 (M6 round 2,
# DECISIONS D29: Answer 57's five verdict thresholds to config; Answers 56 and F-v2-65's per-player body and range); 760 / 13
# until 2026-11-28 (M7 round 1 A0, DECISIONS D31: SPEC v2.18's depth_tan_min)
CLIPS_LINES = 600  # 500 until R2 (D50: a rally is a time range, rendering on demand); M7 round 1 (DECISIONS D32, Answer 65): report/clips.py + report/overlay.py, no config key
REPORT_LINES, REPORT_KEYS = (
    1300,
    6,
)  # M7 round 2 (D32): report/html.py + report/sections*.py; `report:` keys (min_n, targets, max_clips); 900 lines from
# M7 round 4 (D34: strengths, cards with bullet graphs, detail on demand, print; SPEC v2.21); 1,000 from after-M7 round 4
# (D39, SPEC v2.25: the owner's design; its style in report/report.css, capped below)
# R2 (D50): 1,300 lines / 6 keys (`report.trust_p`, the page that plays the state); the state player and the replay are
# new files (report/state*, report/replay*) without a budget. R2 also: `scorer:` 8 keys, the app 1,200 lines / 8 keys
REPORT_CSS_LINES = 600  # after M7 round 4 (D39): report/report.css (the fonts and cover.svg are assets, not counted)
TRENDS_LINES = 300  # M7 round 3 (DECISIONS D33): report/trends*.py (AC-7.3); its keys count with `report:`
PLAYER_LINES = (
    300  # after M7 round 2 (DECISIONS D37, SPEC v2.23): report/player.py + report/player.js / .css ("Xem lỗi")
)
SHARE_LINES, SHARE_KEYS = (
    320,
    3,
)  # after M7 round 2 (D37), 320 in round 3 (D38, Answer 85 b): report/share.py; `share:` keys
APP_LINES, APP_KEYS = (
    1200,
    8,
)  # after M7 round 3 (D38, SPEC v2.24): pickleball_analysis/app/ (.py .js .html .css); `app:` keys; 800 from round 4 (D39);
# 840 from M8 round 1 (D41, Answer 98: the cookie's lifetime and the 403 page)
DOCTOR_LINES = (
    250  # 150 until R2 (D50: the device preset and the registry); after M7 round 3 (D38): pickleball_analysis/doctor.py
)
INGEST_LINES, INGEST_KEYS = (
    400,
    12,
)  # M8 round 1 (D41, SPEC v2.27): pickleball_analysis/ingest*.py; `ingest:` keys (the checks' limits)
BENCH_LINES = 250  # M8 round 2 (D44, SPEC v2.28): pickleball_analysis/bench*.py
JOB_LINES = 450  # 300 until R2 (D50: the package step, the private link's window); M8 round 1 (D41, SPEC v2.27): pickleball_analysis/job*.py + report/printpdf*.py (the job, the PDF)
OVERLAY_KEYS = 4  # 2 until R2 (D50); after M7 round 2 (D37, Answer 83 b): `overlay:` keys (trail_max_gap_frames, trail_max_jump_px)


def count_keys(d) -> int:
    """A scalar = 1. A list of <= 2 numbers = 1 (a mean/sigma or a range is one concept); longer lists count per element."""
    if isinstance(d, dict):
        return sum(count_keys(v) for v in d.values())
    if isinstance(d, (list, tuple)):
        return 1 if len(d) <= 2 else len(d)
    return 1


def code_lines(p: Path) -> int:
    return sum(1 for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.strip().startswith("#"))


def main() -> int:
    cfg = yaml.safe_load((ROOT / "config" / "default.yaml").read_text(encoding="utf-8"))
    keys = {k: count_keys(cfg.get(k, {})) for k in ("ball", "hits", "bounces")}
    pkg = ROOT / "pickleball_analysis"
    track = sorted((pkg / "track").glob("ball*.py"))
    rest = sorted((pkg / "physics").glob("*.py")) if (pkg / "physics").is_dir() else []
    rest += sorted((pkg / "events").glob("hits*.py")) + sorted((pkg / "events").glob("bounces*.py"))
    rest += sorted((pkg / "events").glob("contact*.py"))
    rest += sorted((pkg / "events").glob("shot_types*.py"))  # M4 Answer 41
    n_track = sum(code_lines(p) for p in track)
    n_all = n_track + sum(code_lines(p) for p in rest if p.name != "__init__.py")
    print(f"keys: {keys} = {sum(keys.values())} (budget {KEY_BUDGET}; ball <= {BALL_KEY_BUDGET})")
    print(f"2-D tracker lines (track/ball*.py) = {n_track} (cap {TRACK_LINE_BUDGET})")
    print(f"ball + event code lines = {n_all} (cap {LINE_BUDGET})")
    for p in track + rest:
        print(f"  {p.relative_to(pkg)!s:28s} {code_lines(p)}")
    decoder = sorted((pkg / "events").glob("rally*.py")) + sorted((pkg / "events").glob("point*.py"))
    n_dec = sum(code_lines(p) for p in decoder)
    k_rally, k_pose = count_keys(cfg.get("rally", {})), count_keys(cfg.get("pose", {}))
    print(
        f"point segmentation + rally decoder lines (events/rally*.py + point*.py) = {n_dec} (cap {DECODER_LINES}); rally keys {k_rally} (<= {RALLY_KEYS}); pose keys {k_pose} (<= {POSE_KEYS})"
    )
    n_sc = sum(code_lines(p) for p in sorted((pkg / "events").glob("scorer*.py")))
    k_sc = count_keys(cfg.get("scorer", {}))
    print(
        f"contact scorer lines (events/scorer*.py) = {n_sc} (cap {SCORER_LINES}); scorer keys {k_sc} (<= {SCORER_KEYS})"
    )
    n_out = sum(code_lines(p) for p in sorted((pkg / "events").glob("outcome*.py")))
    k_rules = count_keys(cfg.get("rules", {}))
    print(f"outcome lines (events/outcome*.py) = {n_out} (cap {OUTCOME_LINES}); rules keys {k_rules} (<= {RULES_KEYS})")
    n_tech = sum(code_lines(p) for p in sorted((pkg / "technique").glob("*.py")))
    k_tech = count_keys(cfg.get("technique", {}))
    print(
        f"technique lines (technique/*.py) = {n_tech} (cap {TECHNIQUE_LINES}); technique keys {k_tech} (<= {TECHNIQUE_KEYS})"
    )
    rep = pkg / "report"
    n_clips = sum(code_lines(p) for p in (rep / "clips.py", rep / "overlay.py") if p.exists())
    n_rep = sum(code_lines(p) for p in [rep / "html.py", *sorted(rep.glob("sections*.py"))] if p.exists())
    rcfg = cfg.get("report", {})  # `targets` is one table (one key), its rows are data
    k_rep = count_keys({k: v for k, v in rcfg.items() if k != "targets"}) + ("targets" in rcfg)
    print(f"clips lines (report/clips.py + overlay.py) = {n_clips} (cap {CLIPS_LINES})")
    n_trends = sum(code_lines(p) for p in sorted(rep.glob("trends*.py")))
    print(f"trends lines (report/trends*.py) = {n_trends} (cap {TRENDS_LINES})")
    n_player = sum(code_lines(p) for p in (rep / "player.py", rep / "player.js", rep / "player.css") if p.exists())
    n_share = code_lines(rep / "share.py") if (rep / "share.py").exists() else 0
    k_share, k_ov = count_keys(cfg.get("share", {})), count_keys(cfg.get("overlay", {}))
    app_dir, doctor = pkg / "app", pkg / "doctor.py"
    n_app = (
        sum(code_lines(p) for p in sorted(app_dir.glob("*")) if p.suffix in (".py", ".js", ".html", ".css"))
        if app_dir.is_dir()
        else 0
    )
    n_doctor = code_lines(doctor) if doctor.exists() else 0
    k_app = count_keys(cfg.get("app", {}))
    print(
        f"app lines (app/ .py .js .html .css) = {n_app} (cap {APP_LINES}); app keys {k_app} (<= {APP_KEYS}); doctor lines {n_doctor} (cap {DOCTOR_LINES})"
    )
    print(f"player lines (report/player.py + .js + .css) = {n_player} (cap {PLAYER_LINES})")
    print(
        f"share lines (report/share.py) = {n_share} (cap {SHARE_LINES}); share keys {k_share} (<= {SHARE_KEYS}); overlay keys {k_ov} (<= {OVERLAY_KEYS})"
    )
    print(
        f"report lines (report/html.py + sections*.py) = {n_rep} (cap {REPORT_LINES}); report keys {k_rep} (<= {REPORT_KEYS})"
    )
    n_ing = sum(code_lines(p) for p in sorted(pkg.glob("ingest*.py")))
    n_job = sum(code_lines(p) for p in [*sorted(pkg.glob("job*.py")), *sorted(rep.glob("printpdf*.py"))])
    k_ing = count_keys(cfg.get("ingest", {}))
    n_bench = sum(code_lines(p) for p in sorted(pkg.glob("bench*.py")))
    print(f"bench lines (bench*.py) = {n_bench} (cap {BENCH_LINES})")
    print(f"ingest lines (ingest*.py) = {n_ing} (cap {INGEST_LINES}); ingest keys {k_ing} (<= {INGEST_KEYS})")
    print(f"job + pdf lines (job*.py + report/printpdf*.py) = {n_job} (cap {JOB_LINES})")
    css = rep / "report.css"
    n_css = code_lines(css) if css.exists() else 0
    print(f"report css lines (report/report.css) = {n_css} (cap {REPORT_CSS_LINES})")
    ok = (
        n_bench <= BENCH_LINES
        and n_ing <= INGEST_LINES
        and k_ing <= INGEST_KEYS
        and n_job <= JOB_LINES
        and n_clips <= CLIPS_LINES
        and n_player <= PLAYER_LINES
        and n_share <= SHARE_LINES
        and k_share <= SHARE_KEYS
        and k_ov <= OVERLAY_KEYS
        and n_app <= APP_LINES
        and k_app <= APP_KEYS
        and n_doctor <= DOCTOR_LINES
        and n_trends <= TRENDS_LINES
        and n_rep <= REPORT_LINES
        and n_css <= REPORT_CSS_LINES
        and k_rep <= REPORT_KEYS
        and n_tech <= TECHNIQUE_LINES
        and k_tech <= TECHNIQUE_KEYS
        and n_dec <= DECODER_LINES
        and n_out <= OUTCOME_LINES
        and k_rules <= RULES_KEYS
        and n_sc <= SCORER_LINES
        and k_sc <= SCORER_KEYS
        and k_rally <= RALLY_KEYS
        and k_pose <= POSE_KEYS
        and sum(keys.values()) <= KEY_BUDGET
        and keys["ball"] <= BALL_KEY_BUDGET
        and n_track <= TRACK_LINE_BUDGET
        and n_all <= LINE_BUDGET
    )
    print("OK" if ok else "OVER BUDGET")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
