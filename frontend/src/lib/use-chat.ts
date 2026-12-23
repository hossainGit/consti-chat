"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { ApiError, streamChat, type ChatTurn, type DoneInfo, type Source } from "@/lib/api";

/** One question and its answer. */
export type Exchange = {
  id: string;
  question: string;
  answer: string;
  sources: Source[];
  status: "searching" | "streaming" | "done" | "stopped" | "error";
  error?: string;
  info?: DoneInfo;
};

const HISTORY_EXCHANGES = 10; // earlier answers sent along, so follow-ups make sense

export function useChat() {
  const [exchanges, setExchanges] = useState<Exchange[]>([]);
  const controller = useRef<AbortController | null>(null);
  const busy = exchanges.some((e) => e.status === "searching" || e.status === "streaming");

  const update = useCallback(
    (id: string, change: (e: Exchange) => Partial<Exchange>) =>
      setExchanges((all) => all.map((e) => (e.id === id ? { ...e, ...change(e) } : e))),
    [],
  );

  const ask = useCallback(
    async (text: string) => {
      const question = text.trim();
      if (!question || controller.current) return;
      const id = crypto.randomUUID();
      const history = toHistory(exchanges);
      const abort = new AbortController();
      controller.current = abort;
      setExchanges((all) => [
        ...all,
        { id, question, answer: "", sources: [], status: "searching" },
      ]);

      // Tokens arrive many times per frame; add them to the page once per frame.
      let pending = "";
      let frame = 0;
      const flush = () => {
        cancelAnimationFrame(frame);
        frame = 0;
        if (!pending) return;
        const piece = pending;
        pending = "";
        update(id, (e) => ({ answer: e.answer + piece, status: "streaming" }));
      };

      let finished = false;
      try {
        for await (const event of streamChat(question, history, abort.signal)) {
          if (event.type === "token") {
            pending += event.text;
            frame ||= requestAnimationFrame(flush);
          } else if (event.type === "sources") {
            flush();
            update(id, () => ({ sources: event.sources }));
          } else {
            flush();
            finished = true;
            update(id, () => ({ status: "done", info: event.info }));
          }
        }
        if (!finished) {
          update(id, () => ({ status: "error", error: "The answer was cut off. Try again." }));
        }
      } catch (error) {
        flush();
        if (abort.signal.aborted) {
          update(id, () => ({ status: "stopped" }));
        } else {
          const message =
            error instanceof ApiError ? error.message : "Something went wrong. Try again.";
          update(id, () => ({ status: "error", error: message }));
        }
      } finally {
        controller.current = null;
      }
    },
    [exchanges, update],
  );

  const stop = useCallback(() => controller.current?.abort(), []);

  const reset = useCallback(() => {
    controller.current?.abort();
    setExchanges([]);
  }, []);

  /** Ask a failed question again, in place of the failed attempt. */
  const retry = useCallback(
    (id: string) => {
      const failed = exchanges.find((e) => e.id === id);
      if (!failed || controller.current) return;
      setExchanges((all) => all.filter((e) => e.id !== id));
      void ask(failed.question);
    },
    [exchanges, ask],
  );

  // Leaving the page cancels an answer that is still streaming.
  useEffect(() => () => controller.current?.abort(), []);

  return { exchanges, busy, ask, stop, reset, retry };
}

/** Finished exchanges as chat turns, for the backend's follow-up rewriting. */
function toHistory(exchanges: Exchange[]): ChatTurn[] {
  return exchanges
    .filter((e) => e.status === "done")
    .slice(-HISTORY_EXCHANGES)
    .flatMap((e) => [
      { role: "user" as const, content: e.question },
      { role: "assistant" as const, content: e.answer },
    ]);
}
