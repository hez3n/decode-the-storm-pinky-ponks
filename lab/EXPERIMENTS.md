# Experiment log (score = 0.7*mean + 0.3*worst; mean in brackets)

Seed noise on 24 maps: about +/-5 on the mean, +/-10 on the score. Smaller differences are treated as ties.

| # | Change | Set | Before | After | Verdict |
|---|---|---|---|---|---|
| 0 | Starter bot | public / dev | - | 151.5 / 127.3 | baseline, 169 crashes on dev |
| 1 | Planner v1: exact step model, insertion, ruin-and-recreate | public | 151.5 | 583.6 | kept |
| 2 | Closed-form hazard cost in planning, ejection moves, hover at the end when no hub is reachable | dev/3 | 543.6 | 542-548 | kept: 3x less CPU, endgame crashes gone |
| 3 | Adaptive price of drone time per class | dev | 548.9 (600.5) | 541-552 (591-598) | rejected: more deliveries, but more late ones |
| 4 | Arrival-side aiming, lower margin 2 | dev | 548.9 | 552.4 / 532.2 | aiming kept, lower margin rejected (crashes) |
| 5 | UNLOAD abandoned cargo (drones were stuck "full" with orders no longer planned) + 4 + fading price after tick 190 | dev | 543.6 (598.3) | 561.6 (612.6) | kept, wins 19/24 |
| 6 | Charge stop at another hub was evaluated as if already there; detour waypoints; softer margin en route; LAM .06 | dev | 561.6 | 570.1 (613.0) | kept |
| 7 | More Heavies (30-55% of budget) | dev | 570.1 (613.0) | 527.8-562.1 (571-604) | rejected |
| 8 | No Heavies (45/55/0) | dev | 570.1 | 567.9 (612.5) | tie; one Heavy kept as insurance on heavy-cargo maps |
| 9 | Re-plan hysteresis 0.2, hub-demand pull 3, recon value .1/.7 | dev | 570.1 | 558-564 (609-613) | rejected / flat |
| 10 | Reach-the-hub check fixed (hovered to death with enough battery), margin beyond the wind forecast | validation | 580.4, 1 crash | 580.6, 0 crashes | kept |
| 11 | Search depth 14 -> 80 rounds | dev | 558.9 (609.7) | 566.4 (622.3) | gain confirmed, too slow |
| 12 | 4 nearest drones per order, 70% ejection moves, 60 rounds | dev | 558.9 (609.7) | 568.9 (617.6) | kept, 8 s CPU |
| 13 | Fleet mix 35/50/15 instead of 42/33/25 | dev2 | 577.0 (610.5) | 584.7 (618.4) | kept, wins 14/24 |
| 14 | Discount on far-ahead value .005 / .01 | dev, dev2 | - | +2 on dev, -4 / -2 on dev2 | rejected: noise |
| 15 | 11-13 together, v2 -> v3 | validation + public | 586.0 (635.5) | 589.4 (638.6) | accepted |
| 16 | Hover-to-the-end check uses the storm forecast (2.4x drain) | validation | 1 crash | 0 crashes | kept, fixes the pad_shortage_2 crash |
| 17 | Search bounded by evaluation count (per tick and per game) | stress maps | 25.6 s CPU worst | about 15 s | kept, public maps unchanged |
| 18 | Fleet 25/60/15, 50/35/15, 40/60/0 | dev+dev2 | 570.7 (618.8) | 555.6 (601.5), 559.6 (610.4), 570.8 (615.2) | rejected / tie |
| 19 | Runner price .9 / 1.3 | dev+dev2 | 618.8 | 611.6 / 615.2 | flat |
| 20 | Search seed 1 / 2 | dev+dev2 | 618.8 | 615.5 / 616.1 | our seed is about 3 points lucky on these maps |
| 21 | Plans of at most 6 stops | dev+dev2 | 618.8 | 615.4 | rejected |
| 22 | 120 search rounds instead of 60 | dev+dev2 | 618.8 | 613.1 | rejected: more search does not help |
| 23 | Idle drones move ahead of demand (threshold 1.5 / 2.5) | dev | 619.3 | 609.6 / 615.2 | rejected: costs battery, no extra value |
| 24 | Home hubs: ignore pads / prefer central | dev | 619.3 | 619.0 / 618.6 | no effect |
| 25 | Battery price .018 / earlier endgame fade | dev | 619.3 | 616.2 / 617.5 | rejected |
| 26 | Full waiting cost for landing at a dead hub (after the freeze, holdout not used) | dev+dev2 | 618.8 | 618.8 | no effect, reverted |
| 27 | Exact simulator for the leg in progress (after the freeze, holdout not used) | dev+dev2, 2 seeds | 618.8 / 615.5 | 614.4 / 614.9 | rejected: removes the dev_big_recon_3 crash, no gain in score |
| 28 | Exact simulator only for the point-of-no-return check | dev+dev2, 2 seeds | 618.8 / 615.5 | 618.9 / 614.2 | rejected: tie |

## Ablations of the frozen bot (dev+dev2, 48 maps, mean score change +/- standard error)
- no ruin-and-recreate search: -54.7 +/- 4.3
- (almost) no price on drone time: -21.2 +/- 2.9
- recon zones worth nothing: -4.8 +/- 2.2

## Frozen bot (commit f42f2d4)
| Set | Score | Mean | Worst | Crashes | NFZ | Invalid |
|---|---|---|---|---|---|---|
| public (4) | 668.7 | 682.0 | 637.5 | 0 | 0 | 0 |
| validation (24) | 585.1 | 632.4 | 474.6 | 0 | 0 | 0 |
| holdout (16, opened once) | 575.2 | 617.4 | 476.7 | 1 | 0 | 0 |
| starter on holdout | 147.7 | 185.7 | 59.1 | 113 | 88 | 0 |

Probes (lab only, never in the bot): knowing orders 30 ticks early is worth about +18 to +28 mean; 40% more budget about +63.

# Round 2 (paired comparisons, mean difference +/- standard error; lab/pair.py)

New map sets: `generate_b.py` is a second generator with a different design (demand towns, spawn waves, smooth wind, crossing storms, no-fly zones that may cover a hub, overlapping blackouts).
tune_b 32, validation2 64 (32 per generator), storm 112, holdout2 24 (12 per generator). The old holdout moved into validation.

| # | Change | Set | Difference | Crashes / no-fly hits | Verdict |
|---|---|---|---|---|---|
| R1 | Hub under a no-fly zone counts as closed + exact return check + surge reset | validation2 | +8.5 +/- 3.7 (first gen -2.0, second +19.1) | 14 / 16 -> 1 / 0 | kept (safety) |
| | same | storm, 112 maps | +1.6 +/- 1.4 | 15 / 13 -> 6 / 1 | kept |
| | same | old validation + public, 44 maps | -1.2 +/- 1.2 | 1 / 0 -> 0 / 0 | kept |
| R2 | R1 + storm tracked tick by tick in the quick estimate | validation2 | +5.7 +/- 4.6 | 0 / 0 | rejected: 3-6 points worse than R1 alone |
| | same | storm, 112 maps | -1.3 +/- 2.2 | 1 / 1 | rejected |
| R3 | Fleet 30/40/30 | tune_b + dev, 28 maps | -16.8 +/- 4.6 | | rejected |
| R4 | No Heavy, 50/50/0 | same | -2.5 +/- 5.5 (heavy tags -46 and -54, relay and blackout tags up to +40) | | tie; config does not show weights, so no rule can pick |
| R5 | Deadline risk grows with look-ahead, .15 / .4 | tune_b + dev; dev2 | +2.3 +/- 2.0 / -0.9; -2.6 +/- 3.6 / -2.2 | | rejected: noise |
| R6 | End trips at hubs with more demand per drone | tune_b + dev | -1.1 +/- 2.1 | | rejected |
| R7 | Cheaper Heavy time (1.0 instead of 1.6) | tune_b + dev | -2.4 +/- 2.3 | | rejected |
| R8 | Clamp the forecast lookup past the end of the game (IndexError found by the sensitivity test) | 88 maps | +0.0 +/- 0.0 | | kept (bug fix) |

Not tried: rollout look-ahead. Plans are already scored by stepping known orders and forecast hazards, and doubling the search (round 1, #22) did not help.

## Sensitivity (28 maps): LAM -20% -5.0 +/- 2.8; MARGIN +20% -3.1 +/- 2.6; MARGIN -20% -4.7 +/- 3.2.
LAM +20% hit the R8 bug on one map (that map scored 0), so its average is not usable.

## Final comparison
| Set | Round 1 mean / worst quarter | Round 2 mean / worst quarter | Difference | Crashes |
|---|---|---|---|---|
| public (4) | 682.0 / 637.5 | 682.0 / 637.5 | identical replays | 0 -> 0 |
| validation2 (64) | 619.2 / 510.4 | 627.7 / 520.4 | +8.5 +/- 3.7 | 14 -> 1 |
| storm (112) | 585.5 / 470.6 | 587.1 / 474.4 | +1.6 +/- 1.4 | 15 -> 6 |
| **holdout2 (24, opened once for the decision)** | 627.8 / 486.9 | 629.4 / 488.3 | +1.6 +/- 2.2 | 0 -> 0 |
(holdout2 was run again after R8 only to confirm identical scores.)
