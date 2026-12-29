import { redirect } from "react-router";
import { signOut } from "../../../server/accounts/auth";
import type { Route } from "./+types/logout";

export async function action({ request }: Route.ActionArgs) {
	return redirect("/", { headers: { "Set-Cookie": await signOut(request) } });
}

export const loader = () => redirect("/account");
