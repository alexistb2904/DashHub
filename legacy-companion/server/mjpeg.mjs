export const BOUNDARY = "dashhublegacyframe";

export class MjpegHub {
  constructor({ fps = 12, keepaliveMs = 2500 } = {}) {
    this.fps = Math.max(1, Math.min(30, Number(fps) || 12));
    this.keepaliveMs = Math.max(500, Number(keepaliveMs) || 2500);
    this.clients = new Set();
    this.latest = null;
    this.seq = 0;
    this.lastBroadcast = 0;
    this.boostUntil = 0;
    this.framesPublished = 0;
    this.framesSent = 0;
    this.bytesSent = 0;
    this.lastFrameAt = 0;
    this.keepaliveTimer = setInterval(() => this.#keepalive(), Math.min(1000, this.keepaliveMs));
    this.keepaliveTimer.unref?.();
  }

  stop() {
    if (this.keepaliveTimer) clearInterval(this.keepaliveTimer);
    this.keepaliveTimer = null;
  }

  /** Make the next repaint after a touch bypass the normal fps throttle. */
  boost(ms = 600) {
    this.boostUntil = Math.max(this.boostUntil, performance.now() + ms);
  }

  publish(jpeg) {
    if (!Buffer.isBuffer(jpeg) || jpeg.length === 0) return;
    this.latest = jpeg;
    this.framesPublished++;
    this.lastFrameAt = Date.now();
    const now = performance.now();
    const interval = now < this.boostUntil ? 33 : 1000 / this.fps;
    if (this.clients.size === 0) return;
    if (this.lastBroadcast && now - this.lastBroadcast < interval) return;
    this.lastBroadcast = now;
    this.seq++;
    this.#broadcast(jpeg);
  }

  #keepalive() {
    if (!this.clients.size || !this.latest) return;
    const now = performance.now();
    if (this.lastBroadcast && now - this.lastBroadcast < this.keepaliveMs) return;
    this.lastBroadcast = now;
    this.seq++;
    this.#broadcast(this.latest);
  }

  #writeFrame(client, jpeg) {
    const header = Buffer.from(
      `--${BOUNDARY}\r\nContent-Type: image/jpeg\r\nContent-Length: ${jpeg.length}\r\n\r\n`,
      "ascii",
    );
    const tail = Buffer.from("\r\n", "ascii");
    try {
      client.res.write(header);
      client.res.write(jpeg);
      client.res.write(tail);
      this.framesSent++;
      this.bytesSent += jpeg.length;
    } catch {
      this.#drop(client);
    }
  }

  #broadcast(jpeg) {
    for (const client of this.clients) {
      // Slow tablet: drop the frame instead of queueing seconds of stale frames.
      if (client.res.writableLength > 128 * 1024) continue;
      if (client.res.destroyed || client.res.writableEnded) {
        this.#drop(client);
        continue;
      }
      this.#writeFrame(client, jpeg);
    }
  }

  addClient(req, res, meta = {}) {
    try {
      res.socket?.setNoDelay?.(true);
    } catch {
      /* ignore */
    }
    res.writeHead(200, {
      "Content-Type": `multipart/x-mixed-replace; boundary=${BOUNDARY}`,
      "Cache-Control": "no-store, no-cache, must-revalidate",
      Pragma: "no-cache",
      Connection: "keep-alive",
      "X-Accel-Buffering": "no",
    });
    const client = { res, meta, connectedAt: Date.now(), frames: 0 };
    this.clients.add(client);
    if (this.latest) {
      this.#writeFrame(client, this.latest);
      this.lastBroadcast = performance.now();
    }
    const cleanup = () => this.#drop(client);
    req.on("close", cleanup);
    res.on("close", cleanup);
    res.on("error", cleanup);
    return client;
  }

  #drop(client) {
    if (!this.clients.delete(client)) return;
    try {
      if (!client.res.writableEnded) client.res.end();
    } catch {
      /* already gone */
    }
  }

  closeAll() {
    for (const client of [...this.clients]) this.#drop(client);
  }

  stats() {
    return {
      fps: this.fps,
      viewers: this.clients.size,
      framesPublished: this.framesPublished,
      framesSent: this.framesSent,
      bytesSent: this.bytesSent,
      lastFrameAt: this.lastFrameAt,
      hasFrame: !!this.latest,
      lastFrameBytes: this.latest?.length || 0,
    };
  }
}

export function parseTouch(body, width, height) {
  if (!body || typeof body !== "object") return null;
  const action = String(body.action || "");
  if (!["tap", "down", "move", "up"].includes(action)) return null;
  const x = Number(body.x);
  const y = Number(body.y);
  if (!Number.isFinite(x) || !Number.isFinite(y)) return null;
  return {
    action,
    x: Math.max(0, Math.min(width - 1, Math.round(x))),
    y: Math.max(0, Math.min(height - 1, Math.round(y))),
  };
}
