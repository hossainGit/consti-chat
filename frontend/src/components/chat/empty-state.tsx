"use client";

import { Stitch } from "@/components/stitch";
import { partLine, THREAD_NAMES, threadFor } from "@/lib/threads";

// One starting question from each group of Parts, with the article that answers it.
const STARTERS = [
  { question: "Can the police detain someone without telling them why?", article: "Art. 33" },
  { question: "What does the Constitution say about the national language?", article: "Art. 3" },
  { question: "How long is the President’s term of office?", article: "Art. 50" },
  { question: "Who appoints the Chief Justice?", article: "Art. 95" },
  { question: "Who runs elections to Parliament?", article: "Art. 118" },
  { question: "How can the Constitution be amended?", article: "Art. 142" },
];

type Props = { onAsk: (question: string) => void; onCite: (label: string) => void };

/**
 * The first screen: what ConstiChat does, a live citation to try, questions
 * to start with (each marked with the Part it comes from), and, on wide
 * screens, a key to the thread colours in the margin.
 */
export function EmptyState({ onAsk, onCite }: Props) {
  return (
    <section className="grid pt-[9vh] pb-16 lg:grid-cols-[minmax(0,42rem)_minmax(12rem,1fr)] lg:gap-x-16">
      <div>
        <h1 className="font-serif text-5xl text-balance">Ask about the Constitution of Bangladesh</h1>
        <p className="mt-5 max-w-[36rem] text-pretty text-muted-foreground">
          Answers come only from the Constitution&rsquo;s text and cite the articles they rely on,
          like{" "}
          <button
            type="button"
            className="cite-chip"
            data-thread="rights"
            onClick={() => onCite("Art. 27")}
            aria-label="Read Art. 27"
          >
            Art. 27
          </button>
          . Select a citation to read the article in full.
        </p>

        <ul className="mt-12 border-t">
          {STARTERS.map(({ question, article }) => (
            <li key={question} className="border-b" data-thread={threadFor(article, [])}>
              <button
                type="button"
                onClick={() => onAsk(question)}
                className="group/starter grid w-full gap-1.5 rounded-sm py-4 text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring sm:grid-cols-[1fr_auto] sm:items-baseline sm:gap-8"
              >
                <span className="font-serif text-pretty decoration-thread decoration-2 underline-offset-[5px] group-hover/starter:underline group-focus-visible/starter:underline">
                  {question}
                </span>
                <span className="flex items-center gap-2 text-xs text-muted-foreground">
                  <Stitch className="stitch-live w-[22px] shrink-0" />
                  {partLine(article)}
                </span>
              </button>
            </li>
          ))}
        </ul>
      </div>

      {/* The key to the thread colours, in the margin where answers' notes will go. */}
      <aside aria-label="Colour key" className="relative hidden pt-1 pl-7 lg:block">
        <Stitch vertical className="absolute top-0 left-0 [--stitch:var(--seam)]" />
        <p className="text-sm text-pretty">
          Each citation is sewn in the colour of the Part of the Constitution it comes from.
        </p>
        <ul className="mt-5 space-y-3">
          {THREAD_NAMES.map(({ thread, name, parts }) => (
            <li key={thread} data-thread={thread} className="grid grid-cols-[22px_1fr] gap-x-3 text-sm">
              <Stitch className="mt-[0.7em]" />
              <span>
                {name}
                <span className="block text-xs text-muted-foreground">{parts}</span>
              </span>
            </li>
          ))}
        </ul>
      </aside>
    </section>
  );
}
