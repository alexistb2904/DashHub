const { html, live: state = window.DashHub.state, editing, registerWidget, run, Key, Icon, Empty, t } = window.DashHub;

function Board({ w }) {
  const files = state.value.soundboard_files;
  if (!files) return null;
  const picked = (w.sounds ?? []).map((s) => s.value);
  const list = picked.length ? files.filter((s) => picked.includes(s.name)).sort((a, b) => picked.indexOf(a.name) - picked.indexOf(b.name)) : files;
  if (!list.length) return html`<${Empty} icon="megaphone" title=${t("soundboard.no_sounds")} hint=${t("soundboard.add_sounds_hint")} />`;
  const playing = state.value.soundboard?.playing ?? {};
  return html`
    <div class="sb">
      ${list.map(
        (s) => html`
        <${Key} key=${s.name} class="sb-key" label=${s.label} active=${!!playing[s.name]}
          onPress=${() => !editing.value && run(w, "soundboard.play", { sound: s.name, volume: w.volume ?? 100 })}>
          <${Icon} name=${playing[s.name] ? "stop" : "music"} size=${22} />
          <span class="sb-name">${s.label}</span>
        <//>`
      )}
    </div>`;
}

registerWidget("soundboard.board", Board);
