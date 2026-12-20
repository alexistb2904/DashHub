// Chromium 95 is the last WebView on Android 5. It has no AbortSignal.timeout(), and hub.tsx loads a container query polyfill for it.
AbortSignal.timeout ??= (ms: number) => {
	const controller = new AbortController();
	setTimeout(() => controller.abort(new DOMException("The operation timed out.", "TimeoutError")), ms);
	return controller.signal;
};
