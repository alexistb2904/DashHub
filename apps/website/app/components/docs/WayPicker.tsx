import { useState } from "react";
import { rich, t } from "../../i18n";
import { Link } from "../../link";
import { Icon, type IconName } from "../ui/Icon";

type By = "home" | "pc" | "phone" | "bluetooth" | "usb";
const BY_ICONS: Record<By, IconName> = { home: "wifi", pc: "wifi", phone: "wifi", bluetooth: "bluetooth", usb: "plug" };

/** What carries the pages between the PC and the device, drawn next to the one that makes the network. */
export function PathBetween({ by, icon = "phone" }: { by: By; icon?: IconName }) {
	return (
		<div className={`path-between ${by}`} role="img" aria-label={t(`docs-connect.path_${by}_alt`)}>
			<span className="path-end">
				<Icon name="computer" size={24} />
				{t("docs-connect.path_pc_end")}
			</span>
			<span className="path-line">
				<span>
					<Icon name={BY_ICONS[by]} size={16} />
					{t(`docs-connect.path_${by}`)}
				</span>
			</span>
			<span className="path-end">
				<Icon name={icon} size={24} />
				{t("docs-connect.path_device_end")}
			</span>
		</div>
	);
}

const WAYS = {
	app: { by: "home", name: "docs-connect.way_app" },
	browser: { by: "home", name: "docs-connect.way_browser" },
	"pc-hotspot": { by: "pc", name: "docs-connect.way_pc_hotspot" },
	"phone-hotspot": { by: "phone", name: "docs-connect.way_phone_hotspot" },
	bluetooth: { by: "bluetooth", name: "docs-connect.way_bluetooth" },
	usb: { by: "usb", name: "docs-connect.way_usb" },
	old: { by: "home", name: "docs-connect.way_old" },
	"old-hotspot": { by: "pc", name: "docs-connect.way_pc_hotspot" },
} satisfies Record<string, { by: By; name: string }>;

type Pick = [way: keyof typeof WAYS, why: string];
type Place = "home" | "shared" | "none";
const PLACES: Place[] = ["home", "shared", "none"];
const CABLE = "docs-connect.why_hotspot_cable";

/* The first one is the way to try first. */
const DEVICES: { id: string; icon: IconName; picks: Record<Place, Pick[]> }[] = [
	{
		id: "android",
		icon: "phone",
		picks: {
			home: [
				["app", "docs-connect.why_app"],
				["browser", "docs-connect.why_browser"],
				["usb", "docs-connect.why_usb"],
			],
			shared: [
				["pc-hotspot", "docs-connect.why_hotspot"],
				["phone-hotspot", "docs-connect.why_phone"],
				["bluetooth", "docs-connect.why_bluetooth"],
				["usb", "docs-connect.why_usb"],
			],
			none: [
				["bluetooth", "docs-connect.why_bluetooth"],
				["phone-hotspot", "docs-connect.why_phone"],
				["pc-hotspot", CABLE],
				["usb", "docs-connect.why_usb"],
			],
		},
	},
	{
		id: "iphone",
		icon: "phone",
		picks: {
			home: [["browser", "docs-connect.why_browser"]],
			shared: [
				["pc-hotspot", "docs-connect.why_hotspot"],
				["phone-hotspot", "docs-connect.why_phone"],
			],
			none: [
				["phone-hotspot", "docs-connect.why_phone"],
				["pc-hotspot", CABLE],
			],
		},
	},
	{
		id: "other",
		icon: "window",
		picks: {
			home: [["browser", "docs-connect.why_browser"]],
			shared: [["pc-hotspot", "docs-connect.why_hotspot"]],
			none: [["pc-hotspot", CABLE]],
		},
	},
	{
		id: "old",
		icon: "history",
		picks: {
			home: [["old", "docs-connect.why_old"]],
			shared: [["old-hotspot", "docs-connect.why_old_hotspot"]],
			none: [["old-hotspot", CABLE]],
		},
	},
];

function Choice({ group, id, icon, checked, onChange }: { group: string; id: string; icon?: IconName; checked: boolean; onChange: () => void }) {
	return (
		<label className="way-choice">
			<input type="radio" name={group} value={id} checked={checked} onChange={onChange} />
			{icon && <Icon name={icon} size={22} />}
			<span>
				<strong>{t(`docs-connect.${group}_${id}`)}</strong>
				<span>{t(`docs-connect.${group}_${id}_hint`)}</span>
			</span>
		</label>
	);
}

export function WayPicker() {
	const [device, setDevice] = useState(DEVICES[0]);
	const [place, setPlace] = useState<Place>("home");
	const [[best, why], ...others] = device.picks[place];
	return (
		<div className="way-picker">
			<fieldset className="way-devices">
				<legend>{t("docs-connect.ask_device")}</legend>
				{DEVICES.map((d) => (
					<Choice key={d.id} group="device" id={d.id} icon={d.icon} checked={d === device} onChange={() => setDevice(d)} />
				))}
			</fieldset>
			<fieldset className="way-places">
				<legend>{t("docs-connect.ask_place")}</legend>
				{PLACES.map((p) => (
					<Choice key={p} group="place" id={p} checked={p === place} onChange={() => setPlace(p)} />
				))}
			</fieldset>
			<div className="way-answer" aria-live="polite">
				<PathBetween by={WAYS[best].by} icon={device.icon} />
				<div className="way-best">
					<p>
						<strong>{t(WAYS[best].name)}</strong>
						{t(why)}
					</p>
					<a className="button primary" href={`#${best}`}>
						{t("docs-connect.see_the_steps")}
						<Icon name="down" size={18} />
					</a>
				</div>
				{others.length > 0 && (
					<>
						<p className="way-or">{t("docs-connect.other_ways")}</p>
						<ul>
							{others.map(([way, reason]) => (
								<li key={way}>
									<a href={`#${way}`}>{t(WAYS[way].name)}</a>
									<span>{t(reason)}</span>
								</li>
							))}
						</ul>
					</>
				)}
			</div>
			<p className="fine">{rich("docs-connect.cast_instead", [<Link key={0} to="/docs/cast" />])}</p>
		</div>
	);
}
