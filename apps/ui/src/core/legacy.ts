// Chromium 95 is the last WebView on Android 5. It has no AbortSignal.timeout(), and each page loads a container query polyfill for it.
AbortSignal.timeout ??= (ms: number) => {
	const controller = new AbortController();
	setTimeout(() => controller.abort(new DOMException("The operation timed out.", "TimeoutError")), ms);
	return controller.signal;
};
// Edge 92, still found on Windows PCs that stopped updating, has no Object.hasOwn(), and a theme with a font needs it. structuredClone() came in 98, and the editor copies the deck, plain JSON, with it before each change.
Object.hasOwn ??= (o: object, key: PropertyKey) => Object.prototype.hasOwnProperty.call(o, key);
globalThis.structuredClone ??= (value: any) => (value === undefined ? value : JSON.parse(JSON.stringify(value)));
