import { guide } from "../../../server/seo/seo";

export const loader = () => new Response(guide(), { headers: { "content-type": "text/markdown; charset=utf-8", "cache-control": "public, max-age=3600" } });
