import { useState } from "preact/hooks";
import { t } from "../../core/i18n";
import { Icon } from "../../core/icons";
import { api } from "../../core/store";
import { DISCORD, MAX_MESSAGE, refreshFeedback } from "./FeedbackInbox";
import { engine } from "./WhatsNew";

export function ReportProblem({ what, facts = [] }: { what: string; facts?: (string | false | null | undefined)[] }) {
	const [busy, setBusy] = useState(false);
	const [sent, setSent] = useState(false);
	const [error, setError] = useState("");
	const text = [`Connection problem: ${what}`, ...facts.filter(Boolean)].join("\n").slice(0, MAX_MESSAGE);
	const send = async () => {
		setBusy(true);
		setError("");
		try {
			await api("POST", "/api/admin/feedback", { text, web: engine() });
			setSent(true);
			void refreshFeedback().catch(() => {});
		} catch (e) {
			setError((e as Error).message);
		} finally {
			setBusy(false);
		}
	};
	if (sent)
		return (
			<p class="hint report-sent" role="status">
				<Icon name="check" size={16} />
				<span>
					{t("updates.suggest_sent")} {t("updates.feedback_privacy")}
				</span>
			</p>
		);
	return (
		<div class="report">
			<pre dir="ltr" tabIndex={0} aria-label={t("updates.report_text")}>
				{text}
			</pre>
			<div class="row wrap">
				<button type="button" class="btn" disabled={busy} onClick={() => void send()}>
					<Icon name="send" size={16} />
					{t("updates.report_send")}
				</button>
				{error && (
					<a class="btn ghost" href={DISCORD} target="_blank" rel="noreferrer">
						<Icon name="discord" size={16} />
						{t("settings.open_discord")}
					</a>
				)}
			</div>
			<span class="hint">{t("updates.report_hint")}</span>
			{error && (
				<span class="hint warn" role="alert">
					{error}
				</span>
			)}
		</div>
	);
}
