---
title: Sim racing
description: Turn a phone or tablet into a racing dash with revs, gaps, tyres, fuel and a track map.
order: 470
---

# Sim racing

Turns a phone or tablet into a racing dash: gear, revs, shift lights, the gap to your best lap, tyres, fuel, flags, a track map and the cars around you. DashHub finds the running game by itself.

1. Open **Sim racing** in **Editor → Extensions**. It's on from the start.
2. Under **Games on this PC**, press the button next to your game. On Windows, DashHub finds Assetto Corsa, Competizione, F1 23 to F1 25, DiRT Rally 2.0 and BeamNG.drive by itself, and the button sets them up. For the other games, follow [the list of games](sim-racing-games.md), or tap an empty dash to read the same steps on the screen.
3. Add the **Racing dash** widget. For a phone on a wheel stand, give it a page of its own and make it fill the page. It works upright and on its side.
4. No game at hand? Set **Demo drive** to a GT race, a formula race or a rally stage, and place your widgets while it runs. A real game takes over as soon as it starts.

## Widgets

- **Racing dash:** four designs. **Digital** and **Race car** have up to nine values to pick. **Analog** has a rev counter, a speedometer and up to four values. **Rev arc** fits a small tile, with up to two values. The rev counter takes its range from the car, the speedometer starts at 320 km/h or 200 mph and grows for a faster car, and the shift lights follow its own shift point when the game gives it. A change to the traction control, the ABS, the engine map or the brake bias shows large for a moment.
- **Track map:** the **Full track**, a close view that can **Follow my car**, a **Ring**, a **Line** and a bare **Outline**. Colour the track by sector times, by your speed or by the time you win and lose. A rally stage shows as your way to the finish.
- **Opponents:** the cars around you on track with their gap in seconds, or the race order.
- **Radar:** the cars close to you, up to the **Distance** you choose.
- **Flags and pit limiter:** fills its tile with the colour of the flag.
- **Tyres**, **Fuel and battery**, **Timing and sectors**, **Lap times** and **Stints**.

**Track map:** in Assetto Corsa, the drawing comes from the game's own files. Everywhere else, DashHub draws the track during your first clean lap, then keeps it on this PC for next time. A lap that the game invalidates, or with a trip to the pits or a jump, doesn't count. Forza Horizon doesn't say which track you're on, so its map isn't kept for next time. BeamNG.drive has no map.

**Fuel:** the use per lap is the average of your last five full laps. Out laps, in laps, laps that don't count and laps behind the safety car are left out. **Laps of fuel to keep** is added to the fuel to put in. In a timed race, the number of laps left is worked out from your own pace, so it can be one lap off. If you are a lap down, your race ends sooner than DashHub thinks and the fuel to add is too high by that lap. F1 cars can't refuel, so nothing to add shows there. In a car with virtual energy, the laps left follow whichever runs out first.

**Gap to your best lap:** the usual one compares you with your best valid lap since you got on track, at the same place on the track. It appears after your first full lap. On a rally stage, it compares you with your best run on that stage with the same car, as long as you keep playing. When the game has a delta of its own, you can pick it too, as **Game's delta**.

**Sectors:** green is your own best and yellow is slower. Purple is the best of your class, so it only shows in games that share the times of the others, or when you drive alone.

## Smoothness

**Updates** sets how often the needles, the speed and the rev lights move: 10, 20, 30 or 60 times a second. 20 is the default and moves smoothly, because the screen fills in between two updates. 60 is quicker to react and uses more battery. Tyres, fuel and times keep their own slower pace, and a screen only receives what its page shows.

DashHub listens to the game only while a screen shows one of these widgets, or while an automation or another part of your setup uses its values. If you filled in **Also send it to port** (under **Advanced options**) or share a game with another program, it keeps listening so the other program gets everything. Nothing leaves this PC, except to your own screens.

## Pages that follow the car or the track

Every value in [the list of values](sim-racing-values.md) works in the **Value**, **Gauge** and **Key figure** widgets as `{simracing.car}`, in the rules of a button and in automations. In **Automations and APIs**, use one as the condition that opens a page or a profile. For example:

- `simracing.on` is true: open your racing page when a race starts.
- `simracing.game` is `acc`: the page made for Competizione.
- `simracing.car_id` is `ferrari_296_gt3`, or `simracing.car_class` is `GT3`: the page of that car or class.
- `simracing.track_id` is `spa`: the notes you keep for that track.
- `simracing.session` is `qualifying`: the big delta instead of the fuel.

To know the exact text for your car or track, put `{simracing.car_id}` and `{simracing.track_id}` in a **Value** tile and drive.
