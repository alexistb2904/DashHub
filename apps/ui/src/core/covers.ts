import { useLayoutEffect, useRef, useState } from "preact/hooks";

export type CoverOptions = { ratio?: number; min?: number; ideal?: number; scroll?: "vertical" | "horizontal"; cover?: string };
type Sizes = Required<Omit<CoverOptions, "cover">>;
export type CoverPlan = { mode: "fit" | "vertical" | "horizontal"; count: number; size: number };

export function planCovers(count: number, width: number, height: number, gap: number, extra: number, o: Sizes, rowGap = gap): CoverPlan | null {
	if (!count || width <= 0 || height <= 0) return null;
	let best: CoverPlan = { mode: "fit", count: 1, size: 0 };
	for (let c = 1; c <= count; c++) {
		const r = Math.ceil(count / c);
		const size = Math.min((width - (c - 1) * gap) / c, ((height - (r - 1) * rowGap) / r - extra) / o.ratio);
		if (size > best.size) best = { mode: "fit", count: c, size };
	}
	if (best.size >= o.min) return { ...best, size: Math.floor(best.size) };
	const fill = (rows: number) => ((height - (rows - 1) * rowGap) / rows - extra) / o.ratio;
	let rows = Math.max(1, Math.round((height + rowGap) / (o.ideal * o.ratio + extra + rowGap)));
	while (rows > 1 && fill(rows) < o.min) rows--;
	const size = Math.max(1, Math.floor(fill(rows)));
	if (o.scroll === "horizontal") return { mode: "horizontal", count: rows, size };
	const cols = (rows === 1 ? Math.ceil : Math.round)((width + gap) / (size + gap));
	return { mode: "vertical", count: Math.max(1, cols), size };
}

const same = (a: CoverPlan | null, b: CoverPlan | null) => a === b || (!!a && !!b && a.mode === b.mode && a.count === b.count && a.size === b.size);

const px = (v: string) => parseFloat(v) || 0;

export function useCoverGrid(count: number, options: CoverOptions = {}) {
	const ref = useRef<HTMLElement>(null);
	const [plan, setPlan] = useState<CoverPlan | null>(null);
	const left = useRef<{ room: string; plan: CoverPlan | null }>({ room: "", plan: null });
	const { ratio = 1, min = 80, ideal = 130, scroll = "vertical", cover } = options;
	const measure = useRef(() => {});
	measure.current = () => {
		const el = ref.current;
		if (!el) return;
		const css = getComputedStyle(el);
		const ts = px(css.getPropertyValue("--ts")) || 1;
		const item = el.firstElementChild as HTMLElement | null;
		const art = cover && item?.querySelector<HTMLElement>(cover);
		const extra = item && art ? Math.max(0, item.offsetHeight - art.offsetHeight) : 0;
		const width = el.clientWidth - px(css.paddingLeft) - px(css.paddingRight);
		const height = el.clientHeight - px(css.paddingTop) - px(css.paddingBottom);
		const next = planCovers(count, width, height, px(css.columnGap), extra, { ratio, min: min * ts, ideal: ideal * ts, scroll }, px(css.rowGap));
		// The height of a title depends on the plan, so two plans can call for each other forever: in the same room, never go back to the one just left.
		const room = `${count} ${width} ${height}`;
		const stay = same(plan, next) || (left.current.room === room && same(left.current.plan, next));
		el.toggleAttribute("data-noswipe", (stay ? plan : next)?.mode === "horizontal");
		if (stay) return;
		left.current = { room, plan };
		setPlan(next);
	};
	const watch = useRef<{ el: HTMLElement | null; ro?: ResizeObserver }>({ el: null });
	useLayoutEffect(() => {
		const el = ref.current;
		if (watch.current.el !== el) {
			watch.current.ro?.disconnect();
			const ro = el ? new ResizeObserver(() => measure.current()) : undefined;
			if (el) ro?.observe(el);
			watch.current = { el, ro };
		}
		measure.current();
	});
	useLayoutEffect(() => () => watch.current.ro?.disconnect(), []);
	const style = !plan
		? undefined
		: plan.mode === "fit"
			? { gridTemplateColumns: `repeat(${plan.count}, ${plan.size}px)`, justifyContent: "center", alignContent: "center", overflow: "hidden" }
			: plan.mode === "vertical"
				? { gridTemplateColumns: `repeat(${plan.count}, minmax(0, 1fr))`, alignContent: "start", overflowX: "hidden", overflowY: "auto", touchAction: "pan-y" }
				: {
						gridAutoFlow: "column",
						gridTemplateColumns: "none",
						gridTemplateRows: `repeat(${plan.count}, auto)`,
						gridAutoColumns: `${plan.size}px`,
						justifyContent: "start",
						alignContent: "center",
						overflowX: "auto",
						overflowY: "hidden",
						touchAction: "pan-x",
					};
	return [ref, style] as const;
}
