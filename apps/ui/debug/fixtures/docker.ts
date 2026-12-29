import type { MakeFixture } from "../fixture";

const make: MakeFixture = (T) => {
	const c = (id: string, name: string, image: string, state: string, cpu: number | null, mem: number | null, health: string | null = null, update = false) => ({
		id,
		name,
		image,
		state,
		health,
		cpu,
		mem,
		mem_limit: mem === null ? null : mem * 4,
		update,
	});
	const pack = (containers: ReturnType<typeof c>[], problem = "") => {
		const running = containers.filter((x) => x.state === "running").length;
		return {
			connected: problem === "",
			problem,
			containers,
			total: containers.length,
			running,
			stopped: containers.length - running,
			unhealthy: containers.filter((x) => x.health === "unhealthy").length,
			updates: containers.filter((x) => x.update).length,
			looking: true,
			checking: false,
			unchecked: containers.length ? 1 : 0,
		};
	};
	const base = [
		c("a1b2c3d4e5f6", "web-proxy", "nginx:1.27", "running", 2.4, 48 * 2 ** 20, "healthy"),
		c("b2c3d4e5f6a7", "postgres", "postgres:16", "running", 7.9, 1.2 * 2 ** 30, "healthy", true),
		c("c3d4e5f6a7b8", "redis-cache", "redis:7", "running", 0.6, 24 * 2 ** 20, null, true),
		c("d4e5f6a7b8c9", "worker-queue", "sample/worker:2.1", "restarting", null, null),
		c("e5f6a7b8c9d0", "api", "sample/api:latest", "running", 31, 310 * 2 ** 20, "unhealthy"),
		c("f6a7b8c9d0e1", "old-backup", "alpine:3.20", "exited", null, null),
		c("07b8c9d0e1f2", "metrics", "grafana/grafana:11", "paused", null, null),
	];
	const many = Array.from({ length: 34 }, (_, i) =>
		c(
			`id${String(i).padStart(10, "0")}`,
			i === 0
				? "a-really-long-container-name-that-keeps-going-and-going-for-more-than-sixty-characters"
				: i === 1
					? "Supercalifragilisticexpialidocious_container_unbroken_word_name"
					: `service-${i}`,
			`registry.example.com/team/some/deeply/nested/image-name-${i}:1.${i}.0`,
			i % 5 === 4 ? "exited" : "running",
			i % 5 === 4 ? null : (i * 7.3) % 100,
			i % 5 === 4 ? null : (i + 1) * 97 * 2 ** 20,
			i % 9 === 3 ? "unhealthy" : null
		)
	);
	return {
		state: { docker: pack(base) },
		long: { docker: pack(many) },
		empty: { docker: pack([], "off") },
		routes: {
			"/p/docker/containers": base.map((x) => ({
				value: x.name,
				label: x.name,
				icon: "layers",
			})),
			"/p/docker/logs": {
				lines: Array.from({ length: 60 }, (_, i) => ({
					at: T - (60 - i) * 47,
					text:
						i % 9 === 4
							? `ERROR: could not serialize access due to concurrent update on relation "orders_${i}" while running the nightly job`
							: `LOG:  checkpoint complete: wrote ${i * 3} buffers`,
				})),
			},
		},
		widgets: { "docker.containers": { only_running: false } },
	};
};
export default make;
