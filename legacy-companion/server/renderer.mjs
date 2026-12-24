#!/usr/bin/env node
import { pathToFileURL } from "node:url";
import { loadConfig, paths as defaultPaths } from "./config.mjs";
import { PairingStore } from "./auth.mjs";
import { MjpegHub } from "./mjpeg.mjs";
import { ChromeRenderer, sleep } from "./chrome.mjs";
import { createHttpServer } from "./http.mjs";

export const VERSION = "1.0.0";

function log(message) {
  const stamp = new Date().toISOString();
  console.log(`[${stamp}] ${message}`);
}

export class LegacyRendererService {
  constructor({ config, paths, browserEnabled = true, logger = log, rendererFactory }) {
    this.config = config;
    this.paths = paths;
    this.browserEnabled = browserEnabled;
    this.logger = logger;
    this.store = new PairingStore(paths.devicesFile, config.pairingCode);
    this.hub = new MjpegHub({ fps: config.fps });
    this.browser = null;
    this.browserStarting = false;
    this.dashhubUp = false;
    this.pageLoaded = false;
    this.navigating = false;
    this.stopping = false;
    this.startedAt = Date.now();
    this.restarts = 0;
    this.lastError = "";
    this.lastPingAt = 0;
    this.pendingFrame = null;
    this.rendererFactory = rendererFactory || ((options) => new ChromeRenderer(options));
    this.server = createHttpServer({ config, store: this.store, hub: this.hub, service: this, logger });
    this.watchTimer = null;
    this.restartTimer = null;
  }

  health() {
    return {
      ok: true,
      service: "dashhub-legacy-renderer",
      version: VERSION,
      uptimeSeconds: Math.round((Date.now() - this.startedAt) / 1000),
      dashhubUrl: this.config.dashhubUrl,
      dashhubUp: this.dashhubUp,
      pageLoaded: this.pageLoaded,
      width: this.config.width,
      height: this.config.height,
      quality: this.config.quality,
      touchEnabled: !!this.config.touchEnabled,
      pairCodeRequired: true,
      devices: this.store.count(),
      browser: this.browser ? this.browser.status() : null,
      stream: this.hub.stats(),
      restarts: this.restarts,
      lastError: this.lastError,
    };
  }

  async touch(touch) {
    if (!this.browser?.ready || this.browser.closed) {
      throw Object.assign(new Error("Renderer not ready"), { status: 503 });
    }
    this.hub.boost(700);
    await this.browser.touch(touch);
  }

  async listen() {
    await new Promise((resolve, reject) => {
      this.server.once("error", reject);
      this.server.listen(this.config.port, this.config.host, () => {
        this.server.off("error", reject);
        resolve();
      });
    });
    const address = this.server.address();
    this.port = typeof address === "object" && address ? address.port : this.config.port;
    this.logger(`renderer listening on http://${this.config.host}:${this.port}`);
    return this.port;
  }

  async start() {
    await this.listen();
    if (this.browserEnabled) {
      this.watchTimer = setInterval(() => this.#watch(), 3000);
      this.#watch();
    }
  }

  async stop() {
    this.stopping = true;
    if (this.watchTimer) clearInterval(this.watchTimer);
    if (this.restartTimer) clearTimeout(this.restartTimer);
    this.hub.closeAll();
    this.hub.stop?.();
    const browser = this.browser;
    this.browser = null;
    try {
      browser?.kill?.("SIGTERM");
      if (browser?.process && browser.process.exitCode === null) browser.process.kill("SIGTERM");
    } catch {
      /* ignore */
    }
    await new Promise((resolve) => {
      try {
        this.server.close(() => resolve());
      } catch {
        resolve();
      }
      setTimeout(resolve, 1500);
    });
  }

  async pingDashHub() {
    const base = String(this.config.dashhubUrl || "").replace(/\/+$/, "");
    try {
      const res = await fetch(`${base}/api/ping`, { signal: AbortSignal.timeout(2500), cache: "no-store" });
      this.lastPingAt = Date.now();
      return res.ok;
    } catch {
      this.lastPingAt = Date.now();
      return false;
    }
  }

  async #navigateCurrent() {
    if (!this.browser?.ready || this.browser.closed || this.navigating) return;
    this.navigating = true;
    try {
      this.pendingFrame = null;
      await this.browser.navigate(this.config.dashhubUrl);
      await sleep(350);
      this.pageLoaded = true;
      if (this.pendingFrame) this.hub.publish(this.pendingFrame);
      this.lastError = "";
      this.logger(`dashboard loaded at ${this.config.dashhubUrl}`);
    } catch (error) {
      this.pageLoaded = false;
      this.lastError = error.message;
      this.logger(`navigation failed: ${error.message}`);
    } finally {
      this.navigating = false;
    }
  }

  async #watch() {
    if (this.stopping) return;
    const up = await this.pingDashHub();
    const wasUp = this.dashhubUp;
    this.dashhubUp = up;
    if (up && !wasUp) {
      this.logger("DashHub is reachable");
      this.pageLoaded = false;
    }
    if (!up && wasUp) {
      this.logger("DashHub is not reachable; waiting to reconnect");
      this.pageLoaded = false;
    }
    if (!this.browserEnabled) return;
    if (!this.browser || this.browser.closed) {
      if (!this.browserStarting) await this.#startBrowser();
      return;
    }
    if (up && !this.pageLoaded && this.browser.ready) {
      await this.#navigateCurrent();
    }
  }

  async #startBrowser() {
    if (this.browserStarting || this.stopping) return;
    this.browserStarting = true;
    this.restarts++;
    try {
      const renderer = this.rendererFactory({
        chromePath: this.config.chromePath,
        userDataDir: this.config.userDataDir,
        width: this.config.width,
        height: this.config.height,
        quality: this.config.quality,
        logger: this.logger,
        onFrame: (jpeg) => {
          this.pendingFrame = jpeg;
          if (this.pageLoaded && this.dashhubUp) this.hub.publish(jpeg);
        },
        onClose: () => this.#browserClosed(renderer),
      });
      await renderer.start();
      if (this.stopping) {
        try {
          renderer.process?.kill("SIGTERM");
        } catch {
          /* ignore */
        }
        return;
      }
      this.browser = renderer;
      this.lastError = "";
      this.logger("headless Chrome connected");
      if (this.dashhubUp) await this.#navigateCurrent();
    } catch (error) {
      this.lastError = error.message;
      this.browser = null;
      this.logger(`browser start failed: ${error.message}`);
      if (!this.stopping) {
        this.restartTimer = setTimeout(() => this.#watch(), 3000);
      }
    } finally {
      this.browserStarting = false;
    }
  }

  #browserClosed(renderer) {
    if (this.browser === renderer) this.browser = null;
    this.pageLoaded = false;
    if (!this.browser || this.browser.closed) this.browser = null;
    if (this.stopping) return;
    this.logger("headless Chrome disconnected; restarting");
    if (!this.restartTimer) {
      this.restartTimer = setTimeout(() => {
        this.restartTimer = null;
        this.#watch();
      }, 2000);
    }
  }
}

function parseArgs(argv) {
  const out = {};
  for (const arg of argv) {
    if (!arg.startsWith("--")) continue;
    const [key, ...rest] = arg.slice(2).split("=");
    const value = rest.join("=");
    if (key === "port") out.port = Number(value);
    else if (key === "host") out.host = value;
    else if (key === "dashhub-url") out.dashhubUrl = value;
    else if (key === "fps") out.fps = Number(value);
    else if (key === "quality") out.quality = Number(value);
    else if (key === "chrome") out.chromePath = value;
    else if (key === "no-browser") out.noBrowser = true;
    else if (key === "no-touch") out.touchEnabled = false;
  }
  return out;
}

export async function main(argv = process.argv.slice(2)) {
  const args = parseArgs(argv);
  const { noBrowser, ...overrides } = args;
  const { config, paths } = loadConfig({ overrides });
  const service = new LegacyRendererService({ config, paths, browserEnabled: !noBrowser });
  await service.start();
  const local = config.host === "0.0.0.0" ? "127.0.0.1" : config.host;
  console.log("");
  console.log("DashHub Legacy Companion renderer");
  console.log(`  Dashboard:    ${config.dashhubUrl}`);
  console.log(`  Stream:       http://${config.host}:${service.port}/stream?token=<device-token>`);
  console.log(`  Health:       http://${local}:${service.port}/health`);
  console.log(`  Pairing code: ${config.pairingCode}`);
  console.log(`  Config:       ${paths.configFile}`);
  console.log(`  Resolution:   ${config.width}x${config.height} @ ${config.fps} fps, JPEG q${config.quality}`);
  console.log("");
  const shutdown = async () => {
    log("stopping");
    await service.stop();
    process.exit(0);
  };
  process.on("SIGINT", shutdown);
  process.on("SIGTERM", shutdown);
  return service;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  main().catch((error) => {
    console.error(`fatal: ${error.stack || error.message}`);
    process.exit(1);
  });
}
