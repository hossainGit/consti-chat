import type { Metadata } from "next";
import Link from "next/link";

import { SiteHeader } from "@/components/site-header";
import { Button } from "@/components/ui/button";
import { FRAME } from "@/lib/frame";
import { cn } from "@/lib/utils";

export const metadata: Metadata = { title: "Page not found" };

/** Shown for any address that isn't a page: a dropped thread, and the way back. */
export default function NotFound() {
  return (
    <div className="flex min-h-dvh flex-col">
      <SiteHeader />
      <main id="main" tabIndex={-1} className={cn(FRAME, "flex-1 pb-20 outline-none")}>
        <div className="max-w-[42rem] pt-[12vh] lg:ml-16">
          <h1 className="font-serif text-5xl text-balance">This page isn&rsquo;t here</h1>
          <p className="mt-5 max-w-[36rem] text-pretty text-muted-foreground">
            The address may be mistyped, or the page may have moved. ConstiChat has two pages: the
            chat, where you ask about the Constitution, and the list of documents it answers from.
          </p>
          <div className="mt-9 flex flex-wrap items-center gap-x-6 gap-y-3">
            <div className="flex items-center">
              {/* A dropped thread: it wanders, loops once, and runs into the way back.
                  -mr-3 tucks one stitch under the button, so it always meets the edge. */}
              <svg
                viewBox="0 0 140 40"
                preserveAspectRatio="xMaxYMid meet"
                aria-hidden="true"
                className="stitch -mr-3 h-10 w-[140px] min-w-0 shrink [--stitch:var(--turmeric)]"
              >
                <path d="M1.5 20H58c16 0 26-5 26-11 0-5-6-8-11-4-6 5-1 15 17 15h48" />
              </svg>
              <Button asChild size="lg" className="px-5 font-semibold">
                <Link href="/">Ask a question</Link>
              </Button>
            </div>
            <Link
              href="/documents"
              className="rounded-sm text-sm font-medium underline decoration-seam underline-offset-4 hover:decoration-2 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
            >
              See the documents
            </Link>
          </div>
        </div>
      </main>
    </div>
  );
}
