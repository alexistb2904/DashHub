---
title: Sim racing values
description: Every value a racing game can send to your widgets and automations.
order: 490
---

# Sim racing values

A name is always there, and empty (`null` in HTML) when the game doesn't give it. Only the cars in the lists leave out what they don't have. Speeds, temperatures, pressures and volumes follow the units of the settings. A screen receives a group only when its page uses it.

| Group | Names |
| --- | --- |
| `simracing` | `on`, `status` (off, driving, paused, replay, watching), `demo`, `game` (ac, acc, ace, acr, iracing, lmu, raceroom, ams2, pc2, f1, forza, horizon, dr2, beamng), `title` |
|  | `car`, `car_id`, `car_class`, `track`, `track_id`, `layout`, `length` (metres), `session` (practice, qualifying, race, hotlap, time_attack, drift, drag, stage, cruise), `driver` |
|  | `position`, `cars`, `class_position`, `class_cars`, `gap` and `gap_behind` (seconds) |
|  | `lap`, `laps`, `laps_to_go`, `time_left`, `distance_left` (metres, in a stage), `last`, `best`, `valid`, `lap_kind` (out, in), `sectors` (how many), `driver_time_left` |
|  | `flag` (yellow, blue, white, green, red, black, orange, checkered, penalty, sc, vsc, formation, slippery), `yellow_sectors`, `pit` (limiter, lane), `pits`, `pits_to_do`, `incidents`, `warnings`, `penalties`, `beside` (left, right, both, two_left, two_right), `aid` (drs, overtake), `aid_on` |
|  | `unit`, `temp`, `pressure`, `volume` (the units of the settings), `problem` |
| `simracing_live` | `gear`, `speed`, `rpm`, `lights` (0 to 15), `shift`, `time`, `delta` (to your best lap), `delta_last` (to the lap before), `delta_game`, `predicted`, `spot` (0 to 1 along the lap), `throttle`, `brake`, `clutch`, `steer` (-100 to 100), `boost` |
| `simracing_motion` | `g_lateral`, `g_longitudinal`, `g_vertical`, `x`, `y` (metres, in the game's own coordinates), `heading` (degrees). The side a positive `g_lateral` points to depends on the game. |
| `simracing_car` | `max_rpm`, `shift_rpm`, `max_boost`, `tc`, `tc_cut`, `tc_on`, `abs`, `abs_on`, `map`, `bias` (front, in %), `water`, `oil`, `oil_pressure`, `damage` (%), `lights`, `wiper`, `tyre_set`, `power`, `torque` |
| `simracing_tyres` | `compound`, `age`, `stop` (true when they date from your last stop), `cold`, `hot`, `low`, `high`, then `fl`, `fr`, `rl` and `rr`, and the same four in `wheels`. Each has `temp`, `inner`, `middle`, `outer`, `surface`, `pressure`, `wear` (%), `brake` and `heat` (1 is ideal, in Assetto Corsa EVO). Example: `simracing_tyres.fl.pressure`. |
| `simracing_fuel` | `level`, `unit`, `percent`, `capacity`, `per_lap`, `last_lap`, `laps`, `margin` (laps to spare), `to_finish`, `add`, `battery` (%), `energy` (virtual energy, in %) |
| `simracing_sectors` | `number`, `now` and `last` (lists of `time` and `mark`: best, own, slow, or empty on a lap that doesn't count), `best`, `ideal` |
| `simracing_weather` | `air`, `track`, `sky`, `rain`, `rain_10` and `rain_30` (in ten and thirty minutes), `rain_percent`, `wetness` (1 to 7, iRacing), `grip`, `grip_level`, `wind` |
| `simracing_cars` | `me`, `classes`, `list` and `hint` (why the other cars are missing). Each car has `id`, `me`, `number`, `driver`, `short`, `car`, `class`, `color`, `position`, `class_position`, `lap`, `laps_ahead`, `to_leader` and `laps_down` (races only), `spot`, `gap`, `metres`, `pit`, `pace`, `last`, `best`, `compound`. |
| `simracing_spots` | `me`, `heading` and `cars`, ten times a second: one `[id, x, y, spot]` for each car |
| `simracing_track` | `id`, `name`, `layout`, `length`, `closed`, `source` (file, learned), `learning` (%), `box` (`[x, y, width, height]`), `path` (an SVG path in metres), `points` (`[x, y, spot]`), `sectors`, `corners` (`[name, start, end]`) |
| `simracing_laps` | the last 30 laps: `[number, seconds, 1 or 0 when it doesn't count, "out", "in" or null]` |
| `simracing_stints` | one entry for each stint: `n`, `laps`, `time`, `best`, `average` |
| `simracing_raw` | everything else the game holds, under the game's own fields. Put `{simracing_raw}` in a **Value** tile to look at it. It can change with the game, and it's only sent while something reads it. |

View-only screens don't see the names of the drivers, and `simracing_raw` stays empty there.
