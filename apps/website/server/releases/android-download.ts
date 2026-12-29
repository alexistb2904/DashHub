import type { Asset } from "./dashhub";

export function androidDownload(assets: readonly Asset[]): Asset | null {
	return assets.find((asset) =>
		asset.size > 0 && /^dashhub[-_]companion(?:[-_]\d+\.\d+\.\d+)?(?:[-_]release)?\.apk$/i.test(asset.name)
	) ?? null;
}
