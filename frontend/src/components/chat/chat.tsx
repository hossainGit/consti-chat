"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { ArticleSheet, type CitationTarget } from "@/components/chat/article-sheet";
import { Composer } from "@/components/chat/composer";
import { EmptyState } from "@/components/chat/empty-state";
import { Exchange } from "@/components/chat/exchange";
import { NewChatIcon } from "@/components/icons";
import { SiteHeader } from "@/components/site-header";
import { Button } from "@/components/ui/button";
import type { Source } from "@/lib/api";
import { FRAME } from "@/lib/frame";
import { useChat } from "@/lib/use-chat";
import { cn } from "@/lib/utils";

const FOLLOW_MARGIN_PX = 160; // "near the bottom": keep following new text

export function Chat() {
  const { exchanges, busy, ask, stop, reset, retry } = useChat();
  const [target, setTarget] = useState<CitationTarget | null>(null);
  const [sheetOpen, setSheetOpen] = useState(false);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const following = useRef(true);

  // Follow the answer as it streams, unless the reader has scrolled up to read.
  useEffect(() => {
    const onScroll = () => {
      const bottom = window.innerHeight + window.scrollY;
      following.current = bottom >= document.documentElement.scrollHeight - FOLLOW_MARGIN_PX;
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  // Scroll to the very bottom of the page, not to the end of <main>: the
  // composer is pinned below <main>, and would otherwise cover the last lines.
  useEffect(() => {
    if (following.current) window.scrollTo({ top: document.documentElement.scrollHeight });
  }, [exchanges]);

  const askQuestion = useCallback(
    (question: string) => {
      following.current = true;
      void ask(question);
    },
    [ask],
  );

  const openCitation = useCallback((label: string, sources: Source[]) => {
    setTarget({ label, sources });
    setSheetOpen(true);
  }, []);

  function newChat() {
    reset();
    window.scrollTo({ top: 0 });
    inputRef.current?.focus();
  }

  return (
    <div className="flex min-h-dvh flex-col">
      <SiteHeader
        actions={
          exchanges.length > 0 && (
            // Wide screens: icon and "New chat". Phones: the word "New". Below 360px: the icon.
            <Button variant="shell" size="sm" onClick={newChat} title="New chat" className="max-sm:px-2">
              <NewChatIcon className="size-[1.125rem] min-[360px]:max-sm:hidden" />
              <span className="max-[360px]:sr-only">New</span>
              <span className="max-sm:sr-only"> chat</span>
            </Button>
          )
        }
      />

      {/* tabIndex: the "Skip to content" link can move focus here */}
      <main id="main" tabIndex={-1} className={cn(FRAME, "flex-1 outline-none")}>
        <div className="lg:pl-16">
          {exchanges.length === 0 ? (
            <EmptyState onAsk={askQuestion} onCite={(label) => openCitation(label, [])} />
          ) : (
            <>
              <h1 className="sr-only">Chat about the Constitution of Bangladesh</h1>
              <div aria-live="polite" aria-busy={busy}>
                {exchanges.map((exchange) => (
                  <Exchange
                    key={exchange.id}
                    exchange={exchange}
                    onCite={(label) => openCitation(label, exchange.sources)}
                    onRetry={() => retry(exchange.id)}
                  />
                ))}
              </div>
            </>
          )}
        </div>
      </main>

      <Composer busy={busy} onAsk={askQuestion} onStop={stop} inputRef={inputRef} />

      <ArticleSheet target={target} open={sheetOpen} onOpenChange={setSheetOpen} />
    </div>
  );
}
