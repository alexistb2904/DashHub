export const RANGES = { 7: "7 days", 30: "30 days", 90: "90 days" } as const;
export type Range = keyof typeof RANGES;
export const pickRange = (v: string | null): Range => (v === "7" ? 7 : v === "90" ? 90 : 30);
