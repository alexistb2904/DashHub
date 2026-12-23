import { useEffect, useState } from "react";
import { MIX, SCENES, songAt, type Channel, type Pc } from "../stage";
import { Icon, type IconName } from "./Icon";

type Send = (message: object) => void;

const FRIENDS = [
	["Mika", "#6aa7ff"],
	["Juno", "#7be0b0"],
	["Rafa", "#ffd27a"],
];
const DOCK: [string, IconName][] = [
	["music", "music"],
	["discord", "discord"],
	["mixer", "sliders"],
	["agents", "terminal"],
	["stream", "broadcast"],
	["pc", "folder"],
];

/* One picture per scene, in the order of SCENES. The two waiting scenes share the card of the channel. */
const SHOTS = ["card", "gameplay", "chatting", "card"];
const ALERTS = ["harborlight followed", "lumen_ok subscribed", "tidewalker is raiding with 24"];
const CHAT = [
	["pixelmoth", "that jump was so close"],
	["neonfox", "one more run?"],
	["lumen_ok", "first time here, hi"],
	["quietkeys", "what song is this?"],
	["harborlight", "new headset?"],
	["tidewalker", "back from dinner"],
];
/* The stream's own clock drives what moves in it, so nothing here needs a timer. */
const seconds = (clock: string) => clock.split(":").reduce((sum, part) => sum * 60 + Number(part), 0);

const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
const percent = (v: number) => `${Math.round(v * 100)}%`;

function Window({ name, className, children }: { name: string; className: string; children: React.ReactNode }) {
	return (
		<div className={`win ${className}`}>
			<div className="win-bar">
				<span>{name}</span>
				<i />
				<i />
				<i />
			</div>
			<div className="win-in">{children}</div>
		</div>
	);
}

function Player({ pc, send, live }: { pc: Pc; send: Send; live: boolean }) {
	const [now, setNow] = useState(() => songAt(pc));
	useEffect(() => {
		setNow(songAt(pc));
		if (!live || !pc.playing) return;
		const id = setInterval(() => setNow(songAt(pc)), 500);
		return () => clearInterval(id);
	}, [pc.pos, pc.at, pc.playing, pc.title, live]);
	return (
		<Window name="Music" className={`player${pc.playing ? "" : " paused"}`}>
			<img src={pc.art} width="600" height="600" alt="" />
			<div className="player-side">
				<strong>{pc.title}</strong>
				<span>{pc.artist}</span>
				<div className="seek">
					<b style={{ transform: `scaleX(${Math.min(1, now / pc.dur)})` }} />
				</div>
				<div className="seek-time">
					<span>{clock(now)}</span>
					<span>{clock(pc.dur)}</span>
				</div>
				<div className="player-keys">
					<button type="button" className="pc-key" aria-label="Previous song" onClick={() => send({ run: { do: "media.prev" } })}>
						<Icon name="prev" />
					</button>
					<button type="button" className="pc-key main" onClick={() => send({ run: { do: "media.toggle" } })}>
						<Icon name={pc.playing ? "pause" : "play"} />
						{pc.playing ? "Pause" : "Play"}
					</button>
					<button type="button" className="pc-key" aria-label="Next song" onClick={() => send({ run: { do: "media.next" } })}>
						<Icon name="next" />
					</button>
				</div>
				<small>Next: {pc.next}</small>
			</div>
		</Window>
	);
}

function Voice({ pc, send }: { pc: Pc; send: Send }) {
	return (
		<Window name="Discord, Squad voice" className={`voice${pc.deaf ? " deaf" : ""}`}>
			<ul>
				<li className={pc.muted ? "off" : "talking"}>
					<i style={{ background: "#ff8a7a" }}>N</i>
					Nova (you)
					<Icon name={pc.muted ? "mic-off" : "mic"} />
				</li>
				{FRIENDS.map(([name, color]) => (
					<li key={name}>
						<i style={{ background: color }}>{name[0]}</i>
						{name}
						{name === "Mika" && <Icon name="mic-off" />}
					</li>
				))}
			</ul>
			<div className="voice-keys">
				<button type="button" className="pc-key" aria-pressed={pc.muted} onClick={() => send({ run: { do: "discord.mute" } })}>
					<Icon name={pc.muted ? "mic-off" : "mic"} />
					{pc.muted ? "Unmute" : "Mute"}
				</button>
				<button type="button" className="pc-key" aria-pressed={pc.deaf} onClick={() => send({ run: { do: "discord.deafen" } })}>
					<Icon name={pc.deaf ? "headphones-off" : "headphones"} />
					{pc.deaf ? "Undeafen" : "Deafen"}
				</button>
			</div>
		</Window>
	);
}

function Channel() {
	return (
		<Window name="Discord, #squad" className="room">
			<p>
				<b>Rafa</b> after 9, need to finish this build first
			</p>
			<p>
				<b>Mika</b> I'm in. bringing snacks to voice
			</p>
			<p>
				<b>Juno</b> lobby's open, jump in when you can
			</p>
		</Window>
	);
}

function Mixer({ pc, send }: { pc: Pc; send: Send }) {
	return (
		<Window name="Sonar" className="mix">
			{(Object.keys(MIX) as Channel[]).map((id) => (
				<label key={id}>
					<span>{MIX[id]}</span>
					<input
						type="range"
						min="0"
						max="100"
						value={Math.round(pc.mix[id] * 100)}
						style={{ "--v": percent(pc.mix[id]) } as React.CSSProperties}
						onChange={(e) => send({ set: [`sonar.monitoring.${id}`, { vol: Number(e.target.value) / 100, muted: false }] })}
					/>
					<output>{percent(pc.mix[id])}</output>
				</label>
			))}
		</Window>
	);
}

function Terminal({ pc }: { pc: Pc }) {
	return (
		<Window name="Terminal, storefront" className="term">
			<p>
				<b>claude</b> Checkout retries
			</p>
			<p>Edited retry.ts</p>
			<p>Next: run the checkout tests</p>
			{pc.agent && (
				<p className="ask">
					Claude wants to run
					<br />
					<b>pnpm test --filter checkout</b>
				</p>
			)}
			{pc.agent === "ask" && <p className="wait">Waiting for your answer</p>}
			{(pc.agent === "allow" || pc.agent === "session" || pc.agent === "done") && (
				<>
					<p className="yes">
						<Icon name="check" /> Allowed from the phone
					</p>
					{pc.agent === "done" ? (
						<p className="yes">
							<Icon name="check" /> 42 tests passed
						</p>
					) : (
						<p>Running the tests</p>
					)}
				</>
			)}
			{pc.agent === "deny" && (
				<p className="no">
					<Icon name="close" /> Denied from the phone
				</p>
			)}
		</Window>
	);
}

/* Counts down from the moment the scene goes on, like the timer source of a real stream. */
function Countdown({ from, live }: { from: number; live: boolean }) {
	const [left, setLeft] = useState(from);
	useEffect(() => {
		if (!live) return;
		const id = setInterval(() => setLeft((s) => (s ? s - 1 : from)), 1000);
		return () => clearInterval(id);
	}, [from, live]);
	return <time>{clock(left)}</time>;
}

function Obs({ pc, send, live }: { pc: Pc; send: Send; live: boolean }) {
	const at = seconds(pc.clock);
	const playing = pc.scene === "Gameplay";
	const waiting = pc.scene === "Starting soon" || pc.scene === "Be right back";
	const alert = playing && pc.live && at % 12 < 5 && ALERTS[Math.floor(at / 12) % ALERTS.length];
	const line = Math.floor(at / 4);
	return (
		<Window name="OBS" className="obs">
			<div className="program">
				{SHOTS.map((shot, i) => (
					<img key={SCENES[i]} src={`/home/obs-${shot}.webp`} width="600" height="300" alt="" className={SCENES[i] === pc.scene ? "shot on" : "shot"} />
				))}
				{waiting && (
					<div className="wait-card" key={pc.scene}>
						<strong>{pc.scene}</strong>
						<Countdown from={pc.scene === "Starting soon" ? 292 : 118} live={live} />
					</div>
				)}
				{playing && (
					<div className="cam">
						<img src="/home/obs-cam.webp" width="360" height="270" alt="" />
						<span>nova</span>
					</div>
				)}
				{alert && (
					<p className="alert" key={alert} aria-hidden="true">
						<Icon name="heart" /> {alert}
					</p>
				)}
				{pc.scene === "Just chatting" && (
					<p className="chat" aria-hidden="true">
						{[0, 1, 2].map((n) => {
							const [name, text] = CHAT[(line + n) % CHAT.length];
							return (
								<span key={line + n}>
									<b>{name}</b> {text}
								</span>
							);
						})}
					</p>
				)}
				<p className="song" aria-hidden="true">
					<img src={pc.art} width="600" height="600" alt="" />
					<span>
						<b>{pc.title}</b> {pc.artist}
					</span>
				</p>
				<span className={pc.live ? "on-air" : "on-air off"}>
					{pc.live ? "Live" : "Offline"} {pc.live && pc.scene !== "Starting soon" && <time>{pc.clock}</time>}
				</span>
				{pc.obsMuted && (
					<span className="no-mic">
						<Icon name="mic-off" /> Muted
					</span>
				)}
			</div>
			<div className="obs-keys" role="group" aria-label="OBS scenes">
				{SCENES.map((scene) => (
					<button type="button" key={scene} aria-pressed={scene === pc.scene} onClick={() => send({ run: { do: "obs.scene", scene } })}>
						{scene}
					</button>
				))}
			</div>
		</Window>
	);
}

function Game() {
	return (
		<Window name="Chickenhare" className="game">
			<img src="/home/obs-gameplay.webp" width="600" height="300" alt="" />
		</Window>
	);
}

function House({ pc }: { pc: Pc }) {
	const rows: [IconName, string, string, boolean][] = [
		["lightbulb", "Desk light", pc.lamp ? percent(pc.lamp) : "Off", pc.lamp > 0],
		["window", "Blinds", pc.blinds ? `${percent(pc.blinds)} open` : "Closed", pc.blinds > 0],
		["thermometer", "Heating", `${pc.heat}°`, true],
		[pc.open ? "unlock" : "lock", "Front door", pc.open ? "Unlocked" : "Locked", pc.open],
	];
	return (
		<Window name="Home" className="house">
			{rows.map(([icon, name, value, on]) => (
				<div key={name} className={on ? "on" : undefined}>
					<Icon name={icon} />
					<span>{name}</span>
					<b>{value}</b>
				</div>
			))}
		</Window>
	);
}

function Files() {
	return (
		<Window name="Files" className="files">
			{["Desktop", "Documents", "Music", "Pictures", "Projects", "Videos"].map((name) => (
				<span key={name}>
					<Icon name="folder" />
					{name}
				</span>
			))}
		</Window>
	);
}

function Tasks({ pc }: { pc: Pc }) {
	return (
		<Window name="Task Manager" className="tasks">
			{(
				[
					["CPU", pc.cpu],
					["GPU", pc.gpu],
					["Memory", pc.ram],
				] as const
			).map(([name, value]) => (
				<div key={name}>
					<span>{name}</span>
					<div className="seek">
						<b style={{ transform: `scaleX(${value / 100})` }} />
					</div>
					<span>{Math.round(value)}%</span>
				</div>
			))}
		</Window>
	);
}

/** The PC of the landing page: one window per chapter, moved by the state of the deck beside it. */
export function Desktop({ pc, chapter, send, live }: { pc: Pc; chapter: string; send: Send; live: boolean }) {
	const [power, setPower] = useState<"" | "lock" | "off">("");
	const [flyout, setFlyout] = useState(false);
	const [sound, setSound] = useState([pc.volume, pc.silent]);

	useEffect(() => {
		if (!pc.times) return;
		if (pc.asked === "lock") setPower("lock");
		else if (pc.asked !== "sleep" && pc.asked !== "screen_off") return setPower("");
		else setPower("off");
		const id = setTimeout(() => setPower(""), 6000);
		return () => clearTimeout(id);
	}, [pc.times]);
	useEffect(() => setPower(""), [chapter]);

	if (sound[0] !== pc.volume || sound[1] !== pc.silent) {
		setSound([pc.volume, pc.silent]);
		setFlyout(true);
	}
	useEffect(() => {
		if (!flyout) return;
		const id = setTimeout(() => setFlyout(false), 1800);
		return () => clearTimeout(id);
	}, [flyout, pc.volume, pc.silent]);

	return (
		<div className="pc" role="group" aria-label="A PC that reacts to the deck">
			<div className="pc-screen" data-power={power}>
				<svg className="paper" viewBox="0 0 160 100" preserveAspectRatio="xMidYMid slice" aria-hidden="true">
					<rect x="58" y="-34" width="62" height="62" rx="12" />
					<rect x="126" y="-34" width="62" height="62" rx="12" />
					<rect x="58" y="34" width="62" height="62" rx="12" />
					<rect className="lit" x="126" y="34" width="62" height="62" rx="12" />
					<rect x="-10" y="34" width="62" height="62" rx="12" />
				</svg>
				<div className="pc-stage" key={`${chapter}-${pc.times}`} inert={!!power}>
					{chapter === "music" && <Player pc={pc} send={send} live={live} />}
					{chapter === "discord" && (pc.asked === "open_channel" ? <Channel /> : <Voice pc={pc} send={send} />)}
					{chapter === "mixer" && <Mixer pc={pc} send={send} />}
					{chapter === "agents" && <Terminal pc={pc} />}
					{chapter === "stream" && <Obs pc={pc} send={send} live={live} />}
					{chapter === "pc" && (pc.asked === "game" ? <Game /> : pc.asked === "explorer" ? <Files /> : <Tasks pc={pc} />)}
					{chapter === "home" && <House pc={pc} />}
					{chapter === "colour" && <time>21:34</time>}
				</div>
				<div className="dock" aria-hidden="true">
					<span>
						{DOCK.map(([id, icon]) => (
							<i key={id} className={id === chapter ? "on" : undefined}>
								<Icon name={icon} />
							</i>
						))}
					</span>
					<small>
						<Icon name={pc.silent || !pc.volume ? "volume-off" : "volume"} />
						21:34
					</small>
				</div>
				<div className={`flyout${flyout ? " on" : ""}`} aria-hidden="true">
					<Icon name={pc.silent || !pc.volume ? "volume-off" : "volume"} />
					<div className="seek">
						<b style={{ transform: `scaleX(${pc.silent ? 0 : pc.volume})` }} />
					</div>
					{Math.round(pc.volume * 100)}
				</div>
				{power && (
					<button type="button" className="pc-away" onClick={() => setPower("")}>
						{power === "lock" ? (
							<>
								<Icon name="lock" />
								<time>21:34</time>
								<span>Locked from the phone. Tap to unlock.</span>
							</>
						) : (
							<span>Screen off. Tap to wake it.</span>
						)}
					</button>
				)}
			</div>
		</div>
	);
}
