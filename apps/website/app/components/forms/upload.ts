import { t } from "../../i18n";

export const TYPES = "image/png,image/jpeg,image/webp,image/gif,image/avif,image/svg+xml,.svg";

export const pictureFiles = (files: Iterable<File>) => [...files].filter((f) => f.type.startsWith("image/"));

const MAX_BYTES = 10 * 1024 * 1024;

/** Sends one picture. The server checks what the file holds, this only answers sooner for a wrong one. */
export async function uploadPicture(file: File): Promise<{ url?: string; error?: string }> {
	if (file.type && !TYPES.split(",").includes(file.type)) return { error: `${file.name}: ${t("store.use_a_png_jpeg_webp_gif")}` };
	if (file.size > MAX_BYTES) return { error: `${file.name}: ${t("store.a_picture_is_10_mb_at_most")}` };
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
