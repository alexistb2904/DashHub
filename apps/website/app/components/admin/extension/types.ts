import type { Route } from "../../../routes/admin/+types/extension";

export type Result = { ok?: string; error?: string; field?: string };
export type PageData = Route.ComponentProps["loaderData"];
