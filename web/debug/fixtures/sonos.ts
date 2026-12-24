import type { MakeFixture } from "../fixture";
const make: MakeFixture = (T) => {
	const build = (names: string[], long: boolean) => {
		const rooms: Record<string, unknown> = {};
		const groups: Record<string, unknown> = {};
		names.forEach((name, i) => {
			const id = `RINCON_${String(i).padStart(4, "0")}01400`;
			const lead = i % 3 === 0 ? id : `RINCON_${String(i - (i % 3)).padStart(4, "0")}01400`;
			const playing = i % 3 !== 2;
			rooms[id] = { name, group: lead, volume: ((i * 17) % 100) / 100, muted: i % 4 === 3, playing, coordinator: lead === id };
			if (lead === id) {
				const members = names.map((_, k) => `RINCON_${String(k).padStart(4, "0")}01400`).filter((_, k) => k >= i && k < i + 3 && (k === i || k % 3 !== 0));
				groups[id] = {
					has: true,
					title: long ? "An Extremely Long Track Title That Keeps Going And Going Without Any Sign Of Stopping Anytime Soon" : `Evening Drive ${i}`,
					artist: long ? "The Antidisestablishmentarianism Philharmonic Orchestra and Chorus" : "Northern Lights",
					album: "Night Signals",
					art: true,
					playing,
					pos: 62,
					at: T - 5,
					dur: 241,
					key: `x-sonos-spotify:track${i}|Evening Drive`,
					can: { seek: true },
					members,
				};
			}
		});
		return { rooms, groups };
	};
	const a = build(["Living Room", "Kitchen", "Bedroom", "Office"], false);
	const b = build(
		Array.from({ length: 12 }, (_, i) => `Room ${i + 1} with a very long name that overflows ${"x".repeat(60)}`),
		true
	);
	const base = (count: number) => ({ connected: true, problem: "", playing: true, count });
	return {
		state: { sonos: base(4), sonos_rooms: a.rooms, sonos_groups: a.groups },
		long: { sonos: base(12), sonos_rooms: b.rooms, sonos_groups: b.groups },
		empty: { sonos: { connected: false, problem: "none", playing: false, count: 0 }, sonos_rooms: {}, sonos_groups: {} },
		routes: {
			"/p/sonos/rooms": ["Bedroom", "Kitchen", "Living Room", "Office"].map((label) => ({ value: label, label, icon: "speaker" })),
		},
		widgets: { "sonos.rooms": {}, "sonos.player": {} },
	};
};
export default make;
