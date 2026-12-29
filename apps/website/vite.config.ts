import { reactRouter } from "@react-router/dev/vite";
import { defineConfig } from "vite";
import { developerDocs } from "./scripts/developer-docs.ts";

export default defineConfig({
	plugins: [reactRouter(), developerDocs()],
	build: { target: "es2022" },
});
