import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import net from "node:net";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { loadConfig } from "../config.mjs";
import { LegacyRendererService } from "../renderer.mjs";

const DASHHUB_URL = process.env.DASHHUB_LEGACY_DASHHUB_URL || "http://127.0.0.1:8770/";

function freePort() {
  return new Promise((resolve, reject) => {
    const s = net.createServer();
    s.once("error", reject);
    s.listen(0, "127.0.0.1", () => {
      const port = s.address().port;
      s.close(() => resolve(port));
    });
  });
}

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

async function waitFor(fn, timeoutMs = 25000, intervalMs = 250) {
  const deadline = Date.now() + timeoutMs;
  let last;
  while (Date.now() < deadline) {
    try {
      last = await fn();
      if (last) return last;
    } catch (e) {
      last = e;
    }
    await sleep(intervalMs);
  }
  throw new Error(`waitFor timed out; last=${last instanceof Error ? last.message : JSON.stringify(last)}`);
}

async function dashhubReachable() {
  try {
    const res = await fetch(new URL("/api/ping", DASHHUB_URL), { signal: AbortSignal.timeout(2500) });
    return res.ok;
  } catch {
    return false;
  }
}

function jpegSize(buf) {
  if (!buf || buf[0] !== 0xff || buf[1] !== 0xd8) return null;
  let i = 2;
  while (i + 9 < buf.length) {
    if (buf[i] !== 0xff) return null;
    const marker = buf[i + 1];
    const len = buf.readUInt16BE(i + 2);
    if ([0xc0, 0xc1, 0xc2].includes(marker)) {
      return { height: buf.readUInt16BE(i + 5), width: buf.readUInt16BE(i + 7) };
    }
    i += 2 + len;
  }
  return null;
}

test("full renderer end-to-end against local DashHub and Chrome", async (t) => {
  if (process.env.DASHHUB_LEGACY_SKIP_E2E === "1") return t.skip("E2E disabled by env");
  if (!(await dashhubReachable())) return t.skip(`DashHub not reachable at ${DASHHUB_URL}`);

  const base = fs.mkdtempSync(path.join(os.tmpdir(), "dashhub-legacy-e2e-"));
  const env = {
    ...process.env,
    DASHHUB_LEGACY_CONFIG_DIR: path.join(base, "config"),
    DASHHUB_LEGACY_STATE_DIR: path.join(base, "state"),
  };
  const port = await freePort();
  const { config, paths } = loadConfig({
    env,
    overrides: { port, host: "127.0.0.1", dashhubUrl: DASHHUB_URL, fps: 8, quality: 55 },
  });
  const service = new LegacyRendererService({
    config,
    paths,
    browserEnabled: true,
    logger: () => {},
  });
  try {
    await service.start();
    const origin = `http://127.0.0.1:${port}`;
    const health = await waitFor(async () => {
      const res = await fetch(`${origin}/health`);
      const data = await res.json();
      return data.browser?.connected && data.pageLoaded && data.stream?.hasFrame ? data : null;
    }, 30000);
    assert.equal(health.width, 1024);
    assert.equal(health.height, 600);
    assert.equal(health.dashhubUp, true);

    const badPair = await fetch(`${origin}/api/pair`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code: "000000" === config.pairingCode ? "111111" : "000000", name: "Bad" }),
    });
    assert.equal(badPair.status, 401);

    const pairRes = await fetch(`${origin}/api/pair`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ code: config.pairingCode, name: "Legacy Test Tablet" }),
    });
    assert.equal(pairRes.status, 200);
    const paired = await pairRes.json();
    assert.ok(paired.token.length >= 32);
    assert.equal(paired.width, 1024);
    assert.equal(paired.height, 600);

    const noAuth = await fetch(`${origin}/api/frame.jpg`);
    assert.equal(noAuth.status, 401);

    const frameRes = await fetch(`${origin}/api/frame.jpg?token=${encodeURIComponent(paired.token)}`);
    assert.equal(frameRes.status, 200);
    assert.equal(frameRes.headers.get("content-type"), "image/jpeg");
    const frame = Buffer.from(await frameRes.arrayBuffer());
    assert.ok(frame.length > 5000, `frame too small: ${frame.length}`);
    assert.deepEqual(jpegSize(frame), { width: 1024, height: 600 });

    const touchRes = await fetch(`${origin}/api/touch?token=${encodeURIComponent(paired.token)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "tap", x: 28, y: 117 }),
    });
    assert.equal(touchRes.status, 200);
    assert.deepEqual(await touchRes.json(), { ok: true });

    const badTouch = await fetch(`${origin}/api/touch?token=${encodeURIComponent(paired.token)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action: "nope", x: 1, y: 1 }),
    });
    assert.equal(badTouch.status, 400);

    const streamResult = await new Promise((resolve, reject) => {
      const req = http.get(`${origin}/stream?token=${encodeURIComponent(paired.token)}`, (res) => {
        assert.equal(res.statusCode, 200);
        assert.match(res.headers["content-type"], /multipart\/x-mixed-replace/);
        let data = Buffer.alloc(0);
        const timer = setTimeout(() => {
          req.destroy();
          reject(new Error("stream timeout"));
        }, 8000);
        res.on("data", (chunk) => {
          data = Buffer.concat([data, chunk]);
          const headerEnd = data.indexOf("\r\n\r\n");
          if (headerEnd < 0) return;
          const header = data.subarray(0, headerEnd).toString("ascii");
          const m = /Content-Length:\s*(\d+)/i.exec(header);
          if (!m) return;
          const len = Number(m[1]);
          if (data.length < headerEnd + 4 + len) return;
          const jpeg = data.subarray(headerEnd + 4, headerEnd + 4 + len);
          clearTimeout(timer);
          req.destroy();
          resolve({ header, jpeg });
        });
        res.on("error", () => {});
      });
      req.on("error", (e) => {
        if (e.code !== "ECONNRESET") reject(e);
      });
    });
    assert.match(streamResult.header, /--dashhublegacyframe/);
    assert.deepEqual(jpegSize(streamResult.jpeg), { width: 1024, height: 600 });
  } finally {
    await service.stop();
    await sleep(300);
    fs.rmSync(base, { recursive: true, force: true });
  }
});
