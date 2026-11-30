"""M2a projection batching, review evidence and persisted automatic roster."""

import json

import cv2
import numpy as np
from synth_helpers import IMAGE_SIZE, make_stream

from pickleball_analysis import analyze_detections, load_config
from pickleball_analysis.calib.timeline import build_timeline
from pickleball_analysis.io.tables import empty_table
from pickleball_analysis.io.writers import write_match
from pickleball_analysis.report.identity import annotate_identity
from pickleball_analysis.track.candidates import candidate_frames, make_candidates


def four_players(n=60):
    paths = {str(i): [point] * n for i, point in enumerate([(1.5, 2), (4.5, 2), (1.5, 11), (4.5, 11)])}
    return make_stream(paths, n, 30.0)[0]


def test_batched_projections_preserve_individual_candidates():
    frames = four_players()
    cfg = load_config()
    timeline = build_timeline(frames, IMAGE_SIZE, cfg)
    for fd, batch in candidate_frames(frames, timeline, IMAGE_SIZE, cfg.players):
        single = make_candidates(fd.persons, timeline.at(fd.frame), IMAGE_SIZE, cfg.players)
        assert len(batch) == len(single)
        for a, b in zip(batch, single, strict=True):
            np.testing.assert_allclose([a.x, a.y, a.u, a.v], [b.x, b.y, b.u, b.v], rtol=0, atol=1e-12)
            np.testing.assert_allclose(a.cov, b.cov, rtol=0, atol=1e-12)
            assert a.box == b.box and a.can_start == b.can_start and a.cut == b.cut


def test_proposal_writes_usable_thumbnails_and_stable_metadata(tmp_path):
    source = tmp_path / "source.avi"
    writer = cv2.VideoWriter(str(source), cv2.VideoWriter_fourcc(*"MJPG"), 30, IMAGE_SIZE)
    assert writer.isOpened()
    frame = np.full((IMAGE_SIZE[1], IMAGE_SIZE[0], 3), 128, np.uint8)
    for _ in range(60):
        writer.write(frame)
    writer.release()
    match = analyze_detections(four_players(), 30, IMAGE_SIZE)
    match.info["video"] = str(source)
    write_match(match, tmp_path / "out")
    proposal = json.loads((tmp_path / "out/roster_proposal.json").read_text())
    assert proposal["proposed"] is True
    assert {e["player_id"] for e in proposal["entries"]} == {"A1", "A2", "B1", "B2"}
    for entry in proposal["entries"]:
        assert entry["frame"] == 0 and len(entry["box"]) == 4
        assert cv2.imread(str(tmp_path / "out" / entry["thumb"])).size > 0


def test_rally_confidence_combines_assignment_evidence_and_coverage():
    from types import SimpleNamespace

    from pickleball_analysis.types import Roster, RosterEntry

    rallies = empty_table("rallies")
    rallies.loc[0, ["rally_id", "t_start", "t_end"]] = [1, 0.0, 1.0]
    players = empty_table("players")
    tracker = SimpleNamespace(
        cfg=load_config(), proposal=Roster([RosterEntry("A1", 0)]), tracklets=[], ids={}, confidence={}
    )
    assert annotate_identity(rallies, players, tracker, 30) == [1]
    assert json.loads(rallies.loc[0, "identity_conf"]) == {"A1": 0.0}
    assert json.loads(rallies.loc[0, "review_flags"]) == ["low_identity_conf"]
