import { t } from "../../i18n";
import { Form } from "../../link";
import { Icon } from "../ui/Icon";

/** Deletes a listing once its address is typed. The action of the form reads the intent delete. */
export function DeleteListing({ title, text, label, slug, error }: { title: string; text: string; label: string; slug: string; error?: string }) {
	return (
		<section className="danger-zone" style={{ marginTop: 48, maxWidth: 720 }} aria-labelledby="delete-title">
			<h2 id="delete-title">{title}</h2>
			<p>{text}</p>
			<Form method="post">
				<label className="sr" htmlFor="confirm">
					{label}
				</label>
				<input id="confirm" type="text" name="confirm" placeholder={t("store.type_to_confirm_2", slug)} autoComplete="off" aria-invalid={!!error} />
				<button className="btn danger" name="intent" value="delete">
					<Icon name="trash" size={18} />
					{t("store.delete")}
				</button>
			</Form>
			{error && (
				<p className="error-text" role="alert">
					{error}
				</p>
			)}
		</section>
	);
}
