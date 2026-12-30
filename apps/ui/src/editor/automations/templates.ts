import { t } from "../../core/i18n";
import { plugins, type Action, type PluginInfo } from "../../core/store";
import type { Automation } from "./Triggers";
import type { Cond } from "../logic/Conditions";

// Every action id, field and state path below is checked against the extensions by apps/server/tests/automation/test_automation_templates.py.
// Name and description come from automate.tpl_<id> and automate.tpl_<id>_desc.

export type Category = "macros" | "work" | "developer" | "streaming" | "gaming" | "media" | "home" | "system" | "wellbeing";
type Made = Partial<Automation> & { actions: Action[] };
export type Template = {
	id: string;
	cat: Category;
	kind: "automation" | "sequence";
	icon: string;
	needs?: string[]; // extensions the template needs that its actions and values don't name
	make: () => Made;
};

export const CATEGORIES: { id: Category; icon: string }[] = [
	{ id: "macros", icon: "keyboard" },
	{ id: "work", icon: "calendar" },
	{ id: "developer", icon: "terminal" },
	{ id: "streaming", icon: "broadcast" },
	{ id: "gaming", icon: "gamepad" },
	{ id: "media", icon: "music" },
	{ id: "home", icon: "home" },
	{ id: "system", icon: "cpu" },
	{ id: "wellbeing", icon: "leaf" },
];

type Trigger = Automation["trigger"];
const WEEKDAYS = [1, 2, 3, 4, 5];
const cond = (path: string, op: string, value?: string): Cond => (value === undefined ? { path, op } : { path, op, value });
const at = (time: string, days: number[] = []): Trigger => ({ kind: "time", at: time, days });
const every = (minutes: number): Trigger => ({ kind: "interval", every: minutes });
const watch = (conds: Cond[], hold = 0): Trigger => ({ kind: "when", conds, join: "and", hold });
const changes = (path: string): Trigger => ({ kind: "change", path });
const keys = (combo: string, count = 1): Trigger => ({ kind: "keys", keys: combo, count });
const press = (combo: string): Action => ({ do: "keyboard.hotkey", keys: combo });
// The key of the usual shortcuts, copy and paste included.
const MOD = /Mac/.test(navigator.platform) ? "cmd" : "ctrl";
const only = (...conds: Cond[]) => ({ conds, join: "and" as const });

const ifThen = (c: Cond, then: Action[]): Action => ({ do: "flow.if", branches: [{ join: "and", conds: [c], then }], else: [] });
const notify = (title: string, body = ""): Action => ({ do: "flow.notify", title, body });
const desktop = (title: string, body = "", position = "top-right"): Action => ({ do: "flow.desktop_message", title, body, position, seconds: 6 });
const pcNote = (title: string, body = ""): Action => ({ do: "flow.pc_notify", title, body });
const sound = (name: string): Action => ({ do: "sound.play", speaker: "screens", sound: name });
const wait = (ms: number): Action => ({ do: "flow.delay", ms });
const bright = (percent: number): Action => ({ do: "brightness.set", display: "all", percent });
const volume = (step: number): Action => ({ do: "windows.volume_step", step });
const setVar = (name: string, op: string, value: string): Action => ({ do: "flow.set", name, op, value });
const append = (name: string, by: string, label = "", keep = 100): Action => ({ do: "flow.append", name, by, label, value: "1", keep });
const pauseMusic = () => ifThen(cond("media.playing", "true"), [{ do: "media.toggle" }]);
const playMusic = () => ifThen(cond("media.playing", "false"), [{ do: "media.toggle" }]);
const muteOn = () => ifThen(cond("windows.muted", "false"), [{ do: "windows.mute" }]);
const muteOff = () => ifThen(cond("windows.muted", "true"), [{ do: "windows.mute" }]);

const automation = (id: string, cat: Category, icon: string, make: () => Made, needs?: string[]): Template => ({ id, cat, kind: "automation", icon, make, needs });
const sequence = (id: string, cat: Category, icon: string, actions: () => Action[], needs?: string[]): Template => ({
	id,
	cat,
	kind: "sequence",
	icon,
	make: () => ({ actions: actions() }),
	needs,
});

export const TEMPLATES: Template[] = [
	automation("micshortcut", "macros", "mic-off", () => ({ trigger: keys("f9"), actions: [{ do: "windows.mic_mute" }] })),
	automation("wheelpause", "macros", "mouse", () => ({ trigger: { kind: "click", button: "middle", count: 3 }, actions: [{ do: "media.toggle" }] })),
	automation("autoclick", "macros", "repeat", () => ({
		trigger: keys("ctrl+shift+f8"),
		repeat: { mode: "again", pause: 0.1 },
		tell: { pc: "bottom-right" },
		actions: [{ do: "mouse.click", button: "left" }],
	})),
	automation("holdkey", "macros", "keyboard", () => ({ trigger: keys("f8"), repeat: { mode: "held", pause: 0.05 }, actions: [press("e")] })),
	automation("searchtext", "macros", "search", () => ({
		trigger: keys("ctrl+alt+g"),
		actions: [press(`${MOD}+c`), wait(200), press(`${MOD}+t`), wait(400), press(`${MOD}+v`), press("enter")],
	})),
	automation("signature", "macros", "edit", () => ({ trigger: keys("ctrl+alt+s"), actions: [{ do: "keyboard.text", text: t("automate.tpl_signature_text") }] })),
	automation("daystart", "work", "sun", () => ({ trigger: at("09:00", WEEKDAYS), actions: [bright(80), notify(t("automate.tpl_daystart_note"))] })),
	sequence("workstart", "work", "rocket", () => [bright(80), { do: "mail.check" }, notify(t("automate.tpl_workstart_note"), t("automate.tpl_workstart_body"))]),
	automation("agenda", "work", "calendar", () => ({
		trigger: at("08:45", WEEKDAYS),
		only: only(cond("calendar.today_count", ">", "0")),
		actions: [notify(t("automate.tpl_agenda_note"), t("automate.tpl_agenda_body"))],
	})),
	automation("meetsoon", "work", "bell", () => ({
		trigger: watch([cond("calendar.minutes_to_next", "<=", "5"), cond("calendar.minutes_to_next", ">", "0")]),
		cooldown: 60,
		actions: [desktop(t("automate.tpl_meetsoon_note"), "{calendar.next.title}"), sound("nudge")],
	})),
	automation("meetstart", "work", "group", () => ({
		trigger: watch([cond("calendar.now", "true")]),
		actions: [pauseMusic(), ifThen(cond("windows.mic_muted", "true"), [{ do: "windows.mic_mute" }])],
	})),
	automation("meetend", "work", "music", () => ({ trigger: watch([cond("calendar.now", "false")], 60), actions: [playMusic()] })),
	sequence("meeting", "work", "group", () => [pauseMusic(), volume(-20), notify(t("automate.tpl_meeting_note"))]),
	sequence("presentation", "work", "tv", () => [pauseMusic(), muteOn(), bright(100), notify(t("automate.tpl_presentation_note"))]),
	sequence("presentationoff", "work", "tv", () => [muteOff(), bright(70), notify(t("automate.tpl_presentationoff_note"))]),
	automation("remindpc", "work", "bell", () => ({
		trigger: watch([cond("reminders.due_count", ">", "0")]),
		actions: [desktop("{reminders.next.text}", t("automate.tpl_remindpc_body")), sound("nudge")],
	})),
	sequence("reminder", "work", "timer", () => [{ do: "reminders.snooze_next", minutes: 15 }, notify(t("automate.tpl_reminder"))]),
	sequence("inbox", "work", "send", () => [{ do: "mail.check" }, notify(t("automate.tpl_inbox"), "{mail.unread}")]),
	automation("slackping", "work", "chat", () => ({
		trigger: watch([cond("slack.mentions", ">", "0")]),
		actions: [desktop(t("automate.tpl_slackping_note"), "{slack.recent.0.text}"), sound("message")],
	})),
	automation("duedate", "work", "list", () => ({
		trigger: at("09:00", WEEKDAYS),
		only: only(cond("trello.due_today", ">", "0")),
		actions: [notify(t("automate.tpl_duedate"), "{trello.due_today}")],
	})),
	automation("trellolate", "work", "list", () => ({
		trigger: at("09:05", WEEKDAYS),
		only: only(cond("trello.overdue", ">", "0")),
		actions: [notify(t("automate.tpl_trellolate_note"))],
	})),
	automation("weekly", "work", "flag", () => ({ trigger: at("16:30", [5]), actions: [notify(t("automate.tpl_weekly_note"), t("automate.tpl_weekly_body"))] })),
	automation("lunch", "work", "clock", () => ({ trigger: at("12:30", WEEKDAYS), actions: [pauseMusic(), notify(t("automate.tpl_lunch_note"))] })),
	sequence("dayend", "work", "power", () => [pauseMusic(), notify(t("automate.tpl_dayend_note")), wait(5000), { do: "windows.sleep" }]),

	automation("cifail", "developer", "branch", () => ({
		trigger: watch([cond("github.failing", ">", "0")]),
		actions: [sound("error"), desktop(t("automate.tpl_cifail_note"), t("automate.tpl_cifail_body"))],
	})),
	automation("cifixed", "developer", "check", () => ({
		trigger: watch([cond("github.failing", "false")]),
		only: only(cond("github.connected", "true")),
		actions: [sound("success"), notify(t("automate.tpl_cifixed_note"))],
	})),
	automation("review", "developer", "eye", () => ({
		trigger: watch([cond("github.to_review", ">", "0")]),
		actions: [desktop(t("automate.tpl_review_note"), t("automate.tpl_review_body")), sound("question")],
	})),
	automation("sitedown", "developer", "globe", () => ({
		trigger: watch([cond("websites.down", ">", "0")], 30),
		actions: [pcNote(t("automate.tpl_sitedown_note"), t("automate.tpl_sitedown_body")), sound("alert")],
	})),
	automation("grafanafire", "developer", "grafana", () => ({
		trigger: watch([cond("grafana.firing", ">", "0")]),
		actions: [desktop(t("automate.tpl_grafanafire_note"), "{grafana.alerts.0.name}"), sound("alert")],
	})),
	sequence("health", "developer", "globe", () => [{ do: "websites.check" }, notify(t("automate.tpl_health"), "{websites.up}/{websites.total}")]),
	automation("agentwait", "developer", "bot", () => ({
		trigger: watch([cond("agents.attention", ">", "0")]),
		actions: [desktop(t("automate.tpl_agentwait_note"), t("automate.tpl_agentwait_body")), sound("question")],
	})),
	automation("agentdone", "developer", "bot", () => ({
		trigger: watch([cond("agents.working", "false")]),
		actions: [desktop(t("automate.tpl_agentdone_note"), "", "bottom-right"), sound("complete")],
	})),
	automation("codingtime", "developer", "terminal", () => ({
		trigger: watch([cond("activity.coding_seconds", ">=", "7200")]),
		actions: [notify(t("automate.tpl_codingtime_note"), t("automate.tpl_codingtime_body"))],
	})),
	automation("pushbuild", "developer", "upload", () => ({
		trigger: watch([cond("push.build.value", "==", "failed")]),
		actions: [sound("error"), notify(t("automate.tpl_pushbuild_note"), "{push.build.sub}")],
	})),
	automation("pushdeploy", "developer", "rocket", () => ({
		trigger: changes("push.deploy.value"),
		actions: [notify(t("automate.tpl_pushdeploy_note"), "{push.deploy.sub}")],
	})),
	automation("pushgoal", "developer", "target", () => ({
		trigger: watch([cond("push.visitors.value", ">=", "100")]),
		actions: [sound("levelup"), notify(t("automate.tpl_pushgoal_note"), "{push.visitors.value}")],
	})),
	sequence("hookdoor", "developer", "door", () => [sound("doorbell"), desktop(t("automate.tpl_hookdoor_note"), "", "center"), pauseMusic()], ["push"]),
	sequence("counter", "developer", "plus", () => [setVar("count", "add", "1"), notify(t("automate.tpl_counter_note"), "{vars.count}")]),
	sequence("counterreset", "developer", "undo", () => [setVar("count", "set", "0"), notify(t("automate.tpl_counter_note"), "{vars.count}")]),
	automation("countergoal", "developer", "trophy", () => ({
		trigger: watch([cond("vars.count", ">=", "10")]),
		actions: [sound("levelup"), notify(t("automate.tpl_countergoal_note"))],
	})),

	sequence("golive", "streaming", "rocket", () => [{ do: "obs.stream", mode: "start" }, { do: "obs.record", mode: "start" }, notify(t("automate.tpl_golive_note"))]),
	sequence("endlive", "streaming", "stop", () => [{ do: "obs.stream", mode: "stop" }, { do: "obs.record", mode: "stop" }, notify(t("automate.tpl_endlive_note"))]),
	automation("live", "streaming", "broadcast", () => ({ trigger: watch([cond("obs.streaming", "true")]), actions: [pauseMusic(), notify(t("automate.tpl_live_note"))] })),
	automation("livepc", "streaming", "broadcast", () => ({
		trigger: watch([cond("obs.streaming", "true")]),
		actions: [desktop(t("automate.tpl_live_note")), pcNote(t("automate.tpl_live_note"))],
	})),
	automation("norecord", "streaming", "record", () => ({
		trigger: watch([cond("obs.streaming", "true"), cond("obs.recording", "false")], 60),
		actions: [desktop(t("automate.tpl_norecord_note")), sound("alert")],
	})),
	automation("livemic", "streaming", "mic-off", () => ({
		trigger: watch([cond("obs.streaming", "true"), cond("obs.mic_muted", "true")], 30),
		actions: [desktop(t("automate.tpl_livemic_note")), sound("nudge")],
	})),
	automation("drops", "streaming", "alert", () => ({
		trigger: watch([cond("obs_stats.dropping_now", "true")]),
		cooldown: 300,
		actions: [desktop(t("automate.tpl_drops_note"), t("automate.tpl_drops_body"))],
	})),
	sequence("brb", "streaming", "timer", () => [ifThen(cond("obs.mic_muted", "false"), [{ do: "obs.mic" }]), { do: "twitch.chat", text: t("automate.tpl_brb_chat") }]),
	sequence("back", "streaming", "mic", () => [ifThen(cond("obs.mic_muted", "true"), [{ do: "obs.mic" }]), { do: "twitch.chat", text: t("automate.tpl_back_chat") }]),
	sequence("replay", "streaming", "download", () => [{ do: "obs.save_replay" }, notify(t("automate.tpl_replay_note"))]),
	sequence("clip", "streaming", "scissors", () => [{ do: "twitch.clip" }, { do: "twitch.marker" }, notify(t("automate.tpl_clip_note"))]),
	sequence("signoff", "streaming", "stop", () => [
		{ do: "twitch.chat", text: t("automate.tpl_signoff_chat") },
		wait(8000),
		{ do: "obs.stream", mode: "stop" },
		{ do: "obs.record", mode: "stop" },
	]),
	automation("twitchhello", "streaming", "chat", () => ({
		trigger: watch([cond("twitch.live", "true")]),
		actions: [{ do: "twitch.chat", text: t("automate.tpl_twitchhello_chat") }],
	})),
	automation("twitchalert", "streaming", "twitch", () => ({ trigger: changes("twitch_feed"), actions: [sound("levelup")] })),
	automation("viewers", "streaming", "group", () => ({
		trigger: watch([cond("twitch.viewers", ">=", "50")]),
		only: only(cond("twitch.live", "true")),
		cooldown: 3600,
		actions: [{ do: "twitch.chat", text: t("automate.tpl_viewers_chat") }],
	})),
	automation("ytlive", "streaming", "youtube", () => ({
		trigger: watch([cond("youtube.live", "true")]),
		actions: [pauseMusic(), { do: "youtube.chat", text: t("automate.tpl_twitchhello_chat") }],
	})),
	automation("sbgolive", "streaming", "play", () => ({ trigger: watch([cond("obs.streaming", "true")]), actions: [{ do: "streamerbot.run", action: "" }] })),
	sequence("slgolive", "streaming", "rocket", () => [
		{ do: "streamlabs.stream", mode: "start" },
		{ do: "streamlabs.record", mode: "start" },
		notify(t("automate.tpl_golive_note")),
	]),
	sequence("slendlive", "streaming", "stop", () => [
		{ do: "streamlabs.stream", mode: "stop" },
		{ do: "streamlabs.record", mode: "stop" },
		notify(t("automate.tpl_endlive_note")),
	]),
	automation("sllive", "streaming", "broadcast", () => ({
		trigger: watch([cond("streamlabs.streaming", "true")]),
		actions: [pauseMusic(), notify(t("automate.tpl_live_note"))],
	})),

	automation("gamemode", "gaming", "steam", () => ({ trigger: watch([cond("games.playing", "true")]), actions: [bright(100), pauseMusic()] })),
	automation("gameover", "gaming", "steam", () => ({ trigger: watch([cond("games.playing", "false")], 30), actions: [bright(70)] })),
	automation("anygame", "gaming", "gamepad", () => ({ trigger: watch([cond("activity.category", "==", "gaming")]), actions: [bright(100), pauseMusic()] })),
	sequence("launch", "gaming", "gamepad", () => [pauseMusic(), bright(100), { do: "games.launch", game: "" }]),
	automation("squad", "gaming", "group", () => ({
		trigger: watch([cond("steam.friends_in_game", ">=", "2")]),
		cooldown: 1800,
		actions: [sound("ding"), notify(t("automate.tpl_squad_note"))],
	})),
	automation("playtime", "gaming", "timer", () => ({
		trigger: watch([cond("activity.gaming_seconds", ">=", "10800")]),
		actions: [notify(t("automate.tpl_playtime_note"), t("automate.tpl_playtime_body"))],
	})),
	automation("lategame", "gaming", "moon", () => ({
		trigger: at("01:00"),
		only: only(cond("activity.category", "==", "gaming")),
		actions: [desktop(t("automate.tpl_lategame_note"), t("automate.tpl_lategame_body"), "center")],
	})),
	automation("batterydesk", "gaming", "battery-low", () => ({
		trigger: watch([cond("battery.lowest", ">", "0"), cond("battery.lowest", "<=", "15")], 60),
		cooldown: 1800,
		actions: [desktop(t("automate.tpl_batterydesk_note"), "{battery.list.0.name}", "bottom-right")],
	})),

	automation("topartists", "media", "chart", () => ({
		trigger: changes("media.title"),
		only: only(cond("media.playing", "true"), cond("media.artist", "true")),
		actions: [append("artists", "name", "{media.artist}", 50)],
	})),
	automation("song", "media", "music", () => ({
		trigger: changes("media.title"),
		only: only(cond("media.playing", "true")),
		actions: [notify("{media.title}", "{media.artist}")],
	})),
	automation("songpc", "media", "music", () => ({
		trigger: changes("media.title"),
		only: only(cond("media.playing", "true")),
		actions: [desktop("{media.title}", "{media.artist}", "bottom-left")],
	})),
	sequence("like", "media", "heart", () => [ifThen(cond("spotify.liked", "false"), [{ do: "spotify.like" }]), notify(t("automate.tpl_like_note"), "{spotify.track}")]),
	automation("call", "media", "headphones", () => ({ trigger: watch([cond("discord.channel", "true")]), actions: [pauseMusic()] })),
	sequence("hangup", "media", "phone-off", () => [{ do: "discord.leave" }, playMusic()]),
	sequence("theatre", "media", "film", () => [bright(25), volume(10)]),
	automation("moviedim", "media", "film", () => ({ trigger: watch([cond("jellyfin.playing", "true")]), actions: [bright(25)] })),
	automation("movieend", "media", "film", () => ({ trigger: watch([cond("jellyfin.playing", "false")], 15), actions: [bright(70)] })),

	automation("lightsleft", "home", "lightbulb", () => ({
		trigger: at("23:00"),
		only: only(cond("homeassistant.lights_on", ">", "0")),
		actions: [notify(t("automate.tpl_lightsleft_note"), t("automate.tpl_lightsleft_body"))],
	})),
	sequence("alloff", "home", "power", () => [{ do: "homeassistant.assist", text: t("automate.tpl_alloff_say") }]),
	automation("nobodyhome", "home", "door", () => ({
		trigger: watch([cond("homeassistant.state.zone.home", "==", "0")], 300),
		actions: [{ do: "homeassistant.assist", text: t("automate.tpl_alloff_say") }, { do: "windows.lock" }, { do: "windows.screen_off" }],
	})),
	automation("keylight", "home", "webcam", () => ({ trigger: watch([cond("discord.channel", "true")]), actions: [{ do: "elgato.light", light: "", mode: "on" }] })),
	automation("keylightoff", "home", "webcam", () => ({ trigger: watch([cond("discord.channel", "false")], 10), actions: [{ do: "elgato.light", light: "", mode: "off" }] })),
	automation("callhue", "work", "webcam", () => ({ trigger: watch([cond("meetings.in_call", "true")]), actions: [{ do: "hue.color", light: "", color: "#ff3b30" }] })),
	automation("callstrip", "work", "webcam", () => ({ trigger: watch([cond("meetings.in_call", "true")]), actions: [{ do: "elgato.color", light: "", color: "#ff3b30" }] })),
	automation("moviehue", "home", "lightbulb", () => ({ trigger: watch([cond("jellyfin.playing", "true")]), actions: [{ do: "hue.set_brightness", light: "", percent: 15 }] })),
	sequence("dinner", "home", "megaphone", () => [{ do: "googlehome.broadcast", message: t("automate.tpl_dinner_say") }]),
	automation("printdone", "home", "check", () => ({
		trigger: watch([cond("printers.any_printing", "false")]),
		actions: [sound("complete"), desktop(t("automate.tpl_printdone_note"))],
	})),
	automation("rain", "home", "rain", () => ({
		trigger: at("07:45"),
		only: only(cond("weather.days.0.rain", ">=", "50")),
		actions: [notify(t("automate.tpl_rain_note"), t("automate.tpl_rain_body"))],
	})),
	automation("frost", "home", "snowflake", () => ({
		trigger: at("20:00"),
		only: only(cond("weather.days.1.low", "<=", "0")),
		actions: [notify(t("automate.tpl_frost_note"), t("automate.tpl_frost_body"))],
	})),
	automation("airq", "home", "leaf", () => ({
		trigger: watch([cond("weather.air.eu", ">=", "80")]),
		cooldown: 21600,
		actions: [notify(t("automate.tpl_airq_note"), t("automate.tpl_airq_body"))],
	})),

	automation("night", "system", "moon", () => ({
		trigger: at("23:30"),
		actions: [muteOn(), notify(t("automate.tpl_night_note")), wait(5000), { do: "windows.screen_off" }],
	})),
	automation("sunset", "system", "moon", () => ({ trigger: at("21:30"), actions: [bright(30)] })),
	sequence("daylight", "system", "sun", () => [bright(70)]),
	automation("duskdim", "system", "moon", () => ({ trigger: watch([cond("weather.is_day", "false")]), actions: [bright(40)] })),
	automation("dawn", "system", "sun", () => ({ trigger: watch([cond("weather.is_day", "true")]), actions: [bright(80)] })),
	automation("cpu", "system", "thermometer", () => ({
		trigger: watch([cond("system.cpu", ">", "90")], 30),
		cooldown: 600,
		actions: [notify(t("automate.tpl_cpu_note"), t("automate.tpl_cpu_body"))],
	})),
	automation("ram", "system", "memory", () => ({
		trigger: watch([cond("system.ram", ">", "90")], 30),
		cooldown: 600,
		actions: [notify(t("automate.tpl_ram_note"), t("automate.tpl_ram_body"))],
	})),
	automation("gputemp", "system", "thermometer", () => ({
		trigger: watch([cond("system.gpu_temp", ">", "83")], 30),
		cooldown: 600,
		actions: [desktop(t("automate.tpl_gputemp_note"), "{system.gpu_temp} °C")],
	})),
	automation("diskfull", "system", "disk", () => ({
		trigger: watch([cond("system.disk", ">=", "90")]),
		cooldown: 86400,
		actions: [notify(t("automate.tpl_diskfull_note"))],
	})),
	automation("hog", "system", "cpu", () => ({
		trigger: watch([cond("system.top_cpu.0.cpu", ">", "50")], 60),
		cooldown: 900,
		actions: [notify(t("automate.tpl_hog_note"), t("automate.tpl_hog_body"))],
	})),
	automation("unplugged", "system", "battery", () => ({ trigger: watch([cond("system.on_battery", "true")]), actions: [bright(40)] })),
	automation("lowbatt", "system", "battery", () => ({
		trigger: watch([cond("system.on_battery", "true"), cond("system.pc_battery", "<=", "20")]),
		cooldown: 1800,
		actions: [pcNote(t("automate.tpl_lowbatt_note"), t("automate.tpl_lowbatt_body"))],
	})),
	automation("micwarn", "system", "mic-off", () => ({
		trigger: watch([cond("windows.mic_muted", "true")]),
		actions: [desktop(t("automate.tpl_micwarn_note"), "", "bottom-right")],
	})),
	automation("idle", "system", "walk", () => ({ trigger: watch([cond("activity.status", "==", "idle")]), actions: [pauseMusic(), bright(20)] })),
	automation("idleback", "system", "walk", () => ({ trigger: watch([cond("activity.status", "==", "active")]), actions: [bright(70)] })),
	automation("lockpause", "system", "lock", () => ({
		trigger: watch([cond("activity.status", "==", "locked")]),
		actions: [pauseMusic(), ifThen(cond("discord.mute", "false"), [{ do: "discord.mute" }])],
	})),
	automation("timerdone", "system", "timer", () => ({
		trigger: { kind: "timer", timer: "" },
		actions: [sound("alarm"), desktop(t("automate.tpl_timerdone_note"), "", "center")],
	})),
	sequence("afk", "system", "walk", () => [pauseMusic(), ifThen(cond("windows.mic_muted", "false"), [{ do: "windows.mic_mute" }]), { do: "windows.lock" }]),
	sequence("silence", "system", "mic-off", () => [
		muteOn(),
		ifThen(cond("discord.mute", "false"), [{ do: "discord.mute" }]),
		ifThen(cond("discord.deaf", "false"), [{ do: "discord.deafen" }]),
	]),

	automation("countday", "wellbeing", "chart", () => ({ trigger: keys("ctrl+alt+d"), actions: [append("daily_count", "day", "", 366)] })),
	automation("break", "wellbeing", "timer", () => ({ trigger: every(60), actions: [notify(t("automate.tpl_break_note"), t("automate.tpl_break_body"))] })),
	automation("eyes", "wellbeing", "eye", () => ({ trigger: every(20), actions: [notify(t("automate.tpl_eyes_note"), t("automate.tpl_eyes_body"))] })),
	automation("posture", "wellbeing", "user", () => ({ trigger: every(45), actions: [notify(t("automate.tpl_posture_note"), t("automate.tpl_posture_body"))] })),
	sequence("water", "wellbeing", "water", () => [setVar("water", "add", "1"), notify(t("automate.tpl_water_note"), "{vars.water}/8")]),
	automation("waterremind", "wellbeing", "drop", () => ({
		trigger: every(90),
		only: only(cond("vars.water", "<", "8")),
		actions: [notify(t("automate.tpl_waterremind_note"), "{vars.water}/8")],
	})),
	automation("waterreset", "wellbeing", "drop", () => ({ trigger: at("00:00"), actions: [setVar("water", "set", "0")] })),
	sequence("focus", "wellbeing", "target", () => [{ do: "activity.start_focus" }, notify(t("automate.tpl_focus_note"))]),
	sequence("focusend", "wellbeing", "check", () => [{ do: "activity.end_focus" }, muteOff(), notify(t("automate.tpl_focusend_note"))]),
	automation("focusquiet", "wellbeing", "volume-off", () => ({
		trigger: watch([cond("activity.focus_session", "true")]),
		actions: [muteOn(), notify(t("automate.tpl_focusquiet_note"))],
	})),
	automation("pomodoro", "wellbeing", "timer", () => ({
		trigger: every(25),
		only: only(cond("activity.focus_session", "true")),
		actions: [sound("soft"), notify(t("automate.tpl_pomodoro_note"), t("automate.tpl_pomodoro_body"))],
	})),
	automation("walkbreak", "wellbeing", "walk", () => ({
		trigger: watch([cond("activity.session_seconds", ">=", "5400")]),
		only: only(cond("activity.status", "==", "active")),
		actions: [notify(t("automate.tpl_walkbreak_note"), t("automate.tpl_walkbreak_body"))],
	})),
	automation("screentime", "wellbeing", "monitor", () => ({
		trigger: watch([cond("activity.active_seconds", ">=", "28800")]),
		actions: [notify(t("automate.tpl_screentime_note"))],
	})),
	automation("goal", "wellbeing", "trophy", () => ({ trigger: watch([cond("activity.daily_goal", "true")]), actions: [sound("success"), notify(t("automate.tpl_goal_note"))] })),
	automation("winddown", "wellbeing", "moon", () => ({
		trigger: at("22:30"),
		actions: [bright(30), volume(-20), notify(t("automate.tpl_winddown_note"), t("automate.tpl_winddown_body"))],
	})),
];

function collect(value: unknown, out: Set<string>, key = "") {
	if (typeof value === "string") {
		if (key === "do" || key === "path") out.add(value.split(".")[0]);
		for (const m of value.matchAll(/\{([a-z][\w]*)[.}]/g)) out.add(m[1]);
	} else if (Array.isArray(value)) {
		for (const v of value) collect(v, out);
	} else if (value && typeof value === "object") {
		for (const [k, v] of Object.entries(value)) collect(v, out, k);
	}
}

export function usesOf(tpl: Template): PluginInfo[] {
	const roots = new Set<string>(tpl.needs);
	collect(tpl.make(), roots);
	const byId = new Map(plugins.value.map((p) => [p.id, p]));
	const out = new Map<string, PluginInfo>();
	for (const root of roots) {
		const id = byId.has(root) ? root : root.split("_")[0];
		const p = byId.get(id);
		if (p && (!p.builtin || !p.enabled)) out.set(id, p);
		else if (!p && !["vars", "states", "timer", "run", "loop"].includes(id)) out.set(id, { id, name: id, icon: "puzzle", enabled: false, builtin: false } as PluginInfo);
	}
	return [...out.values()];
}

export const blocking = (uses: PluginInfo[]) => uses.filter((p) => !p.enabled || (p.missing?.length ?? 0) > 0);
