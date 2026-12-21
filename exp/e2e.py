"""Experiment only (never merged): the whole pipeline, local vs segmented breaks, with 1 px of extra ball noise."""
import json, sys, time
from dataclasses import replace
from multiprocessing import Pool
from pathlib import Path
import numpy as np
sys.path.insert(0, ".")
import pickleball_analysis as pa
from pickleball_analysis.config import load_config
from pickleball_analysis.types import Box
from qc.sim import scenarios as S
from qc.sim import metrics_eval as me

def jitter(stream, seed, s):
    if not seed: return list(stream)
    r = np.random.default_rng(seed); out = []
    for fd in stream:
        b = []
        for x in fd.balls:
            dx, dy = r.normal(0, s, 2); b.append(Box(x.x1 + dx, x.y1 + dy, x.x2 + dx, x.y2 + dy, x.conf))
        out.append(replace(fd, balls=b))
    return out

def scene(n):
    if n in S.ALL: return S.ALL[n]()
    k, seed = n.rsplit("_", 1)
    cam = {"height": 1.9, "back": 2.7, "lateral": 2.2, "hfov": 90.0, "target": (3.048, 5.0, 0.0)}
    kw = dict(camera=cam) if k.startswith("low") else {}
    return S.make(n, S.SimConfig(seed=int(seed), fps=60.0 if "60" in k else 30.0, max_rallies=12, **kw))

def conf(kind):
    cfg = load_config(); cfg["flights"]["breaks"] = kind; return cfg

def flips(a, b):
    n = 0; used = set()
    for r in a.itertuples():
        near = [(abs(q.t_start - r.t_start), q.Index) for q in b.itertuples() if abs(q.t_start - r.t_start) <= 1.0]
        if not near: n += 1; continue
        q = b.loc[min(near)[1]]; used.add(min(near)[1])
        n += abs(q.t_end - r.t_end) > 0.25 or (q.winner_team or None) != (r.winner_team or None)
    return n + len(b) - len(used)

def job(a):
    n, kind = a; sc = scene(n); cfg = conf(kind); g = sc.gt; tol = max(1, round(sc.fps * 0.05)); out = []; base = None
    for seed in (0, 1, 2):
        t = time.time(); md = pa.analyze_detections(jitter(sc.stream(), seed, 1.0), sc.fps, sc.image_size, cfg, sc.match_meta(roster=True)); t = time.time() - t
        row = {}
        for k, gt in (("hit", g.hits), ("bounce", g.bounces)):
            m = me.match_events(gt.frame, md.events[md.events.type == k].frame, tol); row[k] = (m["tp"], m["fp"], m["fn"])
        m = me.match_by_time(g.rallies.t_start, md.rallies.t_start, 1.0)["pairs"]
        pr = md.rallies.reset_index(drop=True)
        try:
            from qc.acc import team_map
            tm = team_map(md, sc)
        except Exception: tm = {}
        win = sum(tm.get(pr.loc[p, "winner_team"], pr.loc[p, "winner_team"]) == g.rallies.reset_index(drop=True).loc[q, "winner_team"] for q, p in m)
        row["rallies"] = (len(g.rallies), len(pr), len(m), int(win)); row["s"] = round(t, 1); row["ball_s"] = round(md.info["ball_events_seconds"], 1)
        if base is None: base = md
        else:
            row["rally_flips"] = (int(flips(base.rallies.reset_index(drop=True), pr)), len(base.rallies))
            f = [me.match_events(base.events[base.events.type == k].frame, md.events[md.events.type == k].frame, tol) for k in ("hit", "bounce")]
            row["event_flips"] = (sum(x["fn"] + x["fp"] for x in f), int(base.events.type.isin(["hit", "bounce"]).sum()))
        out.append(row)
    return a, out

def sim(names):
    tot = {}
    with Pool(2) as p:
        for (n, kind), out in p.imap_unordered(job, [(n, k) for n in names for k in ("local", "segmented")], chunksize=1):
            print("SIM", n, kind, json.dumps(out), flush=True)
            for seed, row in enumerate(out):
                d = tot.setdefault((kind, "clean" if not seed else "jitter"), {})
                for k, v in row.items(): d[k] = np.add(d.get(k, 0), v)
    for key, d in sorted(tot.items()):
        f = {k: round(2 * d[k][0] / (2 * d[k][0] + d[k][1] + d[k][2]), 4) for k in ("hit", "bounce")}
        print("TOTAL", *key, "F1", f, "rallies gt/found/paired/winner", d["rallies"].tolist(), "flips r", np.ravel(d.get("rally_flips", 0)).tolist(), "e", np.ravel(d.get("event_flips", 0)).tolist(), "ball s", round(float(d["ball_s"]), 1), flush=True)

def real(runs):
    from pickleball_analysis.io.detections import load_detections
    for r in runs:
        got = load_detections(Path(r)); print("LOADED", r, type(got), flush=True)
        stream, info = (got if isinstance(got, tuple) else (got, None))
        stream = list(stream.frames if hasattr(stream, "frames") else stream)
        fps, size = 30000 / 1001, (640, 360)
        for kind in ("local", "segmented"):
            base = None
            for seed in range(5):
                md = pa.analyze_detections(jitter(stream, seed, 0.34), fps, size, conf(kind))  # 1 px at 1080p
                e = md.events[md.events.type.isin(["hit", "bounce"])]; c = md.contacts[md.contacts.kind.isin(["paddle", "floor"])]
                if base is None:
                    base = md; print("REAL", r, kind, "events", len(e), "contacts", len(c), "rallies", len(md.rallies), md.info["calibration"]["status"] if "status" in md.info["calibration"] else "", flush=True)
                    print("REAL-EVENTS", r, kind, json.dumps([[int(a), b, str(p)] for a, b, p in zip(e.frame, e.type, e.player_id)])); be, bc = e, c
                else:
                    f = [me.match_events(be[be.type == k].frame, e[e.type == k].frame, 2) for k in ("hit", "bounce")]
                    h = [me.match_events(bc[bc.kind == k].frame, c[c.kind == k].frame, 2) for k in ("paddle", "floor")]
                    print("REAL-JITTER", r, kind, seed, "event flips", sum(x["fn"] + x["fp"] for x in f), "of", len(be), "contact flips", sum(x["fn"] + x["fp"] for x in h), "of", len(bc), "rally flips", flips(base.rallies.reset_index(drop=True), md.rallies.reset_index(drop=True)), "of", len(base.rallies), flush=True)

def centres():
    from pickleball_analysis.calib.manual import calibrate_from_points
    from pickleball_analysis.events import flight_breaks as fb
    from pickleball_analysis.events.hits import turns
    for clip in ("pirates-daytona", "pirates-orlando-men"):
        g = json.load(open(f"qc/fixtures/pub/{clip}_ball_gt.json")); pts = json.load(open(f"qc/fixtures/pub/{clip}_points.json"))
        size = tuple(pts["image_size"]); diag = float(np.hypot(*size)); cfg = load_config()
        cam = calibrate_from_points(pts["points"], size); cam = cam[0] if isinstance(cam, tuple) else cam
        print("CAMERA", clip, np.round(cam.center, 2).tolist(), round(cam.focal), cam.k1)
        np.set_printoptions(suppress=True); print("CAMDICT", clip, json.dumps(cam.to_dict()))
        prior = fb.flight_prior(cam, diag, cfg); fr = np.array(sorted(map(int, g["centres"]))); W = []
        for w in g["windows"]:
            f = fr[(fr >= w["frame0"]) & (fr <= w["frame1"])]; W.append(np.c_[f, f / g["fps"], np.array([g["centres"][str(x)] for x in f]) / diag, np.ones(len(f))])
        noise = fb.track_noise(W, cfg)
        new = lambda v: [b.t for b in fb.find_breaks(v, prior, noise_now, cfg, 0.5) if b.significance >= cfg.flights.min_significance]
        old = lambda v: [c.t for c in turns(v, cfg)]
        for name, fn in (("local", old), ("segmented", new)):
            noise_now = noise; base = [np.array(fn(v)) * g["fps"] for v in W]
            print("CENTRES", clip, name, [[int(w["frame0"]), np.round(b).astype(int).tolist()] for w, b in zip(g["windows"], base) if len(b)])
            for s, drop in ((0.5, 0), (1, 0), (1, .1), (2, .1)):
                lost = add = 0
                for seed in range(20):
                    J = []
                    for v in W:
                        r = np.random.default_rng(seed); keep = r.random(len(v)) > drop; q = v.copy(); q[:, 2:4] += r.normal(0, s / diag, (len(v), 2)); J.append(q[keep])
                    noise_now = fb.track_noise(J, cfg)
                    for b, q in zip(base, J):
                        m = me.match_events(b, np.array(fn(q)) * g["fps"], 3); lost += m["fn"]; add += m["fp"]
                n = 20 * sum(map(len, base)); print("CENTRES-JITTER", clip, name, s, drop, "base", n // 20, "lost %.3f new %.3f" % (lost / n, add / n), flush=True)

if __name__ == "__main__":
    if sys.argv[1] == "sim": sim(sys.argv[2:])
    elif sys.argv[1] == "real": real(sys.argv[2:])
    else: centres()
