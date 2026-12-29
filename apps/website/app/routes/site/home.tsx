import { env } from "../../../server/env";
import { greet } from "../../../server/locale";
import { LandingBody } from "../../components/home/LandingBody";
import { RIG_SET, RIG_SIZES } from "../../rig";
import { org, seo } from "../../seo";
import landingCss from "../../styles/landing.css?url";
import versusCss from "../../styles/versus.css?url";
import { stringsWith } from "../../i18n";
import type { Route } from "./+types/home";

export function loader({ request }: Route.LoaderArgs) {
	greet(request);
	return { origin: env.publicUrl };
}

export const links: Route.LinksFunction = () => [
	{ rel: "stylesheet", href: landingCss },
	{ rel: "stylesheet", href: versusCss },
	{
		rel: "preload",
		as: "image",
		type: "image/webp",
		href: "/home/rig-pc-1000.webp",
		imageSrcSet: RIG_SET,
		imageSizes: RIG_SIZES,
		fetchPriority: "high",
	},
];

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	const page = { title: "home.title", description: "home.description" };
	return seo({
		...page,
		origin,
		path: "/",
		jsonLd: [
			{ "@context": "https://schema.org", ...org(origin) },
			{
				"@context": "https://schema.org",
				"@type": "SoftwareApplication",
				name: "DashHub",
				description: page.description,
				url: `${origin}/`,
				inLanguage: "en",
				applicationCategory: "UtilitiesApplication",
				operatingSystem: "Windows, Linux, macOS",
				featureList: stringsWith("features", /<0>(.+?)<\/0>/),
				isAccessibleForFree: true,
				offers: { "@type": "Offer", price: 0, priceCurrency: "USD" },
				downloadUrl: "https://github.com/alexistb2904/DashHub/releases/latest",
				codeRepository: "https://github.com/alexistb2904/DashHub",
				license: "https://github.com/alexistb2904/DashHub/blob/main/LICENSE",
				image: `${origin}/home/screens.webp`,
				screenshot: `${origin}/home/editor.webp`,
			},
			{
				"@context": "https://schema.org",
				"@type": "WebSite",
				name: "DashHub",
				url: `${origin}/`,
				inLanguage: "en",
				potentialAction: { "@type": "SearchAction", target: `${origin}/search?q={search_term_string}`, "query-input": "required name=search_term_string" },
			},
		],
	});
}

export default function Home() {
	return <LandingBody />;
}
