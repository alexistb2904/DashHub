import http from "node:http";
import { PairingRateLimiter } from "./auth.mjs";
import { parseTouch } from "./mjpeg.mjs";

const MAX_BODY = 32 * 1024;

function tokenFrom(req, url) {
  const query = url.searchParams.get("token");
  if (query) return query;
  const auth = req.headers.authorization || "";
  if (auth.toLowerCase().startsWith("bearer ")) return auth.slice(7).trim();
  return "";
}

function sendJson(res, status, body) {
  const payload = Buffer.from(JSON.stringify(body));
  res.writeHead(status, {
    "Content-Type": "application/json; charset=utf-8",
    "Content-Length": payload.length,
    "Cache-Control": "no-store",
  });
  res.end(payload);
}

async function readJson(req) {
  const chunks = [];
  let size = 0;
  for await (const chunk of req) {
    size += chunk.length;
    if (size > MAX_BODY) throw Object.assign(new Error("Body too large"), { status: 413 });
    chunks.push(chunk);
  }
  if (!chunks.length) return {};
  try {
    const parsed = JSON.parse(Buffer.concat(chunks).toString("utf8"));
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) throw new Error("Invalid JSON object");
    return parsed;
  } catch {
    throw Object.assign(new Error("Invalid JSON"), { status: 400 });
  }
}

export function createHttpServer({ config, store, hub, service, logger = () => {} }) {
  const limiter = new PairingRateLimiter();
  const server = http.createServer(async (req, res) => {
    const url = new URL(req.url || "/", `http://${req.headers.host || "localhost"}`);
    const path = url.pathname;
    try {
      if (req.method === "GET" && (path === "/health" || path === "/api/health")) {
        return sendJson(res, 200, service.health());
      }

      if (req.method === "POST" && path === "/api/pair") {
        const remote = req.socket.remoteAddress || "unknown";
        if (limiter.blocked(remote)) return sendJson(res, 429, { error: "too_many_attempts" });
        let body;
        try {
          body = await readJson(req);
        } catch (error) {
          return sendJson(res, error.status || 400, { error: "bad_request" });
        }
        const paired = store.pair(body.code, body.name);
        if (!paired) {
          limiter.fail(remote);
          return sendJson(res, 401, { error: "invalid_code" });
        }
        limiter.success(remote);
        logger(`paired device ${paired.name} (${paired.deviceId}) from ${remote}`);
        return sendJson(res, 200, {
          deviceId: paired.deviceId,
          token: paired.token,
          name: paired.name,
          width: config.width,
          height: config.height,
          fps: config.fps,
        });
      }

      if (req.method === "GET" && path === "/stream") {
        const device = store.authenticate(tokenFrom(req, url));
        if (!device) return sendJson(res, 401, { error: "unauthorized" });
        const remote = req.socket.remoteAddress || "unknown";
        logger(`stream viewer ${device.name} from ${remote}`);
        hub.addClient(req, res, { deviceId: device.id, name: device.name, remote });
        return;
      }

      if (req.method === "GET" && path === "/api/frame.jpg") {
        const device = store.authenticate(tokenFrom(req, url));
        if (!device) return sendJson(res, 401, { error: "unauthorized" });
        if (!hub.latest) return sendJson(res, 503, { error: "no_frame_yet" });
        res.writeHead(200, {
          "Content-Type": "image/jpeg",
          "Content-Length": hub.latest.length,
          "Cache-Control": "no-store",
        });
        res.end(hub.latest);
        return;
      }

      if (req.method === "POST" && path === "/api/touch") {
        const device = store.authenticate(tokenFrom(req, url));
        if (!device) return sendJson(res, 401, { error: "unauthorized" });
        if (!config.touchEnabled) return sendJson(res, 403, { error: "touch_disabled" });
        const body = await readJson(req);
        const touch = parseTouch(body, config.width, config.height);
        if (!touch) return sendJson(res, 400, { error: "invalid_touch" });
        await service.touch(touch);
        return sendJson(res, 200, { ok: true });
      }

      if (path === "/") {
        return sendJson(res, 200, {
          service: "dashhub-legacy-renderer",
          endpoints: ["/health", "/api/pair", "/stream", "/api/touch", "/api/frame.jpg"],
        });
      }
      return sendJson(res, 404, { error: "not_found" });
    } catch (error) {
      logger(`request error ${req.method} ${path}: ${error.message}`);
      if (!res.headersSent) {
        sendJson(res, error.status || 500, { error: error.status ? "bad_request" : "internal_error" });
      } else {
        try {
          res.end();
        } catch {
          /* ignore */
        }
      }
    }
  });
  return server;
}
