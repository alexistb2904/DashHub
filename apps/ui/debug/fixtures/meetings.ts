import type { MakeFixture } from "../fixture";
const make: MakeFixture = () => ({
	state: { meetings: { in_call: true, app: "zoom", mic: true, camera: true } },
	long: { meetings: { in_call: true, app: "teams", mic: true, camera: false } },
	empty: { meetings: { in_call: false, app: null, mic: false, camera: false } },
	routes: {},
	widgets: { "meetings.controls": { app: "auto" } },
});
export default make;
