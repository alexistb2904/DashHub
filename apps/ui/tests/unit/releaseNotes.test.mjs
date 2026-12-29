import assert from "node:assert/strict";
import { mediaOf, releaseNotes } from "../../src/editor/help/releaseNotes.ts";

const text = (nodes) => nodes.map((n) => n.text ?? text(n.children ?? [])).join("");
const CLIP = "https://github.com/user-attachments/assets/7f4ab901-29c5";

const notes = releaseNotes(`DashHub 9.9.1 adds things. It installs itself: click **Restart to update** in Settings. The app stays at 0.3.

![A desk](https://x.example/desk.webp)

## Highlights

- **🖥️ Widgets on your desktop.** For every monitor.

## What's new

### 👁️ Vision (experimental)
<img width="1920" height="1080" alt="Photos" src="https://x.example/photos.png" />

- **Read a region** from [Network](https://x.example/a).

${CLIP}

[![Watch](https://x.example/thumb.png)](https://video.example/1)

### 🔒 Empty

## What's fixed

- One thing.

## Download

### Windows

![Badge](https://x.example/badge.png)
`);

assert.equal(text(notes.intro[0].children), "DashHub 9.9.1 adds things. The app stays at 0.3.");
assert.deepEqual(notes.cover, [{ src: "https://x.example/desk.webp", alt: "A desk", video: false }]);
assert.equal(text(notes.highlights[0].items[0].children[0].children), "Widgets on your desktop. For every monitor.");
assert.deepEqual(
	notes.sections.map((s) => s.title),
	["Vision (experimental)", "What's fixed"]
);
assert.deepEqual(notes.sections[0].blocks.flatMap(mediaOf), [
	{ src: "https://x.example/photos.png", alt: "Photos", video: false },
	{ src: CLIP, alt: "", video: true },
	{ src: "https://x.example/thumb.png", alt: "Watch", video: false, href: "https://video.example/1" },
]);

const media = (body) => releaseNotes(body).cover;
assert.deepEqual(media('<video controls src="https://x.example/a.mp4"></video>'), [{ src: "https://x.example/a.mp4", alt: "", video: true }]);
assert.deepEqual(
	media("![](https://x.example/a.webm)\n![b](https://x.example/b.png)").map((m) => [m.alt, m.video]),
	[
		["", true],
		["b", false],
	]
);
for (const plain of ["See ![a](https://x.example/a.png)", "https://x.example/page", "[a](https://x.example/a.png)", "![a](javascript:alert(1))", ""])
	assert.deepEqual(media(plain), [], plain);

console.log("release notes ok");
