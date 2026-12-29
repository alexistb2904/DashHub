import type { Config } from "@react-router/dev/config";

// Behind a TLS proxy the server sees http while browsers send an https Origin, so React Router's CSRF check refuses every form unless the public host is allowed.
const host = process.env.PUBLIC_URL ? new URL(process.env.PUBLIC_URL).host : undefined;

export default { ssr: true, allowedActionOrigins: host ? [host] : undefined } satisfies Config;
