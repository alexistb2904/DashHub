export type TourId = "start" | "buttons" | "profiles" | "look" | "extensions" | "automations" | "macros" | "sequences" | "apis";

const DOCS = "https://dashhub.alexistb.com/docs";

export const TOURS: { id: TourId; icon: string; docs: string }[] = [
	{ id: "start", icon: "rocket", docs: DOCS },
	{ id: "buttons", icon: "grid", docs: DOCS },
	{ id: "profiles", icon: "layers", docs: `${DOCS}/profiles` },
	{ id: "look", icon: "palette", docs: `${DOCS}/themes` },
	{ id: "extensions", icon: "puzzle", docs: DOCS },
	{ id: "automations", icon: "bolt", docs: DOCS },
	{ id: "macros", icon: "keyboard", docs: DOCS },
	{ id: "sequences", icon: "play", docs: DOCS },
	{ id: "apis", icon: "api", docs: `${DOCS}/api-requests` },
];
