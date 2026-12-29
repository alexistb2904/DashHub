import { signal } from "@preact/signals";

// Code pasted from someone else reaches only the origins its owner approved, none at first. The browser holds that line, so an
// address the code hides or builds later is refused all the same. The policy comes first, before the code can act.
export const ORIGIN = /^(?:https?|wss?):\/\/[a-z0-9.-]+(?::\d{1,5})?$/i;
const portOf = (u: { port: string; protocol: string }) => u.port || (/^(?:https|wss):$/.test(u.protocol) ? "443" : "80");
// Never DashHub's own server: shared code would read it with the hub's address.
const ownServer = (origin: string) => {
	const u = new URL(origin);
	return portOf(u) === portOf(location) && (u.hostname === location.hostname || /^(?:localhost|127(?:\.\d+){3}|0\.0\.0\.0)$/.test(u.hostname));
};
export const sharedPolicy = (allow?: unknown, locked = false) => {
	const o = (Array.isArray(allow) ? allow : []).filter((x): x is string => typeof x === "string" && ORIGIN.test(x) && !ownServer(x)).join(" ");
	const plus = o ? ` ${o}` : "";
	// Without 'unsafe-inline' for script elements, a javascript: address runs nowhere. In WebKit one would replace the page with a new one, where the lock below never ran.
	const scripts = locked ? `; script-src-elem 'nonce-dashhub'${plus}; script-src-attr 'unsafe-inline'; worker-src 'none'` : "";
	return `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'${plus}${scripts}; style-src 'unsafe-inline'${plus}; img-src data: blob:${plus}; font-src data:${plus}; media-src data: blob:${plus}${o ? `; connect-src ${o}` : ""}">`;
};
// What the browser refused, sent up before the code runs: the owner sees what a shared widget tried to reach.
export const reporter = (up: string) =>
	`<script>(function(){var to=${up},post=to.postMessage.bind(to);addEventListener("securitypolicyviolation",function(e){post({dashhub:"blocked",url:String(e.blockedURI||"")},"*")},true)})()</script>`;
export const blockedBy = signal<Record<string, string[]>>({});

// No policy covers WebRTC, which sends data to any address. Shared code that the owner did not allow to use it runs after this lock.
// 1. The WebRTC constructors of the page are gone for good.
// 2. A frame the code adds is taken out before its page loads, also inside a shadow root: a frame is another page, whose constructors are intact.
//    Every shadow root is watched from its creation, so the declarative kind, which the lock would never see, is switched off wherever HTML is parsed.
// The code may change any built-in afterwards, so the lock keeps its own copies and never looks one up again.
export const RTC_LOCK = `<script>
(function () {
  var W = window,
    D = document,
    O = Object,
    F = Function.prototype,
    U = F.bind.bind(F.call),
    app = U(F.apply),
    def = O.defineProperty,
    desc = O.getOwnPropertyDescriptor,
    none = function () {},
    gone = { value: void 0, writable: false, configurable: false };

  O.getOwnPropertyNames(W)
    .concat(
      "RTCPeerConnection",
      "webkitRTCPeerConnection",
      "mozRTCPeerConnection",
      "RTCDataChannel"
    )
    .forEach(function (k) {
      if (/RTC/.test(k) && (desc(W, k) || { configurable: true }).configurable) {
        def(W, k, { get: none, set: none, configurable: false });
      }
    });

  var qs = U(Document.prototype.querySelector),
    fq = U(DocumentFragment.prototype.querySelector),
    rm = U(Element.prototype.remove),
    MO = MutationObserver,
    watch = U(MO.prototype.observe),
    mk = O.create,
    opt = mk(null),
    rt = Node.prototype.getRootNode
      ? U(Node.prototype.getRootNode)
      : function () {
          return D;
        },
    tg = desc(MutationRecord.prototype, "target"),
    SEL = "iframe,frame,object,embed,fencedframe,portal";

  tg = tg && tg.get
    ? U(tg.get)
    : function (r) {
        return r.target;
      };

  var mo = new MO(function (rs) {
    for (var i = 0, t, p, e; i < rs.length; i++) {
      t = rt(tg(rs[i]));
      if (t !== p) {
        p = t;
        try {
          for (; (e = (t === D ? qs : fq)(t, SEL)); ) rm(e);
        } catch (x) {}
      }
    }

    if (W[0] !== void 0 && (e = qs(D, "*"))) rm(e);
  });

  opt.childList = opt.subtree = true;
  watch(mo, D, opt);

  var E = Element.prototype,
    at = E.attachShadow && U(E.attachShadow);

  if (at) {
    def(E, "attachShadow", {
      value: function (i) {
        var o = mk(null), r;
        o.mode = i.mode;
        o.delegatesFocus = !!i.delegatesFocus;
        if (i.slotAssignment) o.slotAssignment = i.slotAssignment;
        r = at(this, o);
        watch(mo, r, opt);
        return r;
      },
      writable: false,
      configurable: false
    });
  }

  ["createShadowRoot", "webkitCreateShadowRoot"].forEach(function (k) {
    if (k in E) def(E, k, gone);
  });

  var S = String,
    cc = U(S.prototype.charCodeAt),
    cut = U(S.prototype.slice),
    T = "shadowroot",
    tail = "",
    clean = function (s) {
      s = S(s);
      for (var i = 0, j; i + 10 <= s.length; i++) {
        for (j = 0; j < 10 && (cc(s, i + j) | 32) === cc(T, j); j++);
        if (j === 10) s = cut(s, 0, i + 6) + "-" + cut(s, i + 6);
      }
      return s;
    },
    wr = function (f, nl) {
      return function () {
        for (var s = "", i = 0; i < arguments.length; i++) s += S(arguments[i]);
        s = clean(s);
        if (clean(tail + s) !== tail + s) s = "-" + s;
        tail = nl ? "" : cut(tail + s, -9);
        return f(this, s);
      };
    };

  [
    E,
    W.ShadowRoot && ShadowRoot.prototype,
    Document,
    Document.prototype,
    W.DOMParser && DOMParser.prototype
  ].forEach(function (P) {
    P && O.getOwnPropertyNames(P).forEach(function (k) {
      var f = desc(P, k).value;

      if (
        typeof f !== "function" ||
        !/HTML|^write|^parseFromString$/.test(k) ||
        k === "insertAdjacentHTML" ||
        k === "getHTML"
      ) return;

      def(P, k, /^stream/.test(k) ? gone : {
        value: /^write/.test(k)
          ? wr(U(f), k !== "write")
          : function () {
              for (var i = 0; i < arguments.length; i++) {
                if (!i || typeof arguments[i] === "string") {
                  arguments[i] = clean(arguments[i]);
                }
              }
              return app(f, this, arguments);
            },
        writable: false,
        configurable: false
      });
    });
  });

  var ce = Document.prototype.createElement;

  Document.prototype.createElement = function () {
    var e = app(ce, this, arguments);
    try {
      if (e.localName === "script") e.nonce = "dashhub";
    } catch (x) {}
    return e;
  };
})();
</script>`;
export const nonced = (page: string) => page.replace(/<script(?=[\s/>])/gi, "<script nonce=dashhub");
// The attribute keeps its name and loses its value, so no root is made, and a script that names a variable shadowRoot still runs.
export const noDeclarativeRoots = (code: string) => code.replace(/shadowroot(?:mode)?(?=\s*=)/gi, "$&/**/");

// Shared code runs one frame deeper. Its own policy does not stop it from opening an address in its frame, with what it read in
// that address. The policy of the frame around it does: that shell only holds the page and follows the deck's colours.
// The page inherits the shell's policy on top of its own, so both carry the approved origins. Neither names a frame source: a page
// framed from an approved origin would run under no policy at all and reach any address from there.
export const sharedShell = (page: string, colours: string, policy: string) => `<!doctype html>
<html>
  <head>
    ${policy}
    ${reporter("parent")}

    <style>
      :root {
        ${colours}
      }

      html, body {
        margin: 0;
        height: 100%;
        background: transparent;
      }

      iframe {
        display: block;
        width: 100%;
        height: 100%;
        border: 0;
      }
    </style>

    <script>
      addEventListener("message", function (e) {
        var d = e.data;

        if (e.source === parent && d && d.dashhub === "theme") {
          document.documentElement.style.cssText = d.css;
        }
      });
    </script>
  </head>
  <body>
    <iframe
      sandbox="allow-scripts"
      srcdoc="${page.replace(/&/g, "&amp;").replace(/"/g, "&quot;")}"
    ></iframe>
  </body>
</html>`;
