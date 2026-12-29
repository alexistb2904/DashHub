import assert from "node:assert/strict";
import { test } from "node:test";
import { cleanSvg } from "../server/pictures/svg.ts";

test("a plain icon keeps its drawing, case and gradient references", () => {
	const svg = `<?xml version="1.0"?><svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg"><defs><linearGradient id="g"><stop offset="0" stop-color="#f00"/></linearGradient></defs><path d="M0 0h24v24H0z" fill="url(#g)"/></svg>`;
	const out = cleanSvg(svg)!;
	assert.match(out, /^<svg viewBox="0 0 24 24" xmlns="http:\/\/www.w3.org\/2000\/svg">/);
	assert.match(out, /<linearGradient id="g">/);
	assert.match(out, /fill="url\(#g\)"/);
});

test("scripts, events, links and outside resources are removed", () => {
	const svg = `<svg xmlns="http://www.w3.org/2000/svg" onload="alert(1)">
    <script>alert(2)</script><script><![CDATA[alert(3)]]></script>
    <a href="javascript:alert(4)"><rect width="1" height="1"/></a>
    <foreignObject><iframe src="https://evil.example"></iframe><p>hi</p></foreignObject>
    <image href="https://evil.example/x.png"/>
    <animate attributeName="href" to="javascript:alert(5)"/><set attributeName="onclick" to="alert(6)"/>
    <use href="https://evil.example/s.svg#a"/><use xlink:href="#ok"/>
    <circle r="2" fill="url(https://evil.example/t)" onclick="alert(7)" style="background:url(https://evil.example/u)"/>
    <style>@import url(https://evil.example/c.css); .a{fill:url(https://evil.example/v)}</style><style>.b{fill:red}</style>
  </svg>`;
	const out = cleanSvg(svg)!;
	assert.ok(out);
	for (const bad of ["alert", "evil.example", "javascript", "onload", "onclick", "<script", "<a", "<image", "<foreignObject", "<iframe", "<animate", "<set", "@import", "hi"])
		assert.ok(!out.includes(bad), `${bad} survived: ${out}`);
	assert.match(out, /<use href="#ok"/);
	assert.match(out, /\.b\{fill:red\}/);
});

test("anything that isn't an SVG is refused", () => {
	assert.equal(cleanSvg("<html><body>hello</body></html>"), null);
	assert.equal(cleanSvg("just text"), null);
	assert.equal(cleanSvg(`<script>alert(1)</script>`), null);
	assert.equal(cleanSvg(`<svg xmlns="http://www.w3.org/2000/svg">${"<g/>".repeat(200_000)}</svg>`), null);
});

test("styles that hide an outside link behind escapes are dropped", () => {
	const out = cleanSvg(
		String.raw`<svg xmlns="http://www.w3.org/2000/svg"><style><![CDATA[.a{fill:u\72l(https://evil.example/w)}]]></style><style>.b{fill:red}</style><rect style="fill:u\72l(x)" width="1"/></svg>`
	)!;
	assert.ok(!out.includes("evil") && !out.includes("72l"), out);
	assert.match(out, /\.b\{fill:red\}/);
	assert.match(out, /<rect width="1"/);
});

test("a style can't close itself to slip in a script", () => {
	const out = cleanSvg(`<svg xmlns="http://www.w3.org/2000/svg"><style><![CDATA[.x{}</style><script>alert(1)</script><style>]]></style><rect/></svg>`)!;
	assert.equal(out, `<svg xmlns="http://www.w3.org/2000/svg"><rect></rect></svg>`);
});

test("a style with attributes is checked like any other", () => {
	const out = cleanSvg(
		`<svg xmlns="http://www.w3.org/2000/svg"><style type="text/css">@import url(https://evil.example/c.css);</style><style id="a">.a{fill:image-set("https://evil.example/x.png" 1x)}</style><style type="text/css">.b{fill:red}</style></svg>`
	)!;
	assert.equal(out, `<svg xmlns="http://www.w3.org/2000/svg"><style type="text/css">.b{fill:red}</style></svg>`);
	const nested = cleanSvg(`<svg xmlns="http://www.w3.org/2000/svg"><style><style></style>@import url(https://evil.example/c.css);</style></svg>`);
	assert.ok(!nested?.includes("<style"), String(nested));
});
