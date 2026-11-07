# ruff: noqa  -- QC repro script, not product code
# throwaway review probe: LOW camera, near players' feet below the image
import sys, numpy as np

sys.path.insert(0, sys.argv[2] if len(sys.argv) > 2 else ".")
from qc.sim.camera import make_camera
from pickleball_analysis import analyze_detections, load_config
from pickleball_analysis.calib.camera import Camera
from pickleball_analysis.types import Box, FrameDetections

W, H = 1276, 718


def cam_for(bottom_y):
    # choose look-at target so the bottom image row hits the ground at y=bottom_y on the centre column
    best = None
    for tz in np.linspace(0, 3.0, 601):
        c = make_camera(height=1.48, back=3.59, lateral=0.24, hfov=72.5, image_size=(W, H), target=(3.048, 6.7, tz))
        g = c.ground_from_pixel([[W / 2, H - 1]])[0]
        if best is None or abs(g[1] - bottom_y) < best[0]:
            best = (abs(g[1] - bottom_y), c)
    return best[1]


def box(c, x, y, rng, hm=1.75, noise=2.0):
    foot = c.project([[x, y, 0.0]])[0]
    head = c.project([[x, y, hm]])[0]
    h = foot[1] - head[1]
    w = 0.4 * h
    n = rng.normal(0, noise, 4)
    x1, y1, x2, y2 = foot[0] - w / 2 + n[0], head[1] + n[1], foot[0] + w / 2 + n[2], foot[1] + n[3]
    if x2 < 0 or x1 > W - 1 or y1 > H - 1:
        return None
    return Box(max(0, x1), max(0, y1), min(W - 1, x2), min(H - 1, y2), 0.9)


def paths(n, fps, seed):
    rng = np.random.default_rng(seed)
    t = np.arange(n) / fps
    P = {}
    # near players: move between behind-baseline (y=-1.2) and kitchen (y=4.0), sideways too
    P["A1"] = np.c_[4.6 + 0.8 * np.sin(2 * np.pi * t / 7.0), 1.3 + 2.5 * np.sin(2 * np.pi * t / 11.0 + 0.5)]
    P["A2"] = np.c_[1.5 + 0.8 * np.sin(2 * np.pi * t / 6.0 + 1), 1.3 + 2.5 * np.sin(2 * np.pi * t / 13.0 + 2.0)]
    P["B1"] = np.c_[1.5 + 0.8 * np.sin(2 * np.pi * t / 8.0), 11.5 + 1.5 * np.sin(2 * np.pi * t / 9.0)]
    P["B2"] = np.c_[4.6 + 0.8 * np.sin(2 * np.pi * t / 7.5 + 2), 11.5 + 1.5 * np.sin(2 * np.pi * t / 10.0 + 1)]
    return P


def run(label, c, P, n, fps=30.0, extra=None, noise=2.0, seed=0):
    rng = np.random.default_rng(seed)
    cam = Camera(c.K, c.R, c.t, (W, H))
    st = []
    cutfr = {k: 0 for k in P}
    for f in range(n):
        ps = []
        for k, xy in P.items():
            b = box(c, *xy[f], rng, noise=noise)
            if b is not None:
                ps.append(b)
                cutfr[k] += b.y2 >= H - 1 - 4
        for e in extra or []:
            b = box(c, *e(f), rng, noise=noise)
            if b is not None:
                ps.append(b)
        rng.shuffle(ps)
        st.append(FrameDetections(f, f / fps, None, ps, [], []))
    md = analyze_detections(st, fps, (W, H), load_config(), camera=cam)
    df = md.players
    print(f"== {label}: cut-frac", {k: round(v / n, 2) for k, v in cutfr.items()})
    # match each output id to nearest GT per frame
    for pid, g in df.groupby("player_id"):
        fr = g.frame.to_numpy()
        xy = g[["x", "y"]].to_numpy()
        d = {k: np.linalg.norm(xy - P[k][fr], axis=1) for k in P}
        best = min(d, key=lambda k: np.median(d[k]))
        own = {k: float(np.mean(d[k] == np.min(np.stack(list(d.values())), axis=0))) for k in P}
        print(
            f"  {pid}: rows {len(g)}/{n} gt={best} med_err {np.median(d[best]):.2f} p90 {np.quantile(d[best], 0.9):.2f} "
            f"max {d[best].max():.2f}  mean_speed {np.nanmean(g.speed):.2f} gt_speed {np.mean(np.linalg.norm(np.diff(P[best], axis=0), axis=1)) * fps:.2f} "
            f"segments? first {fr[0]} last {fr[-1]}"
        )
    print("  warnings:", md.metrics.get("tracking"))
    return md


if __name__ == "__main__":
    n = 1800
    c = cam_for(float(sys.argv[1]) if len(sys.argv) > 1 else 1.0)
    print(
        "camera centre",
        c.center,
        "bottom-row ground",
        c.ground_from_pixel([[W / 2, H - 1], [0, H - 1], [W - 1, H - 1]]),
    )
    print("far baseline v", c.project([[3.048, 13.41, 0]])[0], "near baseline v", c.project([[3.048, 0, 0]])[0])
    P = paths(n, 30.0, 0)
    run("lowcam normal", c, P, n)
    # static person 0.5 m outside near sideline, visible feet
    run("lowcam + static near-sideline person", c, P, n, extra=[lambda f: (6.6, 5.0)])
    # near player standing still at the baseline for first 12 s, then plays
    P2 = {k: v.copy() for k, v in P.items()}
    P2["A1"][:360] = (4.6, -0.3)
    # walk (2 s) from the baseline spot onto the path; before 2026-11-08 he jumped 3.9 m in one frame (C2 rejects it)
    P2["A1"][360:420] = np.linspace((4.6, -0.3), P["A1"][420], 60)
    run("lowcam A1 still at baseline 12 s", c, P2, n)
    # near player starts 1.0 m outside sideline for 8 s, then walks in
    P3 = {k: v.copy() for k, v in P.items()}
    P3["A2"][:240] = (-1.0, 2.0)
    P3["A2"][240:300] = np.linspace((-1.0, 2.0), P["A2"][300], 60)
    run("lowcam A2 starts outside sideline 8 s", c, P3, n)
