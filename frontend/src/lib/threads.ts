import type { Source } from "@/lib/api";

/**
 * Threads: each group of Parts of the Constitution has a colour (see
 * globals.css), so a citation shows at a glance where it comes from.
 * Uploaded documents share one neutral thread, "other".
 */
export type Thread = "foundations" | "rights" | "government" | "courts" | "service" | "change" | "other";

type Part = { numeral: string; name: string; thread: Thread };

// The Parts of the Constitution, in order, with the first article of each.
// Article numbers can carry letters ("7A", "141B"), compared below as (number, letters).
const PARTS: (Part & { from: [number, string] })[] = [
  { numeral: "I", name: "The Republic", thread: "foundations", from: [1, ""] },
  { numeral: "II", name: "Fundamental principles of state policy", thread: "foundations", from: [8, ""] },
  { numeral: "III", name: "Fundamental rights", thread: "rights", from: [26, ""] },
  { numeral: "IV", name: "The executive", thread: "government", from: [48, ""] },
  { numeral: "V", name: "The legislature", thread: "government", from: [65, ""] },
  { numeral: "VI", name: "The judiciary", thread: "courts", from: [94, ""] },
  { numeral: "VII", name: "Elections", thread: "service", from: [118, ""] },
  { numeral: "VIII", name: "The Comptroller and Auditor-General", thread: "service", from: [127, ""] },
  { numeral: "IX", name: "The services of Bangladesh", thread: "service", from: [133, ""] },
  { numeral: "IXA", name: "Emergency provisions", thread: "change", from: [141, "A"] },
  { numeral: "X", name: "Amendment of the Constitution", thread: "change", from: [142, ""] },
  { numeral: "XI", name: "Miscellaneous", thread: "change", from: [143, ""] },
];

/** What each thread stands for, for the key on the first screen. */
export const THREAD_NAMES: { thread: Thread; name: string; parts: string }[] = [
  { thread: "foundations", name: "The Republic and state policy", parts: "Parts I and II" },
  { thread: "rights", name: "Fundamental rights", parts: "Part III" },
  { thread: "government", name: "The executive and Parliament", parts: "Parts IV and V" },
  { thread: "courts", name: "The judiciary", parts: "Part VI" },
  { thread: "service", name: "Elections and public services", parts: "Parts VII to IX" },
  { thread: "change", name: "Emergencies and amendments", parts: "Parts IXA to XI" },
];

/** "141A" -> [141, "A"]; null for anything that isn't an article number. */
function parseArticle(articleNo: string): [number, string] | null {
  const match = articleNo.match(/^(\d+)([A-Z]*)$/);
  return match ? [Number(match[1]), match[2]] : null;
}

function isBefore(a: [number, string], b: [number, string]) {
  return a[0] < b[0] || (a[0] === b[0] && a[1] < b[1]);
}

/** The Part an article belongs to: "33" -> Part III. Null for the Preamble and non-articles. */
export function partOfArticle(articleNo: string | null): Part | null {
  const at = articleNo ? parseArticle(articleNo) : null;
  if (!at) return null;
  let found: Part | null = null;
  for (const part of PARTS) {
    if (isBefore(at, part.from)) break;
    found = part;
  }
  return found;
}

/** The Part named in a source's "Part III - FUNDAMENTAL RIGHTS" heading, if any. */
function partFromHeading(heading: string | null): Part | null {
  const numeral = heading?.match(/^Part ([IVXA]+)\b/)?.[1];
  return PARTS.find((p) => p.numeral === numeral) ?? null;
}

/** The article number behind "Art. 33" (or "Preamble"), when the label is one. */
function articleOfLabel(label: string): string | null {
  if (label === "Preamble") return "Preamble";
  return label.match(/^Art\. (\d+[A-Z]*)$/)?.[1] ?? null;
}

/** The Part a citation belongs to, from its source when we have one, else from its label. */
function partOf(label: string, source?: Source): Part | null {
  return partFromHeading(source?.part ?? null) ?? partOfArticle(source?.article_no ?? articleOfLabel(label));
}

/** The thread colour for a citation label such as "Art. 33" or "Report, p. 4". */
export function threadFor(label: string, sources: Source[]): Thread {
  const source = sources.find((s) => s.citation === label);
  if (label === "Preamble" || source?.article_no === "Preamble") return "foundations";
  return partOf(label, source)?.thread ?? "other";
}

/** "Part III, Fundamental rights" for an article; null for the Preamble and uploads. */
export function partLine(label: string, source?: Source): string | null {
  const part = partOf(label, source);
  return part ? `Part ${part.numeral}, ${part.name}` : null;
}
