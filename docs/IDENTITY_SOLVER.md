# Bounded identity assignment and its size

`track/identity.py::_flow` solves one temporal segment at a time, not the whole match. For roster identity p and candidate piece i,
a binary variable `edge[p, source, i]` means that p enters piece i from its previous segment end state (`source=0`) or from an earlier
piece (`source=j+1`). Only finite-cost transitions exist. A transition between pieces requires the earlier piece to end strictly before
the next starts, so the graph is acyclic and a path never overlaps itself in time. A piece with no incoming edge is **nobody**.

The sparse constraint matrix has three row blocks:

1. Sum of incoming edges to each piece across all identities ≤1: exclusive ownership. A hard anchor's piece has lower bound 1;
   `assign` removes transitions carrying any other identity before constructing this matrix.
2. For each identity/piece, outgoing edges minus incoming edges ≤0: continuity and no branching. A path may end at any piece.
3. For each identity, at most one edge leaves its previous-segment source: one continuous path per identity in the segment.

`assign` retains each named identity's latest end state and a bounded appearance gallery. Existing pure-tracklet ownership is carried
forward; a later manual anchor releases the old ownership and becomes the new hard constraint. Background paths compete for pieces
but are never emitted as named players. The objective sums motion/turn costs, appearance distance and side-of-net prior, minus each
piece's duration/detector-confidence reward. All costs use the existing physical configuration. The optional second solve excludes
the selected named piece/identity assignment and measures a whole-segment margin. Appearance agreement and observed coverage reduce
this margin when producing rally confidence. Stable ordering is retained throughout; no solver time limit or approximate gap is used.

M2b's runtime change is in the pure tracklet ambiguity check: test the existing alternate-assignment cost before computing a covariance
eigensolve and spatial distance. If the cost fails, the original conjunction was already false. All surviving pairs execute the same
floating-point operations in the same order, with the same thresholds. This changes neither gating nor tie-breaking.

## F-v2-7 rationale

The ~900-line budget remains exceeded; the exact `keys.py` result is in CURRENT. The retained pure tracking/filter/smoothing modules
already consumed most of the Phase-0 budget. Joint labelled paths, anchors, automatic proposal, second-best confidence, and explicit
re-tag smoothing boundaries require additional code. This round retains those tested mechanisms and reorders the ambiguity predicate
above. It does not move identity logic into uncounted files or compress statements to satisfy the counter. `_flow` now names its index
arrays and documents all three constraint blocks; this note records the requested formulation. The line exception is submitted for QC
under the owner's explicit “≤~900 or a written reason” instruction. The parameter budget is unchanged at 25 keys.

The current 1,019 lines are the QC probe's `track/` count (QC accepted a 1,050 cap for M2). Correction orchestration remains in the existing `pipeline.py` hook and
adds code beyond that count; it has not been moved out of `track/` to reduce the measurement. All numerical assignment, filtering
and smoothing code remains in the counted modules.

M2b round 2 retains the pure tracklets for correction replay. The baseline assignment supplies the unchanged prefix and the
reference for feedback; one additional identity solve includes every matched tag together, reusing those tracklets. No tag builds
tracklets again or triggers its own solve. Swap/unknown row edits follow the joint result in recorded order; rally/score edits follow
them. Tag feedback compares the joint result with the baseline for that id until its next tag, rather than claiming an independent
counterfactual effect that would require another solve per tag. Unmatched/no-change tags remain visible as warnings.
