type Errors<Name extends string> = Partial<Record<Name, string>>;

/** The name of a field, and its hint read with it, or its error when it has one. */
export const fieldProps = <Name extends string>(errors: Errors<Name>, name: Name) => ({
	name,
	"aria-invalid": !!errors[name],
	"aria-describedby": errors[name] ? `${name}-error` : `${name}-hint`,
});

export function FieldError<Name extends string>({ errors, name }: { errors: Errors<Name>; name: Name }) {
	return errors[name] ? (
		<span id={`${name}-error`} className="error-text" role="alert">
			{errors[name]}
		</span>
	) : null;
}
