export const SVG = /\.svg(\?|$)/i;

export const ytThumb = (id: string) => `https://i.ytimg.com/vi/${id}/hqdefault.jpg`;

/** The pictures a link preview or a Discord message can show for a listing. They don't show SVG files. */
export const shareImages = (images: string[], youtubeId?: string | null) => [...images.filter((src) => !SVG.test(src)), ...(youtubeId ? [ytThumb(youtubeId)] : [])];
