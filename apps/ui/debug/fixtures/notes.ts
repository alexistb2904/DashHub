import type { MakeFixture } from "../fixture";
const list = (name: string, note: string, items: { id: string; text: string; done: boolean }[]) => ({
	name,
	note,
	items,
	left: items.filter((i) => !i.done).length,
});
const make: MakeFixture = () => {
	const items = [
		{ id: "a1", text: "Milk", done: false },
		{ id: "a2", text: "Bread", done: true },
		{ id: "a3", text: "Tomatoes", done: false },
		{ id: "a4", text: "Coffee beans", done: false },
		{ id: "a5", text: "Olive oil", done: true },
	];
	const many = Array.from({ length: 35 }, (_, i) => ({
		id: `l${i}`,
		text: i === 0 ? "Supercalifragilisticexpialidocious".repeat(3) : `A very long checklist item number ${i + 1} that goes on and on to test wrapping of the text`,
		done: i % 3 === 0,
	}));
	return {
		state: {
			notes: {
				lists: { main: list("", "Call the plumber on Monday.\nBook the train tickets.", items), groceries: list("Groceries", "", items) },
				left: 3,
			},
		},
		long: {
			notes: {
				lists: { main: list("A very long list name for the stress test of the notes widget Supercalifragilisticexpialidocious", "Long note ".repeat(300).trim(), many) },
				left: 23,
			},
		},
		empty: { notes: { lists: {}, left: 0 } },
		routes: {
			"/p/notes/lists": [
				{ value: "", label: "Notes" },
				{ value: "Groceries", label: "Groceries" },
			],
		},
		widgets: { "notes.list": { list: "", show: "checklist" } },
	};
};
export default make;
