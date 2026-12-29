import { signal } from "@preact/signals";
import { useEffect, useLayoutEffect, useRef, useState } from "preact/hooks";
import { accentOf, useTheme } from "../core/appearance";
import { lang, t } from "../core/i18n";
import { Icon } from "../core/icons";
import { Boot, Logo } from "../core/logo";
import { editorColor } from "../core/server";
import { asLook } from "../core/theme";
import { deck, desktopOptions, editingServer, enabledPlugins, hosting, linkInfo, pageIndex, plugins, practicing } from "../core/store";
import { AccessAsks } from "./screens/Access";
import { Assistant } from "./assistant/Assistant";
import { DialPanel, PagePanel, SharedLook, WidgetPanel } from "./Inspector";
import { sortPages, Stage } from "./Stage";
import { nameOf } from "./catalog";
import { PagesFromCatalogue } from "./profiles/Catalogue";
import { openPalette, paletteKeys } from "./CommandPalette";
import { Extensions } from "./extensions/Extensions";
import { ExtensionUpdates } from "./extensions/ExtensionUpdates";
import { FeedbackBadge, inboxAsked } from "./help/FeedbackInbox";
import { Library } from "./library/Library";
import {
	addPage,
	copied,
	copyWidget,
	currentPage,
	dialog,
	duplicatePage,
	duplicateWidget,
	findWidget,
	fits,
	isDesktop,
	isDial,
	menu,
	movePage,
	moveWidget,
	onSurface,
	pageOn,
	panels,
	pasteWidget,
	placeWidget,
	redo,
	removePage,
	removeWidget,
	saveNow,
	saving,
	selected,
	showPanel,
	stepOf,
	steps,
	storeSlug,
	surface,
	blockOf,
	pick,
	picked,
	placeWidgets,
	undo,
} from "./model";
import { Profiles } from "./profiles/Profiles";
import { reopen as openDialog, Settings, settingsJump } from "./settings/Settings";
import { DeckSetup, firstPage, openScreens, openStreamDeck, presets } from "./StreamDeck";
import { SeveralPanel, DesktopPanel, desktopOn, DesktopSetup, DesktopStage, MonitorRow, openDesktop, shifted, useDesktop } from "./Desktop";
import { inside } from "../core/layout/desktop";
import { Menu, Select, Toast, type MenuItem, type Option } from "./ui";
import { WhatsNew } from "./help/WhatsNew";
import { ThemeEditor } from "./themes/ThemeEditor";
import { ThemeButton } from "./themes/Themes";
import { copyWidgetCode, parseCode, pasteCode, PasteCode } from "./code/WidgetCode";
import { AutomationStudio, studioStart } from "./automations/AutomationStudio";

type Side = "left" | "right";
const PANEL_WIDTHS = "dashhub.editor.panelWidths";

function readPanelWidths(): Partial<Record<Side, number>> {
	try {
		const saved = JSON.parse(localStorage.getItem(PANEL_WIDTHS) ?? "{}");
		return Object.fromEntries(
			(["left", "right"] as const)
				.filter((side) => typeof saved[side] === "number" && Number.isFinite(saved[side]))
				.map((side) => [side, Math.max(220, Math.min(800, saved[side]))])
		);
	} catch {
		return {};
	}
}

function PanelResize({ side, onResize }: { side: Side; onResize: (side: Side, width: number) => void }) {
	const drag = useRef<{ x: number; width: number } | null>(null);
	useEffect(() => {
		const stop = () => {
			drag.current = null;
		};
		window.addEventListener("resize", stop);
		window.addEventListener("blur", stop);
		return () => {
			window.removeEventListener("resize", stop);
			window.removeEventListener("blur", stop);
		};
	}, []);
	const panel = () => document.querySelector<HTMLElement>(`.ed-${side}`);
	const label = t(side === "left" ? "editor.library" : "editor.selection_settings");
	return (
		<div
			class={`ed-resize ${side}`}
			role="separator"
			aria-label={label}
			aria-orientation="vertical"
			tabindex={0}
			onPointerDown={(e) => {
				if (e.button !== 0) return;
				const width = panel()?.getBoundingClientRect().width;
				if (!width) return;
				drag.current = { x: e.clientX, width };
				e.currentTarget.setPointerCapture(e.pointerId);
				e.preventDefault();
			}}
			onPointerMove={(e) => {
				if (drag.current) onResize(side, drag.current.width + (e.clientX - drag.current.x) * (side === "left" ? 1 : -1));
			}}
			onPointerUp={() => {
				drag.current = null;
			}}
			onPointerCancel={() => {
				drag.current = null;
			}}
			onLostPointerCapture={() => {
				drag.current = null;
			}}
			onKeyDown={(e) => {
				if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
				e.preventDefault();
				e.stopPropagation();
				const delta = (e.key === "ArrowRight" ? 16 : -16) * (side === "left" ? 1 : -1);
				onResize(side, (panel()?.getBoundingClientRect().width ?? 320) + delta);
			}}
		/>
	);
}

const SHORTCUTS = { duplicate: "Ctrl+D", copy: "Ctrl+C", paste: "Ctrl+V" };

function TileMenu({ at }: { at: { x: number; y: number; id?: string; page?: number; order?: number[] } }) {
	const el = useRef<HTMLDivElement>(null);
	const pages = deck.value!.pages;
	const close = () => (menu.value = null);
	const [confirm, setConfirm] = useState(false);
	useLayoutEffect(() => {
		setConfirm(false);
		const pop = el.current!;
		pop.showPopover();
		const r = pop.getBoundingClientRect();
		pop.style.left = `${Math.max(8, Math.min(at.x, innerWidth - r.width - 8))}px`;
		pop.style.top = `${Math.max(8, Math.min(at.y, innerHeight - r.height - 8))}px`;
		pop.querySelector("button")?.focus();
		window.addEventListener("scroll", close, true);
		window.addEventListener("wheel", close, true);
		window.addEventListener("resize", close);
		return () => {
			window.removeEventListener("scroll", close, true);
			window.removeEventListener("wheel", close, true);
			window.removeEventListener("resize", close);
		};
	}, [at]);
	const item = (icon: string, label: string, run: () => void, keys?: string, off?: boolean) => (
		<button
			type="button"
			role="menuitem"
			class="select-opt"
			disabled={off}
			onClick={() => {
				close();
				run();
			}}>
			<Icon name={icon} size={16} />
			<span class="select-text">{label}</span>
			{keys && <span class="select-hint">{keys}</span>}
		</button>
	);
	const id = at.id;
	const one = id && picked.value.includes(id) ? undefined : id;
	const p = at.page;
	const same = pages.filter((x) => p !== undefined && x.target === pages[p]?.target);
	const order = at.order ?? pages.flatMap((x, i) => (same.includes(x) ? [i] : []));
	const spot = p === undefined ? -1 : order.indexOf(p);
	const shift = (by: number) => p !== undefined && movePage(p, order[spot + by] - p);
	return (
		<div
			ref={el}
			popover="auto"
			role="menu"
			class="select-pop tile-menu"
			aria-label={t(p === undefined ? "editor.widget_menu" : "editor.page_menu")}
			onToggle={(e) => {
				if (e.newState === "closed") close();
			}}
			onContextMenu={(e) => e.preventDefault()}
			onKeyDown={(e) => {
				const step = { ArrowDown: 1, ArrowUp: -1 }[e.key];
				if (!step) return;
				e.preventDefault();
				const all = Array.from(el.current!.querySelectorAll<HTMLButtonElement>("button:not(:disabled)"));
				all[(all.indexOf(document.activeElement as HTMLButtonElement) + step + all.length) % all.length]?.focus();
			}}>
			{p !== undefined && (
				<>
					{item("chevron-left", t("editor.move_left"), () => shift(-1), undefined, spot <= 0)}
					{item("chevron-right", t("editor.move_right"), () => shift(1), undefined, spot < 0 || spot === order.length - 1)}
					{item("copy", t("editor.duplicate"), () => duplicatePage(p))}
					<hr />
					<button
						type="button"
						role="menuitem"
						class={`select-opt${confirm ? " danger" : ""}`}
						disabled={!pages[p]?.target && same.length < 2}
						onClick={() => {
							if (!confirm) return setConfirm(true);
							close();
							removePage(p);
						}}>
						<Icon name="trash" size={16} />
						<span class="select-text">{confirm ? t("editor.confirm_q") : t("editor.delete_page")}</span>
					</button>
				</>
			)}
			{id && item("copy", t("editor.duplicate"), () => duplicateWidget(id), SHORTCUTS.duplicate)}
			{one && item("note", t("access.copy"), () => copyWidget(one), SHORTCUTS.copy)}
			{one && item("api", t("editor.widget_code_copy"), () => void copyWidgetCode(one, nameOf(findWidget(deck.value!, one)!)))}
			{p === undefined && !id && item("download", t("editor.paste"), pasteWidget, SHORTCUTS.paste, !copied.value)}
			{p === undefined && !id && item("api", t("editor.widget_code_paste"), () => (pasteCode.value = { screen: { x: at.x, y: at.y } }))}
			{one && pages.filter(onSurface).length > 1 && <p class="select-group">{t("editor.move_to_page")}</p>}
			{one && pages.map((p, i) => i !== pageIndex.value && onSurface(p) && item(p.icon, p.name, () => moveWidget(one, i)))}
			{id && <hr />}
			{id && item("trash", t("editor.delete"), () => removeWidget(id), t("editor.key_del"))}
		</div>
	);
}

function EditingWhere() {
	const link = linkInfo.value!;
	const go = (server: boolean) => {
		const url = new URL(location.href);
		url.searchParams.set("deck", server ? "server" : "pc");
		url.searchParams.delete("surface");
		location.assign(url.toString());
	};
	const busy = saving.value === "saving";
	return (
		<span class="segmented ed-where" role="group" aria-label={t("hosting.editing_where")}>
			<button
				type="button"
				class={editingServer ? "" : "on"}
				aria-pressed={!editingServer}
				disabled={busy}
				title={t("hosting.edit_this_pc")}
				onClick={() => editingServer && go(false)}>
				<Icon name="computer" size={16} />
				<span>{t("hosting.edit_this_pc")}</span>
			</button>
			<button type="button" class={editingServer ? "on" : ""} aria-pressed={editingServer} disabled={busy} title={link.server} onClick={() => !editingServer && go(true)}>
				<Icon name="cloud" size={16} />
				<span>{link.server}</span>
				<span class={`ed-where-dot${link.status === "online" ? " on" : ""}`} aria-hidden="true" />
			</button>
		</span>
	);
}

const rowProfile = signal("");

function PageRow({ onCatalogue }: { onCatalogue: () => void }) {
	const d = deck.value!;
	const keys = surface.value === "streamdeck";
	const all = d.pages.map((p, i) => ({ p, i })).filter(({ p }) => onSurface(p));
	const here = currentPage();
	const profiles = keys ? [] : (d.profiles ?? []).filter((x) => all.some(({ p }) => x.pages.includes(p.id)));
	const picked = profiles.find((x) => x.id === rowProfile.value);
	const profile = picked && here && picked.pages.includes(here.id) ? picked : undefined;
	const tabs = profile ? all.filter(({ p }) => profile.pages.includes(p.id)) : all;
	const remember = (id: string) => (rowProfile.value = id);
	useEffect(() => {
		if (rowProfile.value && !profile) remember("");
	}, [profile?.id, here?.id]);
	const choose = (id: string) => {
		const next = profiles.find((x) => x.id === id);
		const first = next && !next.pages.includes(here?.id ?? "") && (all.find(({ p }) => p.id === next.defaultPage) ?? all.find(({ p }) => next.pages.includes(p.id)));
		if (first) {
			pageIndex.value = first.i;
			selected.value = null;
		}
		remember(id);
	};
	const go = (i: number) => {
		pageIndex.value = i;
		selected.value = null;
	};

	const strip = useRef<HTMLElement>(null);
	const fade = () => {
		const el = strip.current;
		if (!el) return;
		el.classList.toggle("more-left", el.scrollLeft > 1);
		el.classList.toggle("more-right", el.scrollLeft + el.clientWidth < el.scrollWidth - 1);
	};
	useEffect(() => {
		const el = strip.current;
		if (!el) return;
		el.querySelector(".pagetab.on")?.scrollIntoView({ block: "nearest", inline: "nearest" });
		fade();
		const observer = new ResizeObserver(fade);
		observer.observe(el);
		return () => observer.disconnect();
	}, [here?.id, tabs.length, panels.value, surface.value]);

	const grab = (e: PointerEvent, from: number) => {
		if (strip.current) sortPages(e, strip.current, ".pagetab", from, tabs.map((x) => x.i));
	};

	const blank: MenuItem = { icon: "plus", label: t("streamdeck.blank_page"), run: () => addPage(undefined, profile?.id) };
	const more: MenuItem[] = keys
		? presets.value.map((x) => ({ icon: x.icon, label: x.name, run: () => void firstPage(x.id, d.streamdeck) }))
		: [{ icon: "sparkle", label: t("editor.catalogue_open"), run: onCatalogue }];
	const every = d.profiles ?? [];
	const jump: Option[] = all.map(({ p }) => {
		const owners = every.filter((x) => x.pages.includes(p.id)).map((x) => x.name);
		return {
			value: p.id,
			label: p.name,
			icon: p.icon,
			full: t("editor.pages_n", { n: all.length }),
			sub: keys || !every.length ? undefined : owners.length ? owners.join(", ") : t("editor.page_in_no_profile"),
		};
	});
	return (
		<div class="ed-pages">
			{profiles.length > 0 && (
				<div class={`ed-pages-profile${profile ? " on" : ""}`}>
					<Select
						label={t("editor.profile_filter")}
						title={t("editor.profile_filter")}
						value={profile?.id ?? ""}
						onChange={choose}
						options={[
							{ value: "", label: t("hub.all_pages"), icon: "layers", hint: String(all.length) },
							...profiles.map((x) => ({
								value: x.id,
								label: x.name,
								icon: x.icon || "layers",
								group: t("profiles.profiles"),
								hint: String(all.filter(({ p }) => x.pages.includes(p.id)).length),
							})),
						]}
					/>
				</div>
			)}
			<nav
				class="pagetabs"
				ref={strip}
				aria-label={t("editor.pages")}
				onScroll={fade}
				onWheel={(e) => {
					if (!e.deltaX) e.currentTarget.scrollLeft += e.deltaY;
				}}>
				{tabs.map(({ p, i }, n) => (
					<button
						type="button"
						key={p.id}
						aria-current={i === pageIndex.value ? "page" : undefined}
						class={`pagetab${i === pageIndex.value ? " on" : ""}`}
						onPointerDown={(e) => grab(e, n)}
						onClick={() => go(i)}
						onContextMenu={(e) => {
							e.preventDefault();
							go(i);
							const r = e.currentTarget.getBoundingClientRect();
							menu.value = { x: e.clientX || r.left, y: e.clientY || r.bottom, page: i, order: tabs.map((x) => x.i) };
						}}>
						<Icon name={p.icon} size={16} />
						<span>{p.name}</span>
					</button>
				))}
			</nav>
			{all.length > 1 && (
				<div class="ed-pages-all">
					<Select
						label={t("editor.go_to_page")}
						title={t("editor.go_to_page")}
						value={here?.id ?? ""}
						options={jump}
						search
						icon="list"
						onChange={(id) => {
							const to = all.find(({ p }) => p.id === id);
							if (to) go(to.i);
						}}
					/>
				</div>
			)}
			{more.length ? (
				<Menu class="ed-new-page" label={t("editor.new_page")} icon="plus" items={[blank, ...more]} />
			) : (
				<button type="button" class="btn ed-new-page" aria-label={t("editor.new_page")} title={t("editor.new_page")} onClick={blank.run}>
					<Icon name="plus" size={16} />
				</button>
			)}
		</div>
	);
}

const OPEN = { screens: openScreens, streamdeck: openStreamDeck, desktop: openDesktop };

export function Editor() {
	const [catalogueOpen, setCatalogueOpen] = useState(false);
	const [panelWidths, setPanelWidths] = useState(readPanelWidths);
	const resizePanel = (side: Side, width: number) => {
		const max = Math.min(800, window.innerWidth < 1180 ? Math.max(0, window.innerWidth - 40) : (window.innerWidth - 280) / 2);
		setPanelWidths((previous) => {
			const next = { ...previous, [side]: Math.round(Math.min(max, Math.max(Math.min(220, max), width))) };
			try {
				localStorage.setItem(PANEL_WIDTHS, JSON.stringify(next));
			} catch {
				/* Storage may be unavailable. */
			}
			return next;
		});
	};
	const d = deck.value;
	useTheme(d, editorColor(accentOf(d?.theme), asLook(d?.theme.look)?.editor));
	const install = storeSlug.value;
	useEffect(() => {
		const media = matchMedia("(max-width: 1179px)");
		let desktopPanels = media.matches ? null : { ...panels.peek() };
		const onChange = (event: MediaQueryListEvent) => {
			if (event.matches) {
				desktopPanels = { ...panels.peek() };
				if (panels.peek().left && panels.peek().right) panels.value = { left: true, right: false };
			} else {
				if (!desktopPanels) {
					try {
						const saved = JSON.parse(localStorage.getItem("dashhub.editor.panels") ?? "{}");
						desktopPanels = { left: saved.left !== false, right: saved.right !== false };
					} catch {
						desktopPanels = { left: true, right: true };
					}
				}
				panels.value = desktopPanels;
			}
		};
		media.addEventListener("change", onChange);
		return () => media.removeEventListener("change", onChange);
	}, []);
	useEffect(() => {
		if (location.hash === "#profiles") studioStart.tab = "profiles";
		if (location.hash === "#automations" || location.hash === "#profiles") dialog.value = "automations";
		if (!install) return;
		history.replaceState(null, "", location.pathname);
		openDialog("plugins");
	}, []);
	useEffect(() => {
		const onHash = () => {
			if (location.hash !== "#feedback") return;
			history.replaceState(null, "", location.pathname + location.search);
			settingsJump.value = { tab: "suggest", id: "" };
			inboxAsked.value = true;
			openDialog("settings");
		};
		onHash();
		addEventListener("hashchange", onHash);
		return () => removeEventListener("hashchange", onHash);
	}, []);
	useEffect(() => {
		const onKey = (e: KeyboardEvent) => {
			const el = e.target as HTMLElement;
			const key = e.key.toLowerCase();
			if ((e.ctrlKey || e.metaKey) && !e.altKey && (key === "z" || key === "y") && !el.closest("input, textarea, select, dialog, [contenteditable]")) {
				e.preventDefault();
				if (key === "y" || e.shiftKey) redo();
				else undo();
				return;
			}
			if (el.closest("input, textarea, select, dialog, [popover]") || dialog.value) return;
			const combo = (e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey;
			// The paste event says whether the clipboard holds widget code, the internal copy follows when no event comes.
			if (combo && key === "v") {
				clearTimeout(pasteLater);
				pasteLater = window.setTimeout(() => copied.value && pasteWidget(), 150);
				return;
			}
			const base = currentPage();
			if (combo && key === "a" && base && isDesktop(base) && onSurface(base) && desktopOn()) {
				e.preventDefault();
				pick(base, base.widgets.map((w) => w.id));
				return;
			}
			if (!selected.value) return;
			const page = base && pageOn(base);
			const w = page?.widgets.find((x) => x.id === selected.value) ?? findWidget(deck.value!, selected.value);
			if (!page || !w) return;
			const step = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
			if (step && page.widgets.includes(w)) {
				e.preventDefault();
				const by = isDesktop(page) && e.altKey ? 1 : stepOf(page);
				const block = blockOf(page, w);
				if (block.length > 1) return placeWidgets(shifted(page, block, step[0] * by, step[1] * by));
				const moved = { x: w.x + step[0] * by, y: w.y + step[1] * by, w: w.w, h: w.h };
				const box = isDesktop(page) ? inside(moved, page.monitor!.w, page.monitor!.h) : moved;
				if (!isDial(w) && fits(page, box, w.id)) placeWidget(w.id, { x: box.x, y: box.y });
			} else if (e.key === "Delete") removeWidget(w.id);
			else if (e.key === "Escape") selected.value = null;
			else if (combo && key === "d") {
				e.preventDefault();
				duplicateWidget(w.id);
			} else if (combo && key === "c" && !picked.value.length && !getSelection()?.toString()) {
				e.preventDefault();
				copyWidget(w.id);
			} else if (e.key === "ContextMenu" || (e.key === "F10" && e.shiftKey)) {
				e.preventDefault();
				const r = document.querySelector(".ed-tile.sel")?.getBoundingClientRect();
				if (r) menu.value = { x: r.left + r.width / 2, y: r.top + r.height / 2, id: w.id };
			}
		};
		const onPaste = (e: ClipboardEvent) => {
			if ((e.target as HTMLElement).closest?.("input, textarea, select, dialog, [popover], [contenteditable]") || dialog.value) return;
			clearTimeout(pasteLater);
			const text = e.clipboardData?.getData("text") ?? "";
			if (parseCode(text.trim())) {
				e.preventDefault();
				pasteCode.value = { text };
			} else if (copied.value) pasteWidget();
		};
		let pasteLater = 0;
		window.addEventListener("keydown", onKey);
		window.addEventListener("paste", onPaste);
		return () => {
			window.removeEventListener("keydown", onKey);
			window.removeEventListener("paste", onPaste);
		};
	}, []);

	const tabsOf = (d?.pages ?? []).map((p, i) => ({ p, i })).filter(({ p }) => onSurface(p));
	const here = d?.pages[Math.min(pageIndex.value, (d?.pages.length ?? 1) - 1)];
	const keysOn = enabledPlugins.value.has("streamdeck");
	useDesktop();
	const deskOn = desktopOn(),
		hasDesktop = desktopOptions.value !== null;
	useEffect(() => {
		if ((surface.value === "streamdeck" && !keysOn && plugins.value.length) || (surface.value === "desktop" && !hasDesktop && here)) openScreens();
		// An undo or an import can leave the editor on a page of the other surface.
		else if (here && !onSurface(here) && (surface.value === "screens" || tabsOf.length)) OPEN[surface.value]();
	}, [here?.id, surface.value, tabsOf.length, keysOn, hasDesktop]);

	const top = useRef<HTMLElement>(null);
	const [narrow, setNarrow] = useState(false);
	const fit = () => {
		const el = top.current;
		if (!el) return;
		el.removeAttribute("data-narrow");
		for (const level of ["wide", "menu", "tight"]) {
			el.dataset.fit = level;
			if (el.scrollWidth <= el.clientWidth) break;
		}
		const over = el.scrollWidth > el.clientWidth;
		el.toggleAttribute("data-narrow", over);
		setNarrow(over);
	};
	useEffect(() => {
		const el = top.current;
		if (!el) return;
		const observer = new ResizeObserver(fit);
		observer.observe(el);
		document.fonts?.ready.then(fit);
		return () => observer.disconnect();
	}, [!d, dialog.value === "automations"]);
	// The bar's own size does not change when its content does, so these refit it too.
	const where = !!linkInfo.value && (editingServer || (!!linkInfo.value.shown && linkInfo.value.edit));
	useLayoutEffect(fit, [lang.value, where, linkInfo.value?.server, keysOn, hasDesktop, hosting.value, saving.value]);

	document.title = editingServer && linkInfo.value ? `${t("editor.dashhub_editor")} · ${linkInfo.value.server}` : t("editor.dashhub_editor");
	if (!d && editingServer) {
		return (
			<>
				<Boot text={t("hosting.waiting_server")} />
				<a class="btn boot-back" href="/edit?deck=pc">
					<Icon name="computer" size={16} />
					{t("hosting.back_to_pc")}
				</a>
			</>
		);
	}
	if (!d) return <Boot text={t("editor.loading_your_setup")} />;
	if (dialog.value === "automations") return <AutomationStudio onClose={() => (dialog.value = null)} />;
	const page = pageOn(currentPage()!);
	const setup = surface.value !== "screens" && (!onSurface(page) || (surface.value === "desktop" && !deskOn));
	const widget = setup ? undefined : (page.widgets.find((w) => w.id === selected.value) ?? findWidget(d, selected.value));
	const status = { saved: t("editor.saved"), saving: t("editor.saving"), error: t("editor.not_saved") }[saving.value];
	const { left, right } = panels.value;
	const tools: MenuItem[] = [
		{
			icon: "layers",
			label: t("profiles.profiles"),
			run: () => {
				studioStart.tab = "profiles";
				openDialog("automations");
			},
		},
		{ icon: "bolt", label: t("automate.studio_title"), run: () => openDialog("automations") },
		{ icon: "puzzle", label: t("editor.extensions"), run: () => openDialog("plugins") },
	];
	// The buttons a narrow bar hides.
	const hidden: MenuItem[] = [
		{ icon: "search", label: t("editor.cmdk_open"), run: openPalette },
		{ icon: "external", label: t("setup.open_dashboard"), run: () => window.open("/", "_blank", "noopener") },
	];
	const leftLabel = t(left ? "editor.hide_the_library" : "editor.show_the_library");
	const rightLabel = t(right ? "editor.hide_the_settings_panel" : "editor.show_the_settings_panel");

	return (
		<div
			class={`ed${left ? "" : " no-left"}${right ? "" : " no-right"}${editingServer || hosting.value === "server" ? " on-server" : ""}`}
			style={{
				...(panelWidths.left && { "--left-width": `${panelWidths.left}px` }),
				...(panelWidths.right && { "--right-width": `${panelWidths.right}px` }),
			}}>
			<header class="ed-top" ref={top}>
				<button type="button" class="btn ed-toggle" aria-pressed={left} aria-label={leftLabel} title={leftLabel} onClick={() => showPanel("left", !left)}>
					<Icon name="panel-left" size={18} />
				</button>
				<span class="brand">
					<Logo size={24} />
					<span>DashHub</span>
				</span>
				{hosting.value === "server" && (
					<span class="chip static ed-host">
						<Icon name="cloud" size={14} />
						<span>{t("hosting.short_server")}</span>
					</span>
				)}
				{linkInfo.value && (editingServer || (linkInfo.value.shown && linkInfo.value.edit)) && <EditingWhere />}
				{(keysOn || hasDesktop) && (
					<span class="segmented ed-surface" role="group" aria-label={t("streamdeck.surface")}>
						{(
							[
								["screens", "devices", "streamdeck.screens", true],
								["desktop", "computer", "desktop.title", hasDesktop],
								["streamdeck", "grid", "streamdeck.title", keysOn],
							] as const
						).map(
							([id, icon, label, there]) =>
								there && (
									<button
										type="button"
										key={id}
										class={surface.value === id ? "on" : ""}
										aria-pressed={surface.value === id}
										title={t(label)}
										onClick={() => {
											selected.value = null;
											OPEN[id]();
										}}>
										<Icon name={icon} size={16} />
										<span>{t(label)}</span>
									</button>
								)
						)}
					</span>
				)}
				<span class="ed-top-gap" />
				<button type="button" class="btn ed-find" onClick={openPalette} aria-label={t("editor.cmdk_title")} title={`${t("editor.cmdk_title")} (${paletteKeys})`}>
					<Icon name="search" size={16} />
					<span>{t("editor.cmdk_open")}</span>
					<kbd>{paletteKeys}</kbd>
				</button>
				<span class="ed-top-gap" />
				<button type="button" class="mini" disabled={!steps.value.undo} aria-label={t("editor.undo")} title={t("editor.undo_ctrl_z")} onClick={undo}>
					<Icon name="undo" size={16} />
				</button>
				<button type="button" class="mini" disabled={!steps.value.redo} aria-label={t("editor.redo")} title={t("editor.redo_ctrl_y")} onClick={redo}>
					<Icon name="redo" size={16} />
				</button>
				{saving.value === "error" ? (
					<button type="button" class="save error" title={t("editor.retry")} onClick={saveNow}>
						<span class="save-dot" />
						<span>
							{status} · {t("editor.retry")}
						</span>
					</button>
				) : (
					<span class={`save ${saving.value}`} role="status" title={status}>
						<span class="save-dot" />
						<span>{status}</span>
					</span>
				)}
				<span class="ed-sep" />
				<span class="ed-tools">
					{tools.map((tool) => (
						<button type="button" key={tool.label} class="btn" onClick={tool.run}>
							<Icon name={tool.icon} size={16} />
							<span>{tool.label}</span>
						</button>
					))}
				</span>
				<Menu class="ed-more" label={t("editor.more_tools")} icon="menu" items={narrow ? [...tools, ...hidden] : tools} />
				<ThemeButton />
				<button type="button" class="btn ed-icon ed-settings" aria-label={t("editor.settings")} title={t("editor.settings")} onClick={() => openDialog("settings")}>
					<Icon name="settings" size={18} />
					<FeedbackBadge />
				</button>
				<button
					type="button"
					class="btn ed-open"
					onClick={() => window.open("/", "_blank", "noopener")}
					title={t("setup.open_dashboard")}>
					<Icon name="external" size={16} />
					<span>{t("editor.open_hub")}</span>
				</button>
				<button type="button" class="btn ed-toggle" aria-pressed={right} aria-label={rightLabel} title={rightLabel} onClick={() => showPanel("right", !right)}>
					<Icon name="panel-right" size={18} />
				</button>
			</header>
			{!setup && (isDesktop(page) ? <MonitorRow onCatalogue={() => setCatalogueOpen(true)} /> : <PageRow onCatalogue={() => setCatalogueOpen(true)} />)}
			{catalogueOpen && <PagesFromCatalogue onClose={() => setCatalogueOpen(false)} />}

			<Library />
			{left && <PanelResize side="left" onResize={resizePanel} />}
			{setup ? surface.value === "desktop" ? <DesktopSetup /> : <DeckSetup /> : isDesktop(page) ? <DesktopStage key={page.id} page={page} /> : <Stage page={page} />}

			<aside class="ed-right" aria-label={t("editor.selection_settings")}>
				{setup ? (
					<p class="empty">{t(surface.value === "desktop" ? "desktop.setup_first" : "streamdeck.setup_first")}</p>
				) : isDial(widget) ? (
					<DialPanel key={widget!.id} w={widget!} />
				) : widget && picked.value.length ? (
					<SeveralPanel id={widget.id}>
						<SharedLook page={page} last={widget} />
					</SeveralPanel>
				) : widget ? (
					<WidgetPanel key={widget.id} page={page} w={widget} />
				) : isDesktop(page) ? (
					<DesktopPanel page={page} />
				) : (
					<PagePanel page={page} />
				)}
			</aside>
			{right && <PanelResize side="right" onResize={resizePanel} />}

			{dialog.value === "plugins" && (
				<Extensions
					install={install}
					onClose={() => {
						dialog.value = null;
						storeSlug.value = undefined;
					}}
				/>
			)}
			{dialog.value === "profiles" && <Profiles onClose={() => (dialog.value = null)} />}
			{dialog.value === "settings" && <Settings onClose={() => (dialog.value = null)} />}
			<ThemeEditor />
			{!practicing && !editingServer && !install && <Assistant />}
			{!practicing && !dialog.value && !install && <ExtensionUpdates />}
			{!practicing && !dialog.value && !install && <WhatsNew />}
			{!practicing && !dialog.value && <AccessAsks />}
			{menu.value && <TileMenu at={menu.value} />}
			{pasteCode.value && <PasteCode />}
			<Toast />
		</div>
	);
}
