export type Box = { x: number; y: number; w: number; h: number };

/** Whether two boxes share a part. Side by side, they don't. */
export const overlap = (a: Box, b: Box) => a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h;
