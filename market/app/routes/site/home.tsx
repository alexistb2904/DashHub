import { env } from "../../../server/env";
import { latest } from "../../../server/latest";
import { LandingBody } from "../../components/LandingBody";
import { RIVALS } from "../../content/discover";
import { RIG_SET, RIG_SIZES, SHORT_SET, SHORT_SIZES } from "../../rig";
import { app, org, seo } from "../../seo";
import landingCss from "../../styles/landing.css?url";
import type { Route } from "./+types/home";

export const loader = async () => ({
	origin: env.publicUrl,
	latest: await Promise.race([latest(6), new Promise<never>((_, fail) => setTimeout(fail, 2000, new Error("The database is slow")))]).catch((e) => {
		console.error("Could not list the latest contributions", e);
		return [];
	}),
});

export const links: Route.LinksFunction = () => [
	{ rel: "stylesheet", href: landingCss },
	{
		rel: "preload",
		as: "image",
		type: "image/webp",
		media: "(max-width: 599px)",
		href: "/home/rig-phone-short-480.webp",
		imageSrcSet: SHORT_SET,
		imageSizes: SHORT_SIZES,
		fetchPriority: "high",
	},
	{
		rel: "preload",
		as: "image",
		type: "image/webp",
		media: "(min-width: 600px)",
		href: "/home/rig-pc-1000.webp",
		imageSrcSet: RIG_SET,
		imageSizes: RIG_SIZES,
		fetchPriority: "high",
	},
];

export function meta({ loaderData: data }: Route.MetaArgs) {
	const origin = data?.origin ?? "";
	const description =
		"Turn an old Android phone, a tablet or a Nest Hub into keys, sliders and live widgets for your PC. Free and open source for Windows, Linux and macOS.";
	return seo({
		title: "DashHub: PC Control Deck for Phones, Tablets and Nest Hub",
		description,
		origin,
		path: "/",
		jsonLd: [
			{ "@context": "https://schema.org", ...org(origin) },
			{
				"@context": "https://schema.org",
				"@type": "SoftwareApplication",
				name: "DashHub",
				description,
				url: `${origin}/`,
				applicationCategory: "UtilitiesApplication",
				operatingSystem: "Windows, Linux, macOS",
				isAccessibleForFree: true,
				offers: { "@type": "Offer", price: 0, priceCurrency: "USD" },
				downloadUrl: "https://github.com/alexistb2904/DashHub/releases/latest",
				codeRepository: "https://github.com/alexistb2904/DashHub",
				license: "https://github.com/alexistb2904/DashHub/blob/main/LICENSE",
				image: `${origin}/home/desk.webp`,
				screenshot: `${origin}/home/editor.webp`,
			},
			{
				"@context": "https://schema.org",
				"@type": "SoftwareApplication",
				name: "DashHub Companion",
				description: "Turns an Android phone or tablet into a DashHub screen. Pairs over Wi-Fi with the DashHub app on your PC.",
				url: `${origin}/docs/android`,
				applicationCategory: "UtilitiesApplication",
				operatingSystem: "Android 5.0 or later",
				isAccessibleForFree: true,
				offers: { "@type": "Offer", price: 0, priceCurrency: "USD" },
				downloadUrl: `${origin}/download#android-companion`,
			},
			{
				"@context": "https://schema.org",
				"@type": "WebSite",
				name: "DashHub",
				url: `${origin}/`,
				potentialAction: { "@type": "SearchAction", target: `${origin}/extensions?q={search_term_string}`, "query-input": "required name=search_term_string" },
			},
			{
				"@context": "https://schema.org",
				"@type": "ItemList",
				name: "PC control decks compared: DashHub, Stream Deck, Macro Deck and PhoneBox",
				url: `${origin}/#compare`,
				numberOfItems: RIVALS.length + 1,
				itemListElement: [{ name: "DashHub", url: `${origin}/`, os: "Windows, macOS, Linux" }, ...RIVALS].map((item, i) => ({ "@type": "ListItem", position: i + 1, item: app(item) })),
			},
		],
	});
}

export default function Home({ loaderData }: Route.ComponentProps) {
	return <LandingBody latest={loaderData.latest} />;
}
