# Coaching digest → measurable definitions (audited against the books 2026-11-08, see §6)

Sources: *The Art of Pickleball* (G. Leach, 4th ed.) [AoP p.N = printed body page; PDF page = N + 22], *Mark Price Pro Coaching Tips Vol.1*
[MP p.N = PDF page], school *Pickleball Study Guide* [SG — vocabulary only; its rules are outdated, see RULES_DIGEST §6].
These definitions drive shot classification thresholds (configurable, see `config/default.yaml`) and technique checks.
**All numeric thresholds below (1 m, 1.5 m, 0.6 m, 2.5 m, 140–170°, 1 m/s, …) are project choices, not from the books.** The books give
only two numbers: feet 0.15–0.30 m behind the NVZ line [AoP 93] and partners ~10 ft (3 m) apart [AoP 126].

## 1. Shot taxonomy (observable)
| Shot | Observable definition | Good vs bad | Ref |
|---|---|---|---|
| Serve | shot #1 of rally, hitter behind baseline, underhand | deep (landing ≤ 1 m from baseline), centre/backhand, low & fast; priority = get it in | AoP 31–37, 86 |
| Return | shot #2, must be off the bounce | deep; then receiver advances to NVZ | AoP 87–88 |
| Third shot | shot #3 off bounce: drop (low arc into opponent NVZ), drive (hard, deep to feet/centre) or lob | **the book's ranking depends on the receivers' position**: drive first when they are still back (AoP 102, 104), drop first when both are at the line (AoP 106); drop lets servers advance; too high → attacked | AoP 54, 88, 102–106 |
| Drive | hard, flat, low trajectory to back court | at feet or middle of baseline players | AoP 40–44 |
| Dink | soft, contact near own NVZ, off bounce (or volley-dink), lands in opponent NVZ | low over net; cross-court safer; too high gets smashed | AoP 56–58 |
| Drop volley | AoP: an **offensive** soft volley that lands short when the opponents are at the baseline | slows the ball, pulls them forward | AoP 54, A-9 |
| Reset | **MP only** (AoP has no "reset"): a soft shot into the kitchen when under attack, to neutralise | reset when Off-balance / Outstretched / Off-court ("3 O") or attacked below knee height; never speed up when stretched | MP p.17–18 |
| Speed-up | sudden pace out of a dink exchange | win % matters | AoP 90 |
| Volley | contact before bounce, hitter outside NVZ | contact waist–shoulder, in front | AoP 46–48 |
| Overhead / smash | contact ≥ shoulder height, steep downward | placed > powered; contact ~0.3 m in front of shoulder | AoP 48–52 |
| Lob | high arc over opponent at NVZ, lands near baseline | short lob gets smashed; use sparingly | AoP 52–54 |
| Half volley | contact immediately after bounce, near ground | defensive, at feet | AoP 58–60 |
| Pop-up | (outcome) a ball that reaches the opponent **high enough to attack** — defined by height, **wherever it lands**, incl. a dink that sits up inside the NVZ | the main thing to avoid; a too-high dink gets smashed ("most common problem") | AoP 57, 87; MP p.17 |

## 2. Positioning & strategy KPIs
- **Kitchen arrival**: receiving team should reach the NVZ line right after the return; serving team stays back after serve and advances after a good third shot [AoP 69–71, 93]. KPI: time from own team's return/third-shot contact to feet ≤ 0.6 m behind NVZ line; % rallies a team "owns the line" first.
- **NVZ stance**: feet 6–12 in (0.15–0.30 m) behind NVZ line [AoP 93].
- **Midcourt / "no-man's land" / transition zone** (feet between 2.13 m and 5.0 m from the net; see SPEC §3 zones) is weak; minimise dwell, especially at opponent contact [AoP 56, 94].
- **Set at opponent contact**: player speed ≈ 0 and ready pose when the opponent hits ("stopping isn't enough") [AoP 62, 94].
- **Move as a unit**: partners ≈ 10 ft (3.0 m) apart; one-up-one-back = bad split [AoP 75, 126].
- **Recover to centre** of own half after each shot [AoP 25, 95].
- **Targets**: middle (≈80% of returned shots come down the middle), feet, backhand, open space; safe zone = middle 2/3 width, ~3 ft (0.9 m) inside baseline [AoP 96–97, 122; MP §3].
- **Errors**: ~75% of rallies end on errors, 75 % of errors are made at the baseline into the net/out; "limiting your errors is the most important strategy"; "most players hit too low" → track net clearance as a band (too low / good / pop-up) [AoP 95–96]. MP: margin over the net reduces unforced errors [MP p.6].
- **Attack decisions by height**: attack only balls above net height; never pass up a smash; dink everything else [AoP 46, 89, 112, 118]. → KPI: speed-ups split by incoming ball height; overhead opportunities not taken.
- **At the line, volley rather than back up** to play the dink off the bounce [AoP 89, 91, 92, 95]. → volley rate at the line; "backing off the line" flag.
- **Cross-court dinks are safer** [AoP 57, 90] → cross-court share of dinks.
- **Server stays behind the baseline** until the return is hit; receiver's partner is already at the line [AoP 70, 86, 93].
- **Move up only when it is safe** (after a deep drive, a lob, a short ball); after a poor shot "remain where you are" [AoP 75, 93–94].
- **Centre line** is only for the serve; after the serve partners cover the whole court; finish your attack across the middle [MP §2].
- Wind: aim 1 ft (0.3 m) inside lines [MP §5] (context only).

## 3. Technique checkpoints (pose)
| Check | Pose definition (COCO-17 keypoints) | Ref |
|---|---|---|
| Ready position | knees flexed (knee angle 140–170°), feet ≈ shoulder width or wider, paddle/wrist between waist and chest in front of body; flag wrist below hip ("paddle dropped") | AoP 25–27, 62 |
| Ready at NVZ | wrist ≈ chest height | AoP 47 |
| Early preparation | MP: "if you are still moving your paddle when the ball bounces, you are already too late" → for groundstrokes only (volleys have little backswing, AoP 29, 46), backswing completed (wrist speed ≈ 0 at max-back position) before the incoming ball's bounce time; KPI = prep_lead_ms = t_bounce − t_backswing_complete (positive = early) | MP p.27; AoP 28, 41, 44, 54 |
| Contact in front | forehand: contact **level with** the forward hip; backhand: **ahead of** the forward hip; "in line with your front foot" | AoP 29, 39, 43 |
| Bend knees not waist | knee flexion vs trunk flexion at contact on low balls | AoP 25, 47, 58, 62 |
| Stationary at contact | hitter foot speed at contact < 1.0 m/s (flag "hitting on the run") | AoP 62 |
| Head still | head (nose) displacement in ±100 ms around contact (near side only) | AoP 25 |
| No backpedal | moving backward (away from net) > 1.5 m/s while torso faces net = backpedal flag (most common cause of falls) | AoP 73 |
| Smash contact | wrist above head, ~0.3 m in front of shoulder | AoP 51 |
| Serve legality | volley serve only (USAP 7.C.1–7.C.3, all with "clearly" → benefit of the doubt to the server): upward arc, paddle head not above the wrist, contact not above the waist; drop serve (7.D) is exempt from these three; feet (7.A) for both. Output FAULT/UNCERTAIN/OK; FAULT only for clear foot/placement violations | USAP 7.A, 7.C, 7.D; AoP 1, 31 |

## 4. Common faults coaches correct (feed coach notes in the report)
Serve into net (late/low contact), serve long (open face), lingering in midcourt, flat-footed at opponent contact, paddle dropped, head lift, not recovering to centre, dink too high (smashed), half-volley contact too late, backpedalling, hitting on the run, overpowering smashes. [AoP "Possible Problems" lists p.36–60, 94–96]

## 5. Contradictions → configurable, not ground truth
Wrist snap on smash (AoP 30 vs 50); dink contact height (AoP 90); flat vs counter-spin returns.

## 6. Audit 2026-11-08 (QC + advisor, full read of the four books)
Corrected above: "reset"/"3 O" were filed under AoP pages (MP only; AoP's drop volley is offensive); pop-up was defined by landing zone
(book: by attackable height, incl. high dinks); the third shot was "drop" only (book ranks drive first when receivers are back); NVZ stance
cite (p.93, not 67); bend-knees cite (p.25, 47); contact-in-front wording (forehand level with the hip); early preparation is also in AoP;
serve legality cite. Added: attack-by-height, volley-at-the-line, cross-court dinks, server-stays-back, safe-to-move-up. All numeric
thresholds flagged as project choices. Everything else in §1–§4 (80 % middle, 75 % errors, 10 ft, "stopping isn't enough", head still,
no backpedal, targets, 3 ft inside the baseline) checks out against the book.
Book-supported MVP KPI order used in SPEC §7 v2: kitchen line & set (p.93, 62, 74, 126) → errors by zone/type (p.95–96) → third shot by
receivers' position (p.88, 102–106) → pop-ups by height (p.57, 87; MP 17) → speed-ups by height (p.46, 89, 112, 118) → serve/return depth
(p.31, 86–88, 93) → partner spacing (p.126–127, 75) → transition dwell (p.56, 62, 94).
