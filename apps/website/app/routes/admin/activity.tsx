import { activity } from "../../../server/admin/audit";
import { requireModerator } from "../../../server/accounts/auth";
import { ActivityLog } from "../../components/admin/Activity";
import { Head, Pager, Tabs, query } from "../../components/admin/ui";
import type { Route } from "./+types/activity";

const VIEWS = { all: "Everything", extension: "Extensions", user: "Users" } as const;
type View = keyof typeof VIEWS;

export async function loader({ request }: Route.LoaderArgs) {
	await requireModerator(request);
	const sp = new URL(request.url).searchParams;
	const view = (Object.keys(VIEWS) as View[]).find((v) => v === sp.get("about")) ?? "all";
	const page = Math.max(1, Number(sp.get("page")) || 1);
	const log = await activity({ type: view === "all" ? undefined : view, page, limit: 50 });
	return { ...log, view };
}

export default function AdminActivity({ loaderData: d }: Route.ComponentProps) {
	const current = { about: d.view === "all" ? undefined : d.view, page: d.page };
	const to = (change: Record<string, string | number | undefined>) => query("/admin/activity", current, change);
	return (
		<>
			<Head title="Activity log" sub="Every moderation and admin action, who did it and when. Entries can't be edited or removed." />
			<div className="filters">
				<Tabs
					label="About"
					items={(Object.keys(VIEWS) as View[]).map((v) => ({ label: VIEWS[v], to: to({ about: v === "all" ? undefined : v, page: undefined }), current: d.view === v }))}
				/>
			</div>
			<section className="box flush" aria-label="Activity">
				<ActivityLog rows={d.rows} empty="Nothing logged yet. Reviews, edits, suspensions and deletions show up here." />
				<Pager page={d.page} pages={d.pages} total={d.total} href={(p) => to({ page: p })} noun={["entry", "entries"]} />
			</section>
		</>
	);
}
