import type { ComponentProps } from "react";
import { type LinkProps, type NavLinkProps, Form as RouterForm, Link as RouterLink, NavLink as RouterNavLink, redirect as routerRedirect } from "react-router";
import { localPath } from "./i18n";

/* The links of React Router, kept in the language of the page. */
const local = <T,>(to: T) => (typeof to === "string" ? localPath(to) : to);
export const Link = (props: LinkProps) => <RouterLink {...props} to={local(props.to)} />;
export const NavLink = (props: NavLinkProps) => <RouterNavLink {...props} to={local(props.to)} />;
export const Form = (props: ComponentProps<typeof RouterForm>) => <RouterForm {...props} action={local(props.action)} />;
export const redirect: typeof routerRedirect = (url, init) => routerRedirect(localPath(url), init);
