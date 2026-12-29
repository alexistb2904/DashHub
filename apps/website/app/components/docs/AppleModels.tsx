import { APPLE_MODELS } from "../../content/apple";

export const AppleModels = () => (
	<dl className="apple-models">
		{APPLE_MODELS.map(([family, models]) => (
			<div key={family}>
				<dt>{family}</dt>
				<dd>{models.join(", ")}</dd>
			</div>
		))}
	</dl>
);
