import preact from "@preact/preset-vite";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { defineConfig } from "vite";
import { DERIVED, plain } from "./src/core/oklch";

// Chromium 95, the last WebView on Android 5, has neither color-mix() nor relative colours, and Lightning CSS cannot lower one built on a var().
// It also lacks the translate property, and drops a whole rule when one of its selectors uses :has().
const oldColors = {
  postcssPlugin: "old-colors",
  Once(root: any, { AtRule, list }: any) {
    root.walkRules((rule: any) => {
      const has = rule.selectors.filter((s: string) => s.includes(":has("));
      if (!has.length || has.length === rule.selectors.length) return;
      rule.before(rule.clone({ selectors: has }));
      rule.selectors = rule.selectors.filter((s: string) => !s.includes(":has("));
    });
    root.walkRules((rule: any) => {
      if (rule.parent?.type === "atrule" && /keyframes$/.test(rule.parent.name)) return;
      const groups = new Map<string, any[]>();
      rule.each((decl: any) => {
        if (decl.type === "decl" && decl.prop === "translate") {
          const test = "not (translate: 0)";
          const parts = list.space(decl.value);
          const value = decl.value.trim() === "none" ? "none" : `${parts.length > 2 ? "translate3d" : "translate"}(${parts.join(", ")})`;
          groups.set(test, [...(groups.get(test) ?? []), decl.clone({ prop: "transform", value })]);
          return;
        }
        if (decl.type !== "decl" || !decl.value.includes("var(") || !decl.value.match(DERIVED)) return;
        const test = /[a-z]+\(\s*from\s/.test(decl.value) ? "not (color: oklch(from red l c h))" : "not (color: color-mix(in srgb, red, red))";
        // A shorthand resets its longhands, so those written after it follow it: background-clip: text, border-left: 0.
        const longhands = rule.nodes.slice(rule.index(decl) + 1).filter((d: any) => d.type === "decl" && d.prop.replace(/^-webkit-/, "").startsWith(`${decl.prop}-`));
        groups.set(test, [...(groups.get(test) ?? []), decl.clone({ value: plain(decl.value) }), ...longhands.map((d: any) => d.clone())]);
      });
      for (const [params, decls] of [...groups].reverse()) rule.after(new AtRule({ name: "supports", params, nodes: [rule.clone({ nodes: decls })] }));
    });
  },
};

// The server refuses a Host or an Origin that is not its own. Only a request from this dev page gets the server's Origin, so another site still can't post through the proxy.
// The server picks its port on its first run and moves when it is busy, so each request reads the one it saved.
const target = () => {
  try {
    return `http://127.0.0.1:${JSON.parse(readFileSync(resolve(process.env.DASHHUB_DATA || resolve(import.meta.dirname, "../../data"), "settings.json"), "utf8")).port || 47615}`;
  } catch {
    return "http://127.0.0.1:47615";
  }
};
const SERVER = {
  target: target(),
  changeOrigin: true,
  configure: (proxy: any) => {
    const forward = proxy.web;
    proxy.web = (req: any, res: any) => forward(req, res, { target: target() });
    proxy.on("proxyReq", (out: any, req: any) => {
      if (req.headers.origin === `http://${req.headers.host}`) out.setHeader("origin", `http://${out.getHeader("host")}`);
    });
  },
};

// One character past U+00FF makes the browser keep the whole script at two bytes per character, for as long as the page lives.
const oneByteScripts = {
  name: "one-byte-scripts",
  generateBundle(_: unknown, bundle: Record<string, any>) {
    for (const file of Object.values(bundle)) {
      if (file.type !== "chunk") continue;
      const escaped = file.code.replace(/[^\0-\xff]/g, (c: string) => `\\u${c.charCodeAt(0).toString(16).padStart(4, "0")}`);
      // Russian or Japanese texts would only get longer.
      if (escaped.length < file.code.length * 2) file.code = escaped;
    }
  },
};

export default defineConfig({
  plugins: [preact(), oneByteScripts],
  css: { postcss: { plugins: [oldColors] } },
  build: {
    target: "chrome95",
    rollupOptions: { input: { index: resolve(import.meta.dirname, "index.html"), edit: resolve(import.meta.dirname, "edit.html"), setup: resolve(import.meta.dirname, "setup.html"), desktop: resolve(import.meta.dirname, "desktop.html") } },
  },
  server: { fs: { allow: [resolve(import.meta.dirname, "../..")] }, proxy: Object.fromEntries(["/api", "/ext", "/p", "/icons", "/photos", "/sounds/", "/videos/", "^/(app|login|healthz|overlay|old-tablet(\\.apk)?|manifest\\.webmanifest)(\\?|$)", "/overlay/"].map((path) => [path, SERVER])) },
});
