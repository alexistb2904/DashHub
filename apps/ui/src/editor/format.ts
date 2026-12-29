import { locale } from "../core/i18n";

/** "A, B and C" */
export const listText = (names: string[]) => new Intl.ListFormat(locale(), { type: "conjunction" }).format(names);

export const dateTimeText = (seconds: number) => new Date(seconds * 1000).toLocaleString(locale(), { dateStyle: "medium", timeStyle: "short" });

/** A size as people read it: a cell of the grid is half a unit. */
export const units = (n: number) => (n / 2).toLocaleString(locale());
