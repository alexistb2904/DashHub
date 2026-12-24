import { spawn } from "node:child_process";
import fs from "node:fs";
import net from "node:net";
import path from "node:path";

const CHROME_CANDIDATES = [
  "google-chrome-stable",
  "google-chrome",
  "chromium",
  "chromium-browser",
  "/usr/bin/google-chrome-stable",
  "/usr/bin/chromium",
];

export function findChrome(configured = "") {
  const candidates = [
    configured,
    process.env.CHROME_PATH,
    ...CHROME_CANDIDATES,
  ].filter(Boolean);
  for (const candidate of candidates) {
    if (candidate.includes("/") && fs.existsSync(candidate)) return candidate;
    const found = which(candidate);
    if (found) return found;
  }
  throw new Error("Chrome/Chromium not found. Set chromePath in config.json or CHROME_PATH.");
}

function which(name) {
  for (const dir of String(process.env.PATH || "").split(path.delimiter)) {
    const full = path.join(dir, name);
    try {
      if (fs.existsSync(full)) return full;
    } catch {
      /* ignore */
    }
  }
  return "";
}

export function freePort() {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.unref();
    server.on("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const port = server.address().port;
      server.close(() => resolve(port));
    });
  });
}

async function waitForJson(url, timeoutMs = 15000) {
  const deadline = Date.now() + timeoutMs;
  let lastError = null;
  while (Date.now() < deadline) {
    try {
      const res = await fetch(url, { signal: AbortSignal.timeout(1000) });
      if (res.ok) return await res.json();
    } catch (error) {
      lastError = error;
    }
    await sleep(150);
  }
  throw new Error(`Timed out waiting for ${url}: ${lastError?.message || "no response"}`);
}

export function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

class CdpConnection {
  constructor(ws) {
    this.ws = ws;
    this.nextId = 1;
    this.pending = new Map();
    this.listeners = new Map();
    this.closed = false;
    ws.addEventListener("message", (event) => {
      let message;
      try {
        message = JSON.parse(typeof event.data === "string" ? event.data : String(event.data));
      } catch {
        return;
      }
      if (message.id) {
        const entry = this.pending.get(message.id);
        if (!entry) return;
        this.pending.delete(message.id);
        clearTimeout(entry.timer);
        if (message.error) entry.reject(new Error(`${entry.method}: ${message.error.message || "CDP error"}`));
        else entry.resolve(message.result || {});
        return;
      }
      if (message.method) {
        const handlers = this.listeners.get(message.method);
        if (handlers) for (const handler of [...handlers]) handler(message.params || {});
      }
    });
    ws.addEventListener("close", () => {
      this.closed = true;
      for (const entry of this.pending.values()) {
        clearTimeout(entry.timer);
        entry.reject(new Error("CDP connection closed"));
      }
      this.pending.clear();
    });
    ws.addEventListener("error", () => {
      /* close follows */
    });
  }

  send(method, params = {}, timeoutMs = 15000) {
    if (this.closed) return Promise.reject(new Error("CDP connection closed"));
    const id = this.nextId++;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error(`${method}: timed out after ${timeoutMs} ms`));
      }, timeoutMs);
      this.pending.set(id, { resolve, reject, timer, method });
      this.ws.send(JSON.stringify({ id, method, params }));
    });
  }

  on(method, handler) {
    if (!this.listeners.has(method)) this.listeners.set(method, new Set());
    this.listeners.get(method).add(handler);
    return () => this.listeners.get(method)?.delete(handler);
  }

  once(method, timeoutMs = 20000) {
    return new Promise((resolve, reject) => {
      let off = () => {};
      const timer = setTimeout(() => {
        off();
        reject(new Error(`${method}: timed out after ${timeoutMs} ms`));
      }, timeoutMs);
      off = this.on(method, (params) => {
        clearTimeout(timer);
        off();
        resolve(params);
      });
    });
  }

  close() {
    try {
      this.ws.close();
    } catch {
      /* already closed */
    }
  }
}

export class ChromeRenderer {
  constructor({
    chromePath,
    userDataDir,
    width = 1024,
    height = 600,
    quality = 60,
    onFrame,
    onClose,
    logger = () => {},
  }) {
    this.chromePath = findChrome(chromePath);
    this.userDataDir = userDataDir;
    this.width = width;
    this.height = height;
    this.quality = quality;
    this.onFrame = onFrame;
    this.onClose = onClose;
    this.logger = logger;
    this.process = null;
    this.cdp = null;
    this.debugPort = 0;
    this.stderr = "";
    this.pageUrl = "about:blank";
    this.ready = false;
    this.closed = false;
    this.lastError = "";
  }

  async start() {
    this.debugPort = await freePort();
    fs.mkdirSync(this.userDataDir, { recursive: true });
    const args = [
      "--headless=new",
      "--no-first-run",
      "--no-default-browser-check",
      "--disable-background-timer-throttling",
      "--disable-renderer-backgrounding",
      "--disable-backgrounding-occluded-windows",
      "--disable-features=Translate,MediaRouter,OptimizationHints",
      "--hide-scrollbars",
      "--mute-audio",
      "--autoplay-policy=no-user-gesture-required",
      "--disable-session-crashed-bubble",
      "--disable-infobars",
      "--disable-pinch",
      "--force-device-scale-factor=1",
      `--window-size=${this.width},${this.height}`,
      `--remote-debugging-port=${this.debugPort}`,
      `--user-data-dir=${this.userDataDir}`,
      "about:blank",
    ];
    this.logger(`launching ${this.chromePath} (debug port ${this.debugPort})`);
    const child = spawn(this.chromePath, args, {
      stdio: ["ignore", "ignore", "pipe"],
      detached: process.platform !== "win32",
    });
    this.process = child;
    child.stderr.on("data", (chunk) => {
      this.stderr = (this.stderr + chunk.toString()).slice(-6000);
    });
    child.on("exit", (code, signal) => {
      this.lastError = `Chrome exited (${code ?? signal ?? "?"}) ${this.stderr.split("\n").slice(-2).join(" ")}`.trim();
      this.logger(this.lastError);
      this.#handleClose();
    });
    child.on("error", (error) => {
      this.lastError = `Chrome failed to start: ${error.message}`;
      this.logger(this.lastError);
      this.#handleClose();
    });

    const targets = await waitForJson(`http://127.0.0.1:${this.debugPort}/json/list`, 15000);
    const page = targets.find((t) => t.type === "page" && t.webSocketDebuggerUrl) || targets.find((t) => t.webSocketDebuggerUrl);
    if (!page) throw new Error("Chrome started without a debuggable page target");
    this.targetId = page.id;
    await this.#connect(page.webSocketDebuggerUrl);
    await this.#setup();
  }

  async #connect(wsUrl) {
    const ws = new WebSocket(wsUrl);
    await new Promise((resolve, reject) => {
      const timer = setTimeout(() => reject(new Error("CDP websocket open timed out")), 10000);
      ws.addEventListener("open", () => {
        clearTimeout(timer);
        resolve();
      });
      ws.addEventListener("error", () => {
        clearTimeout(timer);
        reject(new Error("CDP websocket failed to open"));
      });
      ws.addEventListener("close", () => {
        clearTimeout(timer);
        reject(new Error("CDP websocket closed before open"));
      });
    });
    const cdp = new CdpConnection(ws);
    this.cdp = cdp;
    cdp.on("Page.screencastFrame", async (params) => {
      if (params.sessionId !== undefined) {
        cdp.send("Page.screencastFrameAck", { sessionId: params.sessionId }).catch(() => {});
      }
      if (typeof params.data === "string") {
        try {
          const jpeg = Buffer.from(params.data, "base64");
          if (jpeg.length > 2) this.onFrame?.(jpeg, params.metadata || {});
        } catch {
          /* ignore malformed frame */
        }
      }
    });
    cdp.on("Page.frameNavigated", (params) => {
      if (!params.frame?.parentId && params.frame?.url) this.pageUrl = params.frame.url;
    });
    ws.addEventListener("close", () => this.#handleClose());
  }

  async #fitWindow() {
    try {
      const win = await this.cdp.send("Browser.getWindowForTarget", this.targetId ? { targetId: this.targetId } : {}, 5000);
      const measured = await this.cdp.send("Runtime.evaluate", {
        expression: "JSON.stringify({dw: Math.max(0, outerWidth - innerWidth), dh: Math.max(0, outerHeight - innerHeight)})",
        returnByValue: true,
      }, 5000);
      const dims = JSON.parse(measured?.result?.value || "{}");
      if (win?.windowId !== undefined && (dims.dw > 0 || dims.dh > 0)) {
        // Headless new reserves browser chrome inside --window-size; sync native viewport with the target size
        // before starting the screencast so frames are exactly width x height even after profile restores.
        await this.cdp.send("Browser.setWindowBounds", {
          windowId: win.windowId,
          bounds: { width: this.width + dims.dw, height: this.height + dims.dh },
        }, 5000);
        await sleep(200);
      }
    } catch {
      /* best effort: device metrics override still applies to screenshots */
    }
  }

  async #setup() {
    const cdp = this.cdp;
    await cdp.send("Page.enable");
    await cdp.send("Runtime.enable");
    await this.#fitWindow();
    await cdp.send("Emulation.setDeviceMetricsOverride", {
      width: this.width,
      height: this.height,
      deviceScaleFactor: 1,
      mobile: false,
      screenWidth: this.width,
      screenHeight: this.height,
    });
    await cdp.send("Page.startScreencast", {
      format: "jpeg",
      quality: this.quality,
      maxWidth: this.width,
      maxHeight: this.height,
      everyNthFrame: 2,
    });
    this.ready = true;
  }

  async navigate(url) {
    if (!this.cdp || this.closed) throw new Error("Browser not connected");
    const loaded = this.cdp.once("Page.loadEventFired", 20000).catch(() => null);
    const result = await this.cdp.send("Page.navigate", { url }, 20000);
    if (result?.errorText) throw new Error(`Navigation failed: ${result.errorText}`);
    await loaded;
    await this.waitForDashboard();
    this.pageUrl = url;
  }

  async waitForDashboard(timeoutMs = 15000) {
    const deadline = Date.now() + timeoutMs;
    const expression = "(() => { const app = document.getElementById('app'); if (!app) return false; return app.querySelectorAll('.tile').length > 0; })()";
    while (Date.now() < deadline) {
      if (this.closed || !this.cdp) throw new Error("Browser closed while loading dashboard");
      try {
        const result = await this.cdp.send("Runtime.evaluate", { expression, returnByValue: true }, 3000);
        if (result?.result?.value === true) return;
      } catch {
        /* page may be mid-navigation */
      }
      await sleep(200);
    }
    throw new Error("Dashboard widgets did not render (check dashhubUrl and DashHub screen access)");
  }

  async reload() {
    if (!this.cdp || this.closed) throw new Error("Browser not connected");
    const loaded = this.cdp.once("Page.loadEventFired", 20000).catch(() => null);
    await this.cdp.send("Page.reload", { ignoreCache: false }, 20000);
    await loaded;
    await this.waitForDashboard();
  }

  async touch({ action, x, y }) {
    if (!this.cdp || this.closed) throw new Error("Browser not connected");
    const cx = Math.max(0, Math.min(this.width - 1, Math.round(x)));
    const cy = Math.max(0, Math.min(this.height - 1, Math.round(y)));
    if (action === "tap") {
      await this.#mouse("mousePressed", cx, cy, 1);
      await this.#mouse("mouseReleased", cx, cy, 0);
      return;
    }
    if (action === "down") await this.#mouse("mousePressed", cx, cy, 1);
    else if (action === "move") await this.#mouse("mouseMoved", cx, cy, 1);
    else if (action === "up") await this.#mouse("mouseReleased", cx, cy, 0);
  }

  async #mouse(type, x, y, buttons) {
    await this.cdp.send("Input.dispatchMouseEvent", {
      type,
      x,
      y,
      button: "left",
      buttons,
      clickCount: 1,
      pointerType: "mouse",
    });
  }

  kill(signal = "SIGTERM") {
    const child = this.process;
    if (!child) return;
    try {
      if (child.exitCode === null) {
        if (process.platform !== "win32" && child.pid) {
          try {
            process.kill(-child.pid, signal);
          } catch {
            child.kill(signal);
          }
        } else {
          child.kill(signal);
        }
      }
    } catch {
      /* ignore */
    }
  }

  status() {
    return {
      connected: !!this.cdp && !this.closed && this.ready,
      pageUrl: this.pageUrl,
      chromePath: this.chromePath,
      lastError: this.lastError,
      debugPort: this.debugPort,
    };
  }

  #handleClose() {
    if (this.closed) return;
    this.closed = true;
    this.ready = false;
    try {
      this.cdp?.close();
    } catch {
      /* ignore */
    }
    this.kill();
    this.onClose?.();
  }
}
