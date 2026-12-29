---
title: A custom HTML racing dash
description: A complete racing dash in HTML to paste in a widget and change.
order: 500
---

# A custom HTML racing dash

Paste this in a **Custom HTML** widget. It shows the gear, the speed, the delta and the track with every car on it, takes the colour of your car or class, and turns the gear blue at the shift point. `dashhub.on` runs again each time one of the values you name changes, up to 60 times a second, and nothing is drawn twice. Write each name in full and between quotes, since that's how DashHub knows which values to send.

```html
<style>
	#dash {
		display: grid;
		grid-template: 1fr auto / 1fr 1fr;
		gap: 3%;
		height: 100%;
		box-sizing: border-box;
		padding: 4%;
		border-top: 1.5vh solid var(--team, var(--accent));
		font-variant-numeric: tabular-nums;
	}
	#gear {
		font: 700 min(58vh, 30vw) / 1 system-ui;
		text-align: center;
	}
	#dash.shift #gear {
		color: #4a7dff;
	}
	#map {
		width: 100%;
		height: 100%;
		min-height: 0;
		overflow: visible;
	}
	#map path {
		fill: none;
		stroke: var(--text-2);
		stroke-width: 6;
		vector-effect: non-scaling-stroke;
	}
	#map circle {
		fill: var(--text);
	}
	#map .me {
		fill: var(--team, var(--accent));
	}
	#low {
		grid-column: 1 / -1;
		display: flex;
		justify-content: space-between;
		font: 600 min(9vh, 5vw) system-ui;
	}
</style>
<div id="dash">
	<div id="gear"></div>
	<svg id="map">
		<path />
		<g></g>
	</svg>
	<div id="low"><span id="speed"></span><span id="delta"></span><span id="where"></span></div>
</div>
<script>
	// One colour per car or per class. Read simracing.car_id on a Value tile to know yours.
	const TEAMS = { ferrari_296_gt3: "#e0202a", GT4: "#4a90ff" };
	const $ = (id) => document.getElementById(id);
	const road = document.querySelector("#map path"),
		cars = document.querySelector("#map g");
	let drawn, spots;

	dashhub.on((s) => {
		const dash = $("dash");
		dash.classList.toggle("shift", s["simracing_live.shift"] === true);
		$("gear").textContent = s["simracing_live.gear"] ?? "-";
		$("speed").textContent = `${s["simracing_live.speed"] ?? "-"} ${s["simracing.unit"] === "mph" ? "mph" : "km/h"}`;
		const delta = s["simracing_live.delta"];
		$("delta").textContent = delta == null ? "" : (delta > 0 ? "+" : "") + delta.toFixed(2);
		$("where").textContent = s["simracing.track"] ?? "";
		const team = TEAMS[s["simracing.car_id"]] ?? TEAMS[s["simracing.car_class"]];
		team ? dash.style.setProperty("--team", team) : dash.style.removeProperty("--team");

		// The drawing of the track changes with the track, so it is only set when it is a new one
		const path = s["simracing_track.path"],
			box = s["simracing_track.box"];
		if (path !== drawn) {
			drawn = path;
			road.setAttribute("d", path ?? "");
			if (box) $("map").setAttribute("viewBox", `${box[0] - 60} ${box[1] - 60} ${box[2] + 120} ${box[3] + 120}`);
		}
		// The cars move ten times a second: [id, x, y, share of the lap]
		const list = s["simracing_spots.cars"] ?? [],
			me = s["simracing_spots.me"],
			now = JSON.stringify(list);
		if (now === spots) return;
		spots = now;
		while (cars.children.length < list.length) cars.append(document.createElementNS("http://www.w3.org/2000/svg", "circle"));
		[...cars.children].forEach((dot, i) => {
			const [id, x, y] = list[i] ?? [];
			dot.style.display = x == null ? "none" : "";
			if (x == null) return;
			dot.setAttribute("cx", x);
			dot.setAttribute("cy", y);
			dot.setAttribute("r", id === me ? 32 : 20);
			dot.setAttribute("class", id === me ? "me" : "");
		});
	});
</script>
```

Set **Demo drive** to a GT race to try it without a game.
