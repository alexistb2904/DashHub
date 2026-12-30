const read = (name: string, fallback = "") => process.env[name]?.trim() || fallback;

export const env = {
	databaseUrl: read("DATABASE_URL"),
	publicUrl: read("PUBLIC_URL", "http://localhost:5173").replace(/\/+$/, ""),
	oldPublicUrl: read("OLD_PUBLIC_URL").replace(/\/+$/, ""),
	github: { id: read("GITHUB_CLIENT_ID"), secret: read("GITHUB_CLIENT_SECRET") },
	discord: { id: read("DISCORD_CLIENT_ID"), secret: read("DISCORD_CLIENT_SECRET") },
	admins: read("ADMINS")
		.split(",")
		.map((s) => s.trim())
		.filter(Boolean),
	githubToken: read("GITHUB_TOKEN"),
	gitlabToken: read("GITLAB_TOKEN"),
	rybbitHost: read("RYBBIT_HOST").replace(/\/+$/, ""),
	rybbitSiteId: read("RYBBIT_SITE_ID"),
	rybbitApiKey: read("RYBBIT_API_KEY"),
	imgurClientId: read("IMGUR_CLIENT_ID"),
	uploadDir: read("UPLOAD_DIR", "uploads"),
	dashhubRepo: read("DASHHUB_REPO", "alexistb2904/DashHub"),
	breaksUrl: read("BREAKS_URL", "https://raw.githubusercontent.com/alexistb2904/DashHub/main/docs/plugin-api-breaks.json"),
	contactEmail: read("CONTACT_EMAIL", "contact@alexistb.com"),
	hosting: read("HOSTING_PROVIDER", "CLOUD FIVE SAS (CloudFive), 55 rue Victor Hugo, 92400 Courbevoie, France, support@cloudfive.fr"),
	operator: read("OPERATOR_NAME", "the DashHub maintainer"),
	syncMinutes: Number(read("SYNC_MINUTES", "30")) || 30,
	production: process.env.NODE_ENV === "production",
};
