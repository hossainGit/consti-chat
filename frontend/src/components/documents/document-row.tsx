"use client";

import { useRef, useState, type ReactNode } from "react";

import { CloseIcon, TrashIcon } from "@/components/icons";
import { Stitch } from "@/components/stitch";
import { Button } from "@/components/ui/button";
import { ApiError, UPLOADS_ENABLED, type DocumentInfo } from "@/lib/api";
import { cn } from "@/lib/utils";

const DATE = new Intl.DateTimeFormat(undefined, { day: "numeric", month: "short", year: "numeric" });

function passages(count: number) {
  return count === 1 ? "1 passage" : `${count.toLocaleString()} passages`;
}

function fileName(source: string) {
  return source.split("/").pop() ?? source;
}

type Status = DocumentInfo["status"] | "uploading";

// Each status is a short stitch beside its name: still being sewn (moving)
// while the file is on its way, finished when it is ready, madder if it failed.
const STATUS: Record<Status, { label: string; stitch: string; sewing: boolean }> = {
  uploading: { label: "Uploading", stitch: "[--stitch:var(--muted-foreground)]", sewing: true },
  pending: { label: "Processing", stitch: "[--stitch:var(--turmeric)]", sewing: true },
  processing: { label: "Processing", stitch: "[--stitch:var(--turmeric)]", sewing: true },
  ready: { label: "Ready", stitch: "[--stitch:var(--seam)]", sewing: false },
  failed: { label: "Failed", stitch: "[--stitch:var(--destructive)]", sewing: false },
};

function StatusLabel({ status }: { status: Status }) {
  const { label, stitch, sewing } = STATUS[status];
  return (
    <span className="flex shrink-0 items-center gap-2 text-sm">
      <Stitch crawl={sewing} className={cn("w-[18px]", stitch)} />
      {label}
    </span>
  );
}

/** The shared layout of a row: what it is on the left, status and actions on the right. */
function Row(props: { title: string; meta: ReactNode; status: Status; actions?: ReactNode; children?: ReactNode }) {
  return (
    <li className="border-b py-4">
      <div className="flex items-start gap-x-4">
        <div className="min-w-0 flex-1">
          <p className="font-medium break-words">{props.title}</p>
          <p className="mt-0.5 text-sm break-words text-muted-foreground">{props.meta}</p>
        </div>
        <div className="flex h-7 items-center gap-2">
          <StatusLabel status={props.status} />
          {/* fixed width, so the status labels line up whether or not a row has a button */}
          <div className="flex w-8 justify-end">{props.actions}</div>
        </div>
      </div>
      {props.children}
    </li>
  );
}

type Props = { doc: DocumentInfo; onDelete: (doc: DocumentInfo) => Promise<void> };

/** One stored document. Uploaded ones can be deleted (after a confirmation). */
export function DocumentRow({ doc, onDelete }: Props) {
  const [confirming, setConfirming] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const trashButton = useRef<HTMLButtonElement>(null);
  const busy = doc.status === "processing" || doc.status === "pending";

  const meta = [
    fileName(doc.source),
    doc.status === "ready" ? passages(doc.chunk_count) : null,
    doc.uploaded ? `added ${DATE.format(new Date(doc.created_at))}` : "included with ConstiChat",
  ]
    .filter(Boolean)
    .join(", ");

  function cancel() {
    setConfirming(false);
    trashButton.current?.focus({ preventScroll: true });
  }

  async function confirmDelete() {
    setDeleting(true);
    setError(null);
    try {
      await onDelete(doc); // on success the parent removes this row
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "The document couldn't be deleted. Try again.");
      setDeleting(false);
    }
  }

  return (
    <Row
      title={doc.title}
      meta={meta}
      status={doc.status}
      actions={
        UPLOADS_ENABLED && doc.uploaded && (
          <Button
            ref={trashButton}
            variant="ghost"
            size="icon-sm"
            onClick={() => setConfirming(true)}
            disabled={busy}
            aria-label={`Delete ${doc.title}`}
            title={busy ? "Wait until processing has finished" : "Delete"}
            className="text-muted-foreground hover:text-destructive"
          >
            <TrashIcon />
          </Button>
        )
      }
    >
      {doc.status === "failed" && doc.error && (
        <p className="mt-2 text-sm text-destructive">{doc.error}</p>
      )}

      {confirming && (
        <div
          className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-lg bg-muted px-4 py-3 text-sm"
          onKeyDown={(event) => event.key === "Escape" && cancel()}
        >
          <p className="flex-1 basis-56">
            Delete this document? ConstiChat will stop using it in answers.
          </p>
          <div className="flex gap-2">
            <Button variant="destructive" size="sm" onClick={confirmDelete} disabled={deleting} autoFocus>
              {deleting ? "Deleting" : "Delete"}
            </Button>
            <Button variant="ghost" size="sm" onClick={cancel} disabled={deleting}>
              Cancel
            </Button>
          </div>
          {error && (
            <p role="alert" className="basis-full text-destructive">
              {error}
            </p>
          )}
        </div>
      )}
    </Row>
  );
}

/** A file the browser is still sending, or one that was refused. */
export type PendingUpload = { key: number; name: string; error: string | null };

export function UploadRow({ upload, onDismiss }: { upload: PendingUpload; onDismiss: () => void }) {
  return (
    <Row
      title={upload.name}
      meta={upload.error ? "Not added" : "Sending the file"}
      status={upload.error ? "failed" : "uploading"}
      actions={
        upload.error && (
          <Button
            variant="ghost"
            size="icon-sm"
            onClick={onDismiss}
            aria-label={`Dismiss ${upload.name}`}
            title="Dismiss"
            className="text-muted-foreground"
          >
            <CloseIcon />
          </Button>
        )
      }
    >
      {upload.error && (
        <p role="alert" className="mt-2 text-sm text-destructive">
          {upload.error}
        </p>
      )}
    </Row>
  );
}
