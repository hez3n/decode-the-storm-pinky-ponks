# Engine notes (v2.1.0), checked against the code

E = skyfleet/engine.py, S = skyfleet/scoring.py, V = skyfleet/validator.py, X = skyfleet/security.py, R = run.py

## 1. What is visible
- `config` (E:565-635): hubs+pads, specs, budget, max fleet size, storms at tick 0, wind entries with tick <= 20, blackouts with warn_tick <= 20, ALL recon zones with hidden counts. NOT in config: any order, any NFZ, later wind, storm surge schedule. So the draft can only use hubs, pads, budget, wind at start, recon zones.
- `state` (E:637-708): orders only once spawned; wind entries in (t, t+20] (E:362); NFZ from warn_tick (15 ahead) with exact start/end; blackouts from warn_tick (15 ahead); surge only as status + target radius (10 ahead), no start/end tick (E:441).
- Drone x, y, battery are rounded to 3 decimals in state (E:693-695); storms x, y, vx, vy 3 decimals, radius 2 (E:450).
- `occupied_pads` is last tick's usage (E:748).

## 2. Scoring (S:78-155)
- val = base_reward * {1,2,4}. value = 450 * sum(val*fresh*(1 on time, 0.5 late)) / total. sla = 250 * sum(val*fresh on time) / total.
- total includes unscanned hidden orders (E:1187-1193).
- efficiency = 175 * r/(r+32) * min(1, delivered / (0.30*total_orders)); saturating, r = useful_work / battery_used. useful_work += (weight+2) * dist(ORIGIN hub, drop) (E:978-980).
- early = 60 * sum(val*fresh*slack/span)/total, on-time CRITICAL/URGENT only, span = deadline - spawn.
- safety = 125 * (1 - .20 crash - .05 nfz - .004 invalid), 0 with no deliveries. One NFZ hit = 6.25 points, one crash = 25 points, one invalid = 0.5.
- freshness = max(.35, 1 - decay*(delivered - first_loaded)) (E:374). Grace: deadline < t <= expire.

## 3. Movement (E:772-839)
- step = min(dist to target, max_speed * .55 if START in storm * .5 if START in active NFZ), THEN + 0.35*wind of the current tick, then clamp to the map. Drift applies even when already at the target. Drift is not clipped, so it can push a drone out of a dock/delivery radius or into an NFZ.
- Drain and both hazard tests use the DRIFTED segment (E:801-812). One NFZ hit max per drone per move.
- Exact reachability: after n ticks without storm the reachable set is a disc of radius n*speed centred on p + sum(drift).

## 4. Drain and crash (E:1075-1103)
- move: (base + .035*actual_dist + .12*payload) * 2.4 if segment touches storm + 6 if NFZ. Hover .6*storm + nfz. Deliver .3*storm + nfz off-hub, 0 within 25 of any hub. Load/unload/charge 0.
- Crash if battery + 1e-6 < drain, or battery <= 0 and not within 25 of a hub. Drain is applied before docking.
- A LOAD of any number of orders takes one tick (E:852). DELIVER is one order per tick.

## 5. Pads (E:1019-1037)
- Resolved after all actions, lowest battery ratio first, then id. OUTAGE start..end inclusive gives nothing, status NO_POWER, not invalid. Losers wait at 0 drain.
- One action per tick: charging and loading cannot share a tick.

## 6. Recon, relay, perishable
- Scan: movement segment (or position) within drone.sensor_radius of the zone CENTRE while active (E:533-563). Hidden orders become AVAILABLE at their own hub with deadlines relative to the scan tick.
- UNLOAD: order available at the new hub, same tick for later drones in draft order. first_loaded_tick and origin_hub_id never reset.
- Expired cargo is dropped automatically (E:383-401).

## 7. Failure modes
- Exception, non-list return, invalid draft, limit exceeded: 0 for that map (R:230-268). A crash only costs 25 points plus the drone and cargo.
- The bot constructor runs twice (R:162, R:204): draft instance, then fresh instance.

## Guide/brief versus code
- The guide's folder `participant/` does not exist here; the repo root is it.
- Guide p.8 lists a non-list `decide()` return as an invalid action; the runner makes it FATAL (R:232). V:120 would accept a tuple, but the runner rejects it first.
- Blocked names are rejected on read (ast.Load, X:326), so `open = []` alone passes and its first use fails.
- Efficiency is the saturating curve, not linear.

## Public map statistics (basis for lab/generate.py)
- Spawns uniform on 0..205. Drop >= ~125 from its hub; typical median 220-260, max ~440; relay map median ~600, max 906. x, y in 45..955.
- Weights are a 3-band mix (1-4 / 4-7 / 8-12 kg). >7.5 kg: 12-28%. >4 kg: 35-62%.
- Deadline span: STANDARD 32-50, URGENT 25-38, CRITICAL 21-30, about +0.022 per unit of distance on the relay map only. Grace 22-36 / 20-32 / 18-28.
- Base reward about 97/113/148 + 0.05-0.1*distance, sd 10-17. Decay .020-.035, only URGENT/CRITICAL are perishable.
- Hidden orders: 6-8 near the zone centre, mostly CRITICAL/URGENT, all from one hub.

## Baseline (starter bot, public): 200.95 / 176.90 / 215.88 / 100.22, aggregate 151.51, 8-10 crashes per map

## Status at the freeze
- Submitted bot = commit f42f2d4 = lab/safe/team_bot_final.py. Results and rejected ideas: lab/EXPERIMENTS.md. Video facts: lab/VIDEO_NOTES.md.
- Known flaw: `_around` underestimates a leg that runs alongside a moving storm (31 planned, 44 real in dev_big_recon_3).
- The holdout has been opened (once, plus one crash trace for the notes). Do not tune against it.

## Status after round 2
- Submitted bot = `TEAM_CODE.py` = `team_bot.py` = `lab/safe/round2_final.py`. Round 1 fallback: `lab/safe/round1_bot.py`.
- Fixed: hub under a no-fly zone, return check with the step simulator, back-to-back surges, forecast lookup past the end.
- Known and left alone: two hubs closer than 50 units can make a drone hold; idle drones sometimes use a pad another drone needs (tested, no gain).
- Both holdouts have been opened. Python 3.9.13 is installed (`py -3.9`, use `lab/py39.py`).
