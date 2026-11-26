"""The learned contact scorer (ACCEPTANCE M3 round 10, DECISIONS D23): features, the two model formats, the decoder's
emission costs, the shipped model, and the training tool's corpus rules and fitters."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pickleball_analysis import load_config
from pickleball_analysis.config import REPO_ROOT
from pickleball_analysis.events import scorer
from pickleball_analysis.types import Box, FrameDetections

TOOL = REPO_ROOT / "tools" / "train_contact_scorer.py"


def _tool():
    spec = importlib.util.spec_from_file_location("train_contact_scorer", TOOL)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _rows(*cands) -> pd.DataFrame:
    return pd.DataFrame(
        [
            dict(t=t, kind=kind, conf=0.5, evidence=json.dumps(ev), frame=int(t * 60), u=0.0, v=0.0)
            for t, kind, ev in cands
        ]
    )


def _players(t_end: float) -> pd.DataFrame:
    rows = [
        dict(frame=f, t=f / 60, player_id=p, team=p[0], x=x, y=y, speed=s)
        for f in range(0, int(t_end * 60), 6)
        for p, x, y, s in (("A1", 1.5, 3.0, 2.0), ("A2", 4.5, 3.0, 2.0), ("B1", 1.5, 10.0, 0.1), ("B2", 4.5, 10.0, 0.1))
    ]
    return pd.DataFrame(rows)


def test_features_follow_the_names_and_flag_missing_evidence():
    cfg = load_config()
    full = dict(pose_wrist_fl=0.5, pose_beyond_fl=-0.2, pose_wrist_speed=12.0, ground_m=[2.0, 15.0], ground_sigma_m=0.05,
                height_m=1.0, player_side=0, next_bounce_side=1)  # fmt: skip
    x = scorer.features(_rows((1.0, "paddle", full), (1.5, "floor", {}), (4.0, "none", {})), _players(5.0), cfg)
    assert x.shape == (3, len(scorer.FEATURES))
    f = {name: x[:, i] for i, name in enumerate(scorer.FEATURES)}
    assert f["kind_paddle"].tolist() == [1, 0, 0] and f["kind_floor"].tolist() == [0, 1, 0]
    assert f["pose_missing"].tolist() == [0, 1, 1] and np.isnan(f["wrist_fl"][1])
    assert f["beyond_fl"][0] < 0  # a signed log: the ball inside the reach stays negative
    assert f["beyond_line"][0] == pytest.approx(15.0 - 13.4112, abs=1e-3)  # beyond the far baseline
    assert f["next_other_side"][0] == 1 and f["next_same_side"][0] == 0
    assert f["depth_missing"].tolist() == [0, 1, 1]
    assert f["ball_missing"].tolist() == [1, 1, 1]  # no ball table: the ball speed is unknown, not slow
    assert f["in_setup"].tolist() == [0, 0, 0]  # no serve setup in this script


def test_the_players_after_a_contact_never_score_it():
    # Question 15: the players' motion after a contact prices going on past it in the decoder, never the contact. The
    # scorer reads neither the players' motion nor the candidate layer's timing: both describe the tracker and the
    # candidate layer more than the play, and they do not carry over to another source (the simulator, round 10)
    assert not {"relaxed", "players_speed", "players_still", "gap_prev", "density"} & set(scorer.FEATURES)
    cfg, rows = load_config(), _rows((2.0, "paddle", {}))
    still = _players(4.0)
    later = still.assign(speed=np.where(still.t > 2.0, 5.0, still.speed))
    assert np.array_equal(scorer.features(rows, still, cfg), scorer.features(rows, later, cfg), equal_nan=True)


def _lr(d: int) -> dict:
    zeros = [0.0] * d
    return dict(features=list(scorer.FEATURES), caps=scorer.CAPS, impute=zeros, mean=zeros, scale=[1.0] * d,
                type=dict(coef=[[0.0] * d, [0.0] * d, [0.0] * d], intercept=[np.log(6.0), 0.0, 0.0]),
                play=dict(coef=zeros, intercept=np.log(4.0)))  # fmt: skip


def test_probabilities_of_both_model_formats():
    d = len(scorer.FEATURES)
    x = np.zeros((2, d))
    x[1, 0] = np.nan  # imputed with the training median
    p_type, p_play = scorer.probabilities(_lr(d), x)
    assert np.allclose(p_type, [[0.75, 0.125, 0.125]] * 2) and np.allclose(p_play, 0.8)
    stump = [0, 0.5, [-1, 0.0, -1.0, -1.0], [-1, 0.0, 1.0, 1.0]]  # feature 0 at or below 0.5: -1, above: +1
    deep = [0, 0.5, [1, 0.0, -2.0, 2.0], [-1, 0.0, 0.0, 0.0]]  # a second split on feature 1 below the first
    head = dict(base=0.0, rate=0.5, trees=[stump, deep])
    trees = {**_lr(d), "type": dict(heads=[head, head, head]), "play": head}
    z = np.zeros((3, d))
    z[1, 0], z[2, 1] = 1.0, 1.0
    assert np.allclose(scorer.boosted(head, z), [-0.5 - 1.0, 0.5, -0.5 + 1.0])
    p_type, p_play = scorer.probabilities(trees, z)
    assert np.allclose(p_type, 1 / 3) and np.allclose(p_play, 1 / (1 + np.exp([1.5, -0.5, -0.5])))


def test_emission_costs_put_in_play_on_the_state_and_the_type_on_the_label():
    p_type = np.array([[0.8, 0.1, 0.1], [0.1, 0.1, 0.8]])
    costs = scorer.costs_from(p_type, np.array([0.9, 0.9]))
    # columns: none in a live rally, hit, bounce; none in dead time is 0
    assert costs[0, 1] < 0 < costs[0, 0]  # a likely in-play hit: taking it beats dead time, skipping it costs
    assert costs[1, 0] < costs[1, 1]  # a likely non-contact: skipped in play rather than hit
    assert np.allclose(scorer.costs_from(p_type, np.array([0.1, 0.1]))[:, 1], costs[:, 1] + 2 * np.log(9))  # dead time
    assert np.allclose(scorer.costs_from(p_type, np.array([0.9, 0.9]), -np.log(9)), costs + np.log(9))  # the prior


def test_the_shipped_model_loads_and_fits_the_budget(tmp_path):
    cfg = load_config()
    path = Path(scorer.__file__).resolve().parent / cfg.scorer.model
    model = scorer.load(cfg)
    assert path.stat().st_size <= 200_000 and model["trained_on"] == ["pirates-daytona", "pirates-orlando-men"]
    assert model["caps"] == scorer.CAPS and len(model["inputs"]) == 8 and model["corpus_sha"]
    assert set(model["transitions"]) == {*scorer.TRANSITIONS, "prior"} and model["config"] == scorer.config_values(cfg)
    assert all(0.0 <= v <= 12.0 for v in scorer.transition_costs(model))  # the fit's bounds
    other = {**model["config"], "rally.lost_ball_s": model["config"]["rally.lost_ball_s"] + 1.0}
    changes = (
        ("features", {"features": model["features"][:-1]}),
        ("caps", {"caps": {}}),
        ("config", {"config": other}),
    )
    changes += (("transitions", {"transitions": {"miss": 1.0}}), ("exempt", {"config_exempt": ["rally.lost_ball_s"]}))
    for name, change in changes:
        bad = tmp_path / f"other_{name}.json"
        bad.write_text(json.dumps({**model, **change}), encoding="utf-8")
        with pytest.raises(ValueError):
            scorer.load(load_config(overrides={"scorer": {"model": str(bad)}}))


def test_corpus_rules_read_the_verdicts_and_notes():
    t = _tool()
    assert t.labelled("hit", "correct", False, "") == ("paddle", 1, "verdict")
    assert t.labelled("bounce", "true", True, "pre-serve dribble bounce") == ("floor", 0, "verdict")
    assert t.labelled("hit", "false", False, "floor bounce at the far kitchen typed hit A2")[:2] == ("floor", 1)
    assert t.labelled("hit", "false", False, "ring in mid-flight over the net")[:2] == ("none", 1)  # in play
    assert t.labelled("hit", "false", False, "ring with no ball, no contact")[:2] == ("none", None)  # play not shown
    for note in ("ball in the server's hand before the serve", "dead-time handling by B2", "dead ball at A2's feet"):
        assert any(w in note for w in t.DEAD_WORDS), note  # dead time, not play
    assert t.labelled("bounce", "false", False, "the near player's paddle contact typed bounce")[0] == "paddle"
    assert t.labelled("hit", "false", False, "ball in the hand (released for a drop serve)")[0] == "none"
    # negations first: "no paddle contact" and "net tape" are no paddle contact
    assert t.true_type("ball in the hand (released for a drop serve, tossed or caught), no paddle contact") == "none"
    assert t.true_type("ball at the net tape, A1 standing (no contact)") == "none"
    assert t.true_type("dead time: vertical paddle taps at the far baseline") == "paddle"
    assert t.true_type("rolling ball scooped up with the paddle (paddle contact, dead ball: counts)") == "paddle"
    assert t.labelled("hit", "false", True, "dead time: A2 scoops the ball off the floor")[:2] == ("paddle", 0)
    assert t.true_type("the contact is unclear") is None


def test_matching_fills_open_labels_and_a_window_labels_play_between_its_contacts():
    t = _tool()
    contacts = pd.DataFrame(dict(frame=[100, 130, 160, 190, 260]))
    window = dict(clip="c", where="inside", start=90, end=270, found_hits=[100], missed_bounces=[190],
                  false_emissions=[160], unclear=0)  # fmt: skip
    items = t.window_items(window, "builder:r9")
    labels = {
        f: (i["type"], i["play"]) for f, i in ((int(contacts.frame[j]), i) for j, i in t.match(items, contacts)[0])
    }
    # contacts of play, a false ring and an unlisted candidate between them: in play; after the last contact: unknown
    assert labels == {100: ("paddle", 1), 190: ("floor", 1), 160: ("none", 1), 130: ("none", 1), 260: ("none", None)}
    base = dict(clip="c", source="qc", rule="note", window=None)
    first, second = dict(base, frame=100, type=None, play=None), dict(base, frame=101, type="none", play=1)
    pairs, stats = t.match([first, dict(base, frame=99, type="paddle", play=None), second], contacts)
    assert [(i, p["type"], p["play"]) for i, p in pairs] == [(0, "paddle", 1)]  # later items fill an open label
    assert stats["unlabelled"] == 1 and stats["duplicate"] == 1 and stats["disagree"] == 1  # "none" vs "paddle"
    one = t.window_items(dict(window, found_hits=[], missed_bounces=[190]), "builder:r9")  # one contact: no span
    assert {i["frame"]: i["play"] for i in one if i["window"] is None} == {190: 1, 160: None}
    outside = t.window_items(dict(window, where="outside"), "builder:r9")
    assert [(i["window"], i["play"]) for i in outside] == [((90, 270), 0)]  # judged dead time: every candidate dead


def test_the_fitters_learn_a_separable_rule_deterministically():
    t, rng = _tool(), np.random.default_rng(0)
    x = rng.normal(size=(200, 3))
    y = (x[:, 0] > 0).astype(int)
    w = np.ones(200)
    coef, bias = t.fit(x, y, w, 1, 0.1)
    assert ((t.predict(coef, bias, x, 1) > 0.5) == y).mean() > 0.95 and coef[0, 0] > abs(coef[0, 1])
    head = t.boost(x, y.astype(float), w, 20)
    assert ((scorer.boosted(head, x) > 0) == y).mean() > 0.95
    assert t.boost(x, y.astype(float), w, 20) == head  # deterministic
    # thresholds sit between data values: the model written to JSON (9 significant digits) predicts the same
    discrete = np.round(x, 1) / 3.0  # many ties with long decimals, as standardised flags and counts have
    head = t.boost(discrete, y.astype(float), w, 20)
    assert np.array_equal(scorer.boosted(t.rounded(head), discrete), scorer.boosted(head, discrete)) or np.allclose(
        scorer.boosted(t.rounded(head), discrete), scorer.boosted(head, discrete), atol=1e-6
    )


def _seen(t0, t1, px_per_s, height=200.0):
    """Detected ball rows at 60 fps moving `px_per_s` pixels per second along u, and a detection stream with one person
    box `height` pixels tall at the ball."""
    frames = np.arange(int(round(t0 * 60)), int(round(t1 * 60)))
    t = frames / 60
    ball = pd.DataFrame(dict(frame=frames, t=t, u=100.0 + px_per_s * (t - t0), v=300.0, source="det"))
    stream = [
        FrameDetections(int(f), float(f / 60), None, [Box(u - 20.0, 300.0, u + 20.0, 300.0 + height, 0.9)], [], [])
        for f, u in zip(frames, ball.u, strict=True)
    ]
    return ball, stream


def test_ball_speed_reads_the_image_speed_in_person_heights():
    cfg = load_config()
    fast, slow = _seen(0.0, 5.0, 800.0), _seen(20.0, 25.0, 100.0)  # 4 and 0.5 heights per second
    ball, stream = pd.concat([fast[0], slow[0]]), fast[1] + slow[1]
    speed = scorer.ball_speed(ball, stream, np.array([2.0, 22.0, 40.0]), cfg)
    assert np.allclose(speed[:2], [4.0, 0.5]) and np.isnan(speed[2])  # unseen: unknown
    near = _seen(0.0, 5.0, 1600.0, height=400.0)  # depth-free: the same motion seen twice as large reads the same
    assert np.allclose(scorer.ball_speed(near[0], near[1], np.array([2.0]), cfg), 4.0)
    assert np.isnan(scorer.ball_speed(ball, None, np.array([2.0]), cfg)).all()  # no detection stream
    assert np.isnan(scorer.ball_speed(ball.assign(source="interp"), stream, np.array([2.0]), cfg)).all()
    empty = [FrameDetections(fd.frame, fd.t, None, [], [], []) for fd in fast[1]]  # no person box to scale by
    assert np.isnan(scorer.ball_speed(fast[0], empty, np.array([2.0]), cfg)).all()


def test_the_turn_is_in_person_heights_and_an_empty_clip_has_no_rows():
    cfg = load_config()
    rows = _rows((1.0, "paddle", dict(dv_px_s=800.0))).assign(u=100.0, v=300.0)
    box = [Box(80.0, 300.0, 120.0, 500.0, 0.9)]  # 200 px tall
    stream = [FrameDetections(60, 1.0, None, box, [], [])]
    i = scorer.FEATURES.index("turn")
    assert scorer.features(rows, _players(2.0), cfg, None, stream)[0, i] == pytest.approx(np.log1p(4.0))
    assert np.isnan(scorer.features(rows, _players(2.0), cfg)[0, i])  # no box to scale by: missing, not zero
    assert scorer.features(rows.iloc[:0], _players(2.0), cfg).shape == (0, len(scorer.FEATURES))


class _Recorder(dict):
    """A config that records the dotted names read through it."""

    def __init__(self, data, seen, prefix=""):
        super().__init__(
            {k: _Recorder(v, seen, f"{prefix}{k}.") if isinstance(v, dict) else v for k, v in data.items()}
        )
        self.seen, self.prefix = seen, prefix

    def __getattr__(self, name):
        if name not in self:
            raise AttributeError(name)
        value = self[name]
        if not isinstance(value, _Recorder):
            self.seen.add(self.prefix + name)
        return value


def test_the_model_records_every_config_value_the_features_and_the_decoder_read(monkeypatch):
    from pickleball_analysis.events import rally_decode as R

    seen: set = set()
    cfg = _Recorder(load_config().to_dict(), seen)
    full = dict(ground_m=[2.0, 10.0], ground_sigma_m=0.05, height_m=1.0, player_side=0, next_bounce_side=1)
    rows = _rows((1.0, "paddle", full), (1.6, "floor", full), (2.4, "paddle", full), (6.0, "none", {}))
    rows = rows.assign(contact_id=np.arange(1, 5), player_id=["A1", None, "B1", None])
    players = _players(8.0)
    model = {**scorer.load(load_config())}
    monkeypatch.setattr(R.scorer, "load", lambda c: model)
    stream = [FrameDetections(f, f / 60, None, [Box(0.0, 0.0, 10.0, 40.0, 0.9)], [], []) for f in range(0, 480, 6)]
    ball = pd.DataFrame(dict(frame=[60, 66], t=[1.0, 1.1], u=[0.0, 5.0], v=[0.0, 0.0], source=["det", "det"]))
    typed = pd.DataFrame(
        dict(attrs=[json.dumps(dict(contact_id=i)) for i in range(1, 5)], x=np.nan, y=np.nan, z=np.nan)
    )
    R.decode_events(rows, typed, players, cfg, ball, stream)
    assert seen - {"scorer.model"} == set(scorer.CONFIG) | set(scorer.MODES)
    drills = load_config(overrides={"rally": {"points": False}})  # recorded, not refused (`--no-score`)
    assert scorer.load(drills)["config"]["rally.points"] is True
    assert scorer.exemptions(drills) == {"rally.points": {"run": False, "model": True}} and not scorer.exemptions(
        load_config()
    )


def test_qc_rejudgements_key_builder_items_by_id():
    tool = _tool()
    qc = tool.rejudged()
    assert qc and all(isinstance(k, str) for k in qc)
    assert {"7OR011", "8OR017", "8DA068"} <= set(qc)  # rounds 7-8: round + key; round 9 on: the item's own id
    assert any(k.startswith("OR9P") for k in qc)


def test_the_transition_fit_gradient_matches_finite_differences():
    spec = importlib.util.spec_from_file_location("fit_transitions", REPO_ROOT / "tools" / "fit_transitions.py")
    ft = importlib.util.module_from_spec(spec)
    sys.modules["fit_transitions"] = ft  # its dataclass looks the module up
    spec.loader.exec_module(ft)
    from pickleball_analysis.events import rally_decode as R

    cfg, rng = load_config(), np.random.default_rng(3)
    hit = lambda side, start=0: R.Label("hit", side, "A1" if side == 0 else "B1", start=start)  # noqa: E731
    labels = [[R.Label("none"), hit(0, 1)], [R.Label("none"), R.Label("bounce", 1)], [R.Label("none"), hit(1)],
              [R.Label("none"), R.Label("bounce", 0)], [R.Label("none"), hit(0)], [R.Label("none")]]  # fmt: skip
    times = np.array([10.0, 10.8, 11.3, 12.0, 12.4, 16.0])
    costs = [rng.normal(-0.5, 1.0, len(ls)) for ls in labels]
    steps = R.steps_of([(ls, c) for ls, c in zip(labels, costs, strict=True)], times, cfg)
    masks = {i: ft.admissible(labels[i], len(steps[0].fix), kind, play)
             for i, kind, play in ((0, "paddle", 1), (1, "floor", None), (3, None, 1), (5, "none", 0))}  # fmt: skip
    params = np.array([1.2, 2.5, 0.8, 2.0, 0.3, -2.0, -0.4, -3.0])  # shared constants, D-PUB prior / eps, simulator's
    before = {0: "dead", 1: "live", 3: "live"}  # a simulator clip also says where its rally begins
    for clip in (ft.Clip("pub", steps, costs, masks), ft.Clip("sim", steps, costs, masks, "sim", 0.5, before)):
        value, grad = ft.clip_loglik(clip, params)
        numeric = [
            (ft.clip_loglik(clip, params + h)[0] - ft.clip_loglik(clip, params - h)[0]) / 2e-3 for h in np.eye(8) * 1e-3
        ]  # the weights are float32
        assert np.isfinite(value) and value < 0 and np.allclose(grad, numeric, atol=1e-3)
        mine = [6, 7] if clip.domain == "sim" else [4, 5]  # a domain moves only its own prior and label noise
        assert np.allclose(np.delete(grad, [0, 1, 2, 3, *mine]), 0.0)
    # M5 Answer 48: a fit with parameters held moves only the others
    pub = ft.Clip("pub", steps, costs, masks)
    held = {0: 1.2, 1: 2.5, 2: 0.8, 4: 0.0, 6: 0.0}
    fitted, _, ended = ft.fit([pub], params, lambda _: None, held)
    assert all(fitted[i] == v for i, v in held.items()) and fitted[3] != params[3] and "converged" in ended


def test_simulator_candidates_are_labelled_from_truth_and_weighted_as_one_domain():
    tool = _tool()
    contacts = pd.DataFrame(
        dict(frame=[100, 102, 130, 131, 200, 400], t=[100 / 30, 102 / 30, 130 / 30, 131 / 30, 200 / 30, 400 / 30])
    )
    truth = dict(fps=30.0, hits=[dict(frame=101, t=101 / 30)], bounces=[dict(frame=131, t=131 / 30)],
                 rallies=[dict(rally_id=0, t_start=101 / 30, t_last=200 / 30)])  # fmt: skip
    labels = tool.sim_labels(contacts, truth)
    assert [lab["type"] for lab in labels] == ["paddle", "none", "none", "floor", "none", "none"]  # nearest claims it
    assert [lab["play"] for lab in labels] == [1, 1, 1, 1, 1, 0]
    assert [lab["before"] for lab in labels] == ["dead", "live", "live", "live", "live", None]
    w = tool.domain_weights(np.array(["pub", "pub", "pub", "sim", "sim", "sim", "sim", "sim", "sim"]))
    assert np.isclose(w[3:].sum(), w[:3].sum()) and (w[:3] == 1).all()


def test_the_candidates_of_a_one_shot_rally_are_found_for_oversampling():
    # M5 round 2 a3: a rally with one true hit (a serve fault or an ace) is oversampled in the simulator domain
    tool = _tool()
    contacts = pd.DataFrame(dict(t=[1.0, 1.5, 1.9, 5.0, 5.5, 6.0, 9.0]))
    truth = dict(fps=30.0, hits=[dict(frame=30, t=1.0), dict(frame=150, t=5.0), dict(frame=180, t=6.0)],
                 rallies=[dict(rally_id=0, t_start=1.0, t_last=1.5), dict(rally_id=1, t_start=5.0, t_last=6.0)])  # fmt: skip
    assert tool.one_shot(contacts, truth).tolist() == [True, True, False, False, False, False, False]
