const { html, Icon, live: state = window.DashHub.state, t, locale, registerWidget } = window.DashHub;

const SYSTEM = {
  cpu: ["cpu_temp", "°C"],
  gpu: ["gpu_temp", "°C"],
  fan: ["fan_rpm", "rpm"],
};
const CPU_SOURCES = {
  win32: ["LibreHardwareMonitor · OpenHardwareMonitor · AIDA64 · HWiNFO", "hub.cpu_temperature_windows_setup"],
  linux: ["hwmon (coretemp / k10temp)", "hub.cpu_temperature_linux_setup"],
  darwin: ["Apple SMC", "hub.cpu_temperature_macos_setup"],
};

function SensorReading({ w, data }) {
  const current = data ?? state.value;
  const selected = w.sensor || "cpu";
  const system = Object.prototype.hasOwnProperty.call(SYSTEM, selected) && SYSTEM[selected];
  const actual = current.sensors?.items?.[selected];
  const item = system ? { name: t(`sensors.${selected}`), unit: system[1], value: current.system?.[system[0]] } : actual;
  const valid = Number.isFinite(item?.value);
  const missingCpu = !valid && selected === "cpu";
  const value = valid ? new Intl.NumberFormat(locale(), { maximumFractionDigits: 1 }).format(item.value) : missingCpu ? t("hub.cpu_temperature_unavailable") : "—";
  const setup = missingCpu && CPU_SOURCES[current.system?.platform];
  const hint = setup ? t(setup[1]) : (item?.name ?? t("sensors.unavailable"));

  if (setup) {
    return html`<div class="cpu-temperature-empty" title=${hint}>
			<span class="cpu-temperature-name">${item.name}</span>
			<span class="cpu-temperature-status"><${Icon} name="alert" size=${14} /><strong>${value}</strong></span>
			<span class="cpu-temperature-sources">${setup[0]}</span>
		</div>`;
  }

  return html`<div class="dh-sensor" title=${hint}>
		<span class="dh-sensor-name"><${Icon} name=${item?.unit === "rpm" ? "activity" : "thermometer"} size=${16} />${item?.name ?? t("sensors.unavailable")}</span>
		<span class="dh-sensor-value" data-fit>${value}${valid && html`<small>${item.unit}</small>`}</span>
	</div>`;
}

registerWidget("sensors.reading", SensorReading);
