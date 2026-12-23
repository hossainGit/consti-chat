"use client";

import { Stitch } from "@/components/stitch";
import type { Source } from "@/lib/api";
import { articleNoFor } from "@/lib/citations";
import { partLine, threadFor } from "@/lib/threads";
import { cn } from "@/lib/utils";

type Props = {
  sources: Source[];
  cited: string[]; // labels the answer cites, in order
  active?: string | null; // the label whose citation is being pointed at
  onOpen: (label: string) => void;
  className?: string;
};

/**
 * The margin beside an answer, sewn on with a stitched seam: each cited
 * article as a large number with its heading and Part, then the other
 * passages that were searched, each with a short stitch that measures how
 * closely it matched the question.
 */
export function SourceNotes({ sources, cited, active, onOpen, className }: Props) {
  const byLabel = new Map(sources.map((s) => [s.citation, s]));
  const citedNotes = cited.map((label) => byLabel.get(label) ?? labelOnly(label));
  const others = sources.filter((s) => !cited.includes(s.citation));
  if (citedNotes.length === 0 && others.length === 0) return null;

  return (
    <aside aria-label="Cited articles" className={cn("relative pt-7 lg:pt-1 lg:pl-7", className)}>
      {/* The seam: across the top on narrow screens, down the left side on wide ones. */}
      <Stitch className="absolute top-0 left-0 [--stitch:var(--seam)] lg:hidden" />
      <Stitch vertical className="absolute top-0 left-0 hidden [--stitch:var(--seam)] lg:block" />

      {citedNotes.length > 0 && (
        <ul className="grid gap-x-8 gap-y-6 sm:grid-cols-2 lg:grid-cols-1">
          {citedNotes.map((source) => (
            <li key={source.citation}>
              <CitedNote source={source} sources={sources} active={active === source.citation} onOpen={onOpen} />
            </li>
          ))}
        </ul>
      )}

      {others.length > 0 && (
        <div className={cn(citedNotes.length > 0 && "mt-8")}>
          <p className="text-xs text-muted-foreground">Also searched</p>
          <ul className="mt-1.5">
            {others.map((source) => (
              <li key={source.citation}>
                <SearchedRow source={source} sources={sources} active={active === source.citation} onOpen={onOpen} />
              </li>
            ))}
          </ul>
        </div>
      )}
    </aside>
  );
}

type NoteProps = { source: Source; sources: Source[]; active: boolean; onOpen: (label: string) => void };

/** A cited article: "Art. 33" set large, its heading, and its Part with the Part's thread. */
function CitedNote({ source, sources, active, onOpen }: NoteProps) {
  const label = source.citation;
  const isNumbered = source.article_no !== null && source.article_no !== "Preamble";
  // Articles have a marginal heading; an uploaded file's passage shows how it begins.
  const caption = source.article_no ? source.article_title : passageStart(source.snippet);
  const where = partLine(label, source) ?? uploadLine(source);

  return (
    <button
      type="button"
      onClick={() => onOpen(label)}
      data-note-label={label}
      data-thread={threadFor(label, sources)}
      data-active={active || undefined}
      className="group/note block w-full rounded-sm text-left focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-ring"
    >
      {isNumbered ? (
        <span className="block font-serif text-2xl leading-none lg:text-5xl lg:leading-none">
          <span className="mr-1.5 align-top font-sans text-sm font-semibold">Art.</span>
          {source.article_no}
        </span>
      ) : (
        <span className={cn("block font-serif leading-tight", source.article_no ? "text-2xl" : "text-base")}>
          {source.article_no ? "Preamble" : (source.doc_title ?? label)}
        </span>
      )}
      {caption && caption !== label && (
        <span className="mt-2 line-clamp-3 block text-sm leading-snug decoration-thread decoration-2 underline-offset-4 group-hover/note:underline group-data-[active]/note:underline">
          {caption}
        </span>
      )}
      {where && (
        <span className="mt-1.5 flex items-center gap-2 text-xs text-muted-foreground">
          <Stitch className="w-[22px] shrink-0" />
          {where}
        </span>
      )}
    </button>
  );
}

// One stitch per step: a stitch and its gap take 12px of thread.
const RAMP_WIDTHS = ["w-3", "w-6", "w-9", "w-12", "w-15"];

/**
 * How closely a passage matched, from 1 to 5, compared with everything found
 * for this question (the cited passages too): the closest gets 5, the
 * furthest 1. Raw scores sit close together, so on their own they would give
 * every row about the same length.
 */
function matchStep(source: Source, sources: Source[]) {
  const scores = sources.map((s) => s.score);
  const best = Math.max(...scores);
  const worst = Math.min(...scores);
  if (best - worst < 1e-6) return 5; // all equally close
  return 1 + Math.round(((source.score - worst) / (best - worst)) * 4);
}

/** A passage that was searched but not cited: its label and how closely it matched. */
function SearchedRow({ source, sources, active, onOpen }: NoteProps) {
  const label = source.citation;
  const steps = matchStep(source, sources);
  const title = source.article_title ?? passageStart(source.snippet) ?? label;

  return (
    <button
      type="button"
      onClick={() => onOpen(label)}
      data-note-label={label}
      data-thread={threadFor(label, sources)}
      data-active={active || undefined}
      title={title}
      className="group/note flex w-full items-center gap-3 rounded-sm py-1 text-left text-sm text-muted-foreground transition-colors hover:text-foreground focus-visible:outline-2 focus-visible:outline-ring data-[active]:text-foreground"
    >
      <span className={cn("truncate font-semibold", source.article_no ? "w-[4.25rem] shrink-0" : "min-w-0")}>
        {label}
      </span>
      <Stitch className={cn("shrink-0", RAMP_WIDTHS[steps - 1])} />
      <span className="sr-only">, match {steps} of 5</span>
    </button>
  );
}

/** The snippet without Markdown heading marks ("# Notes ..." -> "Notes ..."). */
function passageStart(snippet: string) {
  return snippet.replace(/^#+\s*/, "").trim() || null;
}

/** "Page 4" under a passage from an uploaded file (its title is shown above). */
function uploadLine(source: Source) {
  if (!source.doc_title || source.article_no) return null;
  return source.page ? `Page ${source.page}` : "Your document";
}

/** A label the answer cites that is not in the sources list (rare). */
function labelOnly(label: string): Source {
  return {
    citation: label,
    article_no: articleNoFor(label, []),
    article_title: null,
    part: null,
    doc_title: null,
    page: null,
    snippet: "",
    score: 0,
  };
}
