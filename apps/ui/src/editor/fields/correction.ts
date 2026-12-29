export type White = { level: number; to: string };
export type Match = { from: string; to: string };
export type Profile = { id: string; name: string; whites: White[]; colors: Match[]; least: number; reach: number; vivid: number; curve: number };
export type Corrections = { profiles?: Profile[]; lights?: Record<string, string> };
// Which color of a profile is being set: its place among the whites or among the colors.
export type Spot = { of: "whites" | "colors"; at: number };

export const HEX = /^#[0-9a-f]{6}$/;
export const partsOf = (hex: string) => [1, 3, 5].map((i) => Number.parseInt(hex.slice(i, i + 2), 16));
export const hexOf = (rgb: number[]) =>
	`#${rgb
		.map((c) =>
			Math.max(0, Math.min(255, Math.round(c)))
				.toString(16)
				.padStart(2, "0")
		)
		.join("")}`;
export const gray = (level: number) => hexOf([level, level, level]);

const GUIDE = [255, 128, 64, 40];
const PRIMARIES = ["#ff0000", "#00ff00", "#0000ff"];

export const freshId = () => `p${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`;

export function wantedOf(profile: Profile, { of, at }: Spot) {
	return of === "whites" ? gray(profile.whites[at].level) : profile.colors[at].from;
}

export function setTo(profile: Profile, { of, at }: Spot, to: string): Profile {
	return of === "whites"
		? { ...profile, whites: profile.whites.map((w, i) => (i === at ? { ...w, to } : w)) }
		: { ...profile, colors: profile.colors.map((c, i) => (i === at ? { ...c, to } : c)) };
}

// A white that gets dimmer keeps its balance.
export function setLevel(profile: Profile, at: number, level: number, balance = profile.whites[at]): Profile {
	return { ...profile, whites: profile.whites.map((w, i) => (i === at ? { level, to: hexOf(partsOf(balance.to).map((c) => (c * level) / balance.level)) } : w)) };
}

// What the guide goes through, starting from what the light already has.
export function guided(name: string, from?: Profile): Profile {
	const whites = from?.whites ?? [];
	return {
		id: freshId(),
		name,
		whites: GUIDE.map((level) => whites.find((w) => w.level === level) ?? { level, to: gray(level) }),
		colors: [...PRIMARIES.map((c) => from?.colors.find((m) => m.from === c) ?? { from: c, to: c }), ...(from?.colors ?? []).filter((m) => !PRIMARIES.includes(m.from))],
		least: GUIDE.at(-1)!,
		reach: from?.reach ?? 1,
		vivid: from?.vivid ?? 1,
		curve: from?.curve ?? 1,
	};
}

// The guide moves on from a white it just set: the next one starts with the same balance, unless it has its own.
export function carry(profile: Profile, at: number): Profile {
	const [done, next] = [profile.whites[at], profile.whites[at + 1]];
	if (!next || next.to !== gray(next.level)) return profile;
	return setTo(profile, { of: "whites", at: at + 1 }, hexOf(partsOf(done.to).map((c) => (c * next.level) / done.level)));
}
