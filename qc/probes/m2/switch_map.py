# ruff: noqa  -- QC probe (QC-owned): per-rally identity map on a D-SYN scenario — where do switches happen?
"""Usage: python qc/probes/m2/switch_map.py [end_change_match|crossings] [--auto]

For every GT rally prints which builder id sits on each GT player (majority of rows within 0.5 m) and flags the
rallies where the map changes. Roster mode by default (Scenario.roster()), --auto for the automatic mode.
D-SYN streams carry NO appearance descriptors: identity on D-SYN is decided by motion continuity alone."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
import numpy as np

from qc.acc import analyzed
from qc.sim import scenarios as S

name = next((a for a in sys.argv[1:] if not a.startswith("--")), "end_change_match")
sc = S.ALL[name]()
md = analyzed(sc, roster="--auto" not in sys.argv)
gt, pl, fps = sc.gt.players, md.players.dropna(subset=["x", "y"]), sc.fps
prev, changes = None, 0
for r in sc.gt.rallies.itertuples():
    f0, f1 = int(r.t_start * fps), int(r.t_end * fps)
    g, p = gt[(gt.frame >= f0) & (gt.frame <= f1)], pl[(pl.frame >= f0) & (pl.frame <= f1)]
    out = {}
    for pid, gg in g.groupby("player_id"):
        m = gg.merge(p, on="frame", suffixes=("_g", "_p"))
        m = m[np.hypot(m.x_g - m.x_p, m.y_g - m.y_p) < 0.5]
        out[pid] = m.player_id_p.value_counts().idxmax() if len(m) else "-"
    flag = "" if prev is None or out == prev else "  <-- change"
    changes += bool(flag)
    if flag or prev is None:
        print(f"rally {r.rally_id} game {r.game} t={r.t_start:.1f}s stack={bool(r.stack)} {out}{flag}")
    prev = out
print(f"{name}: {changes} map changes over {len(sc.gt.rallies)} rallies")
