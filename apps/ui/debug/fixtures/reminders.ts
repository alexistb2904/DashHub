import type { MakeFixture } from "../fixture";
const day = (t: number) => new Date(t * 1000).toISOString().slice(0, 10);
const item = (id: string, text: string, when: number | null, o: Record<string, unknown> = {}) => ({
	id,
	text,
	when,
	offset: 0,
	snoozed: false,
	repeat: "none",
	done: false,
	overdue: false,
	from_list: false,
	all_day: false,
	list: "",
	...o,
});
const wrap = (T: number, items: ReturnType<typeof item>[]) => {
	const waiting = items.filter((i) => !i.done);
	const due = items.filter((i) => i.overdue);
	return {
		items,
		due_count: due.length,
		due: Object.fromEntries(due.map((i) => [i.id, true])),
		count: waiting.length,
		next: waiting[0] ?? null,
		minutes_to_next: waiting.find((i) => !i.overdue) ? Math.ceil((waiting.find((i) => !i.overdue)!.when! - T) / 60) : null,
		snooze: 10,
		today: day(T),
		tomorrow: day(T + 86400),
		offset: 0,
	};
};
const make: MakeFixture = (T) => ({
	state: {
		reminders: wrap(T, [
			item("r1", "Call the dentist", T - 1800, { overdue: true }),
			item("r2", "Take the bread out of the oven", T + 600),
			item("r3", "Stand-up meeting", T + 7200, { repeat: "weekdays" }),
			item("r4", "Water the plants", T + 86400 + 3600, { repeat: "weekly" }),
			item("r5", "Pay the rent", T + 5 * 86400, { repeat: "monthly" }),
			item("r6", "Snoozed one", T + 1200, { snoozed: true }),
			item("apple:1", "Renew the passport", Math.floor(T / 86400) * 86400, { all_day: true, list: "Home" }),
			item("apple:2", "Find a present for Tom", null, { list: "Ideas" }),
			item("r7", "Send the invoice", T - 7200, { done: true }),
		]),
	},
	long: {
		reminders: wrap(
			T,
			Array.from({ length: 35 }, (_, i) =>
				item(
					`r${i}`,
					i === 0 ? "Supercalifragilisticexpialidocious".repeat(3) : `A very long reminder text number ${i + 1} that needs to wrap or be cut properly in the list`,
					T + (i - 3) * 5400,
					{ overdue: i < 3, repeat: i % 4 === 0 ? "daily" : "none", done: i % 9 === 8 }
				)
			)
		),
	},
	empty: { reminders: wrap(T, []) },
	routes: {},
	widgets: { "reminders.list": { done: true, add: true } },
});
export default make;
