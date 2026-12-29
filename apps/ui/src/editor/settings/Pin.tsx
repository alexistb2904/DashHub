import { signal } from "@preact/signals";
import { useEffect, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, say } from "../../core/store";
import { Group, Setting } from "../controls/ui";

export const pinSet = signal<boolean | null>(null);

export function loadPin() {
	if (pinSet.value === null)
		void api<{ set: boolean }>("GET", "/api/admin/pin").then(
			(r) => (pinSet.value = r.set),
			() => {}
		);
}

export function PinCode() {
	const [code, setCode] = useState("");
	const [busy, setBusy] = useState(false);
	useEffect(loadPin, []);
	const save = async (pin: string) => {
		setBusy(true);
		try {
			pinSet.value = (await api<{ set: boolean }>("PUT", "/api/admin/pin", { pin })).set;
			setCode("");
			say(t(pin ? "settings.pin_saved" : "settings.pin_removed"));
		} catch (e) {
			say((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	return (
		<Group id="pin" icon="lock" title={t("settings.pin_code")} hint={t("settings.pin_hint")}>
			<Setting id="pin-code" for="pin-input" label={t(pinSet.value ? "settings.pin_change" : "settings.pin_choose")} hint={t("settings.pin_digits")}>
				<form
					class="row"
					onSubmit={(e) => {
						e.preventDefault();
						void save(code);
					}}>
					<input
						id="pin-input"
						type="password"
						inputMode="numeric"
						autoComplete="new-password"
						pattern="\d{4,8}"
						minLength={4}
						maxLength={8}
						value={code}
						onInput={(e) => setCode(e.currentTarget.value.replace(/\D/g, ""))}
					/>
					<button type="submit" class="btn" disabled={busy || code.length < 4}>
						<Icon name="check" size={16} />
						{t("settings.pin_save")}
					</button>
					{pinSet.value && (
						<button type="button" class="btn ghost" disabled={busy} onClick={() => void save("")}>
							{t("settings.pin_remove")}
						</button>
					)}
				</form>
			</Setting>
		</Group>
	);
}
