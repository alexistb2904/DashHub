import crypto from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

export const HOME = os.homedir();

export function paths(env = process.env) {
  const configDir = env.DASHHUB_LEGACY_CONFIG_DIR || path.join(HOME, ".config", "dashhub-legacy-companion");
  const stateDir = env.DASHHUB_LEGACY_STATE_DIR || path.join(HOME, ".local", "share", "dashhub-legacy-companion");
  return {
    configDir,
    stateDir,
    configFile: path.join(configDir, "config.json"),
    devicesFile: path.join(stateDir, "devices.json"),
    chromeProfile: path.join(stateDir, "chrome-profile"),
  };
}

function pairingCode() {
  return String(crypto.randomInt(0, 1_000_000)).padStart(6, "0");
}

export function defaultConfig(p = paths()) {
  return {
    dashhubUrl: "http://127.0.0.1:8770/",
    host: "0.0.0.0",
    port: 41080,
    width: 1024,
    height: 600,
    fps: 12,
    quality: 60,
    touchEnabled: true,
    pairingCode: pairingCode(),
    chromePath: "",
    userDataDir: p.chromeProfile,
  };
}

export function loadConfig({ env = process.env, overrides = {} } = {}) {
  const p = paths(env);
  fs.mkdirSync(p.configDir, { recursive: true });
  fs.mkdirSync(p.stateDir, { recursive: true });
  let stored = {};
  if (fs.existsSync(p.configFile)) {
    try {
      stored = JSON.parse(fs.readFileSync(p.configFile, "utf8"));
    } catch {
      stored = {};
    }
  }
  const base = defaultConfig(p);
  const config = { ...base, ...stored, ...overrides };
  config.width = clampInt(config.width, 320, 3840, base.width);
  config.height = clampInt(config.height, 240, 2160, base.height);
  config.fps = clampInt(config.fps, 1, 30, base.fps);
  config.quality = clampInt(config.quality, 20, 95, base.quality);
  config.port = clampInt(config.port, 1024, 65535, base.port);
  config.pairingCode = /^\d{6}$/.test(String(config.pairingCode)) ? String(config.pairingCode) : base.pairingCode;
  config.userDataDir = config.userDataDir || p.chromeProfile;
  writeJsonAtomic(p.configFile, config);
  return { config, paths: p };
}

export function saveConfig(config, p = paths()) {
  fs.mkdirSync(p.configDir, { recursive: true });
  writeJsonAtomic(p.configFile, config);
}

export function writeJsonAtomic(file, value) {
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const tmp = `${file}.${process.pid}.tmp`;
  fs.writeFileSync(tmp, JSON.stringify(value, null, 2) + "\n", { mode: 0o600 });
  fs.renameSync(tmp, file);
}

function clampInt(value, lo, hi, fallback) {
  const n = Number(value);
  if (!Number.isFinite(n)) return fallback;
  return Math.min(hi, Math.max(lo, Math.round(n)));
}
