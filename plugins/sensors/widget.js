const { html, Icon, state, t, locale, registerWidget } = window.DashHub;

const SYSTEM = {
	cpu: ["cpu_temp", "°C"],
	gpu: ["gpu_temp", "°C"],
	fan: ["fan_rpm", "rpm"],
};

function SensorReading({ w, data }) {
	const current = data ?? state.value;
	const selected = w.sensor || "cpu";
	const system = Object.prototype.hasOwnProperty.call(SYSTEM, selected) && SYSTEM[selected];
	const actual = current.sensors?.items?.[selected];
	const item = system ? { name: t(`sensors.${selected}`), unit: system[1], value: current.system?.[system[0]] } : actual;
	const valid = Number.isFinite(item?.value);
	const value = valid ? new Intl.NumberFormat(locale.value, { maximumFractionDigits: 1 }).format(item.value) : "—";

	return html`<div class="dh-sensor" title=${item?.name ?? t("sensors.unavailable")}>
		<span class="dh-sensor-name"><${Icon} name=${item?.unit === "rpm" ? "activity" : "thermometer"} size=${16} />${item?.name ?? t("sensors.unavailable")}</span>
		<span class="dh-sensor-value" data-fit>${value}${valid && html`<small>${item.unit}</small>`}</span>
	</div>`;
}

registerWidget("sensors.reading", SensorReading);
