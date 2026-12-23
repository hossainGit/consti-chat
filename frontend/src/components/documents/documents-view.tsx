"use client";

import { useEffect, useRef, useState } from "react";

import { DocumentRow, UploadRow, type PendingUpload } from "@/components/documents/document-row";
import { DropZone } from "@/components/documents/drop-zone";
import { ErrorNotice } from "@/components/error-notice";
import { SiteHeader } from "@/components/site-header";
import { Stitch } from "@/components/stitch";
import {
  ApiError,
  deleteDocument,
  listDocuments,
  MAX_UPLOAD_MB,
  UPLOAD_TYPES,
  UPLOADS_ENABLED,
  uploadDocument,
  type DocumentInfo,
} from "@/lib/api";
import { FRAME } from "@/lib/frame";
import { cn } from "@/lib/utils";

const POLL_MS = 1500; // how often to re-check while a file is being processed

function readable(error: unknown) {
  return error instanceof ApiError ? error.message : "Something went wrong. Try again.";
}

/** Catch what the server would refuse anyway, before spending time on the upload. */
function checkFile(file: File): string | null {
  const dot = file.name.lastIndexOf(".");
  const type = dot >= 0 ? file.name.slice(dot).toLowerCase() : "";
  if (!UPLOAD_TYPES.includes(type)) return "Only PDF, Markdown (.md) and text (.txt) files can be added.";
  if (file.size > MAX_UPLOAD_MB * 1024 * 1024) return `This file is larger than ${MAX_UPLOAD_MB} MB.`;
  if (file.size === 0) return "This file is empty.";
  return null;
}

/** The documents page: add files, see their status, delete uploads. */
export function DocumentsView() {
  const [docs, setDocs] = useState<DocumentInfo[] | null>(null); // null until the first load
  const [loadError, setLoadError] = useState<string | null>(null);
  const [uploads, setUploads] = useState<PendingUpload[]>([]);
  const [reloads, setReloads] = useState(0); // bump to fetch the list again
  const nextKey = useRef(0);

  // Load the list (again whenever `reloads` changes).
  useEffect(() => {
    const abort = new AbortController();
    listDocuments(abort.signal)
      .then((list) => {
        setDocs(list);
        setLoadError(null);
      })
      .catch((error) => {
        if (!abort.signal.aborted) setLoadError(readable(error));
      });
    return () => abort.abort();
  }, [reloads]);

  // While a file is being processed, check again shortly. Each new list
  // starts the next wait, so this stops by itself once everything is done.
  const processing = docs?.some((d) => d.status === "processing" || d.status === "pending");
  useEffect(() => {
    if (!processing || loadError) return;
    const timer = setTimeout(() => setReloads((n) => n + 1), POLL_MS);
    return () => clearTimeout(timer);
  }, [processing, loadError, docs]);

  async function addFiles(files: File[]) {
    for (const file of files) {
      const key = nextKey.current++;
      const problem = checkFile(file);
      setUploads((list) => [{ key, name: file.name, error: problem }, ...list]);
      if (problem) continue;
      try {
        const doc = await uploadDocument(file); // one at a time keeps the server calm
        setUploads((list) => list.filter((u) => u.key !== key));
        setDocs((list) => [doc, ...(list ?? []).filter((d) => d.id !== doc.id)]);
      } catch (error) {
        setUploads((list) => list.map((u) => (u.key === key ? { ...u, error: readable(error) } : u)));
      }
    }
  }

  async function remove(doc: DocumentInfo) {
    await deleteDocument(doc.id); // throws: the row shows the error
    setDocs((list) => list?.filter((d) => d.id !== doc.id) ?? null);
  }

  const total = docs?.reduce((sum, d) => sum + (d.status === "ready" ? d.chunk_count : 0), 0) ?? 0;

  return (
    <div className="flex min-h-dvh flex-col">
      <SiteHeader />
      {/* tabIndex: the "Skip to content" link can move focus here */}
      <main id="main" tabIndex={-1} className={cn(FRAME, "flex-1 pb-20 outline-none")}>
        <div className="max-w-[42rem] pt-[9vh] lg:ml-16">
          <h1 className="font-serif text-5xl">Documents</h1>
          <p className="mt-5 text-pretty text-muted-foreground">
            ConstiChat answers from the documents below.
            {UPLOADS_ENABLED &&
              " Add your own files to ask about them alongside the Constitution; answers cite them by name."}
          </p>

          {UPLOADS_ENABLED && <DropZone onFiles={addFiles} className="mt-10" />}

          <section aria-label="Documents" className="mt-10">
            {loadError && (
              <ErrorNotice
                message={loadError}
                onRetry={() => setReloads((n) => n + 1)}
                className="mb-4"
              />
            )}

            {docs === null && !loadError && <ListSkeleton />}

            {docs !== null && (
              <>
                <p className="text-sm text-muted-foreground" aria-live="polite">
                  {docs.length === 0
                    ? "No documents yet."
                    : `${docs.length} ${docs.length === 1 ? "document" : "documents"}, ${total.toLocaleString()} passages searched for every answer`}
                </p>
                <ul className="mt-3 border-t">
                  {uploads.map((upload) => (
                    <UploadRow
                      key={`upload-${upload.key}`}
                      upload={upload}
                      onDismiss={() => setUploads((list) => list.filter((u) => u.key !== upload.key))}
                    />
                  ))}
                  {docs.map((doc) => (
                    <DocumentRow key={doc.id} doc={doc} onDelete={remove} />
                  ))}
                </ul>
                {UPLOADS_ENABLED && docs.length === 0 && uploads.length === 0 && (
                  <p className="mt-4 text-sm text-pretty text-muted-foreground">
                    Add a file above, or load the Constitution with{" "}
                    <code className="rounded-sm bg-muted px-1.5 py-0.5 text-xs">make ingest</code>.
                  </p>
                )}
              </>
            )}
          </section>
        </div>
      </main>
    </div>
  );
}

/** Stitching in the shape of the list that is on its way. */
function ListSkeleton() {
  return (
    <div className="mt-8 space-y-7 [--stitch:var(--border)]" aria-hidden="true">
      {[0, 1, 2].map((i) => (
        <div key={i} className="space-y-3">
          <Stitch crawl className="w-2/3" />
          <Stitch crawl className="w-1/3" />
        </div>
      ))}
    </div>
  );
}
