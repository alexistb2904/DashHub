import { floorsOf, treeStage } from "./game.js";
import { hash, image, INK, make, MAPS, mod, pen, textWidth } from "./sprites.js";

const WALL = 35;
const UPPER = 28;
const ROOF = 19;
const PET_FLOOR = 3;
const GROUND = 13;

const SKY_ICONS = { sun: "sky.sun", moon: "sky.sun", rain: "sky.rain", snow: "sky.snow", bolt: "sky.bolt" };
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
const FEAST_HAT = { christmas: "santa", halloween: "witch", easter: "bunny", newyear: "party", birthday: "party" };

// Body, shade, underside, light, feet, and the color of the eyes when the body is too dark for black ones.
const SKINS = {
  red: [INK.r, INK.R, "#952030", INK.p, INK.d],
  mint: ["#5fcf9f", "#3a9d78", "#2f7f62", "#a8efd0", "#1f5a45"],
  sky: ["#5aa9ee", "#3a7cc4", "#2f659f", "#a9d6fb", "#1f4674"],
  lilac: ["#b48be8", "#8a62c2", "#704da0", "#dcc3fa", "#4d3375"],
  sun: ["#ffb73f", "#d88a2a", "#b56f1f", "#ffdf9a", "#7d4a12"],
  snow: ["#eef4fb", "#bccbdc", "#9fb0c4", "#ffffff", "#71839a"],
  night: ["#353c7a", "#242a5c", "#1a1f47", "#5f69b3", "#12152f", "#fff3cf"],
  candy: ["#ff9fcb", "#e072a6", "#c05a8c", "#ffd3e6", "#8f3a64"],
  gold: ["#f2c53a", "#c28a1c", "#9a6a12", "#fff0a6", "#6b480b"],
  rainbow: ["#ef5b5d", "#8a63d8", "#6d4bb5", "#ffb3ab", "#4a3380"],
};
const BANDS = ["#ef5b5d", "#f5983d", "#ffd24a", "#5fcf7a", "#4fa8ef", "#8a63d8"];
const DISCO = ["#ff5fa8", "#5fd8ff", "#ffe05f", "#8dff7a"];

const ROOFS = {
  red: ["#b93c49", "#8b2836", "#9c2f3d", "#d8606a", "#6d2230"],
  blue: ["#3f6ea6", "#274a78", "#335d90", "#6b9bd0", "#1f3a5e"],
  green: ["#4c8a5b", "#2f6340", "#3f774d", "#7ab886", "#234c31"],
  slate: ["#5d6673", "#3e4550", "#4d5562", "#8892a1", "#2e343d"],
  pink: ["#e58bb0", "#c0668c", "#d3789d", "#ffc0d8", "#93466a"],
  night: ["#3b3f86", "#272b63", "#8d92dd", "#6b70c0", "#1c1f48"],
  gold: ["#e8b93a", "#b98720", "#d3a22c", "#fff0a6", "#7e5a12"],
};
const WALLS = {
  cream: ["#ecd2a8", "#e4c597"],
  mint: ["#bfe0cd", "#aed4be"],
  sky: ["#bcd6ec", "#a9c8e3"],
  rose: ["#f0c3c6", "#e7b1b6"],
  stars: ["#39406f", "#343a66"],
  brick: ["#b9694f", "#a85c44"],
  jungle: ["#cfe3b4", "#bcd6a0"],
  waves: ["#9fd6e2", "#86c6d8"],
};
const RUGS = { red: ["#c4505b", "#a53a47"], sea: ["#4f7fb5", "#7ba6d3"], sun: ["#d8a63f", "#ffd766"], check: ["#2b2e35", "#fff6e6"], rainbow: ["#ef5b5d", "#ffd24a"] };
const BEDS = {
  blue: ["#4f7fb5", "#7ba6d3", "#3c6799"],
  forest: ["#46994f", "#74c365", "#2f7a45"],
  rose: ["#d9718f", "#f29ac0", "#b8506f"],
  cloud: ["#f4f8fc", "#ffffff", "#cfdcea"],
  royal: ["#7a4bb0", "#a67bdc", "#ffd766"],
};
const SKIES = {
  day: ["#4fa9e2", "#79c3ec", "#a9dcf3", "#d8f0f4"],
  dusk: ["#5a5aa0", "#a8659d", "#e58a86", "#fbc08a"],
  night: ["#232a5e", "#303a7a", "#434f96", "#5f6bb0"],
  rain: ["#56687f", "#6b7f95", "#8597a8", "#a3b1bb"],
  snow: ["#7f95ad", "#9aaec2", "#b8c8d6", "#d9e3ea"],
  storm: ["#3d4659", "#4c566b", "#5e697d", "#77828f"],
  cloud: ["#6f97b8", "#8dafc8", "#abc5d6", "#cddde4"],
  fog: ["#98a7b2", "#a9b6bf", "#bbc6cc", "#ced6d9"],
};
const LEAVES = {
  spring: ["#2f7a45", "#5bab58", "#f29ac0"],
  summer: ["#2f7a45", "#46994f", "#74c365"],
  autumn: ["#9c4a24", "#d0702f", "#efa840"],
  winter: ["#3d6b55", "#57826a", "#7fa58b"],
};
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
function drawPet(g, { x, base, stage = 1, on = {}, pose = {}, dir = 1, act = "", t = 0, prop }) {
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
    else if (pose.shut) R(face + e, ey + 2, 3, 1, eye ?? "#3a0f17");
    else {
      R(face + e, ey, 2, 4, eye ?? INK.k);
      R(face + e, ey, 1, 1, "#fff");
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
  } else if (pose.mouth) R(face - 1, ey + 3, 2, 2, "#5a1420");
  else R(face - 1, ey + 4, 2, 1, "#5a1420");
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

const SAMPLE = { time: "10:10", date: 24, moon: 0.62, temp: 21, days: ["sun", "cloud", "rain"] };

/** A small picture of a food, an icon or an item of the shop. */
export function thumb(canvas, id, { size = 20, stage = 1 } = {}) {
  if (id === "pack.balloon") id = "balloon";
  if (id.startsWith("pack.") || id === "hat.halo" || id === "hat.astronaut") size += 7;
  canvas.width = canvas.height = size;
  const g = canvas.getContext("2d"),
    { R, put, disc } = pen(g),
    [slot, look] = id.split("."),
    mid = size / 2;
  const centre = (name) => put(name, (size - image(name).width) / 2, (size - image(name).height) / 2);
  if (["skin", "hat", "face", "neck", "pack"].includes(slot))
    drawPet(g, { x: mid, base: size, stage: Math.min(stage, slot === "skin" ? 3 : 1), on: { [slot]: look }, act: "front" });
  else if (slot === "pet") drawPet(g, { x: mid, base: size, stage, act: "front" });
  else if (MAPS[id]) centre(id);
  else if (slot === "roof" || slot === "house") {
    const c = ROOFS[slot === "roof" ? look : "red"],
      floors = slot === "roof" ? 1 : 2,
      y = 11 - floors * 2;
    for (let i = 0; i < 7; i++) R(1 + i, y - i, size - 2 - i * 2, 1, i % 3 ? c[0] : c[1]);
    R(3, y + 1, size - 6, size - y - 1, WALLS.cream[0]);
    for (let f = 0; f < floors; f++) for (const x of look !== "house" && slot === "house" ? [5, 9, 13] : [5, 12]) R(x, y + 3 + f * 5, 2, 3, "#7ba6d3");
    if (look === "castle")
      for (const x of [1, size - 6]) {
        R(x, 6, 5, size - 6, INK.s);
        for (let i = 0; i < 5; i++) R(x + 2 - (i >> 1), 1 + i, 1 + (i >> 1) * 2, 1, c[0]);
        R(x + 2, 9, 1, 3, INK.z);
      }
    else if (look === "manor") {
      R(mid, y - 10, 1, 4, INK.T);
      R(mid + 1, y - 10, 3, 2, INK.y);
    }
  } else if (slot === "wall") {
    R(2, 2, size - 4, size - 4, WALLS[look][0]);
    for (let x = 4; x < size - 3; x += 5) R(x, 2, 2, size - 4, WALLS[look][1]);
    paper(R, look, 3, 2, size - 6, size - 4);
  } else if (slot === "rug") {
    R(1, 8, size - 2, 6, RUGS[look][0]);
    for (let x = 2, i = 0; x < size - 2; x += 4, i++) R(x, 10, 2, 2, look === "rainbow" ? BANDS[i + 1] : RUGS[look][1]);
  } else if (slot === "bed") {
    R(1, 12, 18, 3, INK.t);
    R(1, 8, 18, 4, INK.w);
    R(1, 8, 11, 4, BEDS[look][0]);
    R(1, 8, 11, 1, BEDS[look][1]);
    R(17, 5, 2, 12, "#7f4c34");
  } else if (slot === "lamp") drawLamp(pen(g), mid - 1, 2, look, false);
  else if (slot === "picture") {
    g.drawImage(pictureOf(look, SAMPLE), 5, 5);
  } else if (slot === "shelf") {
    R(1, 14, size - 2, 2, INK.t);
    drawShelf(pen(g), 1, 14, look, SAMPLE, 0);
  } else if (id === "yard.flowers") for (let i = 0; i < 4; i++) flower(R, 3 + i * 4, 15 - (i % 2) * 2, i);
  else if (id === "yard.pond") {
    R(2, 8, 16, 6, INK.C);
    R(4, 7, 12, 8, INK.C);
    R(6, 9, 5, 1, INK.c);
    R(12, 12, 3, 1, INK.G);
  } else if (id === "yard.lights") for (let i = 0; i < 6; i++) disc(2 + i * 3, 7 + Math.round(Math.sin((i * Math.PI) / 5) * 4), 1, [INK.r, INK.y, INK.c][i % 3]);
}

/** What is drawn on a wallpaper, over its stripes. */
function paper(R, look, x, y, w, h) {
  if (look === "stars") for (let i = 0; i < (w * h) / 60; i++) R(x + hash(i + 3) * w, y + hash(i + 70) * h, 1, 1, i % 3 ? INK.y : INK.W);
  else if (look === "brick")
    for (let j = 0; j < h; j += 4)
      for (let i = (j % 8 ? 4 : 0) - 4; i < w; i += 8) (R(x + Math.max(0, i), y + j, Math.min(7, w - i, i + 7), 1, "#d08a6e"), i > 0 && R(x + i - 1, y + j, 1, 4, "#8f4a36"));
  else if (look === "jungle")
    for (let i = 0; i < (w * h) / 110; i++) {
      const [a, b] = [x + hash(i + 5) * (w - 4), y + hash(i + 55) * (h - 4)];
      R(a, b + 1, 4, 1, "#6fae5c");
      R(a + 1, b, 2, 3, "#8cc56f");
    }
  else if (look === "waves") for (let j = 2; j < h; j += 6) for (let i = 0; i < w; i++) R(x + i, y + j + Math.round(Math.sin(i * 0.7 + j) * 1.2), 1, 1, "#d8f2f6");
}

const flower = (R, x, y, i) => {
  R(x, y, 1, 3, INK.e);
  R(x - 1, y - 1, 3, 1, [INK.f, INK.y, INK.W, INK.V][i % 4]);
  R(x, y - 2, 1, 3, [INK.f, INK.y, INK.W, INK.V][i % 4]);
  R(x, y - 1, 1, 1, INK.o);
};

function drawLamp({ R, disc }, x, y, look, lit) {
  R(x, y, 1, 5, "#5a3626");
  if (look === "paper") {
    disc(x, y + 8, 4, lit ? "#fff0b8" : INK.w);
    R(x - 3, y + 8, 7, 1, "#e4c597");
  } else if (look === "neon") {
    R(x - 6, y + 5, 13, 1, INK.z);
    R(x - 5, y + 6, 11, 2, lit ? "#ffb3e6" : INK.f);
    R(x - 5, y + 6, 11, 1, INK.W);
  } else if (look === "disco") {
    disc(x, y + 8, 4, lit ? "#e8edf5" : INK.s);
    for (let i = 0; i < 9; i++) R(x - 3 + (i % 3) * 2 + (i > 5 ? 1 : 0), y + 5 + Math.floor(i / 3) * 2, 1, 1, i % 2 ? INK.S : INK.W);
  } else {
    R(x - 2, y + 5, 5, 1, INK.R);
    R(x - 3, y + 6, 7, 2, "#c4505b");
    R(x - 4, y + 8, 9, 1, "#a53a47");
    R(x - 1, y + 9, 3, 1, lit ? "#fff0b8" : "#f6e6c4");
  }
}

/** What stands on the shelf, whose top is at `y`. */
function drawShelf({ R, disc, put, text }, x, y, look, real, t) {
  if (look === "thermometer") {
    R(x, y - 10, 18, 10, INK.z);
    R(x + 1, y - 9, 16, 8, "#14161c");
    const value = real.temp == null ? "--" : `${real.temp}°`,
      color = real.temp == null ? INK.S : real.temp <= 4 ? "#8fd0ff" : real.temp < 18 ? "#8fe3a0" : real.temp < 28 ? INK.y : "#ff8a5c";
    text(value, x + 9 - Math.round(textWidth(value, 1) / 2) + (value.endsWith("°") ? 1 : 0), y - 8, 1, color);
    R(x + 2, y - 2, 14, 1, color);
  } else if (look === "forecast") {
    R(x, y - 11, 19, 11, INK.T);
    R(x + 1, y - 10, 17, 9, "#5b8fc4");
    (real.days.length ? real.days : ["cloud", "cloud", "cloud"]).slice(0, 3).forEach((icon, i) => {
      put(SKY_ICONS[icon] ?? "sky.cloud", x + 1 + i * 6, y - 8);
      if (i) R(x + i * 6, y - 9, 1, 7, "#4a7bae");
    });
  } else if (look === "turntable") {
    put("turntable", x + 1, y - 5);
    disc(x + 6, y - 5, 3, INK.z);
    R(x + 5, y - 6, 2, 2, INK.r);
    const a = real.music ? t * 5 : 0.6;
    R(x + 6 + Math.cos(a) * 3, y - 5 + Math.sin(a) * 2, 1, 1, INK.s);
    R(x + 11, y - 9, 1, 5, INK.s);
    R(x + 9, y - 6, 3, 1, INK.s);
  } else if (look === "cactus") {
    R(x + 7, y - 4, 5, 4, INK.o);
    R(x + 6, y - 5, 7, 1, INK.t);
    R(x + 8, y - 12, 3, 7, INK.g);
    R(x + 8, y - 12, 1, 7, INK.G);
    R(x + 5, y - 10, 1, 3, INK.g);
    R(x + 5, y - 8, 3, 1, INK.g);
    R(x + 13, y - 11, 1, 3, INK.g);
    R(x + 11, y - 9, 3, 1, INK.g);
    R(x + 9, y - 13, 1, 1, INK.f);
  } else if (look === "speaker") {
    const big = real.music && Math.sin(t * 12) > 0 ? 1 : 0;
    for (const a of [x + 1, x + 11]) {
      R(a, y - 11, 7, 11, INK.z);
      disc(a + 3, y - 4, 2 + big, INK.S);
      disc(a + 3, y - 4, 1, INK.s);
      disc(a + 3, y - 9, 1, INK.S);
    }
  } else if (look === "robot") {
    R(x + 6, y - 7, 7, 5, INK.s);
    R(x + 5, y - 13, 9, 5, INK.s);
    R(x + 6, y - 12, 7, 3, INK.z);
    R(x + 7, y - 11, 1, 1, INK.c);
    R(x + 11, y - 11, 1, 1, INK.c);
    R(x + 9, y - 15, 1, 2, INK.S);
    R(x + 9, y - 16, 1, 1, INK.r);
    R(x + 4, y - 7, 1, 4, INK.S);
    R(x + 14, y - 7, 1, 4, INK.S);
    R(x + 7, y - 2, 2, 2, INK.S);
    R(x + 10, y - 2, 2, 2, INK.S);
    R(x + 8, y - 5, 3, 1, INK.r);
  } else {
    [
      ["#4f7fb5", 6],
      ["#d8a63f", 5],
      ["#5f9f63", 7],
      ["#c4505b", 5],
    ].forEach(([c, h], i) => R(x + 1 + i * 2, y - h, 2, h, c));
    R(x + 11, y - 3, 4, 3, INK.l);
    R(x + 12, y - 6, 1, 3, INK.g);
    R(x + 10, y - 6, 2, 1, INK.G);
    R(x + 13, y - 7, 2, 2, INK.G);
  }
}

function pictureOf(look, real) {
  const c = make(10, 10),
    g = c.getContext("2d"),
    { R, disc, text } = pen(g);
  if (look === "clock") {
    disc(4, 4, 4, INK.T);
    disc(4, 4, 3, INK.w);
    const [h, m] = real.time.split(":").map(Number);
    const hand = (turn, long, color) => {
      for (let i = 0; i <= long; i++) R(4 + Math.sin(turn * 2 * Math.PI) * i, 4 - Math.cos(turn * 2 * Math.PI) * i, 1, 1, color);
    };
    hand(m / 60, 3, INK.S);
    hand((h % 12) / 12, 2, INK.k);
  } else if (look === "calendar") {
    R(0, 0, 10, 10, INK.w);
    R(0, 0, 10, 3, INK.r);
    R(2, 0, 1, 2, INK.z);
    R(7, 0, 1, 2, INK.z);
    text(real.date, 5 - Math.floor(textWidth(real.date, 1) / 2), 4, 1, INK.k);
  } else if (look === "moon") {
    R(0, 0, 10, 10, "#20264f");
    for (let y = -3; y <= 3; y++)
      for (let x = -3; x <= 3; x++) {
        if (x * x + y * y > 12) continue;
        const edge = Math.cos(real.moon * 2 * Math.PI) * Math.sqrt(12 - y * y),
          lit = real.moon < 0.5 ? x > edge : x < -edge;
        R(5 + x, 5 + y, 1, 1, lit ? "#fff3cf" : "#3a4278");
      }
  } else if (look === "painting") {
    R(0, 0, 10, 10, INK.Y);
    R(1, 1, 8, 8, "#a9dcf3");
    R(1, 6, 8, 3, INK.G);
    R(3, 4, 3, 2, INK.S);
    R(4, 3, 1, 1, INK.W);
    R(7, 2, 1, 1, INK.y);
  } else if (look === "portrait") {
    R(0, 0, 10, 10, INK.Y);
    R(1, 1, 8, 8, "#5b8fc4");
    R(2, 4, 6, 5, INK.r);
    R(3, 5, 1, 2, INK.k);
    R(6, 5, 1, 2, INK.k);
    R(4, 2, 1, 2, INK.g);
    R(5, 2, 2, 1, INK.G);
  } else if (look === "record") {
    R(0, 0, 10, 10, INK.T);
    R(1, 1, 8, 8, INK.w);
    disc(4, 4, 3, INK.y);
    disc(4, 4, 1, INK.Y);
    R(2, 3, 1, 2, INK.W);
  } else {
    R(0, 0, 10, 10, INK.z);
    R(1, 0, 8, 1, "#4a4e58");
    R(2, 2, 3, 3, "#d52b3e");
    R(6, 2, 2, 3, "#90939f");
    R(2, 6, 3, 2, "#90939f");
    R(6, 6, 2, 2, "#f64f4d");
  }
  return c;
}

function fir({ R }, x, y, h, far) {
  R(x, y - 2, 2, 2, far ? "#8296a8" : INK.T);
  for (let i = 0; i < h; i++) {
    const w = Math.round((i % 4) * 0.65 + i * 0.3);
    R(x - w, y - 2 - h + i, w * 2 + 2, 1, far ? (i % 4 ? "#8fb0b4" : "#f3f8fb") : i % 4 === 3 ? "#255c3d" : "#2f7a4d");
  }
}

/** The far scenery of each season, down to the ground at `gy`. */
function land(draw, W, gy, season) {
  const { R, disc, put } = draw;
  const hills = (amp, wave, lift, color, shift = 0) => {
    for (let x = 0; x < W; x++) {
      const a = Math.round(lift + Math.sin(x * wave + shift) * amp + Math.sin(x * wave * 2.3 + shift) * amp * 0.35);
      R(x, gy - a, 1, a, color);
    }
  };
  const row = (from, step, fn) => {
    for (let i = 0, x = from; x < W; x += step + Math.round(hash(i + from) * 9), i++) fn(x, i);
  };
  if (season === "winter") {
    for (const [at, h, c] of [
      [0.12, 26, "#a9bccd"],
      [0.5, 34, "#b7c8d7"],
      [0.86, 28, "#a9bccd"],
    ])
      for (let i = 0; i < h; i++) {
        const w = Math.round(i * 1.15);
        R(W * at - w, gy - h + i, w * 2, 1, i < h * 0.42 + (i % 3) ? "#f6fafc" : c);
      }
    hills(3, 0.07, 7, "#dfe8f0");
    row(4, 13, (x, i) => fir(draw, x, gy - 3 - (i % 3), 8 + (i % 3) * 2, true));
  } else if (season === "summer") {
    R(0, gy - 13, W, 13, "#3f9fc9");
    R(0, gy - 13, W, 1, "#8fd6ea");
    for (let i = 0; i < W / 4; i++) R(hash(i + 2) * W, gy - 11 + hash(i + 50) * 9, 3, 1, "#74c4de");
    R(0, gy - 4, W, 4, "#f0d79b");
    for (let x = 0; x < W * 0.34; x++) R(x, gy - 9 - Math.round(Math.sin((x / (W * 0.34)) * Math.PI * 0.5 + 1.57) * 9), 1, 20, "#8fb964");
  } else if (season === "autumn") {
    hills(5, 0.06, 15, "#c98f58", 1);
    hills(4, 0.09, 8, "#b3713f");
    row(3, 12, (x, i) => {
      const y = gy - 7 - (i % 3) * 2;
      R(x, y, 1, 6, INK.T);
      disc(x, y - 1, 3 + (i % 2), ["#d0702f", "#e09a3c", "#a8432c"][i % 3]);
      disc(x - 1, y - 2, 1, ["#e8964f", "#f3c063", "#cb6040"][i % 3]);
    });
  } else {
    hills(5, 0.05, 16, "#9fd694", 2);
    hills(4, 0.09, 8, "#7cc27c");
    row(6, 17, (x, i) => {
      const y = gy - 7 - (i % 3) * 2;
      R(x, y, 1, 6, INK.T);
      disc(x, y - 2, 3 + (i % 2), i % 2 ? "#f6b3cd" : "#ffd3e2");
      disc(x - 1, y - 3, 1, "#ffeaf2");
    });
  }
  if (season === "summer") put("sailboat", W * 0.72, gy - 17);
}

/** How high the roof carries something: what was bought, or the flag of a large house. */
const crest = (s) => (s.on.top ? image(`top.${s.on.top}`).height : floorsOf(s) > 1 ? 8 : 0);
const SOUNDS = ["turntable", "speaker"];
const yardAt = (p) => p.hx - 9;
const worn = (v, extra) => ({ hat: FEAST_HAT[v.feast], ...v.s.on, ...extra });

export function painter(canvas) {
  const g = canvas.getContext("2d"),
    back = make(1, 1),
    front = make(1, 1),
    light = make(1, 1),
    l = light.getContext("2d");
  const { R, disc, put, text } = pen(g);
  let W = 1,
    H = 1,
    skyKey = "",
    homeKey = "",
    spotted = [],
    fitted = "",
    dock = 0,
    deep = GROUND,
    bar = 0,
    // A wide screen has room for the time next to the house, which is larger then.
    aside = false;

  function sky(v, gy) {
    const draw = pen(back.getContext("2d")),
      { R, disc } = draw;
    const tones = SKIES[v.sky.phase === "night" ? "night" : v.sky.kind !== "clear" ? v.sky.kind : v.sky.phase];
    const band = Math.ceil(gy / 4);
    tones.forEach((c, i) => {
      R(0, i * band, W, band + 1, c);
      if (i) for (let x = i % 2; x < W; x += 2) (R(x, i * band - 1, 1, 1, c), x % 4 < 2 && R(x, i * band - 3, 1, 1, c));
    });
    if (v.sky.kind === "clear" && v.sky.phase !== "night") {
      const [y, far, near] = v.sky.phase === "dusk" ? [gy - 26, "#ffb27a", "#ff8f5e"] : [sunY(), "#ffe9a6", "#ffd766"];
      disc(sunX(), y, 8, far);
      disc(sunX(), y, 6, near);
    }
    land(draw, W, gy, v.season);
  }
  const sunX = () => Math.round(Math.max(13, W * (aside ? 0.07 : 0.14)));
  const sunY = () => bar + 15;

  const plan = (v) => {
    const level = floorsOf(v.s),
      hw = Math.min(Math.round(W * 0.62), [84, 96, 112, 116][level]),
      hx = Math.round(W * 0.61 - hw / 2),
      gy = H - deep - dock,
      top = gy - WALL;
    const I = (f) => hx + Math.round(hw * f);
    return {
      level,
      hx,
      hw,
      gy,
      top,
      I,
      eaves: top - UPPER * Math.ceil(level / 2),
      upper: top - UPPER,
      ladder: hx + 4,
      shelf: I(0.97) - 18,
      nook: hx + (level ? 17 : 9),
      corner: I(0.36),
      attic: I(0.83),
      loft: I(0.38),
      dome: I(0.82),
      guest: W - hx - hw > 22 ? hx + hw + 6 + ((W - hx - hw - 6) >> 1) : 0,
      lamp: I(level ? 0.68 : 0.62),
      window: I(level ? 0.52 : 0.42) - 8,
      tree: Math.round(Math.max(W * 0.13, Math.min(hx * 0.5, 34))),
      bowl: I(0.33),
      bed: I(0.76),
    };
  };

  function castle({ R }, { hx, hw, eaves }, roof, night, white) {
    const stone = "#a9b2c2",
      shade = "#8d96a8",
      glass = night ? "#ffd98a" : "#5b7fa8";
    const tower = (x, w, tall) => {
      const y = eaves - tall;
      R(x, y, w, tall + 2, stone);
      R(x + w - 2, y, 2, tall + 2, shade);
      for (let i = 0; i < tall; i += 4) R(x + 2 + ((i * 5) % (w - 5)), y + i + 1, 3, 1, shade);
      R(x + (w >> 1) - 1, y + 3, 2, 4, glass);
      const cone = Math.round(w * 0.75);
      for (let i = 0; i < cone; i++) {
        const half = Math.round(((cone - i) * (w / 2 + 2)) / cone);
        R(x + w / 2 - half, y - 1 - i, half * 2, 1, white && i > cone - 4 ? "#f3f8fb" : i % 4 ? roof[0] : roof[1]);
        R(x + w / 2 - half, y - 1 - i, 1, 1, roof[3]);
      }
    };
    tower(hx + (hw >> 1) - 9, 18, 9);
    R(hx - 3, eaves - 5, hw + 6, 6, stone);
    for (let x = 0; x < hw + 6; x += 7) R(hx - 3 + x, eaves - 8, 4, 3, stone);
    R(hx - 3, eaves - 1, hw + 6, 1, shade);
    tower(hx - 5, 14, 11);
    tower(hx + hw - 9, 14, 11);
  }

  /** Under the garden and the house: a hole in the soil with what was found there. */
  function under(look, { R, put }, gy) {
    const y = gy + 7,
      name = `under.${look}`,
      { width: w, height: h } = image(name);
    if (look === "metro") {
      R(0, y, W, 11, "#2b2e35");
      R(0, y, W, 1, "#4a4e58");
      R(0, y + 10, W, 1, INK.S);
      for (let x = 6; x < W; x += 18) R(x, y + 2, 4, 1, "#fff0b8");
      return;
    }
    for (let x = W * 0.06; x < W - w; x += w + Math.max(12, W * 0.16)) {
      if (look !== "burrow") for (let i = -1; i <= h; i++) R(x - 2 + Math.abs(i - h / 2) * 0.5, y + i, w + 4 - Math.abs(i - h / 2), 1, "#3f251b");
      put(name, x, y);
    }
  }

  /** What moves by itself in the garden, on the roof and in the sky. */
  function alive(v, p, crown, t) {
    const { tree: tx, gy, hx, hw, eaves, level } = p,
      { branch, yard, top } = v.s.on,
      big = treeStage(v.s.tree) > 2,
      pulse = v.beat?.pulse ?? 0,
      ridge = eaves - (level === 3 ? 24 : ROOF + 1),
      mid = hx + (hw >> 1);
    if (big && branch === "swing") {
      const a = Math.sin(t * 1.6) * 0.35;
      for (const x of [tx + 4, tx + 9]) for (let i = 0; i < 11; i++) R(x + Math.sin(a) * i, gy - 16 + i, 1, 1, INK.l);
      R(tx + 3 + Math.sin(a) * 11, gy - 5, 8, 1, INK.r);
      R(tx + 2, gy - 17, 9, 1, INK.T);
    } else if (big && branch === "birdhouse") {
      put("branch.birdhouse", tx - 2, gy - 15);
      if (t % 9 < 4) R(tx - 1, gy - 11, 2, 1, INK.b);
    } else if (big && branch === "cabin") {
      put("branch.cabin", tx - 4, gy - 23);
      for (let y = gy - 15; y < gy; y += 3) R(tx - 2, y, 4, 1, INK.l);
    } else if (big && branch === "lanterns")
      for (const [i, c] of [INK.o, INK.y, INK.f].entries()) {
        const x = tx - 9 + i * 8,
          y = gy - 17 + (i === 1 ? 4 : 0) + Math.sin(t * 1.4 + i) * 0.6;
        R(x + 1, y - 3, 1, 3, INK.S);
        R(x, y, 3, 4, c);
        R(x + 1, y + 1, 1, 2, INK.W);
      }
    if (yard === "campfire") put("yard.campfire", yardAt(p) - 4, gy - 7, Math.floor(t * 6) % 2);
    if (yard === "fountain")
      for (let i = 0; i < 10; i++) {
        const a = (t * 0.9 + i / 10) % 1,
          d = i % 2 ? 1 : -1;
        R(yardAt(p) + d * a * 5, gy - 8 - Math.sin(a * Math.PI) * (4 + pulse * 5) + a * 4, 1, 1, i % 3 ? INK.c : INK.W);
      }
    if (yard === "hive") for (let i = 0; i < 3; i++) R(yardAt(p) + Math.sin(t * 3 + i * 2) * 7, gy - 7 + Math.cos(t * 4 + i) * 4, 1, 1, INK.y);
    if (top && top !== "flag") {
      const m = image(`top.${top}`);
      const y = ridge - m.height + (top === "dragon" ? 1 : 0);
      put(`top.${top}`, mid - (m.width >> 1), y, top === "weathercock" ? Math.sin(t * (v.windy ? 2 : 0.4)) > 0 : false);
      if (top === "dragon") for (let i = 0; i < 3; i++) t % 8 < 3 && R(mid + 9 + ((t * 9 + i * 3) % 9), y + 3 - ((t * 5 + i * 3) % 5), 2, 1, i % 2 ? INK.o : INK.y);
      if (top === "nest") R(mid - 2 + (t % 2 > 1 ? 4 : 0), y, 1, 1, INK.o);
    } else if (level > 1 || top) {
      const [a, b] = top ? [INK.r, INK.W] : [INK.y, INK.Y];
      R(mid, ridge - 8, 1, 9, INK.T);
      for (let i = 0; i < 7; i++) R(mid + 1 + i, ridge - 8 + Math.round(Math.sin(t * 4 - i) * 0.6), 1, 4, i % 2 ? b : a);
    }
  }

  function flying(v, p, t) {
    const air = v.s.on.air,
      y = Math.max(bar + 4, p.eaves - ROOF - 14) + Math.sin(t * 0.8) * 2;
    if (air === "kite") {
      const x = p.tree + 9 + Math.sin(t * 0.9) * 5,
        ky = Math.max(bar + 2, p.gy - 52) + Math.sin(t * 1.3) * 3;
      for (let i = 0; i < 24; i++) R(p.tree + 3 + ((x - p.tree) * i) / 24, p.gy - 2 + ((ky + 7 - p.gy + 2) * i) / 24, 1, 1, "rgb(255 246 230 / 0.6)");
      put("air.kite", x, ky);
      for (let i = 0; i < 4; i++) R(x + 3 + Math.sin(t * 4 + i) * 1.5, ky + 7 + i * 2, 1, 1, i % 2 ? INK.r : INK.y);
    } else if (air) put(`air.${air}`, mod(t * (air === "blimp" ? 2.4 : 1.5) + W * 0.2, W + 40) - 22, air === "blimp" ? y : y - 3);
  }

  /** The visitor, on the ground or in the air. Returns where it can be touched. */
  function visitor(v, p, crown, t) {
    const { id, met } = v.guest,
      { gy, tree: tx, hx } = p,
      hop = v.beat ? Math.round(v.beat.pulse * 2) : 0,
      turn = Math.sin(t * 0.16),
      walk = (Math.max(-0.7, Math.min(0.7, turn)) / 0.7 + 1) / 2,
      moves = Math.abs(turn) < 0.7,
      left = Math.cos(t * 0.16) < 0;
    const m = image(id),
      from = p.guest ? hx + p.hw + 8 : 1,
      to = Math.max(from, (p.guest ? W - 2 : hx - 4) - m.width);
    let x = from + (to - from) * walk,
      y = gy - m.height + 1 - hop,
      flip = left;
    if (["butterfly", "bee", "ghost", "bird"].includes(id)) {
      x += Math.sin(t * 1.1) * 3;
      y = gy - (id === "ghost" ? 20 : 24) + Math.sin(t * 2) * (id === "ghost" ? 3 : 5) - hop;
    }
    if (id === "owl") [x, y, flip] = [crown.x - 3, crown.y + 5, false];
    else if (id === "mole") [x, flip] = [p.guest ? p.guest - 5 : Math.max(0, tx - 5), false];
    else if (id === "frog") y -= moves ? Math.round(Math.abs(Math.sin(t * 5)) * 5) : 0;
    else if (moves && Math.sin(t * 9) > 0 && id !== "snail") y -= 1;
    if (id === "alien") put("ufo", x - 2, y - 16 + Math.sin(t * 1.5) * 2);
    put(id, x, y, flip);
    if (!met) put(v.guest.new ? "bang" : "heart", x + m.width / 2 - (v.guest.new ? 1 : 3), y - 9 + Math.sin(t * 4) * 1.5);
    return ["guest", x + m.width / 2, y + m.height / 2, m.width / 2 + 3, m.height / 2 + 4];
  }

  function home(v, p) {
    const g = front.getContext("2d"),
      { R, disc, put } = pen(g),
      { level, hx, hw, gy, top, I, eaves } = p,
      on = v.s.on,
      snow = v.sky.kind === "snow",
      night = v.sky.phase === "night";
    g.clearRect(0, 0, W, H);
    const white = snow || v.season === "winter",
      [grass, blade] = white ? ["#f3f8fb", "#d4e2ea"] : { spring: ["#86d163", "#5fae4a"], summer: ["#a3cc56", "#7ea53c"], autumn: ["#b3a54a", "#8d7f34"] }[v.season];
    R(0, gy, W, 3, grass);
    for (let x = 0; x < W; x += 3) R(x, gy + 2 + (x % 2), 2, 1, blade);
    R(0, gy + 3, W, H, "#7a4b35");
    R(0, gy + 6, W, H, "#603a2b");
    for (let i = 0; i < (W * (H - gy)) / 70; i++) R(hash(i + 7) * W, gy + 5 + hash(i + 90) * (H - gy - 6), 2 + (i % 2), 1, i % 3 ? "#8d5c43" : "#4b2c22");
    if (on.under) under(on.under, { R, put }, gy);
    const right = hx + hw + 7;
    if (!white) {
      if (v.season === "spring" && v.feast !== "easter") for (let x = 2; x < W; x += 9) (x < hx - 6 || x > right) && flower(R, x, gy - 2, x);
      if (v.season === "summer") for (let x = right; x < W - 5; x += 7) put("sunflower", x, gy - 9 - (x % 3));
      if (v.season === "autumn") {
        for (let i = 0; i < W / 3; i++) R(hash(i + 11) * W, gy + hash(i + 40) * 3, 2, 1, ["#d0702f", "#efa840", "#a8432c"][i % 3]);
        if (W - right > 11) put("pile", right, gy - 3);
        put("mushroom", 1, gy - 4);
      }
    }

    const roof = ROOFS[on.roof] ?? ROOFS.red,
      walls = WALLS[on.wall] ?? WALLS.cream,
      trim = level === 3 ? "#7c8494" : "#7f4c34",
      light = level === 3 ? "#a9b2c2" : "#a26a48";
    const chimney = I(0.78);
    if (level === 3) castle(pen(g), p, roof, night, white);
    else {
      R(chimney, eaves - 19, 7, 14, "#8a4a42");
      R(chimney, eaves - 19, 2, 14, "#a65d50");
      R(chimney - 1, eaves - 20, 9, 2, "#6d3834");
      const cut = hw / 2 - (level === 2 ? 12 : 3);
      for (let i = 0; i < ROOF; i++) {
        const inset = Math.round((i * cut) / ROOF),
          x = hx - 5 + inset,
          w = hw + 10 - inset * 2,
          y = eaves - 1 - i;
        R(x, y, w, 1, i % 4 === 0 ? roof[1] : roof[0]);
        for (let c = (Math.floor(i / 4) % 2) * 3; c < w; c += 6) R(x + c, y, 1, 1, roof[2]);
        R(x, y, 2, 1, roof[3]);
        if (white && i > 2) {
          R(x, y, 3, 1, "#f3f8fb");
          R(x + w - 3, y, 3, 1, "#f3f8fb");
        }
      }
      if (white) R(hx - 5 + Math.round(cut), eaves - ROOF - 1, hw + 10 - 2 * Math.round(cut), 2, "#f3f8fb");
      for (const at of level === 2 ? [0.3, 0.7] : [0.5]) {
        const x = hx + Math.round(hw * at);
        if (level === 2) {
          for (let i = 0; i < 4; i++) R(x - 5 + i, eaves - 12 - i, 11 - i * 2, 1, roof[1]);
          R(x - 4, eaves - 11, 9, 9, walls[0]);
          R(x - 2, eaves - 9, 5, 6, roof[4]);
          R(x - 1, eaves - 8, 3, 4, night ? "#ffd98a" : "#a9dcf3");
        } else {
          disc(x, eaves - 8, 4, roof[4]);
          disc(x, eaves - 8, 3, night ? "#ffd98a" : "#a9dcf3");
          R(x, eaves - 11, 1, 7, roof[4]);
          R(x - 3, eaves - 8, 7, 1, roof[4]);
        }
      }
    }

    const tall = gy - eaves;
    R(hx, eaves, hw, tall, walls[0]);
    for (let x = 3; x < hw - 3; x += 6) R(hx + x, eaves, 2, tall, walls[1]);
    paper(R, on.wall, hx + 3, eaves + 3, hw - 6, tall - 9);
    R(hx, eaves, hw, 2, "#a97c56");
    R(hx, gy - 5, hw, 2, "#b98a62");
    R(hx, gy - PET_FLOOR, hw, 4, "#a3683f");
    R(hx, gy - PET_FLOOR, hw, 1, INK.l);
    for (let x = 5; x < hw; x += 11) R(hx + x, gy - 2, 1, 3, "#84502f");
    R(hx + hw - 3, eaves, 3, tall + 1, trim);
    R(hx + hw - 3, eaves, 1, tall + 1, light);
    R(hx, eaves, 3, top - eaves + (level ? 11 : 12), trim);
    if (level) {
      for (const [y, slots] of [[top, ["corner", level > 1 && "attic"]], ...(level > 2 ? [[p.upper, ["loft", "dome"]]] : [])]) {
        R(hx, y - PET_FLOOR, hw, 5, "#a3683f");
        R(hx, y - PET_FLOOR, hw, 1, INK.l);
        R(hx, y + 1, hw, 1, "#84502f");
        const w = I(0.6);
        disc(w, y - 16, 4, trim);
        disc(w, y - 16, 3, SKIES[night ? "night" : "day"][1]);
        R(w, y - 19, 1, 7, trim);
        for (const slot of slots) {
          if (!on[slot] || (slot === "loft" && on.loft === "train")) continue;
          const m = image(`${slot}.${on[slot]}`);
          put(`${slot}.${on[slot]}`, p[slot] - (m.width >> 1), y - PET_FLOOR - m.height);
        }
        R(p.ladder, y - PET_FLOOR, 7, 5, "#4b2c22");
      }
      const to = level > 2 ? p.upper : top;
      for (const x of [0, 6]) R(p.ladder + x, to - 9, 1, gy - to + 6, INK.T);
      for (let y = to - 7; y < gy - 4; y += 4) R(p.ladder + 1, y, 5, 1, INK.l);
    }

    const wx = p.window,
      wy = top + 7,
      tones = SKIES[night ? "night" : v.sky.kind !== "clear" ? v.sky.kind : v.sky.phase];
    R(wx - 1, wy - 1, 18, 16, trim);
    R(wx, wy, 16, 14, INK.w);
    R(wx + 1, wy + 1, 14, 12, tones[1]);
    R(wx + 1, wy + 8, 14, 5, tones[2]);
    if (night) R(wx + 4, wy + 3, 2, 2, "#fff3cf");
    R(wx + 7, wy, 2, 14, INK.w);
    R(wx, wy + 6, 16, 1, INK.w);
    R(wx - 2, wy + 14, 20, 2, INK.l);

    g.drawImage(pictureOf(on.picture, v.real), level ? hx + 12 : I(0.07) + 1, top + (level ? 5 : 8));

    R(p.shelf - 1, top + 15, 19, 2, INK.t);
    if (!SOUNDS.includes(on.shelf)) drawShelf(pen(g), p.shelf - (on.shelf ? 1 : 0), top + 15, on.shelf, v.real, 0);

    const bx = p.bed - 11,
      bed = BEDS[on.bed] ?? BEDS.blue;
    R(bx, gy - 6, 23, 4, INK.t);
    R(bx + 1, gy - 2, 2, 2, INK.T);
    R(bx + 20, gy - 2, 2, 2, INK.T);
    R(bx, gy - 9, 22, 4, "#fbf3e6");
    R(bx, gy - 9, 13, 5, bed[0]);
    R(bx, gy - 9, 13, 1, bed[1]);
    R(bx + 3, gy - 7, 2, 2, bed[2]);
    R(bx + 8, gy - 7, 2, 2, bed[2]);
    R(bx + 16, gy - 11, 6, 3, "#ffffff");
    R(bx + 21, gy - 15, 3, 15, trim);
    R(bx + 21, gy - 15, 1, 15, light);
    if (on.bed === "royal") {
      R(bx, gy - 19, 1, 14, INK.y);
      R(bx - 1, gy - 20, 26, 2, INK.y);
      for (let x = 0; x < 24; x += 4) R(bx + x, gy - 18, 3, 2 + (x % 8 ? 1 : 0), bed[1]);
    }
    const rug = RUGS[on.rug] ?? RUGS.red,
      rw = Math.round(hw * 0.26),
      rx = I(0.4) + (level ? 4 : 0);
    R(rx, gy - PET_FLOOR, rw, 1, rug[0]);
    for (let x = 1; x < rw - 1; x += on.rug === "rainbow" ? 1 : 3) R(rx + x, gy - PET_FLOOR, 1, 1, on.rug === "rainbow" ? BANDS[Math.floor((x * 6) / rw)] : rug[1]);
    drawLamp(pen(g), p.lamp, top + 2, on.lamp, night && !v.dim);

    const tx = p.tree;
    if (on.yard === "flowers") for (let i = 0; i < hx - 6; i += 5) Math.abs(i - tx) > 3 && flower(R, i + 2, gy - 2 - (i % 2), i);
    if (on.yard === "pond") {
      R(tx + 5, gy + 1, 12, 4, INK.C);
      R(tx + 7, gy, 8, 6, INK.C);
      R(tx + 8, gy + 2, 4, 1, INK.c);
    }
    if (MAPS[`yard.${on.yard}`] && on.yard !== "campfire") put(`yard.${on.yard}`, yardAt(p) - (image(`yard.${on.yard}`).width >> 1), gy - image(`yard.${on.yard}`).height + 1);
    if (white && v.feast !== "halloween") put("snowman", 1, gy - 11);
    const low = gy - PET_FLOOR;
    if (v.feast === "christmas") {
      fir(pen(g), p.nook - 1, low, 13);
      put("parcel", p.nook + 2, low - 6);
      put("parcelB", p.nook - 9, low - 5);
    } else if (v.feast === "easter") {
      put("basket", p.nook - 4, low - 6);
      for (let i = 0; i < 3; i++) put("egg", 3 + (i * (hx - 12)) / 2.4, gy - 5);
    } else if (v.feast === "halloween") {
      put("pumpkin", 1, gy - 6);
      put("pumpkin", p.nook - 4, low - 7);
      for (let i = 0; i < 7; i++) {
        R(hx + hw - 4 - i, eaves + 2, 1, 7 - i, "rgb(255 255 255 / 0.35)");
        if (i % 2) R(hx + hw - 10, eaves + 2 + i, 7 - i, 1, "rgb(255 255 255 / 0.35)");
      }
    } else if (v.feast === "birthday") put("cake", rx + rw - 8, low - 6);
    if (["birthday", "newyear", "valentine"].includes(v.feast))
      for (let i = 0; i < hw - 8; i += 6) {
        const c = v.feast === "valentine" ? [INK.r, INK.f][(i / 6) % 2] : [INK.r, INK.y, INK.B, INK.G][(i / 6) % 4],
          y = top + 2 + Math.round(Math.sin(((i % 24) / 24) * Math.PI) * 2);
        R(hx + 5 + i, y, 3, 1, c);
        R(hx + 5 + i, y + 1, 3, 1, c);
        R(hx + 6 + i, y + 2, 1, 1, c);
      }
  }

  function tree(v, p, t) {
    const stage = treeStage(v.s.tree),
      { tree: tx, gy } = p,
      grown = Math.min(1, v.s.tree / 72),
      sway = Math.round(v.beat ? (v.beat.n % 2 ? 1 : -1) * (0.4 + v.beat.pulse * (0.8 + v.beat.energy * 1.4)) : Math.sin(t * (v.windy ? 3.2 : 0.9)) * (v.windy ? 1.6 : 0.7));
    if (!stage) {
      R(tx, gy - 4, 1, 4, INK.g);
      R(tx - 2 + sway, gy - 5, 2, 2, INK.G);
      R(tx + 1 + sway, gy - 6, 2, 2, "#8fdc78");
      return { x: tx, y: gy - 6 };
    }
    const th = Math.round(5 + grown * 19),
      thick = stage > 2 ? 4 : 2,
      r = Math.round(2 + grown * 7),
      cx = tx + sway,
      cy = gy - th - Math.round(r * 0.4),
      [dark, mid, bright] = LEAVES[v.season];
    R(tx - thick / 2, gy - th, thick, th, INK.T);
    R(tx - thick / 2, gy - th, 1, th, "#90603f");
    for (const [dx, dy, c, m] of [
      [-0.6, 0.35, dark, 0.8],
      [0.7, 0.3, dark, 0.8],
      [0, -0.3, dark, 1],
      [-0.6, 0.15, mid, 0.65],
      [0.6, 0.1, mid, 0.65],
      [-0.05, -0.5, mid, 0.8],
      [-0.35, -0.65, bright, 0.4],
      [-0.8, 0, bright, 0.3],
    ])
      disc(cx + dx * r, cy + dy * r, Math.max(1, Math.round(r * m)), v.sky.kind === "snow" && c === bright ? "#f3f8fb" : c);
    if (v.ripe)
      for (const [dx, dy] of [
        [-0.8, 0.5],
        [0.5, -0.2],
        [0.9, 0.5],
        [-0.1, 0.4],
      ])
        R(cx + dx * r, cy + dy * r, 2, 2, "#e8474a");
    if (v.feast === "christmas") {
      for (let i = 0; i < 8; i++)
        if ((Math.floor(t * 1.5) + i) % 4) R(cx + (hash(i + 4) * 2 - 1) * r, cy + (hash(i + 31) * 1.6 - 0.9) * r, 1, 1, [INK.r, INK.y, INK.c, INK.W][i % 4]);
      R(cx, cy - r * 1.5, 1, 3, INK.y);
      R(cx - 1, cy - r * 1.5 + 1, 3, 1, INK.y);
    }
    return { x: tx, y: cy - r };
  }

  /** Small things carried by the air, from the right to the left. */
  function drift(n, colors, fall, speed, gy, t, wide = 2) {
    for (let i = 0; i < n; i++) {
      const y = mod(hash(i + 20) * gy + t * fall * (0.7 + hash(i) * 0.6), gy),
        x = mod(hash(i + 60) * W - t * speed * (0.7 + hash(i + 5) * 0.6) + Math.sin(t * 1.5 + i) * 3, W);
      R(x, y, Math.sin(t * 3 + i) > 0 ? wide : 1, 1, colors[i % colors.length]);
    }
  }

  function weather(v, gy, t) {
    const { kind, phase } = v.sky,
      dark = phase === "night";
    if (dark && kind === "clear") {
      for (let i = 0; i < W / 4; i++) if (Math.sin(t * 1.4 + i * 9) > -0.6) R(hash(i) * W, hash(i + 40) * gy * 0.6, 1, 1, "#fff6d8");
      if (v.feast === "newyear")
        for (let i = 0; i < 3; i++) {
          const a = (t * 0.6 + i / 3) % 1,
            n = Math.floor(t * 0.6 + i / 3) + i * 7;
          for (let j = 0; j < 10; j++)
            R(
              W * (0.1 + hash(n) * 0.8) + Math.cos(j * 0.63) * a * 11,
              gy * 0.12 + hash(n + 5) * gy * 0.25 + Math.sin(j * 0.63) * a * 11 + a * a * 4,
              1,
              1,
              [INK.y, INK.r, INK.c][n % 3]
            );
        }
      if (t % 47 < 0.7) R(W * 0.9 - (t % 47) * 60, 6 + (t % 47) * 22, 3, 1, INK.W);
    }
    if (phase === "day" && kind === "clear") {
      for (let i = 0; i < 8; i++) {
        const a = (i * Math.PI) / 4 + t * 0.12,
          far = 11 + (v.beat ? Math.round(v.beat.pulse * 3) : Math.sin(t * 2 + i * 2) > 0 ? 1 : 0);
        for (let r = far; r < far + 3; r++) R(sunX() + Math.cos(a) * r, sunY() + Math.sin(a) * r, 1, 1, "#ffe9a6");
      }
      const x = mod(t * 6, W * 2.5) - 10;
      for (const [dx, dy] of [
        [0, 0],
        [7, 3],
        [-6, 4],
      ]) {
        const up = Math.sin(t * 7 + dx) > 0 ? -1 : 1;
        R(x + dx - 2, gy * 0.32 + dy + up, 2, 1, "#4a6b85");
        R(x + dx, gy * 0.32 + dy, 1, 1, "#4a6b85");
        R(x + dx + 1, gy * 0.32 + dy + up, 2, 1, "#4a6b85");
      }
    }
    const wet = kind === "rain" || kind === "snow" || kind === "storm";
    const clouds = kind === "storm" ? 7 : wet || kind === "cloud" ? 5 : dark || kind === "fog" ? 0 : 2;
    for (let i = 0; i < clouds; i++) {
      const x = ((t * (v.windy ? 5 : 1.4 + i * 0.5) + i * 41) % (W + 40)) - 22,
        y = bar + 9 + ((i * 7) % 15),
        [a, b] = dark
          ? ["#7d86b8", "#626ca3"]
          : kind === "storm"
            ? ["#6b7689", "#4f596b"]
            : wet
              ? ["#b9c4cf", "#8f9daa"]
              : kind === "cloud"
                ? ["#f2f6f9", "#c3d2dc"]
                : phase === "dusk"
                  ? ["#ffd9c0", "#e6a8a0"]
                  : ["#ffffff", "#d5e8f2"];
      for (const [dx, dy, r, c] of [
        [0, 0, 4, b],
        [6, -2, 5, b],
        [12, 0, 4, b],
        [0, -1, 3, a],
        [6, -3, 4, a],
        [12, -1, 3, a],
      ])
        disc(x + dx, y + dy, r, c);
      R(x - 4, y + 2, 21, 2, b);
    }
    if (v.feast === "halloween") for (let i = 0; i < 3; i++) put("bat", mod(W - t * (7 + i * 2) + i * 50, W + 30) - 15, bar + 16 + i * 9 + Math.sin(t * 3 + i) * 4);
    if (wet)
      for (let i = 0; i < (kind === "storm" ? 70 : 44); i++) {
        const snow = kind === "snow",
          s = hash(i),
          y = (hash(i + 20) * H + t * (snow ? 7 : 62) * (0.7 + s * 0.5)) % gy,
          x = mod(hash(i + 60) * W + (snow ? Math.sin(t + i) * 3 : -y * (kind === "storm" ? 0.35 : 0.12)), W);
        R(x, y, snow && i % 4 === 0 ? 2 : 1, snow ? (i % 4 ? 1 : 2) : 3, snow ? "#ffffff" : "#c3dcf2");
      }
    if (kind === "storm" && t % 11 < 0.35) {
      let x = W * (0.1 + hash(Math.floor(t / 11)) * 0.8);
      for (let y = 0; y < gy - 8; y += 4) R((x += (hash(y + x) - 0.5) * 6), y, 2, 5, "#fff3b0");
    }
    if (!wet && kind !== "fog") {
      if (v.season === "spring") drift(9, ["#ffd3e2", "#f6b3cd"], 5, v.windy ? 22 : 4, gy, t);
      else if (v.season === "autumn") drift(v.windy ? 22 : 10, ["#d0702f", "#efa840", "#a8432c"], 8, v.windy ? 30 : 5, gy, t);
      else if (v.windy) drift(8, ["rgb(255 255 255 / 0.7)"], 0, 40, gy, t, 6);
    }
  }

  /** What is in front of everything outdoors. */
  function near(v, p, t) {
    const { gy, hx, hw } = p,
      { kind, phase } = v.sky;
    if (kind === "rain" || kind === "storm")
      for (const [x, w] of [
        [hx - 14, 10],
        [hx + hw + 7, 8],
      ]) {
        if (x + w > W || x < 0) continue;
        R(x, gy + 1, w, 2, "#7fa9cc");
        const a = (t * 1.6 + x) % 1;
        R(x + w / 2 - a * (w / 2), gy + 1, 1, 1, "#d9ecf8");
        R(x + w / 2 + a * (w / 2), gy + 1, 1, 1, "#d9ecf8");
      }
    if (kind === "fog")
      for (let i = 0; i < 7; i++) {
        const x = mod(t * (2 + (i % 3)) + i * 60, W * 1.6) - W * 0.6,
          y = gy - 5 - i * 9;
        for (const [from, to] of i < 4
          ? [
              [0, hx],
              [hx + hw, W],
            ]
          : [[0, W]]) {
          const a = Math.max(x, from),
            b = Math.min(x + W * 0.6, to);
          if (b > a) R(a, y, b - a, 5, `rgb(238 243 246 / ${i < 4 ? 0.62 : 0.4})`);
        }
      }
    if (phase === "night" && v.season === "summer" && kind === "clear")
      for (let i = 0; i < 9; i++) if (Math.sin(t * 2 + i * 5) > 0) R(mod(hash(i + 3) * W + Math.sin(t * 0.5 + i) * 6, W), gy - 4 - hash(i + 30) * 22, 1, 1, "#e9ff8a");
    if (v.feast === "birthday") for (let i = 0; i < 3; i++) put("balloon", hx - 12 + i * 5, gy - 26 - (i % 2) * 5 + Math.sin(t + i) * 1.5);
  }

  function night(v, p, t, pet) {
    const { hx, hw, top, eaves, gy, lamp, level, upper } = p,
      dark = v.sky.phase === "night",
      tall = gy - eaves + 1;
    l.fillStyle = dark
      ? "#6c74b4"
      : v.sky.kind === "snow"
        ? "#dfe8f4"
        : v.sky.kind === "storm"
          ? "#98a3bd"
          : v.sky.kind === "cloud" || v.sky.kind === "fog"
            ? "#e4e8ee"
            : "#b6c1d6";
    l.fillRect(0, 0, W, H);
    l.save();
    l.beginPath();
    l.rect(hx, eaves, hw, tall);
    l.clip();
    const party = v.beat && !v.asleep && (v.s.on.lamp === "disco" || v.beat.energy > 0.6);
    const warm = party
      ? [
          ["#7a4a8c", "#a05fae", "#d583cf", "#ffb4ee"],
          ["#46689c", "#5f8fc4", "#83bfe8", "#b4ecff"],
          ["#8c6a3a", "#c49a4c", "#e8c86a", "#fff0a4"],
          ["#3f7f62", "#5cb084", "#86dba6", "#c4ffd0"],
        ][Math.floor(v.beat.n / 2) % 4]
      : v.s.on.lamp === "neon"
        ? ["#8a5a9c", "#b06fae", "#dd93cf", "#ffc4ee"]
        : ["#b58a94", "#d79f84", "#f2ba86", "#ffdba6"];
    const glow = !dark ? ["#e8d3c4", "#f6e0c6", "#ffedd0", "#fff6e2"] : v.asleep || v.dim ? ["#6a5a8c", "#85688a", "#a57c80", "#c4937c"] : warm;
    l.fillStyle = glow[0];
    l.fillRect(hx, eaves, hw, tall);
    for (const [cx, cy, big] of [
      [lamp, top + 13, 30 + (v.beat ? v.beat.pulse * 5 : 0)],
      ...(level ? [[p.I(0.6), top - 14, 22]] : []),
      ...(level > 2 ? [[p.I(0.6), upper - 14, 22]] : []),
    ])
      [big, big * 0.7, big * 0.4].forEach((r, i) => {
        l.fillStyle = glow[i + 1];
        for (let y = -Math.floor(r); y <= r; y++) {
          const w = Math.floor(Math.sqrt(r * r - y * y)) + (y & 1);
          l.fillRect(cx - w, cy + y, w * 2 + 1, 1);
        }
      });
    l.restore();
    const fires = v.s.on.yard === "campfire" ? [[yardAt(p), gy - 4, 15 + Math.sin(t * 9)]] : v.s.on.branch === "lanterns" && treeStage(v.s.tree) > 2 ? [[p.tree, gy - 13, 14]] : [];
    for (const [x, y, r] of dark ? fires : [])
      for (const [k, c] of [
        [1, "#a98a86"],
        [0.6, "#ffcf98"],
      ]) {
        l.fillStyle = c;
        for (let i = -Math.floor(r * k); i <= r * k; i++) {
          const w = Math.floor(Math.sqrt(r * k * r * k - i * i));
          if (Math.abs(y + i) < gy + 5) l.fillRect(x - w, y + i, Math.min(w * 2, hx - x + w), 1);
        }
      }
    if (!v.asleep)
      for (const [r, c] of pet.inside
        ? [
            [13, dark ? "#b9949a" : "#e8dfdc"],
            [10, dark ? "#ecc7ac" : "#fff6ea"],
          ]
        : [
            [12, dark ? "#7a82c0" : "#dfe4ec"],
            [9, dark ? "#a29dca" : "#f0f1f2"],
          ]) {
        l.fillStyle = c;
        for (let y = -r; y <= r; y++) {
          const w = Math.floor(Math.sqrt(r * r - y * y)) + (y & 1);
          l.globalCompositeOperation = "lighten";
          l.fillRect(pet.x - w, pet.y + y, w * 2 + 1, 1);
        }
      }
    l.globalCompositeOperation = "source-over";
    g.globalCompositeOperation = "multiply";
    g.drawImage(light, 0, 0);
    g.globalCompositeOperation = "source-over";
    if (dark && v.sky.kind === "clear")
      for (let y = -6; y <= 6; y++) for (let x = -6; x <= 6; x++) if (x * x + y * y <= 40 && (x - 3) ** 2 + (y + 2) ** 2 > 29) R(sunX() + x, sunY() + y, 1, 1, "#fff3cf");
    if (v.feast === "halloween" && dark)
      for (const [x, y] of [
        [1, gy - 6],
        [p.nook - 4, gy - 10],
      ])
        for (const [dx, dy, w] of [
          [1, 3, 1],
          [6, 3, 1],
          [1, 5, 5],
        ])
          R(x + dx, y + dy, w, 1, "#fff0a0");
    if (v.s.on.yard === "lights")
      for (let i = 0; i <= hw; i += 5)
        R(
          hx - 2 + i,
          eaves + 1 + Math.round(Math.abs(Math.sin(i * 0.4)) * 2),
          1,
          2,
          ((v.beat ? v.beat.n : Math.floor(t * 2)) + i) % 4 ? [INK.r, INK.y, INK.c, INK.G][((i / 5) % 4) | 0] : INK.W
        );
  }

  return {
    /** `dock` and `top`: what the controls cover at the bottom, in the ground, and at the top, over the sky. */
    size(w, h, dpr, { s, dock: low = 0, top: high = 0 }) {
      const { under, top } = s.on;
      deep = under ? 20 : low ? GROUND - 6 : GROUND;
      aside = w > h * 1.3;
      const need = deep + WALL + ROOF + (aside ? 4 : 15) + UPPER * Math.ceil(floorsOf(s) / 2) + (floorsOf(s) > 2 ? 6 : 0) + crest(s),
        k = Math.max(1, Math.floor(Math.min((w * dpr) / 88, ((h - low - high) * dpr) / need)));
      const fit = [w, h, dpr, k, deep, low, high].join();
      if (fit === fitted) return false;
      fitted = fit;
      dock = Math.round((low * dpr) / k);
      bar = Math.round((high * dpr) / k);
      W = Math.ceil((w * dpr) / k);
      H = Math.ceil((h * dpr) / k);
      for (const c of [canvas, back, front, light]) Object.assign(c, { width: W, height: H });
      canvas.style.width = `${(W * k) / dpr}px`;
      canvas.style.height = `${(H * k) / dpr}px`;
      skyKey = homeKey = "";
      return true;
    },
    draw(v, t) {
      const p = plan(v),
        { gy, hx, hw, top, eaves, level, I } = p,
        P = v.pet,
        on = v.s.on,
        things = [];
      const sk = [v.sky.kind, v.sky.phase, v.season].join();
      if (sk !== skyKey) {
        skyKey = sk;
        sky(v, gy);
      }
      const hk = [sk, JSON.stringify(on), v.feast, v.dim, JSON.stringify(v.real)].join();
      if (hk !== homeKey) {
        homeKey = hk;
        home(v, p);
      }
      g.drawImage(back, 0, 0);
      weather(v, gy, t);
      flying(v, p, t);
      for (let i = 0; i < 3 && level < 3; i++) {
        const a = (t * 0.35 + i / 3) % 1;
        if (v.beat && i < 2) put("note", I(0.78) + Math.sin(a * 6 + i) * 3, eaves - 25 - a * 14);
        else disc(I(0.78) + 3 + Math.sin(a * 5) * 2 + a * 4, eaves - 22 - a * 12, Math.round(1 + a * 2), v.sky.phase === "night" ? "#7d86b8" : "#eef3f6");
      }
      const crown = tree(v, p, t);
      g.drawImage(front, 0, 0);
      alive(v, p, crown, t);
      if (on.under === "metro") {
        const x = mod(t * 26, W * 3 + 60) - 40;
        for (const i of [0, 1]) put("under.metro", x + i * 19, gy + 9);
      } else if (on.under === "crystals") for (let i = 0; i < W / 9; i++) Math.sin(t * 2 + i * 7) > 0.8 && R(hash(i + 8) * W, gy + 8 + hash(i + 80) * 7, 1, 1, INK.W);
      if (on.loft === "train" && level > 2) put("loft.train", p.loft - 9 + Math.sin(t * 0.6) * 5, p.upper - PET_FLOOR - 7, Math.cos(t * 0.6) < 0);
      if (on.lamp === "disco" && (v.beat || v.sky.phase === "night") && !v.dim)
        for (let i = 0; i < 12; i++) {
          const a = t * 0.7 + i * 0.52,
            x = p.lamp + Math.cos(a) * hw * 0.55,
            y = top + 12 + Math.sin(a * 1.7 + i) * 14;
          if (x > hx + 4 && x < hx + hw - 6) R(x, y, 2, 1, DISCO[(i + (v.beat?.n ?? 0)) % 4]);
        }
      if (v.sky.kind === "rain" || v.sky.kind === "snow" || v.sky.kind === "storm")
        for (let i = 0; i < 6; i++) R(p.window + 2 + ((i * 5) % 12), top + 8 + ((t * (v.sky.kind === "snow" ? 4 : 18) + i * 5) % 10), 1, v.sky.kind === "snow" ? 1 : 2, "#eef6fb");
      if (SOUNDS.includes(v.s.on.shelf)) drawShelf(pen(g), p.shelf, top + 15, v.s.on.shelf, { music: v.music }, t);
      if (v.feast === "christmas") {
        const x = p.nook - 1,
          y = gy - PET_FLOOR - 15;
        for (let i = 0; i < 8; i++)
          if ((Math.floor(t * 1.5) + i) % 4) R(x + Math.round((hash(i + 8) * 2 - 1) * (1 + i * 0.6)), y + 2 + i * 1.5, 1, 1, [INK.r, INK.y, INK.c, INK.W][i % 4]);
        R(x, y - 2, 2, 2, INK.y);
      }
      if (level && v.s.on.corner === "aquarium") {
        const swim = Math.sin(t * 0.7),
          fx = p.corner + Math.round(swim * 3);
        R(fx - 1, top - PET_FLOOR - 8 + Math.round(Math.sin(t * 1.3)), 2, 2, INK.o);
        R(fx + (Math.cos(t * 0.7) > 0 ? -2 : 1), top - PET_FLOOR - 8 + Math.round(Math.sin(t * 1.3)), 1, 1, INK.y);
      }
      if (level && v.s.on.corner === "arcade")
        for (let i = 0; i < 4; i++) R(p.corner - 3 + ((i * 2 + Math.floor(t * 3)) % 6), top - PET_FLOOR - 11 + i, 1, 1, [INK.c, INK.y, INK.r, INK.G][i]);
      if (on.dome === "bath" && level > 2) for (let i = 0; i < 3; i++) put("bubble", p.dome - 6 + i * 4 + Math.sin(t + i) * 2, p.upper - 14 - ((t * 4 + i * 5) % 11));

      const bowl = p.bowl;
      if (v.meal) {
        R(bowl - 3, gy - 7, 7, 2, "#9a5b33");
        R(bowl - 1, gy - 8, 3, 1, "#b8703f");
      }
      R(bowl - 4, gy - 5, 9, 1, INK.B);
      R(bowl - 3, gy - 4, 7, 2, INK.b);

      const px = Math.round(P.x * W),
        inside = px > hx - 4 && px < hx + hw + 4 && P.act !== "pull",
        base = (inside ? gy - PET_FLOOR : gy) - Math.round(Math.min(1, P.lift) * WALL + Math.max(0, P.lift - 1) * UPPER) - (P.pose.asleep ? 6 : 0) - Math.round(P.pose.up * 14);
      if (P.act === "pull") {
        R(px + 5, base - 7, Math.max(0, P.rope * W - px - 5), 1, "#f6e6c4");
        R(P.rope * W - 3, base - 9, 3, 5, INK.l);
      }
      const head = drawPet(g, { x: px + Math.round(P.shake ?? 0), base, stage: v.stage, prop: P.prop, on: worn(v, P.wear), pose: P.pose, dir: P.dir, act: P.act, t });
      if (P.pose.ball) {
        const by = gy - 6 - P.pose.ball.y * 20;
        disc(P.pose.ball.x * W, by, 3, INK.y);
        R(P.pose.ball.x * W - 3, by, 7, 1, INK.b);
      }
      if (P.pose.asleep)
        for (let i = 0; i < 2; i++) {
          const a = (t * 0.4 + i * 0.5) % 1;
          put("zed", px - 9 - a * 5, head + 2 - a * 10);
        }
      for (const f of P.fx) {
        const a = f.age / f.life,
          at = f.at === "tree" ? crown : { x: px, y: head };
        put(f.kind, at.x - 3 + (f.at === "tree" ? 0 : Math.sin(a * 6 + f.seed) * 2 + f.side * 6), f.kind === "drop" ? at.y - 8 + a * 16 : at.y - 6 - a * 12);
      }
      if (v.guest) things.push(visitor(v, p, crown, t));
      near(v, p, t);
      if (v.sky.phase === "night" || v.sky.kind !== "clear") night(v, p, t, { x: px, y: base - 7, inside });
      if (v.sky.kind === "storm" && t % 11 < 0.12) R(0, 0, W, H, "rgb(255 255 255 / 0.45)");
      if (v.clock) {
        const roof = eaves - (level === 3 ? 26 : ROOF + 1) - crest(v.s),
          y = Math.max(3, bar) + (aside ? 6 : 12),
          from = aside ? sunX() + 14 : 5,
          to = aside ? hx - 10 : W - 5,
          size = Math.max(1, Math.min(aside ? 6 : 4, Math.floor((to - from) / textWidth(v.clock, 1)), aside ? 6 : Math.floor((roof - y - 3) / 5))),
          x = Math.round((from + to - textWidth(v.clock, size)) / 2);
        text(v.clock, x + 1, y + 1, size, v.sky.phase === "night" ? "#1a2050" : "rgb(20 40 70 / 0.35)");
        text(v.clock, x, y, size, "#fff6e6");
      }
      const add = (id, x, y, w, h) => things.push([id, x, y, w, h]);
      add("pet", px, (head + base) / 2, 12, 13);
      add("bowl", bowl, gy - 6, 6, 5);
      add("shelf", p.shelf + 9, top + 9, 11, 7);
      add("lamp", p.lamp, top + 8, 7, 7);
      add("window", p.window + 8, top + 14, 9, 8);
      add("picture", level ? hx + 17 : I(0.07) + 6, top + 11, 7, 7);
      add("bed", p.bed, gy - 8, 12, 6);
      add("tree", crown.x, (crown.y + gy) / 2, 11, (gy - crown.y) / 2 + 2);
      add("sky", sunX(), sunY(), 9, 9);
      add("roof", hx + (hw >> 1), eaves - ROOF / 2 - 3, hw / 3, ROOF / 2 + 5);
      if (level) add("corner", p.corner, top - 11, 9, 9);
      if (level > 1 && on.attic) add("attic", p.attic, top - 11, 9, 9);
      if (level > 2) for (const slot of ["loft", "dome"]) on[slot] && add(slot, p[slot], p.upper - 11, 10, 9);
      if (on.yard && on.yard !== "lights") add("yard", on.yard === "pond" ? p.tree + 11 : yardAt(p), gy - 4, 6, 9);
      spotted = things;
      return {
        floors: [gy, top, p.upper].slice(0, [1, 2, 2, 3][level]).map((y) => y / H),
        yard: (yardAt(p) - 2) / W,
        loft: p.loft / W,
        dome: p.dome / W,
        home: [hx / W, (hx + hw) / W],
        pet: { x: px / W, y: (head + base) / 2 / H },
        tree: { x: crown.x / W, y: (crown.y + gy) / 2 / H },
        bowl: { x: bowl / W, y: (gy - 6) / H },
        bed: p.bed / W,
        left: (hx + 10) / W,
        right: (hx + hw - 9) / W,
        out: (p.tree + hx) / 2 / W,
        shelf: { x: (p.shelf + 9) / W, y: (top + 9) / H },
        picture: (level ? hx + 17 : I(0.07) + 6) / W,
        ladder: (p.ladder + 3) / W,
        window: (p.window + 8) / W,
        corner: p.corner / W,
        attic: p.attic / W,
      };
    },
    /** What is under a finger, the closest to its middle. A visitor and the pet come first. */
    at(x, y) {
      const hits = spotted.filter(([, cx, cy, w, h]) => Math.abs(x * W - cx) <= w && Math.abs(y * H - cy) <= h);
      const far = ([, cx, cy, w, h]) => ((x * W - cx) / w) ** 2 + ((y * H - cy) / h) ** 2;
      return (hits.find(([id]) => id === "guest") ?? hits.find(([id]) => id === "pet") ?? hits.sort((a, b) => far(a) - far(b))[0])?.[0] ?? null;
    },
    /** The mini-game: a meadow, the pet under the finger, and what falls. */
    meadow(v, game, t) {
      const gy = H - deep - dock,
        sk = [v.sky.kind, v.sky.phase, v.season].join();
      if (sk !== skyKey) {
        skyKey = sk;
        sky(v, gy);
      }
      g.drawImage(back, 0, 0);
      const white = v.season === "winter" || v.sky.kind === "snow";
      R(0, gy, W, 3, white ? "#f3f8fb" : "#86d163");
      R(0, gy + 3, W, H, "#7a4b35");
      R(0, gy + 6, W, H, "#603a2b");
      for (let x = 0; x < W; x += 3) R(x, gy + 2 + (x % 2), 2, 1, white ? "#d4e2ea" : "#5fae4a");
      for (let i = 0; i < W && !white; i += 11) flower(R, i + 4, gy - 2, i);
      for (const x of game.falls) put(x.kind, x.x * W - (image(x.kind).width >> 1), x.y * gy - 6);
      const px = Math.round(game.x * W);
      drawPet(g, { x: px, base: gy - Math.round(v.pet.pose.up * 14), stage: v.stage, on: worn(v), pose: v.pet.pose, dir: v.pet.dir, act: "walk", t });
      for (const f of game.fx) put(f.kind, f.x * W - 3, gy - 24 - f.age * 14);
      const left = Math.max(0, game.left / game.total),
        size = Math.max(1, Math.min(4, Math.floor(W / 40)));
      text(game.score, Math.round((W - textWidth(game.score, size)) / 2), bar + 6, size, "#fff6e6");
      R(4, bar + 2, W - 8, 2, "#2b2e35");
      R(4, bar + 2, (W - 8) * left, 2, INK.y);
    },
    get width() {
      return W;
    },
  };
}
