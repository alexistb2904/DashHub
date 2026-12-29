import type { MakeFixture } from "../fixture";
const make: MakeFixture = () => ({
	state: {
		lights: {
			connected: true,
			on: { a: true, b: true, c: false },
			brightness: { a: 0.8, b: 1, c: 0 },
			names: { a: "Desk strip", b: "Shapes", c: "Lamp" },
			brands: { a: "Govee", b: "Nanoleaf", c: "WiZ" },
			colors: { a: true, b: true, c: false },
			whites: { a: true, b: false, c: true },
		},
	},
	long: { lights: { connected: true, on: { a: true }, brightness: { a: 1 }, names: { a: "Supercalifragilisticexpialidocious living room ceiling" }, brands: { a: "Govee" } } },
	empty: { lights: { connected: false, on: {}, brightness: {}, names: {}, brands: {} } },
	routes: {},
	widgets: { "lights.list": { title: "", lights: [] } },
});
export default make;
