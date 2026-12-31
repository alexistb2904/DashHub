import type { RefObject } from "preact";
import { useMemo } from "preact/hooks";
import { coverUrl, ink, onPhoto, paint, photoUrl } from "../core/appearance";
import { hourMinute } from "../core/i18n";
import { Icon } from "../core/icons";
import { faceFor } from "../core/registry";
import { deck, live as state, type Idle, type Saver } from "../core/store";
import { useClock } from "../core/useClock";
import { shuffled, Slideshow } from "../widgets/Gallery";
import { PHOTO_DIM } from "../widgets/definitions";
import { PageGrid } from "./PageGrid";
import { SleepFace, sleepShows } from "./SleepFace";

export function background(idle: Idle) {
	if (photoUrl(idle.image)) return onPhoto(idle.image, idle.dim ?? PHOTO_DIM);
	if (!idle.bg) return {};
	return { ...ink(idle.bg), ...(idle.bg2 ? { background: `linear-gradient(160deg, ${paint(idle.bg)}, ${paint(idle.bg2)})` } : {}) };
}

function playing() {
	const media = state.value.media;
	if (!media?.has || !media.playing) return null;
	return (
		<div class="saver-card">
			<img key={coverUrl(media)} src={coverUrl(media)} alt="" width={44} height={44} onError={(e) => (e.currentTarget.hidden = true)} />
			<span>
				<b>{media.title}</b>
				<small>{media.artist}</small>
			</span>
		</div>
	);
}

function lastNotification() {
	const last = state.value.notifications?.list?.at(-1);
	if (!last) return null;
	return (
		<div class="saver-card">
			<Icon name="bell" size={22} />
			<span>
				<b>{last.title}</b>
				<small>{[last.app, last.time && hourMinute(new Date(last.time * 1000))].filter(Boolean).join(" · ")}</small>
			</span>
		</div>
	);
}

/** One entry for each card that is turned on, null while it has nothing to show. */
const cardsOf = (shows: string[]) => [...(shows.includes("music") ? [playing()] : []), ...(shows.includes("notification") ? [lastNotification()] : [])];

function Overlays({ idle, mode }: { idle: Idle; mode: Saver }) {
	const shows = idle.overlays ?? [];
	const now = useClock(shows.length > 0, 15000);
	const time = shows.includes("time") && mode !== "clock";
	const cards = cardsOf(shows);
	if (!time && !cards.some(Boolean)) return null;
	// Still pixels wear an OLED panel: the overlays drift a few pixels every minute.
	const drift = mode === "black" ? { transform: `translate(${(now.getMinutes() % 5) * 3}px, ${-(now.getMinutes() % 3) * 3}px)` } : undefined;
	return (
		<div class="saver-over" style={drift}>
			{time && <time class="saver-time">{hourMinute(now)}</time>}
			<div class="saver-cards">{cards}</div>
		</div>
	);
}

function Photos({ idle }: { idle: Idle }) {
	const key = (idle.photos ?? []).join("|");
	const list = useMemo(() => (idle.shuffle ? shuffled(idle.photos ?? []) : (idle.photos ?? [])), [key, idle.shuffle]);
	return (
		<div class="gallery fit-cover">
			<Slideshow list={list} every={Math.max(3, idle.every ?? 10)} effect="zoom" />
		</div>
	);
}

/** What the screen shows when nobody touches it, for every mode but "dim", which only lowers the brightness. */
export function SaverFace({
	idle,
	mode,
	wakes,
	preview,
	edge,
	box,
}: {
	idle: Idle;
	mode: Saver;
	wakes?: boolean;
	preview?: boolean;
	edge?: () => number;
	box?: RefObject<HTMLDivElement | null>;
}) {
	const Pet = mode === "pet" ? faceFor("pet") : undefined;
	const page = mode === "page" ? deck.value?.pages.find((p) => p.id === idle.page) : undefined;
	const face = Pet ? "pet" : mode === "photos" && idle.photos?.length ? "photos" : mode === "page" && page ? "page" : mode === "black" ? "black" : "clock";
	const weather = state.value.weather;
	const overlays = idle.overlays ?? [];
	return (
		<div ref={box} class={`saver saver-${face}${wakes ? " wakes" : ""}${preview ? " preview" : ""}`} style={face === "clock" ? background(idle) : undefined} aria-hidden="true">
			{face === "clock" && (
				<SleepFace
					shows={sleepShows()}
					weather={weather && { ...weather, hours: weather.hours?.slice(1, 6) }}
					style={idle.image || idle.bg ? { color: "var(--text)" } : undefined}
				/>
			)}
			{face === "pet" && Pet && <Pet mode="idle" weather={weather} edge={edge} time={overlays.includes("time")} cards={cardsOf(overlays)} />}
			{face === "photos" && <Photos idle={idle} />}
			{face === "page" && (
				<section class="page" inert>
					<PageGrid page={page!} />
				</section>
			)}
			{face !== "pet" && <Overlays idle={idle} mode={face} />}
		</div>
	);
}
