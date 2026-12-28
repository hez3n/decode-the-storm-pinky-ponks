# Video facts (raw material, not a script)

Length 3-5 minutes. Own voice or written captions; AI voiceover is not allowed. Scores are per map, about 1000 maximum.
"48 maps" = our synthetic tuning maps. +/- is the standard error. Changes under about 5 points are noise.

## 1. Strategy and trade-offs (35%)

**Headline (public maps):** starter 151.5, ours 668.7. Crashes 36 -> 0.

| Choice | What we do | Rejected alternative | Measured difference |
|---|---|---|---|
| Fleet | Budget split 35% Scout / 50% Runner / 15% Heavy. On $1000: 5 S, 4 R, 1 H | 25/60/15 | -17.3 mean (48 maps) |
| | | 50/35/15 | -8.4 mean |
| | | No Heavy (45/55/0) | A tie on average (+5.1 +/- 4.8 on 32 new maps). Without the Heavy, heavy-cargo maps drop about 50 points; we keep one as insurance for the worst map |
| | | 30% Scout / 20% Runner / 50% Heavy (earlier bot version, 24 maps) | -27 mean |
| Routing | Every drone holds a multi-stop plan. Each tick: insert new orders at the best place, then 60 rounds of "remove some orders, re-insert them better" | Insertion only | -54.7 +/- 4.3 mean, and three times as many late orders (24.7 vs 8.0 per map) |
| | | 120 rounds | -5.7 +/- 2.9: more search did not help |
| Priority | Order value in real score points (priority x reward x freshness, late = half value and no SLA), minus a price for each tick of drone time | Practically no price on time | -21.2 +/- 2.9 mean, late orders double |
| Battery | Reserve of 4 units when planning a trip, 1 unit once under way, plus 0.4 per tick beyond the 20-tick wind forecast | Reserve of 2 (earlier version, 24 maps) | -5 mean and 2 crashes |
| Hazards | Copy of the engine's movement rules, stepped along the real storm, wind and no-fly schedule | - | 17,276 steps checked against the engine: 0 mismatches |
| Recon | A hidden order counts as 35% of an average order | Ignore recon | Unclear: -4.8 +/- 2.2 on 48 older maps, +2.6 +/- 2.8 on 32 newer ones |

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

- Two independent map generators. The second was written after the first bot was frozen, with different hub layouts, order clusters, spawn waves, weights and hazard paths.
- The bot uses no hub names, coordinates or order lists.
- **The best story: the second generator found a weakness the first could not.** A no-fly zone on top of a hub appeared on none of our first maps. On the new ones the round 1 bot lost 14 drones and had 16 no-fly hits on 64 maps. After the fix: 1 crash, 0 hits.

| Set | Round 1 mean | Round 2 mean | Round 2 worst quarter | Crashes |
|---|---|---|---|---|
| validation2 (64, both generators) | 619.2 | 627.7 | 520.4 | 14 -> 1 |
| Storm-heavy maps (112) | 585.5 | 587.1 | 474.4 | 15 -> 6 |
| Final holdout (24, opened once to decide) | 627.8 | 629.4 | 488.3 | 0 -> 0 |

- On the final holdout the two bots tie (+1.6 +/- 2.2). The gain from round 2 is safety, not a higher score on ordinary maps.
- Stress tests, 27 of 27 runs without errors or invalid actions: 3x orders, one hub, 3x storms, $240 budget, non-ASCII hub names, injected faults.
- The emergency fallback fired 0 times on 32 validation maps.
- CPU: 3-5 s of the 30 s limit on public maps, 14.7 s on the heaviest storm map we measured alone. Search is limited by counting work, so replays are identical.

### What each feature is worth (switched off one at a time, 32 maps, both generators)
| Switched off | Change in mean score |
|---|---|
| Re-planning search (remove and re-insert orders) | -51.7 +/- 6.3 |
| Price on drone time | -11.2 +/- 4.3 |
| Round 2 safety fixes (64 maps) | -8.5 +/- 3.7, and 14 crashes instead of 1 |
| Recon | +2.6 +/- 2.8 (no measurable value here) |
| The one Heavy | +5.1 +/- 4.8 (tie; insurance only) |

### An idea that failed
We tracked every storm tick by tick in the planner's quick estimate. It was more accurate and nearly removed crashes, but the bot became too cautious and scored 3-6 points less than the simpler fix. We dropped it.

## 4. Honest limitations (15%)

- **Heavy cargo:** 13.4% of map value is heavy orders we never take (34% on heavy-cargo maps).
- **Lighter orders:** 14.6% of value is never picked up and 5.9% arrives late, while drones sit idle 27% of the time. They are often at the wrong hub. Sending them ahead of demand did not help in any test.
- **Weakest maps:** heavy cargo and long-distance hub layouts.
- **Some drones still crash:** 6 on 112 storm-heavy maps, 1 on 64 mixed maps. In the storm cases the drone was already flying back to a hub when wind and storms made the trip longer than its battery.
- **Blackouts are announced only 15 ticks ahead**, so drones already flying can end up stuck at a dead hub (moment 5).
- **Both generators are our own guesses** at the private maps.
- **Python 3.9:** the bot runs there with the same scores on the public maps. The kit's own checker does not run on 3.9 (it needs `ast.MatchClass`, added in 3.10).

### How AI was used (edit this to match what you did)
- An independent AI reviewer audited the bot against the engine: positions and battery matched on 64,408 of 64,409 moves.
- Claude Code (Anthropic) read the engine, wrote the controller, the map generator and the test tools, and ran the experiments, from a written brief by the team that set the goals, phases, rules and acceptance test.
- Every number above comes from a run on our machine. Full log: `lab/EXPERIMENTS.md`, including the rejected ideas.
