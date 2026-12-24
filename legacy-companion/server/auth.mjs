import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";

const MAX_DEVICES = 32;

export function hashToken(token) {
  return crypto.createHash("sha256").update(String(token)).digest("hex");
}

function safeEqual(a, b) {
  const x = Buffer.from(String(a));
  const y = Buffer.from(String(b));
  return x.length === y.length && crypto.timingSafeEqual(x, y);
}

export class PairingStore {
  constructor(devicesFile, pairingCode) {
    this.devicesFile = devicesFile;
    this.pairingCode = String(pairingCode);
    this.devices = {};
    this.load();
  }

  load() {
    try {
      const raw = JSON.parse(fs.readFileSync(this.devicesFile, "utf8"));
      if (raw && typeof raw === "object" && !Array.isArray(raw)) this.devices = raw;
    } catch {
      this.devices = {};
    }
  }

  save() {
    fs.mkdirSync(path.dirname(this.devicesFile), { recursive: true });
    const tmp = `${this.devicesFile}.${process.pid}.tmp`;
    fs.writeFileSync(tmp, JSON.stringify(this.devices, null, 2) + "\n", { mode: 0o600 });
    fs.renameSync(tmp, this.devicesFile);
  }

  codeMatches(code) {
    return /^\d{6}$/.test(String(code || "")) && safeEqual(String(code).trim(), this.pairingCode);
  }

  pair(code, name, idFactory = () => crypto.randomBytes(12).toString("hex")) {
    if (!this.codeMatches(code)) return null;
    const cleanName = String(name || "Android tablet").replace(/[\u0000-\u001f]/g, "").trim().slice(0, 60) || "Android tablet";
    const entries = Object.entries(this.devices);
    let id = entries.find(([, d]) => d.name === cleanName)?.[0];
    if (!id) {
      id = idFactory();
      if (entries.length >= MAX_DEVICES) {
        entries.sort((a, b) => (a[1].lastSeen || 0) - (b[1].lastSeen || 0));
        delete this.devices[entries[0][0]];
      }
    }
    const token = crypto.randomBytes(32).toString("base64url");
    const now = Date.now();
    this.devices[id] = {
      id,
      name: cleanName,
      tokenHash: hashToken(token),
      createdAt: this.devices[id]?.createdAt || now,
      lastSeen: now,
    };
    this.save();
    return { deviceId: id, token, name: cleanName };
  }

  authenticate(token) {
    if (!token || typeof token !== "string") return null;
    const wanted = hashToken(token);
    for (const [id, device] of Object.entries(this.devices)) {
      if (device && typeof device.tokenHash === "string" && safeEqual(device.tokenHash, wanted)) {
        device.lastSeen = Date.now();
        return { ...device, id };
      }
    }
    return null;
  }

  touch(id) {
    if (this.devices[id]) {
      this.devices[id].lastSeen = Date.now();
      // Avoid rewriting the file on every heartbeat; callers persist periodically if needed.
    }
  }

  count() {
    return Object.keys(this.devices).length;
  }

  list() {
    return Object.values(this.devices).map(({ id, name, createdAt, lastSeen }) => ({ id, name, createdAt, lastSeen }));
  }
}

export class PairingRateLimiter {
  constructor({ maxFailures = 8, windowMs = 60_000 } = {}) {
    this.maxFailures = maxFailures;
    this.windowMs = windowMs;
    this.failures = new Map();
  }

  blocked(key) {
    const now = Date.now();
    const entry = this.failures.get(key);
    if (!entry) return false;
    if (now - entry.first > this.windowMs) {
      this.failures.delete(key);
      return false;
    }
    return entry.count >= this.maxFailures;
  }

  fail(key) {
    const now = Date.now();
    const entry = this.failures.get(key);
    if (!entry || now - entry.first > this.windowMs) this.failures.set(key, { first: now, count: 1 });
    else entry.count++;
  }

  success(key) {
    this.failures.delete(key);
  }
}
