import type { ComponentChildren } from "preact";
import { useEffect, useState } from "preact/hooks";
import { locale, t } from "../core/i18n";
import { Icon } from "../core/icons";
import { checkPort, getNetwork, getSettings, restartAndOpen, saveSettings, type Network, type Settings, type SettingsView } from "../core/server";
import { api, deck, pageIndex, say, type Deck as DeckConfig } from "../core/store";
import { AccessList, useAccess, WebAddress } from "./Access";
import { AndroidCompanion } from "./AndroidCompanion";
import { CastScreens } from "./Cast";
import { mutate, saving, selected } from "./model";
import { Group, Select, Setting, Switch } from "./ui";

type Checks = { automations: number; system: number; focus: number };
type Speed = Checks & { id: "minimal" | "light" | "balanced" | "fast" | "custom"; profile?: string };

// Mirrors CHECKS and CUSTOM_RANGE in server/dashhub/deck.py and the screen's own check in deck/Deck.tsx.
const PRESETS: Speed[] = [
  { id: "minimal", profile: "≈ 5", automations: 3, system: 5, focus: 2 },
  { id: "light", profile: "≈ 2", automations: 1, system: 2, focus: 1 },
  { id: "balanced", profile: "< 1", automations: 0.5, system: 1, focus: 0.25 },
  { id: "fast", profile: "≈ 0.5", automations: 0.25, system: 0.5, focus: 0.1 },
];
const RANGE: Record<keyof Checks, [number, number]> = { automations: [0.1, 60], system: [0.25, 60], focus: [0.05, 60] };

const seconds = (n: number) => `${n.toLocaleString(locale())} s`;
const tick = (s: Checks) => Math.min(Math.max(s.focus * 1.5, 0.25), 3);

function profileTime(s: Speed) {
  if (s.profile) return s.profile.replace(/[\d.]+/, (n) => seconds(Number(n)));
  const guess = tick(s) * 1.5 + s.focus / 2;
  return guess < 1 ? `< ${seconds(1)}` : `≈ ${seconds(Math.round(guess))}`;
}

function load(s: Checks) {
  const busiest = Math.min(s.system, s.automations * 2, s.focus * 4);
  return busiest >= 4 ? 1 : busiest >= 2 ? 2 : busiest >= 1 ? 3 : 4;
}

function Seconds({ field, value, label }: { field: keyof Checks; value: number; label: string }) {
  const save = (input: HTMLInputElement) => {
    const n = Number(input.value.replace(",", "."));
    const [lo, hi] = RANGE[field];
    const next = input.value.trim() && Number.isFinite(n) ? Math.min(Math.max(n, lo), hi) : value;
    input.value = next.toLocaleString(locale());
    if (next !== value) mutate((d) => { d.checks_custom = { ...d.checks_custom, [field]: next }; });
  };
  return (
    <label class="speed-input">
      <input type="text" inputMode="decimal" value={value.toLocaleString(locale())} aria-label={label}
        onChange={(e) => save(e.currentTarget)} onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()} />
      <span aria-hidden="true">s</span>
    </label>
  );
}

export function CheckSpeed() {
  const now = deck.value?.checks ?? "balanced";
  const speeds: Speed[] = [...PRESETS, { ...PRESETS[2], ...deck.value?.checks_custom, id: "custom", profile: undefined }];
  const pick = (s: Speed["id"]) => {
    if (s !== now) mutate((d) => { if (s === "balanced") delete d.checks; else d.checks = s; });
  };
  const row = (label: string, cell: (s: Speed) => ComponentChildren, cls = "") => (
    <tr class={cls}>
      <th scope="row">{t(label)}</th>
      {speeds.map((s) => <td key={s.id} class={now === s.id ? "on" : ""} onClick={() => pick(s.id)}>{cell(s)}</td>)}
    </tr>
  );
  const value = (field: keyof Checks, label: string) =>
    row(label, (s) => (s.id === "custom" && now === "custom" ? <Seconds field={field} value={s[field]} label={t(label)} /> : seconds(s[field])));
  return (
    <Setting id="speed" stack label={t("setup.check_speed")} hint={t(`setup.check_${now}_hint`)} info={t("setup.speed_events")}>
      <table class="speeds" aria-label={t("setup.check_speed")}>
        <thead>
          <tr>
            <td />
            {speeds.map((s) => (
              <th key={s.id} scope="col" class={now === s.id ? "on" : ""}>
                <button type="button" aria-pressed={now === s.id} onClick={() => pick(s.id)}>{t(`setup.check_${s.id}`)}</button>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {row("setup.speed_profile", profileTime, "lead")}
          {row("setup.speed_checked_every", () => null, "group")}
          {value("automations", "setup.speed_automations")}
          {value("focus", "setup.speed_focus")}
          {value("system", "setup.speed_stats")}
          {row("setup.speed_load", (s) => (
            <span class="pips" role="img" aria-label={t("setup.speed_load_of", { n: load(s) })}>
              {[1, 2, 3, 4].map((i) => <i key={i} class={i <= load(s) ? "lit" : ""} />)}
            </span>
          ), "load")}
        </tbody>
      </table>
    </Setting>
  );
}

type Save = (patch: Parameters<typeof saveSettings>[0]) => Promise<boolean>;

function useSettings() {
  const [view, setView] = useState<SettingsView | null>(null);
  useEffect(() => { void getSettings().then(setView); }, []);
  const save: Save = async (patch) => {
    try {
      setView(await saveSettings(patch));
      return true;
    } catch (e) {
      say((e as Error).message);
      return false;
    }
  };
  return { view, save };
}

function Reset() {
  const [confirm, setConfirm] = useState(false);
  const [restoring, setRestoring] = useState(false);
  async function restore() {
    setRestoring(true);
    try {
      const restored = await api<{ deck: DeckConfig }>("POST", "/api/admin/deck/restore");
      pageIndex.value = 0;
      selected.value = null;
      deck.value = restored.deck;
      saving.value = "saved";
      setConfirm(false);
      say(t("editor.default_layout_restored"));
    } catch (e) {
      say((e as Error).message);
    } finally {
      setRestoring(false);
    }
  }
  return (
    <Group title={t("settings.start_over")}>
      <Setting id="setup-again" label={t("setup.run_setup_again")} hint={t("setup.run_setup_again_hint")}>
        <a class="btn" href="/setup?step=apps"><Icon name="star" size={16} />{t("setup.run_setup_again")}</a>
      </Setting>
      <Setting id="restore" label={t("editor.restore_default_layout")} hint={t("editor.restore_default_layout_hint")}>
        {confirm ? (
          <div class="row">
            <button type="button" class="btn" disabled={restoring} onClick={() => setConfirm(false)}>{t("access.cancel")}</button>
            <button type="button" class="btn danger" disabled={restoring || saving.value === "saving"} onClick={() => void restore()}>
              {restoring ? t("editor.restoring_layout") : t("editor.confirm_restore_layout")}
            </button>
          </div>
        ) : (
          <button type="button" class="btn" onClick={() => setConfirm(true)}><Icon name="refresh" size={16} />{t("settings.restore")}</button>
        )}
      </Setting>
    </Group>
  );
}

export function General() {
  const { view, save } = useSettings();
  if (!view) return null;
  const s = view.settings;
  return (
    <>
      <Group>
        <Setting id="language" label={t("setup.language")}>
          <Select label={t("setup.language")} value={s.language}
            options={[
              { value: "auto", label: t("setup.same_as_the_system_lang", { lang: view.languages[view.system_language] ?? view.system_language }) },
              ...Object.entries(view.languages).map(([value, label]) => ({ value, label })),
            ]}
            onChange={(language) => void save({ language })} />
        </Setting>
        <Setting id="keyboard" label={t("setup.screen_keyboard")} hint={t("setup.screen_keyboard_hint")}>
          <Select label={t("setup.screen_keyboard")} value={s.keyboard}
            options={[
              { value: "auto", label: t("setup.keyboard_auto") },
              { value: "azerty", label: "AZERTY", hint: t("setup.keyboard_french") },
              { value: "qwerty", label: "QWERTY", hint: t("setup.keyboard_english") },
              { value: "qwertz", label: "QWERTZ", hint: t("setup.keyboard_german") },
            ]}
            onChange={(keyboard) => void save({ keyboard: keyboard as Settings["keyboard"] })} />
        </Setting>
        {view.managed && (
          <Setting id="autostart" label={t("setup.start_dashhub_when_you_sign_in")} hint={t("settings.autostart_hint")}>
            <Switch checked={s.autostart} label={t("setup.start_dashhub_when_you_sign_in")} onChange={(autostart) => void save({ autostart })} />
          </Setting>
        )}
      </Group>
      <Reset />
    </>
  );
}

function Network({ view, save, children }: { view: SettingsView; save: Save; children: ComponentChildren }) {
  const [net, setNet] = useState<Network | null>(null);
  const [port, setPort] = useState(String(view.settings.port));
  const [portFree, setPortFree] = useState<boolean | null>(null);
  const [busy, setBusy] = useState(false);
  const s = view.settings;
  useEffect(() => { void getNetwork().then(setNet); }, []);
  useEffect(() => {
    if (port === String(view.running.port)) return setPortFree(null);
    const id = setTimeout(() => void checkPort(Number(port) || 0).then((r) => setPortFree(r.free)), 300);
    return () => clearTimeout(id);
  }, [port, view]);
  const apply = async () => {
    setBusy(true);
    try {
      if (await save({ port: Number(port) })) await restartAndOpen("/edit");
    } catch (e) {
      say((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  const changed = Number(port) !== s.port || view.restart;
  return (
    <>
      <Setting id="address" stack label={t("access.address_to_open")}>
        <div class="set-address">
          <img src="/api/admin/qr" width={96} height={96} alt={t("setup.qr_code_of_the_page_address")} />
          <WebAddress view={view} detected={net?.detected} bare />
        </div>
      </Setting>
      {children}
      <details class="advanced set-more" id="set-network">
        <summary><Icon name="chevron-down" size={14} />{t("settings.network")}</summary>
        <Setting id="pc-address" label={t("setup.this_pcs_address")} hint={t("settings.pc_address_hint")}>
          <Select label={t("setup.this_pcs_address")} value={s.pc_ip}
            options={[{ value: "auto", label: t("setup.automatic_ip", { ip: net?.detected ?? view.running.pc_ip }) }, ...(net?.interfaces ?? []).map((i) => ({ value: i.ip, label: i.ip, hint: i.name }))]}
            onChange={(pc_ip) => void save({ pc_ip })} />
        </Setting>
        <Setting id="port" for="conn-port" label={t("setup.port")}
          hint={portFree === false ? <span class="hint warn">{t("setup.another_app_already_uses_this_port_2")}</span> : t("settings.port_hint")}>
          <div class="row">
            <input id="conn-port" inputMode="numeric" value={port} onInput={(e) => setPort(e.currentTarget.value.replace(/\D/g, ""))} />
            <button type="button" class="btn" onClick={() => void checkPort("random").then((r) => setPort(String(r.port)))}>
              <Icon name="star" size={16} />{t("setup.random")}
            </button>
          </div>
        </Setting>
        <div class="row end">
          <button type="button" class={changed ? "btn primary" : "btn"} disabled={busy || portFree === false} onClick={() => void apply()}>
            {busy ? t("setup.restarting") : changed ? t("setup.save_and_restart") : t("setup.restart_the_server")}
          </button>
        </div>
      </details>
    </>
  );
}

export function Devices() {
  const { view, save } = useSettings();
  const live = useAccess(3000);
  if (!view) return null;
  const s = view.settings;
  return (
    <>
      <Group id="screens" title={t("setup.cast_screens")} hint={t("setup.each_screen_can_follow_the_pc")}>
        <CastScreens settings={s} onSave={save} />
      </Group>
      <Group id="browsers" title={t("settings.browsers")} hint={t("settings.browsers_hint")}>
        <Network view={view} save={save}><AccessList settings={s} live={live} onSave={save} bare /></Network>
      </Group>
      <AndroidCompanion />
    </>
  );
}
