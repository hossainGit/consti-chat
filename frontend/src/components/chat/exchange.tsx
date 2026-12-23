"use client";

import { useRef, useState, type FocusEvent, type PointerEvent } from "react";

import { AnswerMarkdown } from "@/components/chat/answer-markdown";
import { SourceNotes } from "@/components/chat/source-notes";
import { ErrorNotice } from "@/components/error-notice";
import { CheckIcon, CopyIcon } from "@/components/icons";
import { Stitch } from "@/components/stitch";
import { Button } from "@/components/ui/button";
import { citedLabels } from "@/lib/citations";
import { threadFor } from "@/lib/threads";
import type { Exchange as ExchangeData } from "@/lib/use-chat";

type Props = {
  exchange: ExchangeData;
  onCite: (label: string) => void;
  onRetry: () => void;
};

/** The dashed thread drawn from a citation to its margin note, and which label it belongs to. */
type Thread = { label: string; path: string };

const WIDE = "(min-width: 64rem)"; // the margin sits beside the answer from Tailwind's `lg` up
const HAS_LABEL = "[data-label], [data-note-label]"; // a citation chip, or a margin note

/**
 * One question and its answer, laid out like a page of the Constitution:
 * the question as a heading, the answer as body text, and the cited
 * articles in a margin column (below the answer on narrow screens).
 *
 * While the answer is being written, a stitch is sewn down its left edge.
 * Pointing at a citation (or a margin note) pulls a stitched thread across
 * to the other end, so you can see which note belongs to which citation.
 */
export function Exchange({ exchange, onCite, onRetry }: Props) {
  const { question, answer, sources, status } = exchange;
  const cited = citedLabels(answer, sources);
  const showNotes = sources.length > 0 || (status === "done" && cited.length > 0);
  const sewing = status === "searching" || status === "streaming";

  const articleRef = useRef<HTMLElement>(null);
  const [thread, setThread] = useState<Thread | null>(null);

  /** Draw the thread for the chip or note under the pointer (or keyboard focus). */
  function pull(target: EventTarget) {
    const article = articleRef.current;
    const from = target instanceof Element ? target.closest<HTMLElement>(HAS_LABEL) : null;
    if (!article || !from || !window.matchMedia(WIDE).matches) return;

    const label = from.dataset.label ?? from.dataset.noteLabel ?? "";
    const find = (attr: string) => article.querySelector(`[${attr}="${CSS.escape(label)}"]`);
    const chip = find("data-label"); // the first time the answer cites it
    const note = find("data-note-label");
    if (!chip || !note) return;

    // Coordinates inside the <article>, which the <svg> overlay covers exactly.
    const box = article.getBoundingClientRect();
    const a = chip.getBoundingClientRect();
    const b = note.getBoundingClientRect();
    const x1 = a.right - box.left + 4;
    const y1 = a.top + a.height / 2 - box.top;
    const x2 = b.left - box.left - 6;
    const y2 = b.top + Math.min(b.height / 2, 22) - box.top; // level with the big article number
    const bend = Math.max(24, (x2 - x1) / 2); // a gentle S-curve between the two
    setThread({ label, path: `M${x1} ${y1} C${x1 + bend} ${y1} ${x2 - bend} ${y2} ${x2} ${y2}` });
  }

  /** Let the thread go once the pointer leaves the chip or note it came from. */
  function release(event: PointerEvent | FocusEvent) {
    const from = (event.target as Element).closest(HAS_LABEL);
    if (from && !from.contains(event.relatedTarget as Node | null)) setThread(null);
  }

  return (
    <article
      ref={articleRef}
      onPointerOver={(event) => pull(event.target)}
      onPointerOut={release}
      onFocus={(event) => pull(event.target)}
      onBlur={release}
      className="relative grid border-t py-10 first:border-t-0 first:pt-14 lg:grid-cols-[minmax(0,42rem)_minmax(12rem,1fr)] lg:gap-x-16"
    >
      <h2 className="font-serif text-2xl text-balance lg:col-start-1">{question}</h2>

      {/* 36rem keeps answer lines to about 65-75 characters of 18px Hind. */}
      <div className="relative mt-5 max-w-[36rem] min-w-0 lg:col-start-1 lg:row-start-2">
        {sewing && (
          <Stitch
            vertical
            crawl
            className="absolute top-1.5 -left-3.5 h-[calc(100%-0.75rem)] min-h-16 [--stitch:var(--turmeric)] sm:-left-5 lg:-left-7"
          />
        )}
        {status === "searching" && (
          <p className="text-muted-foreground" role="status">
            Searching the Constitution
          </p>
        )}
        {answer && (
          <AnswerMarkdown
            text={answer}
            sources={sources}
            streaming={status === "streaming"}
            active={thread?.label ?? null}
            onCite={onCite}
          />
        )}
        {status === "stopped" && (
          <p className="mt-3 text-sm text-muted-foreground">
            {answer ? "Stopped before the answer was finished." : "Stopped."}
          </p>
        )}
        {status === "error" && (
          <ErrorNotice message={exchange.error ?? ""} onRetry={onRetry} className="mt-3" />
        )}
        {status === "done" && <AnswerActions answer={answer} info={exchange.info} />}
      </div>

      {showNotes && (
        <SourceNotes
          sources={sources}
          cited={cited}
          active={thread?.label ?? null}
          onOpen={onCite}
          className="mt-9 lg:col-start-2 lg:row-start-2 lg:mt-5"
        />
      )}

      {/* The thread between a citation and its note. Behind the text (-z-10),
          so it seems to pass under the citation it comes out of. */}
      {thread && (
        <svg
          aria-hidden="true"
          data-thread={threadFor(thread.label, sources)}
          className="pointer-events-none absolute inset-0 -z-10 hidden size-full overflow-visible lg:block"
        >
          <path d={thread.path} className="stitch stitch-crawl" />
        </svg>
      )}
    </article>
  );
}

function AnswerActions({ answer, info }: { answer: string; info?: ExchangeData["info"] }) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    await navigator.clipboard.writeText(answer);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }

  return (
    <div className="mt-5 flex items-center gap-3 text-xs text-muted-foreground">
      <Button variant="ghost" size="sm" onClick={copy} className="-ml-2.5 text-muted-foreground">
        {copied ? <CheckIcon /> : <CopyIcon />}
        {copied ? "Copied" : "Copy"}
      </Button>
      {info && (
        <span>
          {info.cached ? "Saved answer" : `Answered in ${(info.latency_ms / 1000).toFixed(1)} s`}
        </span>
      )}
    </div>
  );
}
