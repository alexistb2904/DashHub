declare module "virtual:developer-docs" {
	const docs: Awaited<ReturnType<typeof import("../scripts/developer-docs").readDeveloperDocs>>;
	export default docs;
}
