export const ZONES: [string, string][] = [
	["Europe/Paris", "hub.city_paris"],
	["Europe/London", "hub.city_london"],
	["America/New_York", "hub.city_new_york"],
	["America/Toronto", "hub.city_montreal"],
	["America/Los_Angeles", "hub.city_los_angeles"],
	["America/Sao_Paulo", "hub.city_sao_paulo"],
	["Africa/Casablanca", "hub.city_casablanca"],
	["Asia/Dubai", "hub.city_dubai"],
	["Indian/Reunion", "hub.city_reunion"],
	["Asia/Kolkata", "hub.city_mumbai"],
	["Asia/Shanghai", "hub.city_beijing"],
	["Asia/Tokyo", "hub.city_tokyo"],
	["Australia/Sydney", "hub.city_sydney"],
	["UTC", "hub.city_utc"],
];

export function zoneOk(zone: unknown) {
	if (!zone || typeof zone !== "string") return undefined;
	try {
		new Intl.DateTimeFormat("en-US", { timeZone: zone });
		return zone;
	} catch {
		return undefined;
	}
}

const formats = new Map<string, Intl.DateTimeFormat>();

// minutes: the wall clock in that zone, counted in minutes since 1970, so two zones can be compared.
export function wallTime(date: Date, zone?: string) {
	const key = zone ?? "";
	let f = formats.get(key);
	if (!f) {
		f = new Intl.DateTimeFormat("en-US", {
			timeZone: zone,
			hourCycle: "h23",
			year: "numeric",
			month: "numeric",
			day: "numeric",
			hour: "numeric",
			minute: "numeric",
			second: "numeric",
		});
		formats.set(key, f);
	}
	const p: Record<string, number> = {};
	for (const x of f.formatToParts(date)) p[x.type] = Number(x.value);
	const h = p.hour % 24;
	return { h, m: p.minute, s: p.second, minutes: Date.UTC(p.year, p.month - 1, p.day, h, p.minute) / 60000 };
}

const FR = ["minuit", "une", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix", "onze", "midi"];
const EN = ["midnight", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "noon"];

export function inWords(h: number, m: number, lang: string): [string, string] {
	const five = Math.round(m / 5) * 5;
	const to = five > 30;
	const hour = (h + (to ? 1 : 0)) % 24;
	const left = to ? 60 - five : five;
	const n = hour === 0 ? 0 : hour === 12 ? 12 : hour % 12;
	if (lang === "fr") {
		const name = n === 0 || n === 12 ? FR[n] : `${FR[n]} ${n === 1 ? "heure" : "heures"}`;
		const half = n === 0 || n === 12 ? "et demi" : "et demie";
		const after = to
			? ["", "moins cinq", "moins dix", "moins le quart", "moins vingt", "moins vingt-cinq"][left / 5]
			: ["", "cinq", "dix", "et quart", "vingt", "vingt-cinq", half][left / 5];
		return ["Il est", after ? `${name} ${after}` : name];
	}
	const name = EN[n];
	if (!left) return ["It's", n === 0 || n === 12 ? name : `${name} o'clock`];
	const said = ["", "five", "ten", "quarter", "twenty", "twenty-five", "half"][left / 5];
	return ["It's", `${said} ${to ? "to" : "past"} ${name}`];
}
