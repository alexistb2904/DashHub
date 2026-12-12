import { env } from "../../../server/env";
import { LandingBody } from "../../components/LandingBody";
import { org, seo } from "../../seo";
import landingCss from "../../styles/landing.css?url";
import type { Route } from "./+types/home";

export const loader = () => ({ origin: env.publicUrl });

export const links: Route.LinksFunction = () => [{ rel: "stylesheet", href: landingCss }];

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
				image: `${origin}/home/hero.webp`,
				screenshot: `${origin}/home/editor.webp`,
			},
			{
				"@context": "https://schema.org",
				"@type": "SoftwareApplication",
				name: "DashHub Companion",
				description: "Turns an Android phone or tablet into a DashHub screen. Pairs over Wi-Fi with the DashHub app on your PC.",
				url: `${origin}/docs/android`,
				applicationCategory: "UtilitiesApplication",
				operatingSystem: "Android 8.0 or later",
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
		],
	});
}

export default function Home() {
	return <LandingBody />;
}
