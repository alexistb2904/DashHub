import { developerLlmsFull } from "../../../server/seo/developers";
import { text } from "../../../server/seo/seo";

export const loader = () => text(developerLlmsFull());
