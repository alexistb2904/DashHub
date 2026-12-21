import { t } from "../core/i18n";

export function cpuTemperatureSetup(w: { type: string; path?: string; sensor?: string }, platform: unknown) {
	if (w.path === "hwinfo.cpu_temp") return { label: "HWiNFO", sources: ["HWiNFO"], hint: t("hwinfo.setup") };
	if (w.path !== "system.cpu_temp" && !(w.type === "sensors.reading" && (!w.sensor || w.sensor === "cpu"))) return;
	switch (platform) {
		case "win32":
			return {
				label: t("hub.cpu_temperature_external_source"),
				sources: ["LibreHardwareMonitor", "OpenHardwareMonitor", "AIDA64", "HWiNFO"],
				hint: t("hub.cpu_temperature_windows_setup"),
			};
		case "linux":
			return { label: "hwmon", sources: ["hwmon (coretemp / k10temp)"], hint: t("hub.cpu_temperature_linux_setup") };
		case "darwin":
			return { label: "Apple SMC", sources: ["Apple SMC"], hint: t("hub.cpu_temperature_macos_setup") };
	}
}
