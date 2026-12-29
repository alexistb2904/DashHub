import { startTransition, StrictMode } from "react";
import { hydrateRoot } from "react-dom/client";
import { HydratedRouter } from "react-router/dom";
import { startStrings } from "./strings";

startStrings(location.pathname, JSON.parse(document.getElementById("strings")?.textContent || "{}"));
startTransition(() => {
	hydrateRoot(
		document,
		<StrictMode>
			<HydratedRouter />
		</StrictMode>
	);
});
