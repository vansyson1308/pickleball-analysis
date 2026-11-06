# Coaching digest → measurable definitions

Sources: *The Art of Pickleball* (G. Leach, 4th ed.) [AoP p.N], *Mark Price Pro Coaching Tips Vol.1* [MP], school *Pickleball Study Guide* [SG, outdated on lets].
These definitions drive shot classification thresholds (configurable, see `config/default.yaml`) and technique checks.

## 1. Shot taxonomy (observable)
| Shot | Observable definition | Good vs bad | Ref |
|---|---|---|---|
| Serve | shot #1 of rally, hitter behind baseline, underhand | deep (landing ≤ 1 m from baseline), centre/backhand, low & fast; priority = get it in | AoP 31–37, 86 |
| Return | shot #2, must be off the bounce | deep; then receiver advances to NVZ | AoP 87–88 |
| Third-shot drop | shot #3 off bounce, from back/mid court, low arc, lands in opponent NVZ | lets servers advance; too high → attacked | AoP 54, 88 |
| Drive | hard, flat, low trajectory to back court | at feet or middle of baseline players | AoP 40–44 |
| Dink | soft, contact near own NVZ, off bounce (or volley-dink), lands in opponent NVZ | low over net; cross-court safer; too high gets smashed | AoP 56–58 |
| Drop volley / reset | soft volley or half-volley landing in NVZ; reset = soft shot under attack | MP: reset when Off-balance / Outstretched / Off-court ("3 O") and when attacked below knee | AoP 54–60, MP §4 |
| Speed-up | sudden pace out of a dink exchange | win % matters | AoP 90 |
| Volley | contact before bounce, hitter outside NVZ | contact waist–shoulder, in front | AoP 46–48 |
| Overhead / smash | contact ≥ shoulder height, steep downward | placed > powered; contact ~0.3 m in front of shoulder | AoP 48–52 |
| Lob | high arc over opponent at NVZ, lands near baseline | short lob gets smashed; use sparingly | AoP 52–54 |
| Half volley | contact immediately after bounce, near ground | defensive, at feet | AoP 58–60 |
| Pop-up | (outcome) a soft shot that rises clearly above net height into attack zone | the main thing to avoid | MP §4, AoP 87 |

## 2. Positioning & strategy KPIs
- **Kitchen arrival**: receiving team should reach the NVZ line right after the return; serving team stays back after serve and advances after a good third shot [AoP 69–71, 93]. KPI: time from own team's return/third-shot contact to feet ≤ 0.6 m behind NVZ line; % rallies a team "owns the line" first.
- **NVZ stance**: feet 6–12 in (0.15–0.30 m) behind NVZ line [AoP 67].
- **Midcourt / "no-man's land" / transition zone** (feet between 2.13 m and 5.0 m from the net; see SPEC §3 zones) is weak; minimise dwell, especially at opponent contact [AoP 56, 94].
- **Set at opponent contact**: player speed ≈ 0 and ready pose when the opponent hits ("stopping isn't enough") [AoP 62, 94].
- **Move as a unit**: partners ≈ 10 ft (3.0 m) apart; one-up-one-back = bad split [AoP 75, 126].
- **Recover to centre** of own half after each shot [AoP 25, 95].
- **Targets**: middle (≈80% of returned shots come down the middle), feet, backhand, open space; safe zone = middle 2/3 width, ~3 ft (0.9 m) inside baseline [AoP 96–97, 122; MP §3].
- **Errors**: ~75% of rallies end on errors, mostly net/out from the baseline; "most players hit too low" → track net clearance [AoP 95–96]. MP: margin over the net reduces unforced errors.
- **Centre line** is only for the serve; after the serve partners cover the whole court; finish your attack across the middle [MP §2].
- Wind: aim 1 ft (0.3 m) inside lines [MP §5] (context only).

## 3. Technique checkpoints (pose)
| Check | Pose definition (COCO-17 keypoints) | Ref |
|---|---|---|
| Ready position | knees flexed (knee angle 140–170°), feet ≈ shoulder width or wider, paddle/wrist between waist and chest in front of body; flag wrist below hip ("paddle dropped") | AoP 25–27, 62 |
| Ready at NVZ | wrist ≈ chest height | AoP 47 |
| Early preparation | MP: "if you are still moving your paddle when the ball bounces, you are already too late" → for groundstrokes, backswing completed (wrist speed ≈ 0 at max-back position) before the incoming ball's bounce time; KPI = prep_lead_ms = t_bounce − t_backswing_complete (positive = early) | MP §6 |
| Contact in front | wrist at contact ahead of the hitter's hip along the shot direction (forehand ≈ front hip, backhand ahead of front hip) | AoP 28–29, 38–45 |
| Bend knees not waist | knee flexion vs trunk flexion at contact on low balls | AoP 61–62 |
| Stationary at contact | hitter foot speed at contact < 1.0 m/s (flag "hitting on the run") | AoP 62 |
| Head still | head (nose) displacement in ±100 ms around contact (near side only) | AoP 25 |
| No backpedal | moving backward (away from net) > 1.5 m/s while torso faces net = backpedal flag (most common cause of falls) | AoP 73 |
| Smash contact | wrist above head, ~0.3 m in front of shoulder | AoP 51 |
| Serve legality | contact height vs hip (waist); paddle top vs wrist (needs paddle box); output FAULT/UNCERTAIN/OK | Rules 7.C |

## 4. Common faults coaches correct (feed coach notes in the report)
Serve into net (late/low contact), serve long (open face), lingering in midcourt, flat-footed at opponent contact, paddle dropped, head lift, not recovering to centre, dink too high (smashed), half-volley contact too late, backpedalling, hitting on the run, overpowering smashes. [AoP "Possible Problems" lists p.36–60, 94–96]

## 5. Contradictions → configurable, not ground truth
Wrist snap on smash (AoP 30 vs 50); dink contact height (AoP 90); flat vs counter-spin returns.
