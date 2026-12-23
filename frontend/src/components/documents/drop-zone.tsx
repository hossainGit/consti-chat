"use client";

import { useEffect, useRef, useState, type DragEvent } from "react";

import { UploadIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { MAX_UPLOAD_MB, UPLOAD_TYPES } from "@/lib/api";
import { cn } from "@/lib/utils";

type Props = { onFiles: (files: File[]) => void; className?: string };

/** Is something being dragged that contains files (not, say, selected text)? */
function hasFiles(event: { dataTransfer: DataTransfer | null }) {
  return event.dataTransfer?.types.includes("Files") ?? false;
}

/**
 * Drag files onto it, or pick them with the button (keyboard and touch users).
 * Its edge is a stitched line, which starts sewing (on a turmeric wash) while
 * files are held over it.
 */
export function DropZone({ onFiles, className }: Props) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);
  // dragenter/dragleave also fire when the pointer crosses child elements;
  // counting them tells us when it has really left the zone.
  const depth = useRef(0);

  // A file dropped beside the zone would make the browser open it in this
  // tab and leave the app (losing the chat). Ignore such drops instead.
  useEffect(() => {
    const ignore = (event: globalThis.DragEvent) => {
      if (hasFiles(event)) event.preventDefault();
    };
    window.addEventListener("dragover", ignore);
    window.addEventListener("drop", ignore);
    return () => {
      window.removeEventListener("dragover", ignore);
      window.removeEventListener("drop", ignore);
    };
  }, []);

  function onDragEnter(event: DragEvent) {
    if (!hasFiles(event)) return;
    event.preventDefault();
    depth.current += 1;
    setOver(true);
  }

  function onDragLeave() {
    depth.current = Math.max(0, depth.current - 1);
    if (depth.current === 0) setOver(false);
  }

  function onDrop(event: DragEvent) {
    event.preventDefault();
    depth.current = 0;
    setOver(false);
    onFiles([...event.dataTransfer.files]);
  }

  return (
    <div
      onDragEnter={onDragEnter}
      onDragOver={(event) => hasFiles(event) && event.preventDefault()} // allows the drop
      onDragLeave={onDragLeave}
      onDrop={onDrop}
      data-over={over}
      className={cn(
        "relative flex flex-col gap-4 rounded-lg px-5 py-6 transition-colors sm:flex-row sm:items-center sm:px-6",
        "[--stitch:var(--seam)] data-[over=true]:bg-accent",
        className,
      )}
    >
      {/* The stitched edge. A <rect> can't be sized with calc() as an attribute, so CSS sizes it. */}
      <svg aria-hidden="true" className="stitch stitch-live pointer-events-none absolute inset-0 size-full">
        <rect x="1.5" y="1.5" rx="6" className="[height:calc(100%-3px)] [width:calc(100%-3px)]" />
      </svg>
      <UploadIcon className="size-6 shrink-0 text-seam" />
      <div className="flex-1">
        <p className="font-medium">
          {over ? "Drop to add them" : "Drop PDF, Markdown or text files here"}
        </p>
        <p className="mt-1 text-sm text-pretty text-muted-foreground">
          Up to {MAX_UPLOAD_MB} MB each. PDFs need selectable text; scans of paper can&rsquo;t be
          read.
        </p>
      </div>
      <Button variant="outline" onClick={() => input.current?.click()} className="self-start sm:self-auto">
        Choose files
      </Button>
      <input
        ref={input}
        type="file"
        multiple
        accept={UPLOAD_TYPES.join(",")}
        className="sr-only"
        tabIndex={-1}
        aria-hidden="true"
        onChange={(event) => {
          onFiles([...(event.target.files ?? [])]);
          event.target.value = ""; // so choosing the same file again still fires
        }}
      />
    </div>
  );
}
