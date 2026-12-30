import { Gallery } from "../store/Gallery";
import { type Need, Needs } from "../store/Needs";

type Props = { title: string; summary: string; images: string[]; youtubeId?: string | null; html: string; tags: string[]; needs?: Need[] };

/** What people read and see on the page of a listing, to judge it without leaving the review. */
export function Listing({ title, summary, images, youtubeId = null, html, tags, needs }: Props) {
	return (
		<div className="listing">
			<p className="summary">{summary}</p>
			{youtubeId || images.length ? <Gallery title={title} youtubeId={youtubeId} images={images} /> : <p className="hint">No picture or video.</p>}
			{needs && (
				<div>
					<h3>Needs</h3>
					{needs.length ? <Needs needs={needs} /> : <p className="hint">Nothing else.</p>}
				</div>
			)}
			<div>
				<h3>Description</h3>
				{html ? <div className="prose" dangerouslySetInnerHTML={{ __html: html }} /> : <p className="hint">No description.</p>}
			</div>
			{tags.length > 0 && (
				<div className="chips">
					{tags.map((tag) => (
						<span key={tag} className="tag">
							{tag}
						</span>
					))}
				</div>
			)}
		</div>
	);
}
