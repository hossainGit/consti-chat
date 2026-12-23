"use client";

import { useEffect, useState } from "react";

import { Stitch } from "@/components/stitch";
import { Button } from "@/components/ui/button";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import { fetchArticle, type Article, type Source } from "@/lib/api";
import { articleNoFor } from "@/lib/citations";
import { partLine, threadFor } from "@/lib/threads";

/** What a citation chip or margin note asked to open. */
export type CitationTarget = { label: string; sources: Source[] };

type Props = {
  target: CitationTarget | null; // kept while closing, so the panel doesn't empty mid-slide
  open: boolean;
  onOpenChange: (open: boolean) => void;
};

/**
 * A side panel with the full text of the cited article, sewn on along its
 * left edge in the colour of the article's Part.
 */
export function ArticleSheet({ target, open, onOpenChange }: Props) {
  const articleNo = target ? articleNoFor(target.label, target.sources) : null;
  const source = target?.sources.find((s) => s.citation === target.label);
  const thread = target ? threadFor(target.label, target.sources) : "other";

  return (
    <Sheet open={open && target !== null} onOpenChange={onOpenChange}>
      <SheetContent
        side="right"
        data-thread={thread}
        className="gap-0 border-l-0 bg-card p-0 shadow-none data-[side=right]:w-full data-[side=right]:sm:max-w-xl"
      >
        <Stitch vertical className="absolute top-0 left-0 h-full" />
        {articleNo ? (
          // key: a new article starts with fresh loading state
          <ArticleText key={articleNo} articleNo={articleNo} />
        ) : (
          <DocumentPassage label={target?.label ?? ""} source={source} />
        )}
      </SheetContent>
    </Sheet>
  );
}

type Loaded = { article: Article } | { error: string } | null;

function ArticleText({ articleNo }: { articleNo: string }) {
  const [loaded, setLoaded] = useState<Loaded>(null);
  const [attempt, setAttempt] = useState(0);
  const isPreamble = articleNo === "Preamble";
  const heading = isPreamble ? "Preamble" : `Article ${articleNo}`;
  const where = partLine(isPreamble ? "Preamble" : `Art. ${articleNo}`);

  useEffect(() => {
    const abort = new AbortController();
    fetchArticle(articleNo, abort.signal)
      .then((article) => setLoaded({ article }))
      .catch((error: Error) => {
        if (!abort.signal.aborted) setLoaded({ error: error.message });
      });
    return () => abort.abort();
  }, [articleNo, attempt]);

  const article = loaded && "article" in loaded ? loaded.article : null;
  const title = article?.article_title !== heading ? article?.article_title : null;

  return (
    <>
      <SheetHeader className="gap-0 border-b px-7 pt-8 pb-6 pr-14">
        <SheetTitle className="font-serif text-5xl leading-none font-normal">
          {isPreamble ? (
            "Preamble"
          ) : (
            <>
              <span className="mr-1 align-top font-sans text-sm font-semibold">Article</span>{" "}
              {articleNo}
            </>
          )}
        </SheetTitle>
        <SheetDescription className="mt-3 text-base text-pretty text-foreground">
          {title ?? (loaded ? "" : "Loading the article")}
        </SheetDescription>
        {where && (
          <p className="mt-2 flex items-center gap-2 text-xs text-muted-foreground">
            <Stitch className="w-[22px] shrink-0" />
            {where}
          </p>
        )}
      </SheetHeader>

      <div className="flex-1 overflow-y-auto px-7 py-7">
        {loaded === null && <TextPlaceholder />}

        {loaded && "error" in loaded && (
          <div role="alert" className="space-y-3 text-sm">
            <p>{loaded.error}</p>
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                setLoaded(null);
                setAttempt((n) => n + 1);
              }}
            >
              Try again
            </Button>
          </div>
        )}

        {article && (
          <>
            <div className="max-w-[34rem] font-serif text-base leading-[1.8] whitespace-pre-line">
              {article.body}
            </div>
            {article.amendment_notes.length > 0 && (
              <section className="mt-10 border-t pt-5">
                <h3 className="text-sm font-semibold">Amendment history</h3>
                <ul className="mt-3 space-y-2.5 text-sm text-muted-foreground">
                  {article.amendment_notes.map((note) => (
                    <li key={note}>{note}</li>
                  ))}
                </ul>
              </section>
            )}
          </>
        )}
      </div>

      {article && (
        <p className="border-t px-7 py-3 text-xs text-muted-foreground">{article.doc_title}</p>
      )}
    </>
  );
}

/** A cited passage from an uploaded document (no article to fetch). */
function DocumentPassage({ label, source }: { label: string; source?: Source }) {
  return (
    <>
      <SheetHeader className="gap-0 border-b px-7 pt-8 pb-6 pr-14">
        <SheetTitle className="font-serif text-2xl font-normal text-pretty">
          {source?.doc_title ?? label}
        </SheetTitle>
        <SheetDescription className="mt-2 text-sm text-muted-foreground">
          {source?.page ? `Page ${source.page}` : "Cited passage"}
        </SheetDescription>
      </SheetHeader>
      <div className="flex-1 overflow-y-auto px-7 py-7">
        <p className="max-w-[34rem] leading-[1.75]">
          {source?.snippet || "This passage isn't available any more."}
        </p>
      </div>
    </>
  );
}

/** Lines of stitching in the shape of the text that is on its way. */
function TextPlaceholder() {
  return (
    <div className="space-y-5 [--stitch:var(--border)]" aria-hidden="true">
      {["w-full", "w-11/12", "w-full", "w-4/5", "w-2/3"].map((width, i) => (
        <Stitch key={i} crawl className={width} />
      ))}
    </div>
  );
}
