import type { Config } from "@react-router/dev/config";

// Behind a TLS proxy the server sees http while browsers send an https Origin, so React Router's CSRF check refuses every form unless the public host is allowed.
const hosts = [process.env.PUBLIC_URL, process.env.OLD_PUBLIC_URL].flatMap((url) => (url ? [new URL(url).host] : []));

export default { ssr: true, allowedActionOrigins: hosts } satisfies Config;
