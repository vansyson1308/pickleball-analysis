"""M2b: saved-input replay, exact edits, hard re-tags, and offline review assets."""

import json
import re

import pandas as pd
import pytest
from synth_helpers import IMAGE_SIZE, make_stream

from pickleball_analysis import analyze_detections
from pickleball_analysis.cli import main
from pickleball_analysis.io.detections import save_detections
from pickleball_analysis.io.roster import load_corrections, load_roster, roster_dict, validate_corrections
from pickleball_analysis.io.writers import read_table, write_json
from pickleball_analysis.types import MatchMeta, Roster, RosterEntry


def scene():
    paths = {str(i): [point] * 90 for i, point in enumerate([(1.5, 2), (4.5, 2), (1.5, 11), (4.5, 11)])}
    frames, _ = make_stream(paths, 90, 30.0, shuffle_seed=None)
    roster = Roster(
        [RosterEntry(pid, 0, box) for pid, box in zip(["A1", "A2", "B1", "B2"], frames[0].persons, strict=True)]
    )
    return frames, roster


def test_roster_and_corrections_load_download_schema(tmp_path):
    frames, roster = scene()
    roster.entries[0].name, roster.entries[0].handedness = "Sơn", "left"
    value = {**roster_dict(roster), "proposed": True, "video": "source.mp4"}
    value["entries"][0]["thumb"] = "roster/entry-0.jpg"
    path = write_json(value, tmp_path / "roster.json")
    loaded = load_roster(path)
    assert loaded.entries[0].name == "Sơn" and loaded.entries[0].handedness == "left"
    assert loaded.entries[0].box.foot == frames[0].persons[0].foot
    ops = [{"op": "unknown", "player_id": "A1", "t0": 1, "t1": 2}]
    assert load_corrections(write_json({"schema_version": "1.0", "ops": ops}, tmp_path / "ops.json")) == ops


@pytest.mark.parametrize(
    "ops",
    [
        [{"op": "swap", "ids": ["A1", "B1"], "t0": 0, "t1": 1}],
        [{"op": "unknown", "player_id": "A1", "t0": 2, "t1": 1}],
        [{"op": "unknown", "player_id": "A1", "t0": 0, "t1": float("nan")}],
        [{"op": "tag", "player_id": "A1", "frame": 3, "box": [0, 0, 0, 10]}],
        [{"op": "other"}],
        [{"op": "score", "rally_id": 1, "score_after": None}],
        [{"op": "unknown", "player_id": "A1", "t0": "1", "t1": 2}],
    ],
)
def test_invalid_edits_are_rejected_before_tracking(ops):
    with pytest.raises(ValueError):
        validate_corrections(ops)


def test_tag_reanchors_from_its_frame_and_preserves_every_prefix_byte():
    frames, roster = scene()
    base = analyze_detections(frames, 30, IMAGE_SIZE, match_meta=MatchMeta(roster=roster))
    box = frames[30].persons[1]
    op = {"op": "tag", "player_id": "A1", "frame": 30, "box": [box.x1, box.y1, box.x2, box.y2]}
    changed = analyze_detections(frames, 30, IMAGE_SIZE, match_meta=MatchMeta(roster=roster), corrections=[op])
    assert (
        base.players[base.players.frame < 30].to_csv(index=False).encode()
        == changed.players[changed.players.frame < 30].to_csv(index=False).encode()
    )
    rows = changed.players[(changed.players.frame >= 30) & (changed.players.player_id == "A1")]
    assert len(rows) >= 55 and (rows.x - 4.5).abs().max() < 0.1
    pd.testing.assert_frame_equal(
        base.players,
        analyze_detections(frames, 30, IMAGE_SIZE, match_meta=MatchMeta(roster=roster)).players,
        check_exact=True,
    )


def test_unmatched_tag_is_ignored_with_a_warning():
    frames, roster = scene()
    base = analyze_detections(frames, 30, IMAGE_SIZE, match_meta=MatchMeta(roster=roster))
    changed = analyze_detections(
        frames,
        30,
        IMAGE_SIZE,
        match_meta=MatchMeta(roster=roster),
        corrections=[{"op": "tag", "player_id": "A1", "frame": 30, "box": [-100, -100, -90, -90]}],
    )
    pd.testing.assert_frame_equal(base.players, changed.players, check_exact=True)
    assert changed.metrics["tracking"]["warnings"][-1]["reason"] == "roster entry unmatched"


def test_repeated_confirmation_does_not_break_an_existing_trajectory():
    frames, roster = scene()
    base = analyze_detections(frames, 30, IMAGE_SIZE, match_meta=MatchMeta(roster=roster))
    repeated = Roster([*roster.entries, RosterEntry("A1", 30, frames[30].persons[0])])
    confirmed = analyze_detections(frames, 30, IMAGE_SIZE, match_meta=MatchMeta(roster=repeated))
    pd.testing.assert_frame_equal(base.players, confirmed.players, check_exact=True)
    assert confirmed.metrics["tracking"]["invariants"]["I1_speed"] == 0


def test_manual_rally_and_score_leave_player_rows_exact():
    from pickleball_analysis.pipeline import apply_corrections

    players = pd.DataFrame({"frame": [0, 1], "t": [0.0, 0.1], "player_id": ["A1", "A1"], "x": [1.234, 2.345]})
    rallies = pd.DataFrame(
        {"rally_id": [1], "t_start": [0.0], "t_end": [1.0], "winner_team": [None], "score_after": [None]}
    )
    ops = [
        {"op": "rally", "rally_id": 1, "t_start": 0.1, "t_end": 0.8, "winner_team": "B"},
        {"op": "score", "rally_id": 1, "score_after": [2, 3]},
    ]
    validate_corrections(ops)
    changed = apply_corrections(players, ops, rallies=rallies)
    assert players.to_csv(index=False).encode() == changed.to_csv(index=False).encode()
    assert rallies.iloc[0].t_start == 0.1 and rallies.iloc[0].winner_team == "B"
    assert json.loads(rallies.iloc[0].score_after) == [2, 3]


def test_analyze_cli_passes_confirmed_roster_and_corrections(tmp_path, monkeypatch):
    from types import SimpleNamespace

    _, roster = scene()
    received = {}

    def analyze(video, out, cfg, meta, **kwargs):
        received.update(meta=meta, **kwargs)
        return SimpleNamespace(info={})

    monkeypatch.setattr("pickleball_analysis.pipeline.analyze_video", analyze)
    roster_path = write_json(roster_dict(roster), tmp_path / "roster.json")
    ops = [{"op": "unknown", "player_id": "A1", "t0": 1, "t1": 2}]
    correction_path = write_json(ops, tmp_path / "corrections.json")
    assert (
        main(
            [
                "analyze",
                "source.mp4",
                "--out",
                str(tmp_path),
                "--roster",
                str(roster_path),
                "--corrections",
                str(correction_path),
                "--no-report",
            ]
        )
        == 0
    )
    assert roster_dict(received["meta"].roster) == roster_dict(roster) and received["corrections"] == ops


def test_cli_confirm_reanalyze_keeps_edits_and_writes_offline_page(tmp_path, capsys):
    frames, roster = scene()
    save_detections(frames, tmp_path / "detections.jsonl.gz")
    write_json({"fps_source": 30, "image_size": IMAGE_SIZE, "video": "missing.mp4"}, tmp_path / "run.json")
    roster_path = write_json(roster_dict(roster), tmp_path / "confirmed.json")
    assert main(["reanalyze", str(tmp_path), "--roster", str(roster_path)]) == 0
    before = read_table(tmp_path, "players")
    proposal = json.loads((tmp_path / "roster_proposal.json").read_text())
    assert proposal["proposed"] is False
    ops = [
        {"op": "swap", "ids": ["A1", "A2"], "t0": 1, "t1": 2},
        {"op": "unknown", "player_id": "A1", "t0": 1.5, "t1": 2},
    ]
    correction_path = write_json({"schema_version": "1.0", "ops": ops}, tmp_path / "edits.json")
    capsys.readouterr()
    assert main(["reanalyze", str(tmp_path), "--corrections", str(correction_path)]) == 0
    output = capsys.readouterr().out
    assert "op 1 swap: rows added=0, removed=0, relabelled=60" in output
    assert "op 2 unknown: rows added=0, removed=15, relabelled=0" in output
    changed = read_table(tmp_path, "players")

    def outside(df):
        return df[(df.t < 1) | (df.t >= 2)].to_csv(index=False).encode()

    assert outside(before) == outside(changed)
    assert not ((changed.player_id == "A1") & (changed.t >= 1.5) & (changed.t < 2)).any()
    first = (tmp_path / "players.parquet").read_bytes()
    assert main(["reanalyze", str(tmp_path)]) == 0
    assert (tmp_path / "players.parquet").read_bytes() == first
    assert main(["review", str(tmp_path), "--no-open"]) == 0
    html = (tmp_path / "review/index.html").read_text(encoding="utf-8")
    data = json.loads(re.search(r'<script id="review-data" type="application/json">(.*?)</script>', html, re.S)[1])
    assert data["corrections"] == ops and len(data["proposal"]["entries"]) == 4
    assert 'lang="vi"' in html and not re.search(r'(?:src|href)=["\']https?://', html)


def test_three_tags_share_one_corrected_solve_and_one_tracklet_build(monkeypatch):
    from pickleball_analysis import pipeline
    from pickleball_analysis.track.tracklets import TrackletBuilder

    frames, roster = scene()
    solves, updates = [], []
    original_solve, original_update = pipeline.track_players, TrackletBuilder.update

    def solve(*args, **kwargs):
        solves.append(args[3])
        return original_solve(*args, **kwargs)

    def update(self, frame, *args):
        updates.append(frame)
        return original_update(self, frame, *args)

    monkeypatch.setattr(pipeline, "track_players", solve)
    monkeypatch.setattr(TrackletBuilder, "update", update)
    tags = []
    for frame in (20, 40, 60):
        b = frames[frame].persons[1]
        tags.append(dict(op="tag", player_id="A1", frame=frame, box=[b.x1, b.y1, b.x2, b.y2]))
    out = analyze_detections(frames, 30, IMAGE_SIZE, match_meta=MatchMeta(roster=roster), corrections=tags)
    assert len(solves) == 2 and len(solves[1].entries) == 7
    assert updates == list(range(90))
    assert len(out.metrics["tracking"]["corrections"]) == 3
    base = analyze_detections(frames, 30, IMAGE_SIZE, match_meta=MatchMeta(roster=roster))
    assert base.players[base.players.frame < 20].to_csv(index=False) == out.players[out.players.frame < 20].to_csv(
        index=False
    )


def test_redundant_tag_reports_zero_rows_and_a_warning():
    frames, roster = scene()
    b = frames[0].persons[0]
    tag = dict(op="tag", player_id="A1", frame=0, box=[b.x1, b.y1, b.x2, b.y2])
    out = analyze_detections(frames, 30, IMAGE_SIZE, match_meta=MatchMeta(roster=roster), corrections=[tag])
    report = out.metrics["tracking"]["corrections"][0]
    assert [report[k] for k in ("added", "removed", "relabelled", "updated")] == [0, 0, 0, 0]
    assert report["warning"] == "tag changed no rows"
    assert out.metrics["tracking"]["warnings"][-1]["reason"] == "tag changed no rows"


def test_tag_delta_counts_relabels_without_double_counting_add_remove():
    from pickleball_analysis.pipeline import tag_row_changes

    before = pd.DataFrame(
        dict(frame=[0, 1, 2], u=[1.0, 2.0, 3.0], v=[4.0, 5.0, 6.0], player_id=["A1"] * 3, x=[1.0, 2.0, float("nan")])
    )
    after = before.copy()
    after.loc[0, "player_id"] = "A2"
    after.loc[1, "x"] = 2.5
    assert tag_row_changes(before, after, "A1") == dict(added=0, removed=0, relabelled=1, updated=1)


def test_cli_reanalyze_takes_the_match_format_from_the_config(tmp_path):
    frames, _ = scene()
    save_detections(frames, tmp_path / "detections.jsonl.gz")
    write_json({"fps_source": 30, "image_size": IMAGE_SIZE, "video": "missing.mp4"}, tmp_path / "run.json")
    (tmp_path / "rally.yaml").write_text("score:\n  scoring: rally\n  game_to: 21\n  win_by: 1\n", encoding="utf-8")
    assert main(["reanalyze", str(tmp_path), "--config", str(tmp_path / "rally.yaml")]) == 0
    meta = json.loads((tmp_path / "run.json").read_text(encoding="utf-8"))["match_meta"]
    assert meta["scoring"] == "rally" and meta["game_to"] == 21
