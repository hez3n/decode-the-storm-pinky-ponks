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

Probes (lab only, never in the bot): knowing orders 30 ticks early is worth about +18 to +28 mean; 40% more budget about +63.
