import { useRef, useState } from "react";
import { Icon } from "../ui/Icon";
import { ytThumb } from "../../cover";
import { srcSet, ytEmbed } from "./ExtensionCard";
import { t } from "../../i18n";

type Item = { kind: "video"; id: string } | { kind: "image"; src: string };

export function Gallery({ title, youtubeId, images }: { title: string; youtubeId: string | null; images: string[] }) {
	const items: Item[] = [...(youtubeId ? [{ kind: "video" as const, id: youtubeId }] : []), ...images.map((src) => ({ kind: "image" as const, src }))];
	const [index, setIndex] = useState(0);
	const [playing, setPlaying] = useState(false);
	const box = useRef<HTMLDialogElement>(null);
	if (!items.length) return null;
	const item = items[index];
	const pick = (i: number) => {
		setIndex(i);
		setPlaying(false);
	};

	return (
		<div className="gallery">
			<div className="stage-view">
				{item.kind === "video" ? (
					playing ? (
						<iframe src={ytEmbed(item.id)} title={t("store.title_video", title)} allow={"autoplay; encrypted-media; picture-in-picture; fullscreen"} allowFullScreen />
					) : (
						<button type="button" className="play" onClick={() => setPlaying(true)} data-track="video_play" data-rybbit-event="">
							<img src={ytThumb(item.id)} alt="" fetchPriority="high" referrerPolicy="no-referrer" />
							<span>
								<Icon name="play" />
								{t("store.play_the_video")}
							</span>
						</button>
					)
				) : (
					<button type="button" className="play" onClick={() => box.current?.showModal()} aria-label={t("store.open_the_picture_full_size")}>
						<img
							src={item.src}
							srcSet={srcSet(item.src)}
							sizes="(max-width: 1000px) 92vw, 860px"
							fetchPriority="high"
							alt={t("store.title_picture_n", title, index + (youtubeId ? 0 : 1))}
							referrerPolicy="no-referrer"
							style={{ objectFit: "contain", filter: "brightness(0.92)" }}
						/>
					</button>
				)}
			</div>
			{items.length > 1 && (
				<div className="thumbs" role="group" aria-label={t("store.pictures_and_video")}>
					{items.map((it, i) => (
						<button
							key={i}
							type="button"
							aria-pressed={i === index}
							onClick={() => pick(i)}
							aria-label={it.kind === "video" ? t("store.video") : t("store.picture_n", i + (youtubeId ? 0 : 1))}>
							<img
								src={it.kind === "video" ? ytThumb(it.id) : it.src}
								srcSet={it.kind === "image" ? srcSet(it.src) : undefined}
								sizes="160px"
								alt=""
								loading="lazy"
								referrerPolicy="no-referrer"
							/>
							{it.kind === "video" && <Icon name="play" size={24} />}
						</button>
					))}
				</div>
			)}
			{item.kind === "image" && (
				<dialog ref={box} className="lightbox" aria-label={title} onClick={(e) => e.target === box.current && box.current.close()}>
					<img src={item.src} alt="" referrerPolicy="no-referrer" />
					<form method="dialog">
						<button className="btn" aria-label={t("store.close")}>
							<Icon name="close" />
						</button>
					</form>
				</dialog>
			)}
		</div>
	);
}
