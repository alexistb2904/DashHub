export type Dependency = { kind: "extension"; slug: string } | { kind: "app"; name: string; url: string };

export const MAX_DEPENDENCIES = 10;
