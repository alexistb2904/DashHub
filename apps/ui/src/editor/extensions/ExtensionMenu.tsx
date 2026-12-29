import { useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api, say, type PluginInfo } from "../../core/store";
import { relayedOf } from "../model/model";
import { useStored } from "../library/stored";
import { PointMenu } from "../controls/ui";

export const LOCAL_BASE = "/api/admin/plugin";
export const SERVER_BASE = "/api/admin/server-plugins";
// The server's extensions: read-only unless this PC is an Admin there, and reloaded after each change since no event says so.
export type ServerSide = { admin: boolean; reload: () => void };

type Entry = { id: string; name: string; members: PluginInfo[] };
type MenuAt = { x: number; y: number; entry: Entry };

/** Right click on an extension, in the library and in the Extensions window. The favorites are the same in both, and kept in this browser. */
export function useExtensionMenu(server?: ServerSide) {
	const [favorites, save] = useStored("dashhub.extensions.favorites");
	const [at, setAt] = useState<MenuAt | null>(null);
	const open = (e: MouseEvent, entry: Entry) => {
		e.preventDefault();
		setAt({ x: e.clientX, y: e.clientY, entry });
	};
	const id = at?.entry.id ?? "";
	const menu = at && (
		<ExtensionMenu key={id} at={at} liked={favorites.includes(id)} like={(on) => save(on ? [...favorites, id] : favorites.filter((x) => x !== id))} server={server} onClose={() => setAt(null)} />
	);
	return { favorites, menu, open };
}

function ExtensionMenu({ at, liked, like, server, onClose }: { at: MenuAt; liked: boolean; like: (on: boolean) => void; server?: ServerSide; onClose: () => void }) {
	const { id, name, members } = at.entry;
	const [sure, setSure] = useState(false);
	// An entry made of several extensions turns off whole. Turning it on brings back those it had, or else its main one.
	const [last, setLast] = useStored(`dashhub.extensions.last.${server ? "server" : "pc"}.${id}`);
	const able = server && !server.admin ? [] : members.filter((p) => !p.id.startsWith("pc-") && !relayedOf(p) && !p.load_error);
	const on = able.filter((p) => p.enabled);
	const had = able.filter((p) => last.includes(p.id));
	const change = on.length ? on : had.length ? had : able.slice(0, 1);
	const toggle = () => {
		if (on.length > 1) setLast(on.map((p) => p.id));
		return Promise.all(change.map((p) => api("PUT", `${server ? SERVER_BASE : LOCAL_BASE}/${p.id}`, { enabled: !on.length })))
			.catch((e) => say(e.message))
			.then(server?.reload);
	};
	return (
		<PointMenu at={at} label={name} onClose={onClose}>
			{(close) => (
				<>
					{change.length > 0 && (
						<button
							type="button"
							role="menuitem"
							class={`select-opt${sure ? " danger" : ""}`}
							onClick={() => {
								if (!sure) return setSure(true);
								close();
								void toggle();
							}}>
							<Icon name={sure ? "check" : "power"} size={16} />
							<span class="select-text">{sure ? t("editor.confirm") : on.length ? t("editor.turn_off") : t("editor.turn_on")}</span>
						</button>
					)}
					<button
						type="button"
						role="menuitem"
						class="select-opt"
						onClick={() => {
							close();
							like(!liked);
						}}>
						<Icon name="star" size={16} />
						<span class="select-text">{liked ? t("editor.remove_from_favorites") : t("editor.add_to_favorites")}</span>
					</button>
				</>
			)}
		</PointMenu>
	);
}
