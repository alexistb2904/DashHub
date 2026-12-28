import type { ComponentChildren } from "preact";
import { type Block, type Inline, parseInline, parseMarkdown } from "./parseMarkdown";

function spans(nodes: Inline[], links?: boolean): ComponentChildren[] {
	return nodes.map((n, i) => {
		if (n.kind === "text") return n.text;
		if (n.kind === "br") return <br key={i} />;
		if (n.kind === "code") return <code key={i}>{n.text}</code>;
		const inside = spans(n.children, links && n.kind !== "link");
		if (n.kind === "link")
			return links && n.href ? (
				<a key={i} href={n.href} target="_blank" rel="noopener noreferrer">
					{inside}
				</a>
			) : (
				<span key={i}>{inside}</span>
			);
		const Tag = n.kind;
		return <Tag key={i}>{inside}</Tag>;
	});
}

function blocks(nodes: Block[], links?: boolean): ComponentChildren[] {
	return nodes.map((b, i) => {
		if (b.kind === "p") return <p key={i}>{spans(b.children, links)}</p>;
		if (b.kind === "hr") return <hr key={i} />;
		if (b.kind === "quote") return <blockquote key={i}>{blocks(b.children, links)}</blockquote>;
		if (b.kind === "h")
			return (
				<p key={i} role="heading" aria-level={b.level} class={`md-h md-h${b.level}`}>
					{spans(b.children, links)}
				</p>
			);
		if (b.kind === "code")
			return (
				<pre key={i} dir="ltr">
					{b.text}
				</pre>
			);
		if (b.kind === "table")
			return (
				<div key={i} class="md-table" data-noswipe tabIndex={0}>
					<table>
						<thead>
							<tr>
								{b.head.map((c, n) => (
									<th key={n} scope="col" style={{ textAlign: b.align[n] }}>
										{spans(c, links)}
									</th>
								))}
							</tr>
						</thead>
						<tbody>
							{b.rows.map((row, r) => (
								<tr key={r}>
									{row.map((c, n) => (
										<td key={n} style={{ textAlign: b.align[n] }}>
											{spans(c, links)}
										</td>
									))}
								</tr>
							))}
						</tbody>
					</table>
				</div>
			);
		const items = b.items.map((item, n) => {
			const [first, ...rest] = item.children;
			return (
				<li key={n} class={item.done === undefined ? undefined : "md-task"}>
					{item.done !== undefined && <input type="checkbox" checked={item.done} disabled />}
					{first?.kind === "p" ? spans(first.children, links) : first && blocks([first], links)}
					{blocks(rest, links)}
				</li>
			);
		});
		return b.ordered ? (
			<ol key={i} start={b.start}>
				{items}
			</ol>
		) : (
			<ul key={i}>{items}</ul>
		);
	});
}

export const Blocks = ({ nodes, links }: { nodes: Block[]; links?: boolean }) => <>{blocks(nodes, links)}</>;

/** Builds elements, never HTML, so nothing in the text can run. */
export function Markdown({ text, links }: { text: string; links?: boolean }) {
	return <div class="md">{blocks(parseMarkdown(text), links)}</div>;
}

export const Line = ({ text }: { text: string }) => <>{spans(parseInline(text))}</>;
