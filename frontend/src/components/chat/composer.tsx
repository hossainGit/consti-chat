"use client";

import { useState, type KeyboardEvent, type RefObject } from "react";

import { StopIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { FRAME } from "@/lib/frame";
import { cn } from "@/lib/utils";

const MAX_LENGTH = 2000; // the backend's limit

type Props = {
  busy: boolean;
  onAsk: (question: string) => void;
  onStop: () => void;
  inputRef: RefObject<HTMLTextAreaElement | null>;
};

/**
 * The question box, pinned to the bottom of the window and lined up with the
 * answers above it. Enter asks; Shift+Enter adds a line.
 */
export function Composer({ busy, onAsk, onStop, inputRef }: Props) {
  const [text, setText] = useState("");

  function submit() {
    if (busy || !text.trim()) return;
    onAsk(text);
    setText("");
  }

  function onKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    // isComposing: don't send while an input method (e.g. Bangla) is composing a word
    if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
      event.preventDefault();
      submit();
    }
  }

  return (
    // The short fade above the bar lets answers slide out of view under it.
    <div className="sticky bottom-0 z-10 bg-background before:pointer-events-none before:absolute before:inset-x-0 before:-top-6 before:h-6 before:bg-linear-to-t before:from-background before:to-transparent">
      <form
        className={cn(FRAME, "pt-2 pb-3 sm:pb-4")}
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
      >
        <div className="lg:pl-16">
          <div className="flex items-end gap-2 rounded-lg border-2 border-primary bg-card p-1.5 pl-4 transition-shadow focus-within:ring-4 focus-within:ring-primary/20 lg:max-w-[42rem] dark:border-input dark:focus-within:border-primary">
            <label htmlFor="question" className="sr-only">
              Your question
            </label>
            <Textarea
              id="question"
              ref={inputRef}
              value={text}
              onChange={(event) => setText(event.target.value)}
              onKeyDown={onKeyDown}
              maxLength={MAX_LENGTH}
              rows={1}
              placeholder="Ask about the Constitution"
              className="max-h-48 min-h-10 resize-none rounded-none border-0 bg-transparent px-0 py-2 text-base shadow-none focus-visible:ring-0 md:text-base dark:bg-transparent"
            />
            {busy ? (
              <Button type="button" onClick={onStop} variant="secondary" size="lg">
                <StopIcon />
                Stop
              </Button>
            ) : (
              <Button
                type="submit"
                disabled={!text.trim()}
                size="lg"
                // Empty box. By day: an unfilled outline stitched in full indigo (faded
                // indigo, as fill or thread, just looks grey on the cotton). At night: a
                // faint turmeric fill.
                // The transparent border keeps the button the same size in both states.
                className={cn(
                  "border-2 border-transparent px-5 font-semibold disabled:opacity-100",
                  "disabled:border-dashed disabled:border-primary disabled:bg-transparent disabled:text-primary/80",
                  "dark:disabled:border-transparent dark:disabled:bg-primary/12 dark:disabled:text-primary/70",
                )}
              >
                Ask
              </Button>
            )}
          </div>
          <p className="mt-2 text-xs text-muted-foreground">
            Answers can still be wrong. Check the cited articles before relying on them.
          </p>
        </div>
      </form>
    </div>
  );
}
