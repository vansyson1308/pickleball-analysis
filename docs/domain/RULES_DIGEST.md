# Rules digest for engineers (USA Pickleball Official Rulebook 2026)

Source: `USAP-Official-Rulebook.pdf` (2026 edition, new numbering — pre-2026 rule numbers do NOT match).
Only what the CV system must detect or model. Rule numbers in brackets.

## 1. Geometry (calibration constants)

| Item | Value | Rule |
|---|---|---|
| Court | 20 ft × 44 ft = 6.096 m × 13.4112 m, same for singles/doubles | 3.A.1 |
| Measurement | to the OUTSIDE edge of perimeter & NVZ lines (lines are inside the rectangle) | 3.A.2 |
| Line width | 2 in = 0.0508 m | 3.A.4.e |
| NVZ (kitchen) | 7 ft = 2.1336 m deep each side, lines belong to NVZ; NVZ is 2-D (ground only) | 3.A.4.c |
| Centerline | NVZ line → baseline only (none inside NVZ) | 3.A.4.d |
| Service court | 10 ft × 15 ft, includes its baseline, sideline, centerline | 3.A.4.f |
| Serving area | behind baseline, between imaginary extensions of sideline & centerline | Sec. 2 |
| Net posts | 22 ft apart inside-to-inside → each post 1 ft outside sideline | 3.B.2 |
| Net height | 36 in (0.9144 m) at sidelines, 34 in (0.8636 m) at centre | 3.B.6, 3.B.7 |
| Net sag model | h(x) ≈ 0.8636 + 0.0508·((x−3.048)/3.048)² m (x across court) | derived |
| Ball | rulebook defers to Equipment Standards; ≈ 0.0737 m diameter (2.87–2.97 in), 22–26.5 g | 3.C (EXTERNAL values) |
| Paddle | length + width ≤ 24 in, length ≤ 17 in | 3.D.2 |

World frame used in this project: see `docs/SPEC.md §3`.

## 2. Serve
- One foot must touch the serving area at contact; no foot on the court (baseline included) or outside the extensions [7.A.1–7.A.3].
- Volley serve: upward arc [7.C.1]; highest point of paddle head not above wrist [7.C.2]; ball contact not above waist [7.C.3].
- Drop serve: released from natural height, not propelled; any bounces allowed; volley-serve height rules do not apply [7.D].
- Lands diagonally in correct service court, must clear NVZ; NVZ line = fault; other lines in [7.E, 8.C]. **No service let in 2026** — net-touch serve that lands in is live [7.E, 13.A].
- 10-second rule after score call [6.D]. Not-ready signals: paddle/hand above head, back turned [6.A.1].
- Officiating output convention for uncertain calls: FAULT / REPLAY(UNCERTAIN) / OK [20.E.2]. Use the same 3-way output.

## 3. Rally rules
- Two-bounce rule: receiver must let serve bounce; serving team must let return bounce; then volleys allowed [10.A].
- Double bounce on one side = fault [10.B.1].
- NVZ: a volley may not be started while touching NVZ (line included); momentum after the volley that carries the player into the NVZ is a fault even after the ball is dead [11.A.1, 11.A.2]; both feet must re-establish outside before volleying [11.A.3]. Hitting a bounced ball while standing in the NVZ is legal.
- In/out: ball touching any line is in, except serve on NVZ line [8.B, 8.C]; "out" only if a visible gap [8.E].
- Ball hitting net/cord and going over: in play [13.A]. Around the post legal [13.C].
- Ball touching player/clothing except paddle or paddle hand below wrist = fault [10.C.3].
- Ball landing on hitter's own side / not clearing net = fault [10.C.2].
- Rally ends on: fault, out call, hinder (replay), stoppage [9.A–9.C].

## 4. Scoring (needed for score engine)
**Side-out (default)** [4.A, 5]:
- Only serving side scores. Game to 11, win by 2 (also 15, 21) [15.C].
- Doubles score = (serving team, receiving team, server number). Game starts **0-0-2**: first serving team has only one server in its first service turn [5.B, 6.B.2].
- After a side out, the player on the correct (right/left) side for the team's score becomes server 1 [5.B.2].
- Server 1 serves, switching sides after each point won, until a rally is lost → server 2 → then side out [5.B.5, 5.B.6].
- **Position parity [5.B.3]**: each team's *starting server* is on the RIGHT when that team's score is even, LEFT when odd; partner opposite. Valid for serving and receiving team. Use as a consistency check against tracked player positions at serve time.
- Wrong server/position discovered after the rally: rally result stands [5.C.2].
- Replays: no point, no server change.
**Rally scoring (provisional)** [14.A]: rally winner scores; doubles one server per side out; score 2 numbers.
**Ends**: single-game matches / deciding games switch ends at 6 (to 11), 8 (to 15), 11 (to 21) [21.B]; between games teams change ends, first serve passes to other team [21.F]. → Team-to-court-end mapping flips; tracker must keep identity by player, not by court half.
**Timeouts**: 2 per game (11/15), 3 (21), 60 s [21.A].

## 5. What one fixed camera can / cannot judge
Can (with tracking + bounce/hit detection): score reconstruction + parity check; two-bounce & double-bounce; drop vs volley serve; wrong diagonal / clearly long/wide/short serve; clearly out returns; gross NVZ volley (feet clearly inside); rough serve legality flags (near server, side-on).
Cannot reliably (needs ≥2 synced cams, ≥120 fps, close angles): close line calls (2-in line, visible gap test), toe on NVZ line, foot faults at contact, ball touching net/player/paddle-hand, double hits, spin on release, between net & post. → Report these as UNCERTAIN, never as FAULT.
