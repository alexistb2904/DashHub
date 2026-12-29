import { useLayoutEffect, useState } from "preact/hooks";
import { appearance } from "../../core/appearance";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { Select } from "../ui";

const KEY_NAMES: Record<string, string> = {
	" ": "space",
	Escape: "esc",
	ArrowUp: "up",
	ArrowDown: "down",
	ArrowLeft: "left",
	ArrowRight: "right",
	PageUp: "pageup",
	PageDown: "pagedown",
	PrintScreen: "printscreen",
	CapsLock: "capslock",
	AudioVolumeUp: "volumeup",
	AudioVolumeDown: "volumedown",
	AudioVolumeMute: "volumemute",
	MediaTrackNext: "medianext",
	MediaTrackPrevious: "mediaprev",
	MediaPlayPause: "mediaplay",
	MediaStop: "mediastop",
};

const MODIFIERS = ["win", "cmd", "ctrl", "alt", "shift"];
const OTHER_KEYS = [
	..."abcdefghijklmnopqrstuvwxyz0123456789",
	// F13 to F24 exist on few keyboards, which makes them the usual keys to give a mouse's extra buttons.
	...Array.from({ length: /Mac/.test(navigator.platform) ? 20 : 24 }, (_, i) => `f${i + 1}`),
	"enter",
	"esc",
	"space",
	"tab",
	"backspace",
	"delete",
	"insert",
	"home",
	"end",
	"pageup",
	"pagedown",
	"up",
	"down",
	"left",
	"right",
	"printscreen",
	"capslock",
	...Array.from({ length: 10 }, (_, i) => `numpad${i}`),
	"volumeup",
	"volumedown",
	"volumemute",
	"mediaplay",
	"medianext",
	"mediaprev",
	"mediastop",
];
const arrange = (keys: string[]) => [...new Set([...MODIFIERS.filter((m) => keys.includes(m)), ...keys.filter((k) => !MODIFIERS.includes(k))])].join("+");

const BUTTONS = ["left", "right", "middle", "back", "forward"];
// The order browsers number them in.
const BY_BROWSER = ["left", "middle", "right", "back", "forward"];
export const buttonName = (b: string) => (BUTTONS.includes(b) ? t(`automate.click_${b}`) : t("automate.click_button", { n: b.replace(/\D/g, "") }));
const keyName = (k: string) => (k.startsWith("mouse:") ? buttonName(k.slice(6)) : k.charAt(0).toUpperCase() + k.slice(1));
export const keysText = (value: string) => value.split("+").filter(Boolean).map(keyName).join(" + ");

/** Keys that go down together, as "ctrl+a". With mouse, the buttons count too, as "ctrl+mouse:left". */
export function KeysField({ id, value, set, mouse }: { id: string; value: string; set: (v: string) => void; mouse?: boolean }) {
	const [down, setDown] = useState<string[] | null>(null);
	const listening = !!down;
	const mac = /Mac/.test(navigator.platform);
	useLayoutEffect(() => {
		if (!listening) return;
		let held: string[] = [];
		let done = false;
		const quiet = (e: Event) => {
			e.preventDefault();
			e.stopPropagation();
		};
		const press = (e: KeyboardEvent | MouseEvent, main?: string) => {
			const mods = [e.ctrlKey && "ctrl", e.shiftKey && "shift", e.altKey && "alt", e.metaKey && (mac ? "cmd" : "win")].filter(Boolean) as string[];
			held = arrange([...held, ...mods, ...(main ? [main] : [])]).split("+");
			setDown(held);
		};
		// The first release ends the recording, unless only Ctrl, Shift or Alt was down.
		const release = () => {
			if (done) return;
			if (held.every((k) => MODIFIERS.includes(k))) {
				held = [];
				return setDown([]);
			}
			done = true;
			set(held.join("+"));
			// Later, so that a side button does not also go back a page.
			setTimeout(() => setDown(null));
		};
		const onKey = (e: KeyboardEvent) => {
			quiet(e);
			if (e.repeat || done) return;
			if (["Control", "Shift", "Alt", "Meta", "AltGraph"].includes(e.key)) return press(e);
			// The digit row by position, except on a Mac: an AZERTY one types & there and e.key alone would record that.
			const code = /^Numpad\d$/.test(e.code) ? `numpad${e.code.slice(-1)}` : !mac && /^Digit\d$/.test(e.code) ? e.code.slice(-1) : "";
			press(e, code || KEY_NAMES[e.key] || e.key.toLowerCase());
		};
		const onUp = (e: Event) => {
			quiet(e);
			release();
		};
		const cancels = (e: Event) => e.target instanceof Element && !!e.target.closest(".keys-record");
		const onMouse = (e: MouseEvent) => {
			if (cancels(e)) return;
			quiet(e);
			if (e.type === "mousedown" && BY_BROWSER[e.button]) press(e, `mouse:${BY_BROWSER[e.button]}`);
			if (e.type === "mouseup" && held.length) release();
		};
		const clicks = mouse ? (["mousedown", "mouseup", "click", "auxclick", "contextmenu"] as const) : [];
		window.addEventListener("keydown", onKey, true);
		window.addEventListener("keyup", onUp, true);
		clicks.forEach((name) => window.addEventListener(name, onMouse, true));
		return () => {
			window.removeEventListener("keydown", onKey, true);
			window.removeEventListener("keyup", onUp, true);
			clicks.forEach((name) => window.removeEventListener(name, onMouse, true));
		};
	}, [listening]);
	const keys = value
		.split("+")
		.map((k) => k.trim().toLowerCase())
		.filter(Boolean);
	const option = (key: string, group: string) => ({ value: key, label: keyName(key), group });
	const extra = appearance.value?.os === "Windows" ? [] : Array.from({ length: 11 }, (_, i) => `button${i + 6}`);
	const options = [
		...MODIFIERS.filter((m) => m !== (mac ? "win" : "cmd")).map((m) => option(m, t("editor.keys_modifiers"))),
		...(mouse ? [...BUTTONS, ...extra].map((b) => option(`mouse:${b}`, t("automate.mouse"))) : []),
		...OTHER_KEYS.map((k) => option(k, t("editor.keys_others"))),
	].filter((o) => !keys.includes(o.value));
	return (
		<>
			<div class={`keys${listening ? " listening" : ""}`}>
				{down ? (
					down.length ? (
						down.map((k) => (
							<span key={k} class="keycap">
								{keyName(k)}
							</span>
						))
					) : (
						<span class="keys-wait">{t(mouse ? "automate.press_keys_or_buttons" : "editor.press_the_shortcut")}</span>
					)
				) : keys.length ? (
					keys.map((k) => (
						<button
							type="button"
							key={k}
							class="keycap"
							aria-label={t("editor.remove_name", { name: keyName(k) })}
							title={t("editor.remove_name", { name: keyName(k) })}
							onClick={() => set(arrange(keys.filter((x) => x !== k)))}>
							{keyName(k)}
							<Icon name="x" size={12} />
						</button>
					))
				) : (
					<span class="keys-wait">{t("editor.no_key_yet")}</span>
				)}
				<button
					type="button"
					class={`btn small keys-record${listening || keys.length ? "" : " primary"}`}
					aria-pressed={listening}
					title={t("editor.record_the_shortcut")}
					onClick={() => setDown(down ? null : [])}>
					<Icon name={listening ? "x" : "keyboard"} size={14} />
					{t(listening ? "profiles.cancel" : "automate.press_it")}
				</button>
			</div>
			<Select
				id={id}
				value=""
				adder
				search
				custom
				options={options}
				placeholder={t("editor.add_a_key")}
				onChange={(key) => key.trim() && set(arrange([...keys, key.trim().toLowerCase()]))}
			/>
			{!mac && <span class="hint">{t("editor.keys_win_hint")}</span>}
		</>
	);
}
