import { hash, image, INK, mod, pen } from "./sprites.js";

const HAT_OVER = {
  "hat.beanie": 3,
  "hat.cap": 3,
  "hat.party": 1,
  "hat.straw": 2,
  "hat.santa": 3,
  "hat.headphones": 6,
  "hat.crown": 2,
  "hat.witch": 2,
  "hat.bunny": 1,
  "hat.flowers": 2,
  "hat.chef": 1,
  "hat.pirate": 2,
  "hat.cowboy": 2,
  "hat.viking": 3,
  "hat.frog": 4,
};

// Body, shade, underside, light, feet, and the color of the eyes when the body is too dark for black ones.
export const SKINS = {
  red: [INK.r, INK.R, "#952030", INK.p, INK.d],
  mint: ["#5fcf9f", "#3a9d78", "#7ab49f", "#a8efd0", "#1f5a45"],
  sky: ["#5aa9ee", "#3a7cc4", "#2f659f", "#a9d6fb", "#1f4674"],
  lilac: ["#b48be8", "#8a62c2", "#704da0", "#dcc3fa", "#4d3375"],
  sun: ["#ffb73f", "#d88a2a", "#b56f1f", "#ffdf9a", "#7d4a12"],
  snow: ["#eef4fb", "#bccbdc", "#9fb0c4", "#ffffff", "#71839a"],
  night: ["#353c7a", "#242a5c", "#1a1f47", "#5f69b3", "#12152f", "#fff3cf"],
  candy: ["#ff9fcb", "#e072a6", "#c05a8c", "#ffd3e6", "#8f3a64"],
  gold: ["#f2c53a", "#c28a1c", "#9a6a12", "#fff0a6", "#6b480b"],
  rainbow: ["#ef5b5d", "#8a63d8", "#6d4bb5", "#ffb3ab", "#4a3380"],
};
export const BANDS = ["#ef5b5d", "#f5983d", "#ffd24a", "#5fcf7a", "#4fa8ef", "#8a63d8"];

function drawBack({ R, disc, put }, look, { px, y0, w, h, side, t, pose }) {
  const edge = px + side * (w >> 1),
    flap = Math.round(Math.sin(t * (pose.up > 0.05 ? 16 : 3)) * 1.4);
  const wing = (rows, a, b) => {
    for (const d of [-1, 1])
      rows.forEach((long, i) => R(d > 0 ? px + (w >> 1) - 1 : px - (w >> 1) + 2 - long, y0 + i + (i < rows.length / 2 ? flap : 0), long, 1, i % 3 === 2 ? b : a));
  };
  if (look === "wings") wing([4, 7, 9, 9, 8, 6, 5, 3], INK.W, INK.s);
  else if (look === "fairy") wing([4, 7, 8, 7, 4, 3, 5, 6, 5, 3], "rgb(150 236 255 / 0.85)", "#ffc3ee");
  else if (look === "bag") {
    R(edge - (side < 0 ? 4 : 0), y0 + 3, 5, h - 5, INK.o);
    R(edge - (side < 0 ? 4 : 0), y0 + h - 6, 5, 3, INK.t);
    R(edge + side * 2, y0 + 5, 1, 1, INK.y);
  } else if (look === "shell") {
    disc(edge, y0 + h - 7, 6, INK.e);
    disc(edge + side, y0 + h - 8, 3, INK.g);
    R(edge - 3, y0 + h - 2, 8, 1, INK.y);
  } else if (look === "sword") {
    for (let i = 0; i < 7; i++) R(edge + side * (i - 1), y0 + 3 - i, 2, 2, i > 4 ? INK.y : i === 4 ? INK.Y : INK.s);
    R(edge + side * 2 - 1, y0 - 3, 1, 5, INK.Y);
  } else if (look === "jetpack") {
    for (const x of [edge - 2 + side, edge + 1 + side]) {
      R(x, y0 + 2, 3, h - 5, INK.s);
      R(x, y0 + 2, 1, h - 5, INK.W);
      R(x, y0 + h - 3, 3, 1, INK.z);
      if (pose.up > 0.03) R(x, y0 + h - 2, 3, 3 + Math.round(Math.sin(t * 30) + pose.up * 6), Math.sin(t * 24) > 0 ? INK.y : INK.o);
    }
  } else if (look === "balloon") {
    const sway = Math.round(Math.sin(t * 1.3) * 2);
    for (let i = 0; i < 15; i++) R(edge + side * 2 + Math.round((sway * i) / 15), y0 + 3 - i, 1, 1, INK.w);
    put("balloon", edge + side * 2 + sway - 2, y0 - 17);
  }
}

/** The pet, standing on `base`, with what it wears. */
export function drawPet(g, { x, base, stage = 1, on = {}, pose = {}, dir = 1, act = "", t = 0, prop }) {
  const { R, disc, put } = pen(g);
  const [W, H] = [
      [11, 10],
      [15, 13],
      [17, 15],
      [19, 17],
    ][stage],
    [main, shade, under, shine, feet, eye] = SKINS[on.skin] ?? SKINS.red;
  const squish = pose.squish ?? 0,
    w = W + Math.round(squish * 9),
    h = H - Math.round(squish * 14);
  const px = Math.round(x),
    x0 = px - (w >> 1),
    y0 = Math.round(base) - h - (pose.asleep ? 0 : 1);
  if (on.neck === "cape") {
    const flow = Math.round(Math.sin(t * 3) + (act === "walk" || act === "pull" ? 2 : 0)),
      side = dir > 0 ? -1 : 1;
    for (let i = 0; i < h - 3; i++) R(px + side * (w / 2 - 2) + (side < 0 ? -2 - (i * (2 + flow)) / h : 0), y0 + 3 + i, 4 + (i * (2 + flow)) / h, 1, i % 5 ? INK.v : INK.V);
  }
  if (on.pack) drawBack(pen(g), on.pack, { px, y0, w, h, side: dir > 0 ? -1 : 1, t, pose });
  if (!pose.asleep) {
    const f = Math.round((pose.foot ?? 0) * 2);
    R(px - (W >> 1) + 2 + f, base - 2, 4, 2, feet);
    R(px + (W >> 1) - 5 - f, base - 2, 4, 2, feet);
  }
  const cut = stage ? 2 : 1;
  R(x0 + cut, y0, w - cut * 2, h, main);
  R(x0 + cut - 1, y0 + 1, w - cut * 2 + 2, h - 2, main);
  R(x0, y0 + cut, w, h - cut * 2, main);
  const inset = (i) => (i === 0 || i === h - 1 ? cut : i === 1 || i === h - 2 ? cut - 1 : 0);
  if (on.skin === "rainbow") for (let i = 0; i < h; i++) R(x0 + inset(i), y0 + i, w - inset(i) * 2, 1, BANDS[Math.floor((i * BANDS.length) / h)]);
  R(x0, y0 + h - 5, w, 3, shade);
  R(x0 + 1, y0 + h - 2, w - 2, 1, shade);
  R(x0 + cut, y0 + h - 1, w - cut * 2, 1, under);
  if (on.skin === "candy")
    for (let i = 1; i < h - 1; i++)
      for (let k = (i + 2) % 6; k < w - inset(i); k += 6) k >= inset(i) && R(x0 + k, y0 + i, Math.min(2, w - inset(i) - k), 1, i < h - 5 ? "#fff" : "#f7c6dc");
  if (on.skin === "night")
    for (let i = 0; i < 7; i++) Math.sin(t * 2 + i * 4) > -0.5 && R(x0 + 2 + hash(i + 3) * (w - 4), y0 + 1 + hash(i + 33) * (h - 3), 1, 1, i % 3 ? "#fff3cf" : INK.c);
  if (on.skin === "gold") for (let i = 1, at = ((t * 9) % (w * 4)) - h; i < h - 1; i++) at + i > inset(i) && at + i < w - 2 - inset(i) && R(x0 + at + i, y0 + i, 2, 1, "#fffbe0");
  R(x0 + cut + 1, y0, w - cut * 2 - 2, 1, shine);
  R(x0 + 1, y0 + 2, 1, 3, shine);
  R(x0 + 2, y0 + 1, 1, 1, shine);
  if (on.neck === "scarf") {
    R(x0, y0 + h - 5, w, 2, INK.b);
    for (let i = 1; i < w; i += 3) R(x0 + i, y0 + h - 5, 1, 2, INK.B);
    R(px - dir * 4, y0 + h - 3, 3, 4, INK.b);
    R(px - dir * 4, y0 + h, 3, 1, INK.B);
  }
  if (on.neck === "bowtie") put("neck.bowtie", px - 2, y0 + h - 5);
  else if (on.neck === "tie") {
    R(px - 1, y0 + h - 5, 3, 1, INK.n);
    R(px - 1, y0 + h - 4, 3, 4, INK.b);
    R(px, y0 + h - 3, 1, 1, INK.B);
    R(px, y0 + h, 1, 1, INK.b);
  } else if (on.neck === "medal") {
    for (const i of [0, 1, 2]) for (const d of [-1, 1]) R(px + d * (3 - i), y0 + h - 5 + i, 1, 1, INK.b);
    R(px - 1, y0 + h - 3, 3, 3, INK.y);
    R(px, y0 + h - 2, 1, 1, INK.W);
  } else if (on.neck === "bell") {
    R(x0, y0 + h - 5, w, 1, INK.z);
    R(px - 1, y0 + h - 4, 3, 3, INK.y);
    R(px, y0 + h - 2, 1, 1, INK.z);
  } else if (on.neck === "pearls") for (let i = 1; i < w - 1; i += 2) R(x0 + i, y0 + h - 5 + Math.round(Math.sin((i / w) * Math.PI) * 2), 1, 1, INK.W);
  const still = act === "look" || act === "front",
    face = px + dir * (still ? 0 : 2),
    ey = y0 + (still ? 2 : 3) - (stage ? 0 : 1),
    gap = stage ? 0 : 1;
  for (const e of [-4 + gap, 2 - gap]) {
    if (pose.dizzy)
      for (const [dx, dy] of [
        [0, 0],
        [2, 0],
        [1, 1],
        [0, 2],
        [2, 2],
      ])
        R(face + e - 1 + dx, ey + dy + 1, 1, 1, eye ?? INK.k);
    else if (pose.happy)
      for (const [dx, dy] of [
        [-1, 2],
        [0, 1],
        [1, 1],
        [2, 2],
      ])
        R(face + e + dx, ey + dy, 1, 1, eye ?? INK.k);
    else if (pose.shut) R(face + e, ey + 2, 3, 1, eye ?? "#3a0f17");
    else {
      const [lx, ly] = pose.look ?? [0, 0],
        big = pose.wide ? 1 : 0,
        low = pose.focus ? 1 : 0;
      R(face + e + lx, ey + ly - big + low, 2, 4 + big - low, eye ?? INK.k);
      R(face + e + lx, ey + ly - big + low, 1, 1 + big, "#fff");
      if (pose.focus) R(face + e + lx - (e > 0 ? 0 : 1), ey + ly, 3, 1, under);
    }
  }
  if (on.face === "glasses")
    for (const e of [-5 + gap, 1 - gap]) {
      for (const [dx, dy, a, b] of [
        [0, -1, 4, 1],
        [0, 4, 4, 1],
        [0, -1, 1, 6],
        [3, -1, 1, 6],
      ])
        R(face + e + dx, ey + dy, a, b, INK.z);
      R(face - 1, ey + 1, 2, 1, INK.z);
    }
  if (on.face === "shades") {
    R(face - 5 + gap, ey, 5 - gap, 3, INK.z);
    R(face + 1 - gap, ey, 5 - gap, 3, INK.z);
    R(face - 5, ey, 10, 1, INK.z);
    R(face - 4 + gap, ey + 1, 1, 1, INK.S);
    R(face + 2, ey + 1, 1, 1, INK.S);
  }
  if (on.face === "hearts") for (const e of [-6 + gap, 1 - gap]) put("hearts", face + e, ey);
  if (on.face === "patch") {
    R(x0 + 1, ey - 1, w - 2, 1, INK.z);
    R(face + 1 - gap, ey - 1, 4, 5, INK.z);
  }
  if (on.face === "monocle") {
    for (const [dx, dy, a, b] of [
      [0, -1, 4, 1],
      [0, 4, 4, 1],
      [-1, 0, 1, 4],
      [4, 0, 1, 4],
    ])
      R(face + 1 - gap + dx, ey + dy, a, b, INK.y);
    R(face + 5 - gap, ey + 5, 1, 4, INK.Y);
  }
  if (on.face === "visor") {
    R(face - 6 + gap, ey, 12 - gap * 2, 3, INK.C);
    R(face - 6 + gap, ey, 12 - gap * 2, 1, INK.c);
    R(face - 5 + gap + mod(t * 6, 9 - gap * 2), ey + 1, 2, 1, INK.W);
  }
  R(face - 6 + gap, ey + 4, 2, 1, "#ffb0a6");
  R(face + 5 - gap, ey + 4, 2, 1, "#ffb0a6");
  if (pose.sad) {
    R(face - 1, ey + 4, 2, 1, "#5a1420");
    R(face - 2, ey + 5, 1, 1, "#5a1420");
    R(face + 1, ey + 5, 1, 1, "#5a1420");
  } else if (pose.happy) {
    R(face - 2, ey + 3, 4, 1, "#5a1420");
    R(face - 1, ey + 4, 2, 1, "#5a1420");
  } else if (pose.mouth) R(face - 1, ey + 3, 2, 2, "#5a1420");
  else R(face - 1, ey + 4, 2, 1, "#5a1420");
  if (pose.tear) R(face - 4 + gap, ey + 4 + mod(t * 3, 4), 1, 2, INK.c);
  if (pose.sweat) {
    const y = y0 + mod(t * 2, 4);
    R(x0 + (dir > 0 ? 1 : w - 3), y, 2, 2, INK.c);
    R(x0 + (dir > 0 ? 1 : w - 3), y - 1, 1, 1, INK.c);
  }
  if (on.face === "moustache") {
    R(face - 3, ey + 4, 6, 1, INK.T);
    R(face - 4, ey + 3, 1, 1, INK.T);
    R(face + 3, ey + 3, 1, 1, INK.T);
  }
  let top = y0;
  if (HAT_OVER[`hat.${on.hat}`]) {
    const name = `hat.${on.hat}`,
      hat = image(name);
    top = y0 - hat.height + HAT_OVER[name];
    put(name, px - (hat.width >> 1), top, dir < 0);
    if (on.hat === "headphones") top = y0;
  }
  const lf = Math.round(Math.sin(t * 3) * 0.6);
  R(px, top - 3, 1, 3, INK.g);
  R(px - 3 + lf, top - 5, 3, 2, INK.G);
  if (stage) {
    R(px + 1 + lf, top - 6, 4, 2, "#8fdc78");
    R(px + 1 + lf, top - 4, 2, 1, INK.g);
  }
  if (stage === 3) {
    for (const [dx, dy, c] of [
      [-2, -8, INK.f],
      [2, -8, INK.f],
      [0, -10, INK.p],
      [0, -6, INK.p],
    ])
      R(px + lf + dx - 1, top + dy, 3, 2, c);
    R(px + lf - 1, top - 8, 3, 2, INK.y);
  } else if (stage === 2) {
    disc(px + lf, top - 7, 1, INK.f);
    R(px + lf, top - 7, 1, 1, INK.y);
  }
  if (on.hat === "halo") put("hat.halo", px - 4, top - 11 + Math.sin(t * 2));
  if (on.hat === "astronaut") {
    const [x, y, a, b] = [x0 - 3, y0 - 8, w + 6, h + 5];
    R(x + 1, y + 1, a - 2, b - 2, "rgb(190 226 255 / 0.22)");
    R(x + 3, y, a - 6, 1, INK.W);
    R(x, y + 3, 1, b - 5, INK.W);
    R(x + a - 1, y + 3, 1, b - 5, INK.W);
    for (const [dx, dy] of [
      [1, 2],
      [2, 1],
      [1, 1],
    ]) {
      R(x + dx, y + dy, 1, 1, INK.W);
      R(x + a - 1 - dx, y + dy, 1, 1, INK.W);
    }
    R(x, y + b - 2, a, 2, INK.s);
    R(x + 3, y + 4, 1, 5, INK.W);
    top = Math.min(top, y + 6);
  }
  if (prop === "umbrella") put(prop, px - 7 + dir * 2, top - 8);
  else if (prop === "butterfly") put(prop, px + dir * 11 - 3 + Math.sin(t * 2.6) * 3, y0 - 5 + Math.sin(t * 5) * 3, Math.sin(t * 14) > 0);
  else if (prop === "juggle") for (let i = 0; i < 3; i++) disc(px + Math.cos(t * 5 + i * 2.1) * 10, top - 9 + Math.sin(t * 5 + i * 2.1) * 5, 1, [INK.y, INK.B, INK.G][i]);
  else if (prop === "book") put(prop, px - 3 + dir * 2, y0 + h - 5);
  else if (prop) put(prop, px + dir * ((w >> 1) + 1) - (dir < 0 ? image(prop).width : 0), y0 + h - 4 - image(prop).height + (prop === "lantern" ? 4 : 2));
  return top - 6;
}
