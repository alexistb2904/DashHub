import { useEffect, useRef, useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { say } from "../../core/store";
import { transcribe } from "./assistantState";

const RATE = 16_000;
const MAX_MS = 290_000;

async function samples(recording: Blob) {
	const ctx = new AudioContext();
	try {
		const audio = await ctx.decodeAudioData(await recording.arrayBuffer());
		// The model reads one channel at 16 kHz: rendering offline mixes and resamples.
		const out = new OfflineAudioContext(1, Math.max(1, Math.ceil(audio.duration * RATE)), RATE);
		const source = out.createBufferSource();
		source.buffer = audio;
		source.connect(out.destination);
		source.start();
		return (await out.startRendering()).getChannelData(0);
	} finally {
		void ctx.close();
	}
}

/** Records until `finish`, then hands over what was said. */
export function useDictation(onText: (text: string) => void) {
	const [phase, setPhase] = useState<"idle" | "listening" | "writing">("idle");
	const recorder = useRef<MediaRecorder | null>(null);
	const alive = useRef(true);
	useEffect(
		() => () => {
			alive.current = false;
			const rec = recorder.current;
			if (rec?.state === "recording") rec.stop();
		},
		[]
	);
	const start = async () => {
		if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === "undefined") return say(t(isSecureContext ? "assistant.mic_missing" : "assistant.mic_insecure"));
		let stream: MediaStream;
		try {
			stream = await navigator.mediaDevices.getUserMedia({ audio: true });
		} catch (e) {
			return say(t((e as Error).name === "NotAllowedError" ? "assistant.mic_refused" : "assistant.mic_missing"));
		}
		const parts: Blob[] = [];
		const rec = (recorder.current = new MediaRecorder(stream));
		const limit = window.setTimeout(() => rec.state === "recording" && rec.stop(), MAX_MS);
		rec.ondataavailable = (e) => parts.push(e.data);
		rec.onstop = async () => {
			clearTimeout(limit);
			for (const track of stream.getTracks()) track.stop();
			if (!alive.current) return;
			setPhase("writing");
			try {
				const text = await transcribe(await samples(new Blob(parts, { type: rec.mimeType })));
				if (!alive.current) return;
				if (text) onText(text);
				else say(t("assistant.mic_nothing"));
			} catch (e) {
				say((e as Error).message);
			} finally {
				if (alive.current) setPhase("idle");
			}
		};
		if (!alive.current) return stream.getTracks().forEach((track) => track.stop());
		rec.start();
		setPhase("listening");
	};
	return { phase, start, finish: () => recorder.current?.state === "recording" && recorder.current.stop() };
}
