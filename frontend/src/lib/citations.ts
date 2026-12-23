import type { Source } from "@/lib/api";

/** "[label]" not followed by "(": a citation, not a Markdown link "[text](url)". */
const BRACKETED = /\[([^[\]\n]{1,80})\](?!\()/g;
const ARTICLE_LABEL = /^Art\. (\d+[A-Z]*)$/;
export const CITE_PREFIX = "#cite:";

/** Is `label` something the answer cites? Articles and the Preamble always are;
 * other labels ("Some report, p. 4") count once the sources list names them. */
export function isCitation(label: string, sources: Source[]): boolean {
  return (
    label === "Preamble" || ARTICLE_LABEL.test(label) || sources.some((s) => s.citation === label)
  );
}

/** Rewrite "[Art. 27]" as a Markdown link "[Art. 27](#cite:Art.%2027)" so the
 * renderer can draw it as a chip. Works on half-streamed text too. */
export function linkCitations(markdown: string, sources: Source[]): string {
  return markdown.replace(BRACKETED, (match, label: string) =>
    isCitation(label, sources) ? `[${label}](${CITE_PREFIX}${encodeURIComponent(label)})` : match,
  );
}

/** The labels an answer cites, in order, without repeats. */
export function citedLabels(markdown: string, sources: Source[]): string[] {
  const labels = [...markdown.matchAll(BRACKETED)].map((m) => m[1]);
  return [...new Set(labels.filter((label) => isCitation(label, sources)))];
}

/** The article number behind a label: "Art. 2A" -> "2A", "Preamble" -> "Preamble". */
export function articleNoFor(label: string, sources: Source[]): string | null {
  const source = sources.find((s) => s.citation === label);
  if (source) return source.article_no;
  if (label === "Preamble") return "Preamble";
  return label.match(ARTICLE_LABEL)?.[1] ?? null;
}

const SMALL_WORDS = new Set(["a", "an", "and", "as", "at", "by", "for", "in", "of", "on", "or", "the", "to"]);

/** "Part III - FUNDAMENTAL RIGHTS" -> "Part III: Fundamental Rights". */
export function formatPart(part: string | null): string | null {
  if (!part) return null;
  const [number, name] = part.split(" - ");
  if (!name) return part;
  const words = name.toLowerCase().split(/\s+/);
  const titled = words.map((word, i) =>
    i > 0 && SMALL_WORDS.has(word) ? word : word.charAt(0).toUpperCase() + word.slice(1),
  );
  return `${number}: ${titled.join(" ")}`;
}
