const SDK = "https://www.gstatic.com/cast/sdk/libs/caf_receiver/v3/cast_receiver_framework.js";
// Inside the page: a picture on the PC would be out of reach when the PC is off, which is when it matters.
const PICTURE = "data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7";
const RENEW_EVERY = 9 * 60_000;

/**
 * A Nest Hub leaves a page that plays nothing after 10 minutes. Home Assistant Cast shows it a picture every 9, and so does this.
 * The page has to do it itself: it took the place of DashCast, the app that loaded it.
 */
export function stayOnCast() {
	if (!navigator.userAgent.includes("CrKey")) return;
	const script = document.createElement("script");
	script.src = SDK;
	script.onload = () => {
		const { framework } = (window as any).cast;
		const receiver = framework.CastReceiverContext.getInstance();
		// The SDK turns touch off on a page without this element.
		const player = document.createElement("cast-media-player");
		player.style.display = "none";
		document.body.append(player);

		const showPicture = () => {
			const request = new framework.messages.LoadRequestData();
			request.requestId = 0;
			request.autoplay = true;
			request.media = new framework.messages.MediaInformation();
			request.media.contentId = PICTURE;
			request.media.contentType = "image/gif";
			request.media.streamType = framework.messages.StreamType.NONE;
			request.media.metadata = new framework.messages.GenericMediaMetadata();
			request.media.metadata.title = "DashHub";
			receiver.getPlayerManager().load(request).catch(console.error);
		};
		receiver.addEventListener(framework.system.EventType.READY, () => {
			showPicture();
			setInterval(showPicture, RENEW_EVERY);
		});

		// Otherwise the SDK closes the page as soon as DashHub quits or the PC shuts down.
		receiver.setLastSenderDisconnectedHandler(() => {});
		const options = new framework.CastReceiverOptions();
		options.disableIdleTimeout = true;
		options.skipPlayersLoad = true;
		receiver.start(options);
	};
	document.head.append(script);
}
