import { useEffect, useId, useLayoutEffect, useRef, useState } from "preact/hooks";
import { locale, t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api } from "../../core/store";
import { Select } from "../controls/ui";
import { VisionComparison, type VisionMode, type VisionRole, type VisionSource } from "../automations/VisionAutomation";

const PACK = "/api/admin/vision/ocr";
const CALIBRATE = "/api/admin/vision/calibrate";
const PREVIEW = "/api/admin/vision/preview";
const PICK_COLOR = "/api/admin/vision/pick-color";
const REFERENCE = "/api/admin/vision/reference";
const PROFILES = "/api/admin/vision/profiles";

type Pack = {
	status: "installed" | "missing" | "unsupported" | "not_configured" | "available" | "unavailable" | "installing" | "downloading" | "error";
	version?: string;
	platform?: string;
	arch?: string;
	size?: number;
	downloaded?: number;
	total?: number;
	error?: string;
};

const bytes = (value: number) => t("vision.mib", { value: percentFormat(value / 1024 ** 2) });
const percentFormat = (value: number) => new Intl.NumberFormat(locale(), { maximumFractionDigits: 1 }).format(value);
const pending = (pack: Pack | null) => pack?.status === "installing" || pack?.status === "downloading";

const STATUS_LABELS: Record<string, string> = {
	loading: "vision.status_loading",
	checking: "vision.status_checking",
	installed: "vision.status_installed",
	missing: "vision.status_missing",
	unsupported: "vision.status_unsupported",
	not_configured: "vision.status_not_configured",
	available: "vision.status_available",
	unavailable: "vision.status_unavailable",
	installing: "vision.status_installing",
	downloading: "vision.status_downloading",
	error: "vision.status_error",
};

const MODE_LABELS: Record<string, string> = {
	sample: "vision.mode_sample",
	color: "vision.mode_color",
	gauge: "vision.mode_gauge",
	ocr: "vision.mode_ocr",
	digits: "vision.mode_digits",
	template: "vision.mode_template",
};

const AXIS_LABELS: Record<string, string> = {
	x: "vision.axis_x",
	y: "vision.axis_y",
	width: "vision.axis_width",
	height: "vision.axis_height",
};

const DIRECTION_LABELS: Record<string, string> = {
	"left-to-right": "vision.left-to-right",
	"right-to-left": "vision.right-to-left",
	"top-to-bottom": "vision.top-to-bottom",
	"bottom-to-top": "vision.bottom-to-top",
};

const PACK_ERRORS: Record<string, string> = {
	invalid_signature: "vision.pack_signature_failed",
	invalid_manifest: "vision.pack_signature_failed",
	incompatible_pack: "vision.pack_incompatible",
	download_failed: "vision.pack_download_failed",
	damaged_installation: "vision.pack_damaged",
	invalid_archive: "vision.pack_archive_failed",
	install_failed: "vision.pack_install_failed",
	invalid_download_origin: "vision.pack_signature_failed",
};

function packError(code: string | undefined, fallback: string) {
	return code && code !== "pack_not_published" ? t(PACK_ERRORS[code] ?? fallback) : "";
}

function failure(e: unknown, fallback: string) {
	// Don't print raw HTTP responses, stack traces or install paths in the editor.
	let message = e instanceof Error ? e.message : "";
	try {
		const json = JSON.parse(message) as { error?: string; message?: string };
		if (json.error && PACK_ERRORS[json.error]) return t(PACK_ERRORS[json.error]);
		if (json.error === "ocr_pack_required") return t("vision.ocr_need_pack");
		if (json.error === "preview_busy") return t("vision.preview_wait");
		message = json.message ?? "";
	} catch {
		message = "";
	}
	if (/wayland/i.test(message)) return t("vision.wayland");
	if (/monitor|display/i.test(message)) return t("vision.display_failed");
	return t(fallback);
}

function OcrPack({ onStatus }: { onStatus: (value: Pack) => void }) {
	const [pack, setPack] = useState<Pack | null>(null);
	const [request, setRequest] = useState<"local" | "check" | "install" | null>("local");
	const [error, setError] = useState("");
	const alive = useRef(true);
	const installing = pending(pack);

	useEffect(() => {
		alive.current = true;
		api<Pack>("GET", PACK)
			.then(
				(value) => {
					if (alive.current) {
						setPack(value);
						onStatus(value);
					}
				},
				() => {
					if (alive.current) setError(t("vision.pack_load_failed"));
				}
			)
			.finally(() => {
				if (alive.current) setRequest(null);
			});
		return () => {
			alive.current = false;
		};
	}, []);

	useEffect(() => {
		if (!installing) return;
		let active = true;
		let timer = 0;
		async function poll() {
			try {
				const next = await api<Pack>("GET", PACK);
				if (!active) return;
				setPack(next);
				onStatus(next);
				setError("");
				if (!pending(next)) return;
			} catch {
				if (!active) return;
				setError(t("vision.pack_refresh_failed"));
			}
			timer = window.setTimeout(poll, 750);
		}
		timer = window.setTimeout(poll, 350);
		return () => {
			active = false;
			window.clearTimeout(timer);
		};
	}, [installing]);

	async function act(action: "check" | "install") {
		setRequest(action);
		setError("");
		try {
			const next = action === "install" ? await api<Pack>("POST", PACK, { confirmed: true }) : await api<Pack>("GET", PACK + "?check=1");
			if (!alive.current) return;
			setPack(next);
			onStatus(next);
			if (next.status === "error" && !next.error) {
				setError(t(action === "install" ? "vision.pack_install_failed" : "vision.pack_load_failed"));
			}
		} catch (e) {
			if (alive.current) setError(failure(e, action === "install" ? "vision.pack_install_failed" : "vision.pack_load_failed"));
		} finally {
			if (alive.current) setRequest(null);
		}
	}

	const busy = request !== null || installing;
	const total = pack?.total ?? pack?.size ?? 0;
	const downloaded = Math.max(0, Math.min(total, pack?.downloaded ?? 0));
	const sizeKnown = typeof pack?.size === "number" && pack.size > 0;
	const canCheck = !pack || !["unsupported", "not_configured"].includes(pack.status);
	const installRetry = pack?.status === "missing" && !!pack.error && sizeKnown;
	const canInstall = sizeKnown && (pack?.status === "available" || installRetry);
	const trouble = error || packError(pack?.error, "vision.pack_install_failed");
	const remoteFailure = pack?.status === "unavailable" && !!pack.error && pack.error !== "pack_not_published";
	const key = request === "check" ? "checking" : request === "local" ? "loading" : request === "install" ? "installing" : remoteFailure ? "error" : (pack?.status ?? "error");
	const version = pack?.version;
	const target = [pack?.platform, pack?.arch].filter(Boolean).join(" / ");
	return (
		<div class="vision-pack-content">
			<p class="hint">{t("vision.pack_hint")}</p>
			<div class="vision-status" role="status">
				<span>{t(STATUS_LABELS[key])}</span>
				{version && (
					<span class="hint">
						{t("vision.pack_version", { version })}
						{target ? " · " + target : ""}
					</span>
				)}
				{!installing && canInstall && <span class="hint">{t("vision.pack_size", { size: bytes(pack.size!) })}</span>}
			</div>
			{(installing || request === "install") && (
				<div class="upd-progress">
					<progress
						class="vision-progress"
						aria-label={t("vision.status_installing")}
						max={total > 0 ? total : undefined}
						value={total > 0 && typeof pack?.downloaded === "number" ? downloaded : undefined}
					/>
					{total > 0 && typeof pack?.downloaded === "number" && <span class="hint">{t("updates.progress", { done: bytes(downloaded), total: bytes(total) })}</span>}
				</div>
			)}
			{trouble && (
				<p class="hint warn" role="alert">
					{trouble}
				</p>
			)}
			<div class="vision-actions">
				{canCheck && (
					<button type="button" class="btn" disabled={busy} onClick={() => void act("check")}>
						<Icon name="refresh" size={16} />
						{t(trouble ? "vision.retry_check" : pack?.status === "installed" ? "vision.verify" : "vision.check")}
					</button>
				)}
				{canInstall && (
					<button type="button" class="btn primary" disabled={busy} onClick={() => void act("install")}>
						<Icon name="download" size={16} />
						{t(installRetry ? "vision.retry_install" : "vision.install", { size: bytes(pack.size!) })}
					</button>
				)}
			</div>
		</div>
	);
}

type Area = [number, number, number, number];
type Point = [number, number];
type RGB = [number, number, number];
type Mode = "sample" | VisionMode;
const MODES: Mode[] = ["sample", "color", "gauge", "ocr", "digits", "template"];
const DIRECTIONS = ["left-to-right", "right-to-left", "top-to-bottom", "bottom-to-top"] as const;
type Direction = (typeof DIRECTIONS)[number];
const AXES = ["x", "y", "width", "height"] as const;
type Reading = { value: boolean | number | string | RGB | null; confidence: number; center?: RGB };
type Preview = { image: string; width: number; height: number; aspect?: string };
type DeclaredMode = Mode;
type NamedSlot = { id: string; label: string; kind: DeclaredMode; required: boolean };
type Profile = {
	aspect: string | null;
	available_aspects: (string | null)[];
	zones: NamedSlot[];
	profile: { monitor: number; zones: Record<string, Area> } | null;
	warning: "not_calibrated" | "aspect_not_calibrated" | "missing_required_zones" | null;
};
const PROFILE_WARNINGS: Record<NonNullable<Profile["warning"]>, string> = {
	not_calibrated: "vision.profile_no_zones",
	aspect_not_calibrated: "vision.profile_no_aspect",
	missing_required_zones: "vision.profile_missing_zones",
};
const DEFAULT_AREA: Area = [0.2, 0.2, 0.25, 0.15];

const bounded = (value: number) => Math.round(Math.max(0, Math.min(1, value)) * 1000) / 1000;
const hex = (rgb: RGB) => "#" + rgb.map((n) => Math.round(n).toString(16).padStart(2, "0")).join("");
const unhex = (value: string): RGB => [parseInt(value.slice(1, 3), 16), parseInt(value.slice(3, 5), 16), parseInt(value.slice(5, 7), 16)];

function validArea([x, y, w, h]: Area) {
	return [x, y, w, h].every(Number.isFinite) && x >= 0 && y >= 0 && w > 0 && h > 0 && x + w <= 1.00000001 && y + h <= 1.00000001;
}

// Match the capture worker's relative tolerance for nominal ratios (1366×768 ≈ 16:9).
function sameAspect(actual: string, expected: string) {
	const [width, height] = actual.split(":").map(Number);
	const [targetWidth, targetHeight] = expected.split(":").map(Number);
	return height > 0 && targetWidth > 0 && Math.abs(width * targetHeight - height * targetWidth) / (height * targetWidth) <= 0.002;
}

type SourceEditor = { id: string; role: VisionRole; initial?: VisionSource; onSave: (source: VisionSource) => void };

function Calibration({ pack, plugin, onShowPack, editor }: { pack: Pack | null; plugin?: string; onShowPack?: () => void; editor?: SourceEditor }) {
	const titleId = useId();
	const modeId = useId();
	const directionId = useId();
	const aspectId = useId();
	const initial = editor?.initial;
	const seed = initial?.spec;
	const initialRgb = seed?.rgb;
	const [monitor, setMonitor] = useState(initial?.monitor ?? 1);
	const [area, setArea] = useState<Area>(Array.isArray(seed?.region) && validArea(seed.region as Area) ? (seed.region as Area) : DEFAULT_AREA);
	const [zoneDefined, setZoneDefined] = useState(!!seed?.region);
	const [mode, setMode] = useState<Mode>(seed?.kind ?? (editor ? "color" : "sample"));
	const [direction, setDirection] = useState<Direction>((seed?.direction as Direction) ?? "left-to-right");
	const [color, setColor] = useState(Array.isArray(initialRgb) && initialRgb.length === 3 ? hex(initialRgb as RGB) : "#ff0000");
	const [tolerance, setTolerance] = useState(Number(seed?.tolerance ?? 20));
	const [threshold, setThreshold] = useState(seed?.kind === "color" ? Number(seed.threshold ?? 0.05) * 100 : editor ? 5 : 85);
	const [image, setImage] = useState(typeof seed?.image === "string" ? seed.image : "");
	const [referenceName, setReferenceName] = useState("");
	const [referenceBusy, setReferenceBusy] = useState(false);
	const [coverage, setCoverage] = useState(Number(seed?.coverage ?? 0.5) * 100);
	const [ocrConfidence, setOcrConfidence] = useState(seed?.kind === "ocr" || seed?.kind === "digits" || seed?.kind === "template" ? Number(seed.threshold ?? 0.85) * 100 : 85);
	const [detect, setDetect] = useState(seed?.detect === true);
	const [preview, setPreview] = useState<Preview | null>(null);
	const [displayAspect, setDisplayAspect] = useState("");
	const [previewBusy, setPreviewBusy] = useState(false);
	const [previewError, setPreviewError] = useState("");
	const [pickingPreview, setPickingPreview] = useState(false);
	const [pickingScreen, setPickingScreen] = useState(false);
	const [pickerError, setPickerError] = useState("");
	const [captureDelay, setCaptureDelay] = useState(false);
	const [queued, setQueued] = useState<"preview" | "measure" | null>(null);
	const captureTimer = useRef<number | null>(null);
	const [aspect, setAspect] = useState("");
	const [profile, setProfile] = useState<Profile | null>(null);
	const [slot, setSlot] = useState("");
	const [profileBusy, setProfileBusy] = useState(!!plugin);
	const [profileError, setProfileError] = useState("");
	const [saved, setSaved] = useState("");
	const declared = profile?.zones.find((z) => z.id === slot);
	const activeMode = declared?.kind ?? mode;
	const wantsOcr = activeMode === "ocr" || activeMode === "digits";
	const wantsColor = activeMode === "color" || activeMode === "gauge";
	const aspectMismatch = !!(plugin && aspect && displayAspect && !sameAspect(displayAspect, aspect));
	const ocrReady = pack?.status === "installed";
	const [reading, setReading] = useState<Reading | null>(null);
	const [error, setError] = useState("");
	const [busy, setBusy] = useState(false);
	const [copied, setCopied] = useState(false);
	const [exportName, setExportName] = useState("");
	const [exportZones, setExportZones] = useState<{ monitor: number; aspect?: string; regions: Record<string, Record<string, unknown>> } | null>(null);
	const anchor = useRef<Point | null>(null);
	const section = useRef<HTMLElement>(null);
	const previewImage = useRef<HTMLImageElement>(null);
	const screenPicker = useRef<AbortController | null>(null);
	useEffect(
		() => () => {
			if (captureTimer.current !== null) window.clearTimeout(captureTimer.current);
			screenPicker.current?.abort();
			screenPicker.current = null;
		},
		[]
	);
	useEffect(() => {
		setPickingPreview(false);
	}, [preview, mode]);
	useLayoutEffect(() => {
		if (!pickingPreview && !pickingScreen) return;
		const dialog = section.current?.closest("dialog");
		const cancel = (event: Event) => {
			event.preventDefault();
			screenPicker.current?.abort();
			setPickingPreview(false);
		};
		const escape = (event: KeyboardEvent) => {
			if (event.key === "Escape") cancel(event);
		};
		window.addEventListener("keydown", escape, true);
		dialog?.addEventListener("cancel", cancel);
		return () => {
			window.removeEventListener("keydown", escape, true);
			dialog?.removeEventListener("cancel", cancel);
		};
	}, [pickingPreview, pickingScreen]);
	const profileUrl = plugin ? PROFILES + "/" + encodeURIComponent(plugin) : "";
	const available = Array.from(new Set([...(profile?.available_aspects ?? []), aspect, displayAspect].filter((value): value is string => !!value)));
	useEffect(() => {
		if (!profileUrl) return;
		let active = true;
		setProfileBusy(true);
		setSaved("");
		setProfileError("");
		setProfile(null);
		setReading(null);
		const query = aspect ? "?aspect=" + encodeURIComponent(aspect) : "";
		api<Profile>("GET", profileUrl + query)
			.then(
				(next) => {
					if (!active) return;
					const slotId = next.zones.some((zone) => zone.id === slot) ? slot : (next.zones[0]?.id ?? "");
					setProfile(next);
					setSlot(slotId);
					setMonitor(next.profile?.monitor ?? monitor);
					if (next.profile && monitor !== next.profile.monitor) {
						setPreview(null);
						setDisplayAspect("");
					}
					setArea(next.profile?.zones[slotId] ?? DEFAULT_AREA);
					setZoneDefined(!!next.profile?.zones[slotId]);
				},
				() => {
					if (active) setProfileError(t("vision.profile_load_failed"));
				}
			)
			.finally(() => {
				if (active) setProfileBusy(false);
			});
		return () => {
			active = false;
		};
	}, [profileUrl, aspect]);
	const stateOk = validArea(area) && Number.isInteger(monitor) && monitor >= 1 && monitor <= 32;
	const modeOk =
		(!wantsColor ||
			(Number.isInteger(tolerance) && tolerance >= 0 && tolerance <= 255 && (mode === "color" ? threshold >= 0 && threshold <= 100 : coverage >= 1 && coverage <= 100))) &&
		(!wantsOcr || (ocrConfidence >= 0 && ocrConfidence <= 100)) &&
		(mode !== "template" || (!!image && ocrConfidence >= 0 && ocrConfidence <= 100));

	const config = {
		kind: mode,
		region: area,
		...(wantsColor ? { rgb: unhex(color), tolerance } : {}),
		...(mode === "color" ? { threshold: threshold / 100 } : {}),
		...(mode === "gauge" ? { direction, coverage: coverage / 100 } : {}),
		...(wantsOcr ? { threshold: ocrConfidence / 100, detect } : {}),
		...(mode === "template" ? { image, threshold: ocrConfidence / 100 } : {}),
	};

	function resetResult() {
		setReading(null);
		setError("");
		setCopied(false);
		setSaved("");
	}

	function locate(e: PointerEvent, element: HTMLDivElement): Point {
		const box = element.getBoundingClientRect();
		return [bounded((e.clientX - box.left) / box.width), bounded((e.clientY - box.top) / box.height)];
	}

	function drag(end: Point) {
		const start = anchor.current;
		if (!start) return;
		const width = bounded(Math.abs(start[0] - end[0]));
		const height = bounded(Math.abs(start[1] - end[1]));
		if (!width || !height) return;
		setArea([Math.min(start[0], end[0]), Math.min(start[1], end[1]), width, height]);
		setZoneDefined(true);
		resetResult();
	}

	async function takePreview() {
		setPreviewBusy(true);
		setPreviewError("");
		try {
			const current = await api<Preview>("POST", PREVIEW, { monitor });
			if (
				!/^data:image\/(?:png|jpeg|webp);base64,[A-Za-z0-9+/=]+$/.test(current.image) ||
				!(Number.isFinite(current.width) && current.width > 0 && Number.isFinite(current.height) && current.height > 0)
			) {
				throw new Error("invalid preview");
			}
			setPreview(current);
			setReading(null);
			const ratio = typeof current.aspect === "string" && /^[1-9]\d{0,4}:[1-9]\d{0,4}$/.test(current.aspect) ? current.aspect : "";
			setDisplayAspect(ratio);
			if (plugin && !aspect && !profile?.profile && ratio) setAspect(ratio);
		} catch (e) {
			setPreviewError(failure(e, "vision.preview_failed"));
		} finally {
			setPreviewBusy(false);
		}
	}

	async function uploadReference(file: File | undefined) {
		if (!file) return;
		resetResult();
		setImage("");
		setReferenceName("");
		if (file.size > 512 * 1024) {
			setError(t("vision.reference_invalid"));
			return;
		}
		setReferenceBusy(true);
		try {
			const encoded = await new Promise<string>((resolve, reject) => {
				const reader = new FileReader();
				reader.onload = () => resolve(String(reader.result).split(",")[1]);
				reader.onerror = reject;
				reader.readAsDataURL(file);
			});
			const result = await api<{ image: string }>("POST", REFERENCE, { image: encoded });
			setImage(result.image);
			setReferenceName(file.name);
		} catch {
			setError(t("vision.reference_invalid"));
		} finally {
			setReferenceBusy(false);
		}
	}

	async function sample() {
		setBusy(true);
		resetResult();
		try {
			const body = plugin ? { plugin, slot, monitor, region: area } : { monitor, ...config, mode };
			const { result } = await api<{ result: Reading }>("POST", CALIBRATE, body);
			setReading(result);
		} catch (e) {
			setError(failure(e, "vision.calibration_failed"));
		} finally {
			setBusy(false);
		}
	}

	function capture(kind: "preview" | "measure") {
		const run = kind === "preview" ? takePreview : sample;
		if (captureTimer.current !== null) return;
		if (!captureDelay) {
			void run();
			return;
		}
		setQueued(kind);
		captureTimer.current = window.setTimeout(() => {
			captureTimer.current = null;
			setQueued(null);
			void run();
		}, 3000);
	}

	function cancelCapture() {
		if (captureTimer.current !== null) window.clearTimeout(captureTimer.current);
		captureTimer.current = null;
		setQueued(null);
	}

	async function saveZone() {
		if (!profile || !slot || profileBusy || !stateOk || !zoneDefined || aspectMismatch) return;
		setProfileBusy(true);
		setProfileError("");
		setSaved("");
		try {
			const next = await api<Profile>("PUT", profileUrl, {
				monitor,
				zones: { ...profile.profile?.zones, [slot]: area },
				...(aspect ? { aspect } : {}),
			});
			setProfile(next);
			setSaved(t("vision.profile_saved", { name: declared ? t(declared.label) : slot }));
			const nextSlot = next.zones.find((zone) => zone.required && !next.profile?.zones[zone.id]);
			if (nextSlot) {
				setSlot(nextSlot.id);
				setArea(DEFAULT_AREA);
				setZoneDefined(false);
				setReading(null);
			}
		} catch (e) {
			setProfileError(failure(e, "vision.profile_save_failed"));
		} finally {
			setProfileBusy(false);
		}
	}

	const useColor = (value: RGB) => {
		setColor(hex(value));
		setMode("color");
		resetResult();
	};
	const canPickColor = !plugin && (wantsColor || mode === "sample");

	function applyPickedColor(value: string) {
		setColor(value);
		if (mode === "sample") setMode("color");
		resetResult();
	}

	function pickFromPreview(event: PointerEvent) {
		const image = previewImage.current;
		const context = document.createElement("canvas").getContext("2d");
		if (!image?.naturalWidth || !context) return;
		const rect = image.getBoundingClientRect();
		const x = Math.min(image.naturalWidth - 1, Math.floor(bounded((event.clientX - rect.left) / rect.width) * image.naturalWidth));
		const y = Math.min(image.naturalHeight - 1, Math.floor(bounded((event.clientY - rect.top) / rect.height) * image.naturalHeight));
		context.canvas.width = context.canvas.height = 1;
		context.drawImage(image, x, y, 1, 1, 0, 0, 1, 1);
		const [r, g, b] = context.getImageData(0, 0, 1, 1).data;
		applyPickedColor(hex([r, g, b]));
		setPickingPreview(false);
	}

	async function pickFromScreen() {
		if (screenPicker.current) return;
		const controller = new AbortController();
		screenPicker.current = controller;
		setPickingPreview(false);
		setPickingScreen(true);
		setPickerError("");
		try {
			const value = await api<{ rgb: RGB | null }>("POST", PICK_COLOR, { confirmed: true }, controller.signal).then(({ rgb }) => rgb && hex(rgb));
			if (!controller.signal.aborted && value) applyPickedColor(value);
		} catch (error) {
			if (!controller.signal.aborted && !(error instanceof DOMException && error.name === "AbortError")) {
				setPickerError(failure(error, "vision.pick_failed"));
			}
		} finally {
			if (screenPicker.current === controller) {
				screenPicker.current = null;
				setPickingScreen(false);
			}
		}
	}

	const display = (value: number) => t("vision.percent", { value: percentFormat(value) });
	const regionName = exportName.trim();
	const aspectForExport = exportZones ? exportZones.aspect : displayAspect || undefined;
	const portable = mode === "template" ? { ...config, image: referenceName } : config;
	const exportSpec = aspectForExport ? { ...portable, expected_aspect: aspectForExport } : portable;
	const exportDocument = exportZones ?? {
		monitor,
		...(aspectForExport ? { aspect: aspectForExport } : {}),
		regions: { region1: exportSpec },
	};
	const preset = JSON.stringify(exportDocument, null, 2);
	const exportNames = Object.keys(exportZones?.regions ?? {});
	const exportMismatch = !!exportZones && (exportZones.monitor !== monitor || !!(exportZones.aspect && displayAspect && !sameAspect(exportZones.aspect, displayAspect)));
	const exportNameOk = !regionName || (/^[a-zA-Z][a-zA-Z0-9_-]{0,63}$/.test(regionName) && !exportNames.includes(regionName));
	const sampleColors = Array.isArray(reading?.value) ? reading.value : null;
	const valid = stateOk && (plugin ? !!declared && !aspectMismatch : modeOk);
	const locked = referenceBusy || busy || previewBusy || profileBusy || queued !== null || pickingScreen;
	const canAddExport = valid && !exportMismatch && exportNames.length < 8 && exportNameOk;
	const addExport = () => {
		if (!canAddExport) return;
		let index = 1;
		while (exportNames.includes("region" + index)) index++;
		setExportZones({ monitor, aspect: aspectForExport, regions: { ...exportZones?.regions, [regionName || "region" + index]: exportSpec } });
		setExportName("");
		setCopied(false);
	};
	const removeExport = (name: string) => {
		if (!exportZones) return;
		const regions = { ...exportZones.regions };
		delete regions[name];
		setExportZones(Object.keys(regions).length ? { ...exportZones, regions } : null);
		setCopied(false);
	};
	const downloadExport = () => {
		const url = URL.createObjectURL(new Blob([preset + "\n"], { type: "application/json" }));
		const link = document.createElement("a");
		link.href = url;
		link.download = "dashhub-vision-zones.json";
		document.body.append(link);
		link.click();
		link.remove();
		window.setTimeout(() => URL.revokeObjectURL(url), 1000);
	};
	const sourceReady = valid && zoneDefined && !!displayAspect && reading !== null && reading.value !== null && (!wantsOcr || ocrReady);
	return (
		<>
			<section ref={section} class="vision-section" aria-labelledby={titleId}>
				<aside class="vision-experimental" role="note">
					<Icon name="alert" size={18} />
					<div>
						<strong>{t("vision.experimental_title")}</strong>
						<p>{t("vision.experimental_hint")}</p>
					</div>
				</aside>
				<div class="vision-heading">
					<div>
						<h4 id={titleId}>{t(editor ? "vision.automation_step_region" : plugin ? "vision.profile_title" : "vision.calibration")}</h4>
						<p class="hint">{t(editor ? "vision.automation_test_before_next" : plugin ? "vision.profile_hint" : "vision.calibration_hint")}</p>
					</div>
				</div>
				{plugin && (
					<>
						<div class="vision-grid">
							<div class="field">
								<label class="label" for={aspectId}>
									{t("vision.profile_aspect")}
								</label>
								<Select
									id={aspectId}
									value={aspect}
									options={[
										{ value: "", label: t("vision.profile_default") },
										...available.map((value) => ({ value, label: value === displayAspect ? t("vision.profile_current", { aspect: value }) : value })),
									]}
									onChange={(value) => {
										if (!locked) {
											setAspect(value);
											resetResult();
										}
									}}
								/>
							</div>
						</div>
						{profile && (
							<div class="vision-slot-picker">
								<p class="hint">
									{t("vision.profile_progress", { done: profile.zones.filter((z) => profile.profile?.zones[z.id]).length, total: profile.zones.length })}
								</p>
								<div class="vision-actions" role="group" aria-label={t("vision.profile_zone")}>
									{profile.zones.map((zone) => {
										const set = !!profile.profile?.zones[zone.id];
										return (
											<button
												key={zone.id}
												type="button"
												class={zone.id === slot ? "btn primary" : "btn"}
												aria-pressed={zone.id === slot}
												disabled={locked}
												aria-label={
													t(zone.label) + " · " + t(set ? "vision.profile_set" : zone.required ? "vision.profile_required" : "vision.profile_optional")
												}
												onClick={() => {
													setSlot(zone.id);
													setArea(profile.profile?.zones[zone.id] ?? DEFAULT_AREA);
													setZoneDefined(!!profile.profile?.zones[zone.id]);
													resetResult();
												}}>
												{set && <Icon name="check" size={14} />}
												{t(zone.label)}
											</button>
										);
									})}
								</div>
							</div>
						)}
						{profileBusy && (
							<p class="hint" role="status">
								{t("vision.profile_loading")}
							</p>
						)}
						{profile?.warning && <p class="hint">{t(PROFILE_WARNINGS[profile.warning])}</p>}
						{aspectMismatch && (
							<p class="hint warn" role="status">
								{t("vision.profile_aspect_mismatch", { aspect, actual: displayAspect })}
							</p>
						)}
						{profileError && (
							<p class="hint warn" role="alert">
								{profileError}
							</p>
						)}
					</>
				)}
				{queued && (
					<div class="vision-actions vision-capture-options">
						<span class="hint" role="status">
							{t(queued === "preview" ? "vision.preview_delayed" : "vision.measure_delayed")}
						</span>
						<button type="button" class="btn" onClick={cancelCapture}>
							{t("access.cancel")}
						</button>
					</div>
				)}
				{pickingScreen && (
					<p class="hint" role="status">
						{t("vision.pick_screen_active")}
					</p>
				)}
				<fieldset class="vision-fields" disabled={locked}>
					<div class="vision-grid">
						<label class="field">
							<span class="label">{t("vision.monitor")}</span>
							<input
								type="number"
								min={1}
								max={32}
								step={1}
								value={monitor}
								onInput={(e) => {
									setMonitor(Number(e.currentTarget.value));
									setPreview(null);
									setDisplayAspect("");
									setPreviewError("");
									resetResult();
								}}
							/>
						</label>
						{!plugin ? (
							<div class="field">
								<label class="label" for={modeId}>
									{t("vision.mode")}
								</label>
								<Select
									id={modeId}
									value={mode}
									options={MODES.filter((kind) => !editor || kind !== "sample").map((kind) => ({ value: kind, label: t(MODE_LABELS[kind]) }))}
									onChange={(value) => {
										setMode(value as Mode);
										resetResult();
									}}
								/>
							</div>
						) : declared ? (
							<div class="vision-read-mode">
								<span class="label">{t("vision.mode")}</span>
								<span>{t(MODE_LABELS[declared.kind])}</span>
							</div>
						) : null}
					</div>
					<div class="vision-actions vision-capture-options">
						<button
							type="button"
							class={editor && !displayAspect ? "btn primary" : "btn"}
							disabled={!(Number.isInteger(monitor) && monitor >= 1 && monitor <= 32) || previewBusy}
							onClick={() => capture("preview")}>
							<Icon name="monitor" size={16} />
							{t(previewBusy ? "vision.preview_capturing" : preview ? "vision.preview_refresh" : "vision.preview_take")}
						</button>
						{preview && (
							<button
								type="button"
								class="btn"
								onClick={() => {
									setPreview(null);
									setPreviewError("");
								}}>
								{t("vision.preview_hide")}
							</button>
						)}
						<label>
							<input type="checkbox" checked={captureDelay} disabled={locked} onChange={(e) => setCaptureDelay(e.currentTarget.checked)} />
							{t("vision.capture_delay")}
						</label>
					</div>
					<p class="hint">{t("vision.preview_privacy")}</p>
					{previewError && (
						<p class="hint warn" role="alert">
							{previewError}
						</p>
					)}
					<div
						class={"vision-map" + (preview ? " with-preview" : "") + (pickingPreview ? " picking" : "")}
						aria-hidden="true"
						style={
							preview ? { aspectRatio: preview.width + " / " + preview.height, maxWidth: Math.min(520, (360 * preview.width) / preview.height) + "px" } : undefined
						}
						onPointerDown={(e) => {
							if (locked || e.button !== 0 || !e.isPrimary) return;
							if (pickingPreview) {
								pickFromPreview(e);
								return;
							}
							e.currentTarget.setPointerCapture(e.pointerId);
							anchor.current = locate(e, e.currentTarget);
						}}
						onPointerMove={(e) => {
							if (anchor.current && e.isPrimary) drag(locate(e, e.currentTarget));
						}}
						onPointerUp={(e) => {
							if (anchor.current && e.isPrimary) {
								drag(locate(e, e.currentTarget));
								anchor.current = null;
							}
						}}
						onLostPointerCapture={() => {
							anchor.current = null;
						}}>
						{preview && <img ref={previewImage} class="vision-preview" src={preview.image} alt="" draggable={false} />}
						{validArea(area) && (
							<span
								class="vision-selection"
								style={{ left: area[0] * 100 + "%", top: area[1] * 100 + "%", width: area[2] * 100 + "%", height: area[3] * 100 + "%" }}
							/>
						)}
					</div>
					<p class="hint">{t(preview ? "vision.preview_selection" : "vision.map_hint")}</p>
					{canPickColor && (
						<div class="vision-actions">
							{preview && (
								<button
									type="button"
									class="btn"
									aria-pressed={pickingPreview}
									onClick={() => {
										setPickerError("");
										setPickingPreview(!pickingPreview);
									}}>
									{t("vision.pick_preview")}
								</button>
							)}
							<button type="button" class="btn" onClick={() => void pickFromScreen()}>
								{t("vision.pick_screen")}
							</button>
						</div>
					)}
					{pickingPreview && (
						<p class="hint" role="status">
							{t("vision.pick_preview_active")}
						</p>
					)}
					{pickerError && (
						<p class="hint warn" role="alert">
							{pickerError}
						</p>
					)}
					<details class="advanced vision-preset vision-adjust">
						<summary>
							{t("vision.adjust_region")}
							<Icon name="chevron-down" size={14} />
						</summary>
						<div class="vision-grid vision-coordinates">
							{AXES.map((axis, i) => (
								<label class="field" key={axis}>
									<span class="label">{t(AXIS_LABELS[axis])}</span>
									<input
										type="number"
										min={0}
										max={100}
										step={0.1}
										value={Math.round(area[i] * 1000) / 10}
										onInput={(e) => {
											const next = [...area] as Area;
											next[i] = Number(e.currentTarget.value) / 100;
											setArea(next);
											setZoneDefined(true);
											resetResult();
										}}
									/>
								</label>
							))}
						</div>
					</details>
					{!stateOk && <p class="hint warn">{t("vision.invalid_region")}</p>}
					{!plugin && wantsColor && (
						<div class="vision-grid">
							<label class="field">
								<span class="label">{t("vision.target_color")}</span>
								<input
									type="color"
									value={color}
									onInput={(e) => {
										setColor(e.currentTarget.value);
										resetResult();
									}}
								/>
							</label>
							<label class="field">
								<span class="label">{t("vision.tolerance")}</span>
								<input
									type="number"
									min={0}
									max={255}
									step={1}
									value={tolerance}
									onInput={(e) => {
										setTolerance(Number(e.currentTarget.value));
										resetResult();
									}}
								/>
							</label>
							{mode === "color" ? (
								<label class="field">
									<span class="label">{t("vision.threshold")}</span>
									<input
										type="number"
										min={0}
										max={100}
										step={1}
										value={threshold}
										onInput={(e) => {
											setThreshold(Number(e.currentTarget.value));
											resetResult();
										}}
									/>
								</label>
							) : (
								<>
									<div class="field">
										<label class="label" for={directionId}>
											{t("vision.direction")}
										</label>
										<Select
											id={directionId}
											value={direction}
											options={DIRECTIONS.map((value) => ({ value, label: t(DIRECTION_LABELS[value]) }))}
											onChange={(value) => {
												setDirection(value as Direction);
												resetResult();
											}}
										/>
									</div>
									<label class="field">
										<span class="label">{t("vision.coverage")}</span>
										<input
											type="number"
											min={1}
											max={100}
											step={1}
											value={coverage}
											onInput={(e) => {
												setCoverage(Number(e.currentTarget.value));
												resetResult();
											}}
										/>
									</label>
								</>
							)}
						</div>
					)}
					{!plugin && mode === "template" && (
						<>
							<div class="vision-grid">
								<label class="field">
									<span class="label">{t("vision.reference_label")}</span>
									<input
										type="file"
										accept="image/png,image/jpeg"
										onChange={(e) => {
											const file = e.currentTarget.files?.[0];
											e.currentTarget.value = "";
											void uploadReference(file);
										}}
									/>
								</label>
								<label class="field">
									<span class="label">{t("vision.reference_similarity")}</span>
									<input
										type="number"
										min={0}
										max={100}
										step={1}
										value={ocrConfidence}
										onInput={(e) => {
											setOcrConfidence(Number(e.currentTarget.value));
											resetResult();
										}}
									/>
								</label>
							</div>
							<p class="hint">{t("vision.reference_hint")}</p>
							{image && (
								<p role="status" class="hint">
									{referenceName || t("vision.reference_saved")}
								</p>
							)}
						</>
					)}
					{wantsOcr && (
						<>
							{!plugin && (
								<div class="vision-grid">
									<label class="field">
										<span class="label">{t("vision.ocr_confidence")}</span>
										<input
											type="number"
											min={0}
											max={100}
											step={1}
											value={ocrConfidence}
											onInput={(e) => {
												setOcrConfidence(Number(e.currentTarget.value));
												resetResult();
											}}
										/>
									</label>
									<label class="field">
										<span class="label">{t("vision.ocr_detect")}</span>
										<span>
											<input
												type="checkbox"
												checked={detect}
												onChange={(e) => {
													setDetect(e.currentTarget.checked);
													resetResult();
												}}
											/>
											{t("vision.ocr_detect_label")}
										</span>
									</label>
								</div>
							)}
							<p class="hint">{t(ocrReady ? "vision.ocr_region_tip" : "vision.ocr_need_pack")}</p>
							{!ocrReady && onShowPack && (
								<div class="vision-actions">
									<button type="button" class="btn" onClick={onShowPack}>
										{t("vision.open_pack_settings")}
									</button>
								</div>
							)}
						</>
					)}
				</fieldset>
				<div class="vision-actions">
					<button
						type="button"
						class={plugin || (editor && (!displayAspect || sourceReady)) ? "btn" : "btn primary"}
						disabled={!valid || locked || (wantsOcr && !ocrReady) || (!!editor && (!displayAspect || !zoneDefined))}
						onClick={() => capture("measure")}>
						<Icon name="play" size={16} />
						{t(busy ? "vision.measuring" : "vision.measure")}
					</button>
					{plugin && (
						<button type="button" class="btn primary" disabled={!valid || !zoneDefined || locked} onClick={() => void saveZone()}>
							<Icon name="check" size={16} />
							{t("vision.profile_save_zone")}
						</button>
					)}
				</div>
				{plugin && !zoneDefined && !saved && <p class="hint">{t("vision.profile_choose_region")}</p>}
				{saved && <p role="status">{saved}</p>}
				{error && (
					<p class="hint warn" role="alert">
						{error}
					</p>
				)}
				{reading && (
					<div role="status" class="vision-status">
						{sampleColors ? (
							<>
								<span>{t("vision.dominant", { color: hex(sampleColors), percent: display(reading.confidence * 100) })}</span>
								{!plugin && (
									<div class="vision-actions">
										<button type="button" class="btn" onClick={() => useColor(sampleColors)}>
											<span class="vision-swatch" style={{ backgroundColor: hex(sampleColors) }} />
											{t("vision.use_dominant")}
										</button>
										{reading.center && (
											<button type="button" class="btn" onClick={() => useColor(reading.center!)}>
												<span class="vision-swatch" style={{ backgroundColor: hex(reading.center) }} />
												{t("vision.use_center", { color: hex(reading.center) })}
											</button>
										)}
									</div>
								)}
							</>
						) : activeMode === "gauge" && typeof reading.value === "number" ? (
							<span>{t("vision.fill", { percent: display(reading.value) })}</span>
						) : wantsOcr ? (
							<span>
								{reading.value === null ? t("vision.ocr_no_read") : t("vision.ocr_read", { value: reading.value, percent: display(reading.confidence * 100) })}
							</span>
						) : activeMode === "template" ? (
							<span>{t("vision.template_match", { percent: display(reading.confidence * 100) })}</span>
						) : (
							<span>{t(reading.value ? "vision.match" : "vision.no_match", { percent: display(reading.confidence * 100) })}</span>
						)}
					</div>
				)}
				{!editor && !plugin && (valid || !!exportZones) && (
					<details class="advanced vision-preset vision-export">
						<summary>
							{t("vision.region_config")}
							<Icon name="chevron-down" size={14} />
						</summary>
						<div class="vision-export-add">
							<label class="field">
								<span class="label">{t("vision.export_name")}</span>
								<input
									maxLength={64}
									value={exportName}
									disabled={exportMismatch || exportNames.length >= 8}
									onInput={(e) => setExportName(e.currentTarget.value)}
									aria-invalid={!exportNameOk}
								/>
							</label>
							<button type="button" class="btn" disabled={!canAddExport} onClick={addExport}>
								<Icon name="plus" size={16} />
								{t("vision.export_add")}
							</button>
							{exportZones && (
								<span class="hint" role="status">
									{t("vision.export_count", { count: exportNames.length, monitor: exportZones.monitor })}
								</span>
							)}
						</div>
						{exportMismatch && <p class="hint">{t("vision.export_monitor_rule")}</p>}
						{!exportNameOk && (
							<p class="hint warn" role="status">
								{t("vision.export_name_invalid")}
							</p>
						)}
						{exportNames.length > 0 && (
							<div class="vision-actions">
								{exportNames.map((name) => (
									<button
										key={name}
										type="button"
										class="btn"
										onClick={() => removeExport(name)}
										aria-label={t("vision.export_remove", { name })}
										title={t("vision.export_remove", { name })}>
										<span>{name}</span>
										<Icon name="x" size={14} />
									</button>
								))}
							</div>
						)}
						<textarea readOnly value={preset} rows={6} aria-label={t("vision.region_config")} class="api-code" onFocus={(e) => e.currentTarget.select()} />
						<div class="vision-actions">
							<button
								type="button"
								class="btn"
								onClick={() => {
									void navigator.clipboard?.writeText(preset).then(
										() => setCopied(true),
										() => setCopied(false)
									);
								}}
								disabled={!navigator.clipboard}>
								<Icon name={copied ? "check" : "copy"} size={16} />
								{t(copied ? "access.copied" : "vision.export_copy")}
							</button>
							<button type="button" class="btn" onClick={downloadExport}>
								<Icon name="download" size={16} />
								{t("vision.export_download")}
							</button>
						</div>
					</details>
				)}
			</section>
			{editor && mode !== "sample" && <VisionComparison key={mode} {...editor} mode={mode} monitor={monitor} spec={config} ready={sourceReady} aspect={displayAspect} />}
		</>
	);
}

function VisionSurface({ editor }: { editor?: SourceEditor }) {
	const [pack, setPack] = useState<Pack | null>(null);
	const packDetails = useRef<HTMLDetailsElement>(null);
	const revealPack = () => {
		const details = packDetails.current;
		if (!details) return;
		details.open = true;
		details.querySelector("summary")?.focus();
	};
	return (
		<div class="vision">
			<Calibration pack={pack} onShowPack={revealPack} editor={editor} />
			<details class="advanced vision-workflow vision-pack" ref={packDetails}>
				<summary>
					{t("vision.pack")}
					<Icon name="chevron-down" size={14} />
				</summary>
				<OcrPack onStatus={setPack} />
			</details>
		</div>
	);
}

export function Vision() {
	return <VisionSurface />;
}

export function VisionSourceContent(props: SourceEditor) {
	return <VisionSurface editor={props} />;
}

export function ExtensionVision({ plugin }: { plugin: string }) {
	// Availability and the privacy-sensitive surface are both retained locally.
	// Merely opening an extension performs no screen capture.
	const [available, setAvailable] = useState(false);
	const [open, setOpen] = useState(false);
	const [pack, setPack] = useState<Pack | null>(null);
	useEffect(() => {
		let active = true;
		api<{ plugins: { id: string }[] }>("GET", PROFILES).then(
			({ plugins }) => {
				if (active) setAvailable(plugins.some((p) => p.id === plugin));
			},
			() => {}
		);
		return () => {
			active = false;
		};
	}, [plugin]);
	useEffect(() => {
		if (!open) return;
		let active = true;
		api<Pack>("GET", PACK).then(
			(next) => {
				if (active) setPack(next);
			},
			() => {}
		);
		return () => {
			active = false;
		};
	}, [open]);
	if (!available) return null;
	return (
		<details class="advanced vision-workflow" onToggle={(e) => setOpen(e.currentTarget.open)}>
			<summary>
				{t("vision.profile_title")}
				<Icon name="chevron-down" size={14} />
			</summary>
			{open && <Calibration pack={pack} plugin={plugin} />}
		</details>
	);
}
