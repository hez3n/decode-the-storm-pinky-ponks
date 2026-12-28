# Video facts (raw material, not a script)

Length 3-5 minutes. Own voice or written captions; AI voiceover is not allowed. Scores are per map, about 1000 maximum.
"48 maps" = our synthetic tuning maps. +/- is the standard error. Changes under about 5 points are noise.

## 1. Strategy and trade-offs (35%)

**Headline (public maps):** starter 151.5, ours 668.7. Crashes 36 -> 0.

| Choice | What we do | Rejected alternative | Measured difference |
|---|---|---|---|
| Fleet | Budget split 35% Scout / 50% Runner / 15% Heavy. On $1000: 5 S, 4 R, 1 H | 25/60/15 | -17.3 mean (48 maps) |
| | | 50/35/15 | -8.4 mean |
| | | No Heavy (40/60/0) | -3.6 mean, same score: a tie. We kept one Heavy because heavy-cargo maps were 34 points better with it |
| | | 30% Scout / 20% Runner / 50% Heavy (earlier bot version, 24 maps) | -27 mean |
| Routing | Every drone holds a multi-stop plan. Each tick: insert new orders at the best place, then 60 rounds of "remove some orders, re-insert them better" | Insertion only | -54.7 +/- 4.3 mean, and three times as many late orders (24.7 vs 8.0 per map) |
| | | 120 rounds | -5.7 +/- 2.9: more search did not help |
| Priority | Order value in real score points (priority x reward x freshness, late = half value and no SLA), minus a price for each tick of drone time | Practically no price on time | -21.2 +/- 2.9 mean, late orders double |
| Battery | Reserve of 4 units when planning a trip, 1 unit once under way, plus 0.4 per tick beyond the 20-tick wind forecast | Reserve of 2 (earlier version, 24 maps) | -5 mean and 2 crashes |
| Hazards | Copy of the engine's movement rules, stepped along the real storm, wind and no-fly schedule | - | 17,276 steps checked against the engine: 0 mismatches |
| Recon | A hidden order counts as 35% of an average order | Ignore recon | -4.8 +/- 2.2 mean |

Why one Heavy: speed 22 is too slow to change hubs before most deadlines expire. We accept losing most cargo above 7.5 kg.

## 2. Replay moments (30%)

Files in `lab/replays/`: `<map>_baseline.json` and `<map>_final.json`.
Load the baseline as run A and the final as run B: `...` menu -> Compare runs. `V` = presentation mode.

| # | Map, ticks | Drone | What to point at |
|---|---|---|---|
| 1 | pub_04_frontier_relay, 24-45 | D08_S, then D06_R and D09_S | **Recon payoff.** D08_S turns off its route to H3 at tick 24 and scans R1 at tick 28: 8 hidden orders appear. At tick 29, D06_R loads 3 in one stop and D09_S loads 2. First drops at ticks 38 and 41 (CRITICAL, on time). 7 of the 8 are delivered |
| 2 | pub_03_cold_chain_surge, 123-131 | D09_S | **No-fly detour.** Loads O088 and O090 at H1 and flies around active NFZ-1, passing about 2 units outside the edge at ticks 128-129. Drops O090 at tick 131. No violation |
| 3 | pub_02_gale_corridor, 102-111 | D07_S | **Storm detour.** Skirts storm S2 on the way to H3, staying 6-20 units outside while the storm moves. Path 15% longer than straight, but storm contact costs 2.4x battery |
| 4 | pub_03_cold_chain_surge, 90-117 | D08_S, then D06_S | **Relay.** D08_S loads O066 at H1 (tick 90) and leaves it at H2 (tick 99). D06_S picks it up at tick 111 and delivers on time at tick 117. Honest note: this comes from re-planning; the bot does not plan relays on purpose |
| 5 | pub_04_frontier_relay, 95-150 | D07_S, D08_S, D06_R; then D09_S | **Blackout, good and bad.** H3 is announced at tick 95 and dark 110-150. D07_S and D08_S charge there before it goes dark. **The mistake:** D09_S lands with 19 battery at tick 114 and waits until tick 150. At tick 141 six drones are stuck there (D02_R, D03_R, D04_R, D06_R, D08_S, D09_S). 132 drone-ticks lost |
| 6 | pub_01_valley_ops, 46-94 (compare) | baseline fleet | **Before and after.** Eight of nine crashes in the baseline happen in this window. Ours: none. Final 201.0 vs 706.7 |

| Public map | Starter | Ours | Delivered | On time | Crashes |
|---|---|---|---|---|---|
| pub_01 | 201.0 | 706.7 | 28 -> 100 of 145 | 22 -> 96 | 9 -> 0 |
| pub_02 | 176.9 | 679.9 | 26 -> 103 of 155 | 20 -> 101 | 8 -> 0 |
| pub_03 | 215.9 | 704.0 | 38 -> 116 of 160 | 26 -> 103 | 9 -> 0 |
| pub_04 | 100.2 | 637.5 | 15 -> 81 of 145 | 10 -> 75 | 10 -> 0 |

## 3. Generalisation (20%)

- 88 synthetic maps from our own generator, in 8 themes: mixed, tight budget, heavy cargo, few pads, rolling blackouts, spread-out hubs, big recon, everything at once.
- 48 for tuning, 24 to accept or reject changes, 16 kept closed until the bot was frozen and then opened **once**.
- Nothing in the bot depends on a map: no hub names, coordinates or order lists.

| Set | Score | Mean | Worst map |
|---|---|---|---|
| Validation (24) | 585.1 | 632.4 | 474.6 (spread-out hubs) |
| Holdout (16) | 575.2 | 617.4 | 476.7 (spread-out hubs) |
| Starter on holdout | 147.7 | 185.7 | 59.1 |

- Better than the starter on 16 of 16 holdout maps.
- Holdout best to worst: big recon 734.8, spread-out hubs 476.7.
- Stress tests: 3x the orders, one hub only, 3x the storms, $240 budget, non-ASCII hub names: no errors, no invalid actions. Two drones crashed on one single-hub map, and there were 2 no-fly hits on one 3x-storm map.
- With 35-45 faults injected per game, the fallback still scored 496-557.
- CPU about 4-6 s of the 30 s limit on public maps. Search is limited by counting work, not by time, so replays are identical.

## 4. Honest limitations (15%)

- **Heavy cargo is mostly lost.** Orders above 7.5 kg that expire are worth about 19% of all value on the map (24 maps).
- **Runner-weight orders:** about 9% of map value expires and 2% arrives late.
- **Spread-out hubs are our weakest maps** (475, 477, 509, 510 and 600 on the five in validation and holdout).
- **Blackouts are announced only 15 ticks ahead**, so drones already flying can end up stuck at a dead hub (moment 5). Charging the full wait in the planner changed nothing (+0.0 +/- 1.4).
- **A few drones still run out of battery:** 1 crash in 48 tuning maps, 1 in 16 holdout maps. The one we traced (tuning map `dev_big_recon_3`, D03_R, ticks 64-77) flew alongside a moving storm. The planner's quick estimate said 31 battery, the real cost was 44. Using the exact simulator there removed the crash but did not raise the average score, so we left it out.
- **It only reacts.** Knowing orders 30 ticks early would add about 18-28 points. Sending idle drones ahead of demand made it worse (-4 to -10).
- **The synthetic maps are our own guess** at the private ones, built from the four public maps.
- **Python 3.9 was not tested by running it.** Checked by parsing with 3.9 rules; run on 3.13 and 3.15.

### How AI was used (edit this to match what you did)
- Claude Code (Anthropic) read the engine, wrote the controller, the map generator and the test tools, and ran the experiments, from a written brief by the team that set the goals, phases, rules and acceptance test.
- Every number above comes from a run on our machine. Full log: `lab/EXPERIMENTS.md`, including the rejected ideas.
