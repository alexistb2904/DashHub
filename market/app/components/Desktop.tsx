import { useEffect, useState } from "react";
import { lang, t } from "../i18n";
import { APPS, opened, songAt, type Pc } from "../stage";
import { Icon, type IconName } from "./Icon";

type Send = (message: object) => void;

const FRIENDS = ["Mika", "Juno", "Rafa"];
const Face = ({ n }: { n: number }) => <img src={`/home/avatars/${n}.webp`} width="64" height="64" alt="" />;
const DOCK: [string, IconName][] = [
	["start", "house"],
	["music", "music"],
	["apps", "apps"],
	["home", "lightbulb"],
	["agents", "terminal"],
	["discord", "discord"],
];

/* The phone shows the time of the visitor, so the PC does too. Until the demo runs, both show the time of the picture. */
const timeOf = (at: Date) => at.toLocaleTimeString(lang(), { hour: "2-digit", minute: "2-digit" }).replace(/\s/g, " ");
const START_TIME = new Date(2026, 11, 12, 21, 34);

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
		<Window name={t("home.music")} className={`player${pc.playing ? "" : " paused"}`}>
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
					<button type="button" className="pc-key" aria-label={t("home.previous_song")} onClick={() => send({ run: { do: "media.prev" } })}>
						<Icon name="prev" />
					</button>
					<button type="button" className="pc-key main" onClick={() => send({ run: { do: "media.toggle" } })}>
						<Icon name={pc.playing ? "pause" : "play"} />
						{t(pc.playing ? "home.pause" : "home.play")}
					</button>
					<button type="button" className="pc-key" aria-label={t("home.next_song")} onClick={() => send({ run: { do: "media.next" } })}>
						<Icon name="next" />
					</button>
				</div>
				<small>{t("home.next_is", pc.next)}</small>
			</div>
		</Window>
	);
}

function Voice({ pc, send }: { pc: Pc; send: Send }) {
	return (
		<Window name="Discord, Squad" className={`voice${pc.deaf ? " deaf" : ""}`}>
			<ul>
				<li className={pc.muted ? "off" : "talking"}>
					<Face n={0} />
					{t("home.you")}
					<Icon name={pc.muted ? "mic-off" : "mic"} />
				</li>
				{FRIENDS.map((name, i) => (
					<li key={name}>
						<Face n={i + 1} />
						{name}
						{name === "Mika" && <Icon name="mic-off" />}
					</li>
				))}
			</ul>
			<div className="voice-keys">
				<button type="button" className="pc-key" aria-pressed={pc.muted} onClick={() => send({ run: { do: "discord.mute" } })}>
					<Icon name={pc.muted ? "mic-off" : "mic"} />
					{t(pc.muted ? "home.unmute" : "home.mute")}
				</button>
				<button type="button" className="pc-key" aria-pressed={pc.deaf} onClick={() => send({ run: { do: "discord.deafen" } })}>
					<Icon name={pc.deaf ? "headphones-off" : "headphones"} />
					{t(pc.deaf ? "home.undeafen" : "home.deafen")}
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

function Terminal({ pc }: { pc: Pc }) {
	return (
		<Window name="Terminal, storefront" className="term">
			<p>
				<b>claude</b> Checkout retries
			</p>
			<p>{t("home.term_edited")}</p>
			<p>{t("home.term_next")}</p>
			{pc.agent && (
				<p className="ask">
					{t("home.term_wants")}
					<br />
					<b>pnpm test --filter checkout</b>
				</p>
			)}
			{pc.agent === "ask" && <p className="wait">{t("home.term_waiting")}</p>}
			{(pc.agent === "allow" || pc.agent === "session" || pc.agent === "done") && (
				<>
					<p className="yes">
						<Icon name="check" /> {t("home.term_allowed")}
					</p>
					{pc.agent === "done" ? (
						<p className="yes">
							<Icon name="check" /> {t("home.term_passed")}
						</p>
					) : (
						<p>{t("home.term_running")}</p>
					)}
				</>
			)}
			{pc.agent === "deny" && (
				<p className="no">
					<Icon name="close" /> {t("home.term_denied")}
				</p>
			)}
		</Window>
	);
}

/* Counts down from the moment the scene goes on, like the timer source of a real stream. */
/* An app fills its window with its icon while it starts, a game with its picture. */
function Opened({ app }: { app: string }) {
	const name = APPS[app];
	return (
		<Window name={name} className={app === "elden-ring.webp" ? "opened game" : "opened"}>
			{app === "elden-ring.webp" ? <img src="/home/elden-ring.webp" width="992" height="620" alt="" /> : <img src={`/home/logos/${app}`} width="96" height="96" alt="" />}
			<strong>{name}</strong>
		</Window>
	);
}

function House({ pc }: { pc: Pc }) {
	const rows: [IconName, string, string, boolean][] = [
		["lightbulb", t("home.desk_light"), pc.lamp ? percent(pc.lamp) : t("home.off"), pc.lamp > 0],
		["window", t("home.blinds"), pc.blinds ? percent(pc.blinds) : t("home.closed"), pc.blinds > 0],
		["thermometer", t("home.heating"), `${pc.heat}°`, true],
		[pc.open ? "unlock" : "lock", t("home.front_door"), t(pc.open ? "home.unlocked" : "home.locked"), pc.open],
	];
	return (
		<Window name="Home Assistant" className="house">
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

/** The PC of the landing page: one window per chapter, moved by the state of the deck beside it. */
export function Desktop({ pc, chapter, send, live, still }: { pc: Pc; chapter: string; send: Send; live: boolean; still: boolean }) {
	const [power, setPower] = useState<"" | "lock" | "off">("");
	const [flyout, setFlyout] = useState(false);
	const [sound, setSound] = useState([pc.volume, pc.silent]);
	const [song, setSong] = useState([pc.title, pc.playing]);
	const [player, setPlayer] = useState(false);
	const [time, setTime] = useState(() => timeOf(START_TIME));

	useEffect(() => {
		if (!live) return;
		const read = () => setTime(timeOf(new Date()));
		read();
		const id = setInterval(read, 5000);
		return () => clearInterval(id);
	}, [live]);

	useEffect(() => {
		if (!pc.times) return;
		if (pc.asked === "lock") setPower("lock");
		else if (pc.asked !== "sleep") return setPower("");
		else setPower("off");
		const id = setTimeout(() => setPower(""), 6000);
		return () => clearTimeout(id);
	}, [pc.times]);
	useEffect(() => setPower(""), [chapter]);
	useEffect(() => setPlayer(false), [chapter, pc.times]);

	if (song[0] !== pc.title || song[1] !== pc.playing) {
		setSong([pc.title, pc.playing]);
		setPlayer(true);
	}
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
		<div className="pc" role="group" aria-label={t("home.pc_label")}>
			<div className="pc-screen" data-power={power}>
				<img className="paper" src="/home/wallpaper.webp" width="1200" height="750" alt="" />
				<div className="pc-stage" key={`${chapter}-${pc.times}`} inert={still || !!power}>
					{chapter === "start" && (player ? <Player pc={pc} send={send} live={live} /> : <Opened app={opened(pc) || "elden-ring.webp"} />)}
					{chapter === "music" && <Player pc={pc} send={send} live={live} />}
					{chapter === "discord" && (pc.asked === "open_channel" ? <Channel /> : <Voice pc={pc} send={send} />)}
					{chapter === "agents" && <Terminal pc={pc} />}
					{chapter === "apps" && <Opened app={opened(pc) || "spotify.svg"} />}
					{chapter === "home" && <House pc={pc} />}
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
						{time}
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
								<time>{time}</time>
								<span>{t("home.locked_tap")}</span>
							</>
						) : (
							<span>{t("home.asleep_tap")}</span>
						)}
					</button>
				)}
			</div>
		</div>
	);
}
