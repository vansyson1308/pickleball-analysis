# Rules digest for engineers (USA Pickleball Official Rulebook 2026) — audited 2026-11-08 (§6)

Source: `USAP-Official-Rulebook.pdf` (2026 edition, new numbering — pre-2026 rule numbers do NOT match).
Only what the CV system must detect or model. Rule numbers in brackets. PDF page = printed page + 5.

## 1. Geometry (calibration constants)

| Item | Value | Rule |
|---|---|---|
| Court | 20 ft × 44 ft = 6.096 m × 13.4112 m, same for singles/doubles | 3.A.1 |
| Measurement | to the OUTSIDE edge of perimeter & NVZ lines (lines are inside the rectangle) | 3.A.2 |
| Line width | 2 in = 0.0508 m | 3.A.4.e |
| NVZ (kitchen) | 7 ft = 2.1336 m deep each side, lines belong to NVZ; NVZ is 2-D (ground only). **Boundary = the OUTER (baseline-side) edge of the 2-in line** [3.A.2]: if the court keypoints mark the line centre, the NVZ test is biased by ~2.5 cm — measure and record (SPEC §5.7 v2) | 3.A.2, 3.A.4.c |
| Centerline | NVZ line → baseline only (none inside NVZ) | 3.A.4.d |
| Service court | 10 ft × 15 ft, includes its baseline, sideline, centerline | 3.A.4.f |
| Serving area | behind baseline, between imaginary extensions of sideline & centerline; the baseline itself is court → a toe on it at contact is a fault | Sec. 2, 3.A.4.g, 7.A.2 |
| Net posts | 22 ft apart inside-to-inside → each post 1 ft outside sideline | 3.B.2 |
| Net height | 36 in (0.9144 m) at sidelines, 34 in (0.8636 m) at centre | 3.B.6, 3.B.7 |
| Net sag model | h(x) ≈ 0.8636 + 0.0508·((x−3.048)/3.048)² m (x across court) | derived |
| Ball | rulebook defers to Equipment Standards; ≈ 0.0737 m diameter (2.87–2.97 in), 22–26.5 g | 3.C (EXTERNAL values) |
| Paddle | length + width ≤ 24 in, length ≤ 17 in | 3.D.2 |

World frame used in this project: see `docs/SPEC.md §3`.

## 2. Serve
- One foot must touch the serving area at contact; no foot on the court (baseline included) or outside the extensions [7.A.1–7.A.3].
- Volley serve: arm in an upward arc [7.C.1]; highest point of paddle head not **clearly** above wrist [7.C.2]; ball contact not **clearly** above waist [7.C.3] — "clearly" = the server gets the benefit of the doubt ("waist" is not defined in the rulebook).
- Drop serve: released from natural height, not propelled; **any number of bounces, anywhere (incl. on the court)** before the hit [7.D.3–7.D.4] → bounce detection must ignore pre-serve bounces; the 7.C height rules are listed only for the volley serve (inference: they do not apply to the drop serve).
- Lands diagonally in correct service court, must clear NVZ "with or without touching the net"; NVZ line = fault; other lines in [7.E, 7.E.2, 8.C]. **No service let in 2026** — a net-touch serve that lands in is live [7.E, 13.A]. A serve that hits the receiver or his partner before landing is a fault on the **receiving** team [7.E.3–7.E.5]; one that hits the server/partner is the server's fault.
- Ball release: one hand or the paddle, no spin imparted, visible to the receiver [7.B]; in self-officiated play a violation is a replay, only a referee calls it a fault [20.E.1].
- 10-second rule after score call [6.D]. Not-ready signals: paddle/hand above head, back turned [6.A.1]; valid only before the score call [6.A.2].
- **Output convention for uncertain calls (vision system):** `OK / UNCERTAIN / FAULT` as a *flag*. It never ends a rally by itself: an uncertain line call is **IN** (8.D, 8.E: a ball is out only with a visible gap); an uncertain NVZ/foot fault is no fault (9.B.3.b: replay only if the two teams disagree); other faults are the alleged offender's own call (9.B.4). (20.E.2's FAULT/REPLAY/OK is the *referee's* rule for serves only.)

## 3. Rally rules
- Two-bounce rule: receiver must let serve bounce; serving team must let return bounce; then volleys allowed [10.A].
- Double bounce on one side = fault [10.B.1].
- NVZ [11.A]: during the act of volleying (from the hit until the follow-through stops, Sec. 2) the volleying player **or anything in contact with him — paddle, cap, his partner** — may not touch the NVZ incl. the line [11.A.1]; momentum after the volley that makes him contact anything that is in contact with the NVZ (partner standing in it, dropped paddle) is a fault **even after the ball is dead** [11.A.2] — the only post-dead-ball fault [9.B.1]; both feet must re-establish outside before volleying again [11.A.3]. Hitting a bounced ball while standing in the NVZ is legal. → the vision check runs from contact until the player's momentum stops (`rules.nvz_momentum_s`).
- In/out: ball touching any line is in, except the serve on the NVZ line [8.B, 8.C]; "out" only with a visible gap [8.E]; doubt → in [8.D]. A ball that was out but nobody called and the opponent played on is live [8.F.3]. A ball that hits an **opponent** before landing is a legal return and never "out" [10.C].
- Ball hitting net/cord and going over: in play [13.A]; caught in the net → replay [13.A.1]. Around the post legal, any height [13.C]. Between net and post, under the net, or hitting the post/support = fault [13.D–13.F, 13.B.1 for the serve].
- A ball that bounces on the receiver's end and spins back over the net by itself: the receiver may reach over (not touch the net) [13.I.1]; if he fails to hit it before it bounces on the opponent's end, the fault is on **the receiver** [13.I.2.b] → `net_cross` is not a hit and the "nearest player on the correct side" rule must not attribute it.
- Ball touching player/clothing except the paddle or the hands below the wrist = fault [10.C.3]. Double hit by one player in one direction is legal; a carry or two directions is not [10.D]. A complete miss (whiff) is **not** a fault; the ball stays live [10.E].
- Ball landing on hitter's own side / not clearing net = fault [10.C.2].
- Rally ends on: fault [9.B], out call [8.F.2], hinder → **replay** (no point, no server change) [9.C], disagreement on NVZ/foot fault → replay [9.B.3.b], stoppage [9.A]. There is no exhaustive "dead ball" list: a vision system must separate "rule event detected" from "players stopped" (SPEC §5.7 v2 `stoppage`).

## 4. Scoring (needed for score engine)
**Side-out (default)** [4.A, 5]:
- Only serving side scores [4.A]. Game typically to 11, win by 2 [4.B, Sec. 1]; tournament formats 11/15/21 win by 2, win-by-1 allowed in team play, 7-point games with the end change at 4 [15.C, 15.B.6] → `game_to` and `win_by` are configuration, not constants.
- Doubles score = (serving team, receiving team, server number). Game starts **0-0-2**: first serving team has only one server in its first service turn [5.B, 5.B.2, 6.B.2].
- After a side out, the player correctly positioned on the **RIGHT** for the team's score becomes server 1 [5.B.2] → every first serve after a side out comes from the right serving area (strong parity check).
- Server 1 serves, switching sides after each point won, until a rally is lost → server 2 → then side out [5.B.5, 5.B.6].
- **Position parity [5.B.3]**: each team's *starting server* is on the RIGHT when that team's score is even, LEFT when odd; partner opposite. Valid for serving and receiving team. Use as a consistency check against tracked player positions at serve time.
- Wrong server/position discovered after the rally: rally result stands [5.C.2]; wrong receiver = fault [5.C.1.c].
- Replays: no point, no server change (Sec. 2 "Replay"; 9.C.2, 9.B.3.b, 13.A.1, 13.B.2).
- Technical foul: one point to the opponent (or one removed), positions move accordingly [22.E.1]. The starting server of a team may change between games [21.F.3, 24.A].
**Rally scoring (provisional)** [14.A]: rally winner scores; doubles one server per side out; score 2 numbers; the first server after a side out is the right-side player for the team's score [14.A.4], and since the receiving team's score also changes, both teams' 5.B.3 positions move.
**Ends**: single-game matches / deciding games switch ends at 6 (to 11), 8 (to 15), 11 (to 21) [21.B]; between games teams change ends, first serve passes to other team [21.F]. → Team-to-court-end mapping flips; tracker must keep identity by player, not by court half.
**Timeouts**: 2 per game (11/15), 3 (21), 60 s [21.A].

## 5. What one fixed camera can / cannot judge
Can (with tracking + bounce/hit detection): score reconstruction + parity check (reconciled with the next serve); two-bounce & double-bounce (half-volleys at 30 fps are marginal → uncertain); drop vs volley serve; wrong diagonal / clearly long/wide/short serve; clearly out returns; gross NVZ volley (feet clearly inside during the momentum window); rough serve legality flags (near server, side-on).
Cannot reliably (needs ≥2 synced cams, ≥120 fps, close angles): close line calls (2-in line, visible gap test — uncertain ⇒ IN for scoring), toe on NVZ line, foot faults at contact, paddle/cap/partner contact with the NVZ, ball touching net/player/paddle-hand, double hits, spin on release, between net & post, far-end server's feet. → Report these as UNCERTAIN, never as FAULT; invisible faults are recovered by reconciling the score with the next serve.

## 6. Audit 2026-11-08 (QC + advisor, full read of the 2026 rulebook)
All rule numbers in this digest were valid 2026 numbers. Corrected: the 3-way output convention (20.E.2 is referee/serve only; uncertain line
call = in, 8.D/8.E; 9.B.3.b/9.B.4); NVZ momentum scope (anything in contact incl. partner, 11.A.1–11.A.3); game_to from 15.C (tournament
only; configurable); first server after a side out = right-side player (5.B.2). Added for detection: 7.B release, 7.E.3–7.E.5, 7.D.3–7.D.4
pre-serve bounces, 10.C opponent contact, 10.D/10.E, 8.F.3, 13.B.1/13.D–13.F, 13.I.2, replay list, 14.A.4, 21.F.3, 22.E.1, the NVZ outer-edge
boundary (3.A.2). Study Guide (school handout) is wrong vs 2026 on: lets (none exist; 7.E, 13.A), "no bounce before the serve" (7.D), "a
missed swing is a fault" (10.E), "receivers never switch" (5.B.4), paddle size (3.D.2), and uses "double-bounce rule" for what is now the
two-bounce rule (10.A; "double bounce" is now a fault, 10.B.1) — use it for vocabulary only.
