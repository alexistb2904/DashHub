import type { Block } from "../../../scripts/developer-docs";
import { DocCodeBlock } from "../docs/DocCodeBlock";
import { DocTable } from "../docs/DocPage";
import { Anchor } from "../ui/Anchor";

const html = (__html: string) => ({ dangerouslySetInnerHTML: { __html } });

/** Shows a page of docs/, turned into blocks at build time. */
export const Blocks = ({ blocks }: { blocks: Block[] }) =>
	blocks.map((block, i) => {
		if ("depth" in block) {
			const Heading = `h${block.depth}` as "h2";
			return (
				<Heading key={i} id={block.id}>
					<span {...html(block.html)} />
					<Anchor id={block.id} />
				</Heading>
			);
		}
		if ("code" in block)
			return (
				<DocCodeBlock key={i} language={block.language} html={block.html}>
					{block.code}
				</DocCodeBlock>
			);
		if ("head" in block)
			return (
				<DocTable key={i} label={block.label}>
					<thead {...html(block.head)} />
					<tbody {...html(block.body)} />
				</DocTable>
			);
		if ("items" in block) {
			const List = block.start === undefined ? "ul" : "ol";
			return (
				<List key={i} start={block.start}>
					{block.items.map((item, n) => (
						<li key={n}>
							<Blocks blocks={item} />
						</li>
					))}
				</List>
			);
		}
		return <div key={i} {...html(block.html)} />;
	});
