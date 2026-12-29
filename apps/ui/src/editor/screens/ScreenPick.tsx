import { useEffect, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, deck, say, type Page, type Rail } from "../../core/store";
import { isPhone, sideOf, sizeKey } from "../../core/layout/screens";
import { KIND_ICON } from "./DeviceMap";
import { machineName } from "../machines";
import { arrangedScreens, canvas, ownLayout, syncLayout, takeLayouts, undo } from "../model";
import { Menu, Select, type Option } from "../ui";

type Size = [number, number, number];
export type Known = { id: string; name: string; kind: string; owner: string; sizes: Partial<Record<"p" | "l", Size>> & { now?: "p" | "l" }; rail?: Rail };

// Real pixels and density: a screen draws in the first divided by the second.
const COMMON: [string, string, Size][] = [
	["Nest Hub Max", "broadcast", [1280, 800, 1]],
	["iPad", "tablet", [2048, 1536, 2]],
	["Android 16:10", "tablet", [1920, 1200, 1.5]],
	["Android", "smartphone", [1080, 2400, 3]],
	["Full HD", "monitor", [1920, 1080, 1]],
];
const CUSTOM = "custom";
const flip = ([w, h, d]: Size): Size => [h, w, d];
const pixels = (w: number, h: number, density: number) => `${Math.round(w * density)} × ${Math.round(h * density)}`;

/** The best name for a screen that is no longer in the list: its address, or the start of a phone's identifier. */
export function goneName(id: string) {
	const [owner, screen] = id.includes("/") ? id.split("/") : ["", id];
	const name = screen === "pc" ? "" : screen.startsWith("a:") ? `Android ${screen.slice(2, 8)}` : screen.slice(2);
	return [owner && machineName(owner === "server" ? owner : `pc:${owner}`), name].filter(Boolean).join(" · ") || t("editor.screen_this_pc");
}

export function ScreenPick({ page }: { page: Page }) {
	const [known, setKnown] = useState<Known[]>([]);
	const [picked, setPicked] = useState("");
	const [custom, setCustom] = useState<Size>([1280, 800, 1]);
	useEffect(() => {
		const load = () =>
			void api<Known[]>("GET", "/api/admin/canvases").then(setKnown, () => {});
		load();
		window.addEventListener("focus", load);
		return () => {
			window.removeEventListener("focus", load);
			canvas.value = null;
		};
	}, []);
	const on = canvas.value;
	const nameOf = (d: Known) => d.name || t("editor.screen_this_pc");

	const bySize = (name: string, [w, h, density]: Size) => {
		const [wide, high] = [Math.round(w / density), Math.round(h / density)];
		canvas.value = { key: sizeKey(wide, high), name, w: wide, h: high, density };
	};
	const byDevice = (d: Known, side: "p" | "l") => {
		const other = d.sizes[side === "p" ? "l" : "p"];
		const [w, h, density] = d.sizes[side] ?? flip(other!);
		canvas.value = { key: `${d.id}@${side}`, name: nameOf(d), w, h, density, rail: d.rail };
	};
	const pick = (value: string) => {
		const device = known.find((d) => d.id === value);
		const common = COMMON.find(([name]) => name === value);
		if (device) {
			const side = device.sizes.now;
			if (!side) return say(t("editor.screen_size_unknown", { name: nameOf(device) }));
			byDevice(device, side);
		} else if (common) bySize(common[0], common[2]);
		else if (value === CUSTOM) bySize(t("editor.screen_custom"), custom);
		else canvas.value = null;
		setPicked(value);
	};
	const turn = () => {
		if (!on) return;
		const device = known.find((d) => d.id === picked);
		if (device) return byDevice(device, sideOf(on.w, on.h) === "p" ? "l" : "p");
		if (picked === CUSTOM) setCustom(flip(custom));
		canvas.value = { ...on, key: sizeKey(on.h, on.w), w: on.h, h: on.w };
	};
	const resize = (at: 0 | 1 | 2, value: number, low: number, high: number) => {
		if (!Number.isFinite(value)) return;
		const next = [...custom] as Size;
		next[at] = Math.min(high, Math.max(low, value));
		// The room it leaves stays one a page can be drawn in.
		if (Math.min(next[0], next[1]) / next[2] < 200 || Math.max(next[0], next[1]) / next[2] > 8000) return say(t("editor.screen_size_odd"));
		setCustom(next);
		bySize(t("editor.screen_custom"), next);
	};

	const arranged = (test: (key: string) => boolean) => (Object.keys(page.layouts ?? {}).some(test) ? t("editor.layout_own") : undefined);
	const device = (d: Known): Option => {
		const size = d.sizes.now && d.sizes[d.sizes.now];
		return {
			value: d.id,
			label: nameOf(d),
			sub: [d.owner, size && pixels(...size)].filter(Boolean).join(" · ") || undefined,
			icon: KIND_ICON[d.kind] ?? "computer",
			group: t("editor.screen_yours"),
			hint: arranged((key) => key.slice(0, key.lastIndexOf("@")) === d.id),
		};
	};
	const options: Option[] = [
		{ value: "", label: t("editor.screen_all"), icon: "devices", sub: "1024 × 600" },
		...known.map(device),
		...COMMON.map(([name, icon, [w, h, d]]) => ({
			value: name,
			label: name,
			sub: pixels(w / d, h / d, d),
			icon,
			group: t("editor.screen_sizes"),
			hint: arranged((key) => key === sizeKey(w / d, h / d) || key === sizeKey(h / d, w / d)),
		})),
		{ value: CUSTOM, label: t("editor.screen_custom"), icon: "settings", group: t("editor.screen_sizes") },
	];
	const used = ownLayout(page);
	const own = !!used && used === on?.key;
	const target = known.find((d) => d.id === picked);
	const phoneAt = (side: "p" | "l") => {
		const other = target!.sizes[side === "p" ? "l" : "p"];
		const [w, h] = target!.sizes[side] ?? flip(other!);
		return isPhone(w, h);
	};
	const takeable = target
		? [...arrangedScreens(deck.value!)]
				.filter((id) => id !== target.id)
				.map((id) => {
					const from = known.find((d) => d.id === id);
					const name = from ? nameOf(from) : goneName(id);
					return {
						icon: from ? (KIND_ICON[from.kind] ?? "computer") : "alert",
						label: name,
						hint: from ? undefined : t("editor.layout_unlisted"),
						run: () =>
							takeLayouts(id, target.id, { p: phoneAt("p"), l: phoneAt("l") })
								? say(t("editor.layout_taken", { name: nameOf(target), from: name }), { label: t("editor.undo"), run: undo })
								: say(t("editor.layout_take_none", { name: nameOf(target) })),
					};
				})
		: [];
	const number = (at: 0 | 1 | 2, label: string, low: number, high: number) => (
		<input
			key={`${at}-${custom[at]}`}
			type="number"
			class="screen-num"
			aria-label={label}
			title={label}
			min={low}
			max={high}
			step={at === 2 ? 0.25 : 1}
			value={custom[at]}
			onChange={(e) => {
				resize(at, e.currentTarget.valueAsNumber, low, high);
				e.currentTarget.value = String(custom[at]);
			}}
		/>
	);
	return (
		<div class="stage-bar" onPointerDown={(e) => e.stopPropagation()}>
			{on && (
				<span class="stage-scope" role="status">
					{t(own ? "editor.layout_only_here" : used ? "editor.layout_by_size" : isPhone(on.w, on.h) ? "editor.layout_phone" : "editor.layout_follows", { name: on.name })}
				</span>
			)}
			{own && (
				<button type="button" class="btn small" title={t("editor.layout_sync_hint")} onClick={syncLayout}>
					<Icon name="refresh" size={14} />
					{t("editor.layout_sync")}
				</button>
			)}
			{picked === CUSTOM && on && (
				<span class="screen-size">
					{number(0, t("editor.screen_width"), 200, 8000)}
					<span aria-hidden="true">×</span>
					{number(1, t("editor.screen_height"), 200, 8000)}
					{number(2, t("editor.screen_density"), 0.5, 6)}
				</span>
			)}
			<Select label={t("editor.screen_pick")} title={t("editor.screen_pick")} value={picked} options={options} onChange={pick} />
			{takeable.length > 0 && <Menu class="ed-icon screen-take" label={t("editor.layout_take")} icon="copy" items={takeable} />}
			{on && (
				<button type="button" class="mini" aria-label={t("editor.screen_turn")} title={t("editor.screen_turn")} onClick={turn}>
					<Icon name="rotate" size={16} />
				</button>
			)}
		</div>
	);
}
