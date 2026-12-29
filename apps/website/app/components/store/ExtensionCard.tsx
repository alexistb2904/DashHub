import { useRef, useState } from "react";
import type { Card } from "../../../server/extensions/catalog";
import { count } from "../../seo";
import { ExtensionIcon } from "../ui/AppIcon";
import { Icon } from "../ui/Icon";
import { t } from "../../i18n";
import { Link } from "../../link";

export const ytThumb = (id: string) => `https://i.ytimg.com/vi/${id}/hqdefault.jpg`;
/** Our own captures have a light copy for phones. Pictures hosted elsewhere have a single size. */
export const srcSet = (src: string) => {
	const name = /^\/shots\/([\w-]+)\.jpg$/.exec(src)?.[1];
	return name && `/shots/small/${name}.webp 1080w, ${src} 1920w`;
};
export const ytEmbed = (id: string, preview = false) =>
	`https://www.youtube-nocookie.com/embed/${id}?${preview ? `autoplay=1&mute=1&controls=0&loop=1&playlist=${id}&` : "autoplay=1&"}rel=0&playsinline=1&modestbranding=1`;

export function Cover({ ext }: { ext: Pick<Card, "slug" | "title" | "images" | "youtubeId" | "builtin" | "logo"> }) {
	const src = ext.images[0] ?? (ext.youtubeId ? ytThumb(ext.youtubeId) : null);
	if (src) return <img src={src} srcSet={srcSet(src)} sizes="(max-width: 700px) 92vw, 420px" alt="" loading="lazy" decoding="async" referrerPolicy="no-referrer" />;
	return (
		<div className={`monogram${ext.builtin ? " builtin" : ""}`}>
			<ExtensionIcon ext={ext} className="" />
		</div>
	);
}

/** A video plays muted under the pointer after a short pause, so skimming the grid doesn't start ten of them. */
export function ExtensionCard({ ext, level = 3 }: { ext: Card; level?: 2 | 3 }) {
	const [playing, setPlaying] = useState(false);
	const [shown, setShown] = useState(false);
	const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
	const H = `h${level}` as "h3";
	const start = () => {
		if (!ext.youtubeId || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
		timer.current = setTimeout(() => setPlaying(true), 450);
	};
	const stop = () => {
		clearTimeout(timer.current);
		setPlaying(false);
		setShown(false);
	};
	return (
		<article className="card" onPointerEnter={(e) => e.pointerType === "mouse" && start()} onPointerLeave={stop}>
			<div className="cover">
				<Cover ext={ext} />
				{ext.builtin && <span className="badge">{t("store.included_with_dashhub")}</span>}
				{ext.youtubeId && (
					<span className="badge video">
						<Icon name="play" size={14} />
						{t("store.video")}
					</span>
				)}
				{playing && ext.youtubeId && (
					<iframe
						className={shown ? "on" : undefined}
						src={ytEmbed(ext.youtubeId, true)}
						title=""
						tabIndex={-1}
						aria-hidden="true"
						allow={"autoplay; encrypted-media"}
						onLoad={() => setTimeout(() => setShown(true), 600)}
					/>
				)}
			</div>
			<div className="card-body">
				<H>
					{(ext.logo || ext.builtin) && <ExtensionIcon ext={ext} className="mini-logo" />}
					<Link to={`/extensions/${ext.slug}`} prefetch="intent">
						{ext.title}
					</Link>
				</H>
				<p>{ext.summary}</p>
				<div className="meta">
					{!ext.builtin && (
						<span title={t(ext.downloads === 1 ? "store.one_download" : "store.n_downloads", ext.downloads)}>
							<Icon name="download" size={15} />
							<span aria-hidden="true">{count(ext.downloads)}</span>
							<span className="sr">{t(ext.downloads === 1 ? "store.one_download" : "store.n_downloads", ext.downloads)}</span>
						</span>
					)}
					<span title={t(ext.likes === 1 ? "store.one_like" : "store.n_likes", ext.likes)}>
						<Icon name="heart" size={15} />
						<span aria-hidden="true">{count(ext.likes)}</span>
						<span className="sr">{t(ext.likes === 1 ? "store.one_like" : "store.n_likes", ext.likes)}</span>
					</span>
					{ext.version && <span>v{ext.version}</span>}
					{ext.author && <span>{t("store.by", ext.author)}</span>}
				</div>
			</div>
		</article>
	);
}
