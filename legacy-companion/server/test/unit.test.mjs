import assert from "node:assert/strict";
import { EventEmitter } from "node:events";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { hashToken, PairingRateLimiter, PairingStore } from "../auth.mjs";
import { loadConfig } from "../config.mjs";
import { BOUNDARY, MjpegHub, parseTouch } from "../mjpeg.mjs";

function tempDirs() {
  const base = fs.mkdtempSync(path.join(os.tmpdir(), "dashhub-legacy-test-"));
  return {
    base,
    env: {
      DASHHUB_LEGACY_CONFIG_DIR: path.join(base, "config"),
      DASHHUB_LEGACY_STATE_DIR: path.join(base, "state"),
    },
  };
}

test("config creates defaults with a 6 digit pairing code and clamps values", () => {
  const { base, env } = tempDirs();
  try {
    const { config, paths } = loadConfig({ env, overrides: { port: 42000, fps: 999, quality: 1, width: 10 } });
    assert.equal(config.port, 42000);
    assert.equal(config.fps, 30);
    assert.equal(config.quality, 20);
    assert.equal(config.width, 320);
    assert.match(config.pairingCode, /^\d{6}$/);
    assert.ok(fs.existsSync(paths.configFile));
  } finally {
    fs.rmSync(base, { recursive: true, force: true });
  }
});

test("pairing rejects wrong codes, issues hashed tokens and reloads devices", () => {
  const { base } = tempDirs();
  try {
    const file = path.join(base, "devices.json");
    const store = new PairingStore(file, "123456");
    assert.equal(store.pair("000000", "Tablet"), null);
    assert.equal(store.pair("12345", "Tablet"), null);
    const paired = store.pair("123456", "Test Tablet");
    assert.ok(paired.token.length >= 32);
    assert.equal(paired.name, "Test Tablet");
    const raw = JSON.parse(fs.readFileSync(file, "utf8"));
    assert.equal(raw[paired.deviceId].tokenHash, hashToken(paired.token));
    assert.notEqual(raw[paired.deviceId].tokenHash, paired.token);
    assert.equal(store.authenticate("bad token"), null);
    assert.equal(store.authenticate(paired.token).id, paired.deviceId);
    const reloaded = new PairingStore(file, "123456");
    assert.equal(reloaded.authenticate(paired.token).name, "Test Tablet");
    const again = reloaded.pair("123456", "Test Tablet");
    assert.equal(again.deviceId, paired.deviceId);
    assert.equal(reloaded.count(), 1);
  } finally {
    fs.rmSync(base, { recursive: true, force: true });
  }
});

test("pairing rate limiter blocks after repeated failures and clears on success", () => {
  const limiter = new PairingRateLimiter({ maxFailures: 3, windowMs: 60_000 });
  assert.equal(limiter.blocked("ip"), false);
  limiter.fail("ip");
  limiter.fail("ip");
  assert.equal(limiter.blocked("ip"), false);
  limiter.fail("ip");
  assert.equal(limiter.blocked("ip"), true);
  limiter.success("ip");
  assert.equal(limiter.blocked("ip"), false);
});

test("parseTouch clamps coordinates and rejects invalid payloads", () => {
  assert.deepEqual(parseTouch({ action: "tap", x: -5, y: 9999 }, 1024, 600), { action: "tap", x: 0, y: 599 });
  assert.deepEqual(parseTouch({ action: "move", x: 100.4, y: 50.6 }, 1024, 600), { action: "move", x: 100, y: 51 });
  assert.equal(parseTouch({ action: "zoom", x: 1, y: 1 }, 1024, 600), null);
  assert.equal(parseTouch({ action: "tap", x: "nope", y: 1 }, 1024, 600), null);
  assert.equal(parseTouch(null, 1024, 600), null);
});

test("MjpegHub sends cached frame to new clients and throttles frames to fps", async () => {
  const hub = new MjpegHub({ fps: 10 });
  const jpeg = Buffer.from([0xff, 0xd8, 0xff, 0xd9]);
  hub.publish(jpeg);
  assert.equal(hub.stats().hasFrame, true);

  const chunks = [];
  const res = Object.assign(new EventEmitter(), {
    writableLength: 0,
    destroyed: false,
    writableEnded: false,
    writeHead(status) {
      this.status = status;
    },
    write(chunk) {
      chunks.push(Buffer.from(chunk));
      return true;
    },
    end() {
      this.writableEnded = true;
    },
  });
  const req = new EventEmitter();
  hub.addClient(req, res, { name: "test" });
  const first = Buffer.concat(chunks).toString("latin1");
  assert.ok(first.includes(`--${BOUNDARY}`));
  assert.ok(first.includes("Content-Length: 4"));
  assert.equal(hub.stats().viewers, 1);

  const before = hub.stats().framesSent;
  hub.publish(Buffer.from([0xff, 0xd8, 1, 2, 0xff, 0xd9]));
  assert.equal(hub.stats().framesSent, before, "second frame inside the fps interval is skipped");
  await new Promise((resolve) => setTimeout(resolve, 120));
  hub.publish(Buffer.from([0xff, 0xd8, 3, 4, 0xff, 0xd9]));
  assert.ok(hub.stats().framesSent > before, "frame after the interval is sent");
  assert.ok(Buffer.concat(chunks).length > 50);
  req.emit("close");
  assert.equal(hub.stats().viewers, 0);
});

test("MjpegHub keepalive resends the latest frame so legacy clients never time out on a static page", async () => {
  const hub = new MjpegHub({ fps: 10, keepaliveMs: 500 });
  try {
    hub.publish(Buffer.from([0xff, 0xd8, 1, 0xff, 0xd9]));
    const chunks = [];
    const res = Object.assign(new EventEmitter(), {
      writableLength: 0,
      destroyed: false,
      writableEnded: false,
      writeHead() {},
      write(chunk) {
        chunks.push(Buffer.from(chunk));
        return true;
      },
      end() {
        this.writableEnded = true;
      },
    });
    const req = new EventEmitter();
    hub.addClient(req, res);
    const before = hub.stats().framesSent;
    assert.equal(before, 1);
    await new Promise((resolve) => setTimeout(resolve, 650));
    assert.ok(hub.stats().framesSent >= before + 1, "keepalive sent a cached frame");
    req.emit("close");
  } finally {
    hub.stop();
  }
});

test("MjpegHub boost lets a repaint after touch bypass the fps throttle", async () => {
  const hub = new MjpegHub({ fps: 1, keepaliveMs: 5000 });
  try {
    const chunks = [];
    const res = Object.assign(new EventEmitter(), {
      writableLength: 0,
      destroyed: false,
      writableEnded: false,
      writeHead() {},
      write(chunk) {
        chunks.push(Buffer.from(chunk));
        return true;
      },
      end() {
        this.writableEnded = true;
      },
    });
    const req = new EventEmitter();
    hub.publish(Buffer.from([0xff, 0xd8, 1, 0xff, 0xd9]));
    hub.addClient(req, res);
    const before = hub.stats().framesSent;
    hub.boost(500);
    await new Promise((resolve) => setTimeout(resolve, 40));
    hub.publish(Buffer.from([0xff, 0xd8, 2, 0xff, 0xd9]));
    assert.ok(hub.stats().framesSent > before, "boost frame sent despite fps=1");
    req.emit("close");
  } finally {
    hub.stop();
  }
});
