import type { ComponentChildren } from "preact";
import { useState } from "preact/hooks";
import { t } from "../core/i18n";
import { Icon } from "../core/icons";
import type { Profile } from "../core/profiles";
import type { Can } from "../core/server";
import { deck, type Rail, type Side } from "../core/store";
import { Modal, Select, Switch } from "./ui";

/** What the owner sets for any screen, whether it is a Cast device, a browser or the Android companion. */
export type ScreenPrefs = Rail & { name?: string; show?: string; can?: Can; commands?: boolean; patient?: boolean };
export type ScreenKind = "cast" | "browser" | "companion";

const SIDES: Side[] = ["left", "right", "top", "bottom"];
const SIZES = [48, 60, 76, 96];

export function RailPicker({ value, onChange }: { value: Rail; onChange: (rail: Rail) => void }) {
  return (
    <span class="row rail-picker">
      <Select label={t("access.rail_side")} value={value.side ?? "left"}
        options={SIDES.map((v) => ({ value: v, label: t(`access.side_${v}`) }))}
        onChange={(v) => onChange({ ...value, side: v as Side })} />
      <Select label={t("access.rail_size")} value={String(value.size ?? 60)}
        options={SIZES.map((v, i) => ({ value: String(v), label: t(`access.size_${i}`) }))}
        onChange={(v) => onChange({ ...value, size: Number(v) })} />
    </span>
  );
}

type Show = "pc" | "profile" | "pages";
const SHOWS: [Show, string][] = [["pc", "setup.shows_follows_the_pc"], ["profile", "setup.a_profile"], ["pages", "setup.some_pages"]];
const showOf = (show = ""): Show => (show.startsWith("profile:") ? "profile" : show.startsWith("pages:") ? "pages" : "pc");
const idsOf = (show: string) => show.slice(show.indexOf(":") + 1).split(",");

/** One line for a screen's row: what it shows, by name. */
export function showSummary(show = "") {
  const d = deck.value;
  if (showOf(show) === "profile") {
    const profile = d?.profiles?.find((p) => p.id === idsOf(show)[0]);
    if (profile) return t("setup.shows_profile", { name: profile.name });
  }
  if (showOf(show) === "pages") {
    const pages = (d?.pages ?? []).filter((p) => idsOf(show).includes(p.id));
    if (pages.length === 1) return t("setup.shows_page", { name: pages[0].name });
    if (pages.length) return t("setup.shows_n_pages", { n: pages.length });
  }
  return t("setup.shows_follows_the_pc");
}

/** A screen's row: the rights it has, then what it shows. */
export const screenSummary = (screen: ScreenPrefs, kind: ScreenKind) =>
  [kind === "cast" ? t("access.control") : t(screen.can === "control" ? "access.control" : "access.view"), showSummary(screen.show)].join(" · ");

function Option({ title, hint, children }: { title: string; hint: string; children: ComponentChildren }) {
  return (
    <label class="cast-option">
      <span class="cast-step-text"><strong>{title}</strong><span class="hint">{hint}</span></span>
      {children}
    </label>
  );
}

type Props = {
  kind: ScreenKind;
  title: string;
  value: ScreenPrefs;
  /** The live state of this screen, above its settings. */
  status?: ComponentChildren;
  /** Settings only this kind of screen has, under the shared ones. */
  children?: ComponentChildren;
  /** Changes outside the shared settings are waiting to be saved. */
  dirty?: boolean;
  busy?: boolean;
  note?: ComponentChildren;
  removeLabel?: string;
  onSave: (patch: ScreenPrefs) => void;
  onRemove?: () => void;
  onClose: () => void;
};

/** The settings window every screen shares, so a phone, a tablet, a PC browser and a Cast device are set up the same way. */
export function ScreenDialog({ kind, title, value, status, children, dirty, busy, note, removeLabel, onSave, onRemove, onClose }: Props) {
  const profiles = deck.value?.profiles ?? [];
  const pages = deck.value?.pages ?? [];
  const [name, setName] = useState(value.name ?? "");
  const [show, setShow] = useState<Show>(showOf(value.show));
  const [profile, setProfile] = useState(show === "profile" ? idsOf(value.show!)[0] : profiles[0]?.id ?? "");
  const [picked, setPicked] = useState<string[]>(show === "pages" ? idsOf(value.show!) : []);
  const [can, setCan] = useState<Can>(value.can ?? "view");
  const [commands, setCommands] = useState(value.commands !== false);
  const [patient, setPatient] = useState(!!value.patient);
  const [rail, setRail] = useState<Rail>({ side: value.side, size: value.size });
  const [removing, setRemoving] = useState(false);
  const chosen = pages.filter((p) => picked.includes(p.id));
  const shown = show === "profile" && profiles.some((p) => p.id === profile) ? `profile:${profile}`
    : show === "pages" && chosen.length ? `pages:${chosen.map((p) => p.id).join(",")}` : "";
  const ready = show === "pc" || shown !== "";
  const pagesIn = (p: Profile) => (p.pages.length ? pages.filter((x) => p.pages.includes(x.id)) : pages);
  const toggle = (id: string) => setPicked(picked.includes(id) ? picked.filter((x) => x !== id) : [...picked, id]);
  const tidy = (s: ScreenPrefs): ScreenPrefs => ({
    show: s.show ?? "", commands: s.commands !== false, side: s.side, size: s.size,
    ...(kind !== "companion" && { name: s.name?.trim() ?? "" }),
    ...(kind !== "cast" && { can: s.can ?? "view" }),
    ...(kind === "cast" && { patient: !!s.patient }),
  });
  const next = tidy({ name, show: shown, can, commands, patient, ...rail });
  const changed = JSON.stringify(next) !== JSON.stringify(tidy(value));

  return (
    <Modal title={title} class="screen-modal" onClose={onClose} footer={<>
      {removing ? <>
        <span class="hint warn screen-remove-ask" role="alert">{t("settings.screen_remove_confirm")}</span>
        <button type="button" class="btn" disabled={busy} onClick={() => setRemoving(false)}>{t("setup.cancel")}</button>
        <button type="button" class="btn danger" disabled={busy} onClick={onRemove}>{removeLabel}</button>
      </> : <>
        {onRemove && <button type="button" class="btn ghost danger cast-remove" disabled={busy} onClick={() => setRemoving(true)}><Icon name="x" size={16} />{removeLabel}</button>}
        {note}
        <button type="button" class="btn" onClick={onClose}>{t("setup.cancel")}</button>
        <button type="button" class="btn primary" disabled={busy || !ready || !(changed || dirty)} onClick={() => onSave(next)}>{t("editor.save")}</button>
      </>}
    </>}>
      {status}
      {kind !== "companion" && (
        <label class="field screen-name">
          <span class="label">{t("settings.screen_name")}</span>
          <input value={name} maxLength={80} placeholder={t("settings.screen_name_placeholder")} onInput={(e) => setName(e.currentTarget.value)} />
        </label>
      )}
      <section class="cast-part" aria-label={t("setup.what_this_screen_shows")}>
        <span class="label">{t("setup.what_this_screen_shows")}</span>
        <div class="segmented" role="radiogroup" aria-label={t("setup.what_this_screen_shows")}>
          {SHOWS.map(([id, label]) => (
            <button type="button" key={id} role="radio" aria-checked={show === id} class={show === id ? "on" : ""} onClick={() => setShow(id)}>{t(label)}</button>
          ))}
        </div>
        {show === "pc" && <p class="hint">{t("setup.follows_the_pc_hint")}</p>}
        {show === "profile" && (profiles.length ? <>
          <div class="cast-choices" role="radiogroup" aria-label={t("setup.a_profile")}>
            {profiles.map((p) => (
              <button type="button" key={p.id} role="radio" aria-checked={profile === p.id} class={`cast-choice${profile === p.id ? " on" : ""}`} onClick={() => setProfile(p.id)}>
                <Icon name={p.icon} size={18} />
                <span class="cast-choice-text">
                  <strong>{p.name}</strong>
                  <span>{t("setup.pages_list", { pages: pagesIn(p).map((x) => x.name).join(", ") })}</span>
                </span>
                {profile === p.id && <Icon name="check" size={16} />}
              </button>
            ))}
          </div>
          <p class="hint">{t("setup.profile_pages_hint")}</p>
        </> : <p class="hint">{t("setup.no_profile_yet")}</p>)}
        {show === "pages" && <>
          <span class="chips" role="group" aria-label={t("setup.some_pages")}>
            {pages.map((p) => (
              <button type="button" key={p.id} class={`chip${picked.includes(p.id) ? " on" : ""}`} aria-pressed={picked.includes(p.id)} onClick={() => toggle(p.id)}>{p.name}</button>
            ))}
          </span>
          <p class={`hint${chosen.length ? "" : " warn"}`}>{chosen.length ? t("setup.this_screen_shows_n_pages", { n: chosen.length }) : t("setup.pick_at_least_one_page")}</p>
        </>}
      </section>
      <section class="cast-part" aria-label={t("settings.screen_can")}>
        <span class="label">{t("settings.screen_can")}</span>
        {kind === "cast" ? <p class="hint">{t("settings.cast_always_controls")}</p> : <>
          <div class="segmented" role="radiogroup" aria-label={t("settings.screen_can")}>
            {(["view", "control"] as const).map((id) => (
              <button type="button" key={id} role="radio" aria-checked={can === id} class={can === id ? "on" : ""} onClick={() => setCan(id)}>{t(`access.${id}`)}</button>
            ))}
          </div>
          <p class="hint">{t(`access.${can}`)}: {t(`access.${can}_means`)}</p>
        </>}
      </section>
      {kind === "cast" && (
        <Option title={t("setup.dont_interrupt")} hint={t("setup.dont_interrupt_hint")}>
          <Switch checked={patient} label={t("setup.dont_interrupt")} onChange={setPatient} />
        </Option>
      )}
      <Option title={t("access.show_agent_commands")} hint={t("access.show_agent_commands_hint")}>
        <Switch checked={commands} label={t("access.show_agent_commands")} onChange={setCommands} />
      </Option>
      <div class="cast-option">
        <span class="cast-step-text"><strong>{t("access.rail")}</strong><span class="hint">{t("access.rail_hint")}</span></span>
        <RailPicker value={rail} onChange={setRail} />
      </div>
      {children}
    </Modal>
  );
}
