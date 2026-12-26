/** The JSON in the answer of an AI: its code block when there is one, else what sits between the first and the last brace. */
export function jsonIn(answer: string) {
	const blocks = [...answer.matchAll(/```[a-z]*\s*(\{[\s\S]*?\})\s*```/gi)].map((m) => m[1]);
	const best = blocks.sort((a, b) => b.length - a.length)[0];
	return best ?? answer.slice(Math.max(0, answer.indexOf("{")), answer.lastIndexOf("}") + 1);
}

/** The part of a guide written for the AI. What comes before it speaks to the person. */
export const forTheAi = (guide: string) => guide.slice(Math.max(0, guide.indexOf("## For the AI assistant")));
