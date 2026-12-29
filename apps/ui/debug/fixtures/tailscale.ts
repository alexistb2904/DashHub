import type { MakeFixture } from "../fixture";
const make: MakeFixture = (T) => {
	const systems = ["windows", "linux", "macOS", "iOS", "android", "tvOS"];
	const devices = (n: number, long: boolean) =>
		Array.from({ length: n }, (_, i) => ({
			name:
				i === 0
					? "this-pc"
					: long
						? `workstation-${"averylonghostnamewithoutanybreak".repeat(2)}-${i}`
						: ["nas", "laptop", "phone", "raspberrypi", "tablet", "build-server"][i % 6] + (i > 5 ? `-${i}` : ""),
			os: systems[i % systems.length],
			ip: `100.64.${Math.floor(i / 200)}.${(i % 200) + 10}`,
			online: i === 0 || i % 3 !== 2,
			self: i === 0,
			last_seen: i === 0 || i % 3 !== 2 ? null : T - 3600 * (i + 1),
			exit_node: i === 4,
		}));
	const build = (d: ReturnType<typeof devices>, tailnet: string) => ({
		tailscale: { connected: true, problem: "", tailnet, devices: d, total: d.length, online: d.filter((x) => x.online).length },
	});
	return {
		state: build(devices(8, false), "example.ts.net"),
		long: build(devices(35, true), "my-extremely-long-tailnet-name-for-a-very-large-organisation.example.ts.net"),
		empty: { tailscale: { connected: false, problem: "off", tailnet: "", devices: [], total: 0, online: 0 } },
		routes: {},
		widgets: { "tailscale.devices": {} },
	};
};
export default make;
