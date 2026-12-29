const { html, state, registerWidget, run, Key, Empty, t } = window.DashHub;

// w holds the fields of this widget: w.bar is the one declared in plugin.py.
function Stopwatch({ w }) {
	const s = state.value.live_widget;
	if (!s) return html`<${Empty} icon="clock" title=${t("live_widget.off")} />`;
	const part = Math.min(1, s.seconds / s.target);
	return html`
		<${Key} class="live-widget" active=${s.running} label=${t("live_widget.seconds", { count: s.seconds })} onPress=${() => run(w, "live_widget.toggle")}>
			<span class="live-widget-time">${s.seconds}</span>
			${w.bar !== false && html`<span class="live-widget-bar"><span style=${{ width: `${part * 100}%` }} /></span>`}
		<//>
	`;
}

registerWidget("live_widget.stopwatch", Stopwatch);
