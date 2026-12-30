import { t } from "../../i18n";

export const TYPES = "image/png,image/jpeg,image/webp,image/gif,image/avif,image/svg+xml,.svg";

export const pictureFiles = (files: Iterable<File>) => [...files].filter((f) => f.type.startsWith("image/"));

export async function uploadPicture(file: File): Promise<{ url?: string; error?: string }> {
	const body = new FormData();
	body.set("image", file);
	try {
		const res = await fetch("/api/uploads", { method: "POST", body });
		const out = (await res.json().catch(() => ({ error: t("store.the_site_answered_try_again_in", res.status) }))) as { url?: string; error?: string };
		return out.url ? out : { error: `${file.name}: ${out.error ?? t("store.the_upload_failed")}` };
	} catch {
		return { error: t("store.the_connection_dropped", file.name) };
	}
}
