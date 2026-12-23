"use client";

import { createContext, useContext, useMemo, type ReactNode } from "react";
import Markdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

import type { Source } from "@/lib/api";
import { CITE_PREFIX, linkCitations } from "@/lib/citations";
import { threadFor } from "@/lib/threads";

type Props = {
  text: string;
  sources: Source[];
  streaming: boolean;
  active?: string | null; // the label whose thread is drawn; its chips are highlighted
  onCite: (label: string) => void;
};

type CiteInfo = Pick<Props, "sources" | "onCite"> & { active: string | null };

// The links below read the answer's sources through context, so the
// `components` object handed to react-markdown never changes. (A new object
// would make React rebuild every citation button, losing keyboard focus.)
const CiteContext = createContext<CiteInfo>({ sources: [], active: null, onCite: () => {} });

/**
 * A link in the answer. Citations ("#cite:Art. 27") become buttons that open
 * the article; data-label lets the exchange find the chip's margin note, and
 * data-thread colours its stitched border by the article's Part.
 */
function AnswerLink({ href, children }: { href?: string; children?: ReactNode }) {
  const { sources, active, onCite } = useContext(CiteContext);
  if (href?.startsWith(CITE_PREFIX)) {
    const label = decodeURIComponent(href.slice(CITE_PREFIX.length));
    return (
      <button
        type="button"
        className="cite-chip"
        data-label={label}
        data-thread={threadFor(label, sources)}
        data-active={label === active || undefined}
        onClick={() => onCite(label)}
        aria-label={`Read ${label}`}
      >
        {children}
      </button>
    );
  }
  return (
    <a href={href} target="_blank" rel="noreferrer">
      {children}
    </a>
  );
}

const COMPONENTS: Components = { a: AnswerLink };

/** The answer as Markdown, with every [Art. N] drawn as a button that opens the article. */
export function AnswerMarkdown({ text, sources, streaming, active = null, onCite }: Props) {
  const cite = useMemo(() => ({ sources, active, onCite }), [sources, active, onCite]);

  return (
    <CiteContext value={cite}>
      <div className="answer" data-streaming={streaming}>
        <Markdown remarkPlugins={[remarkGfm]} components={COMPONENTS}>
          {linkCitations(text, sources)}
        </Markdown>
      </div>
    </CiteContext>
  );
}
