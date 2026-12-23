"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { BrandMark } from "@/components/brand-mark";
import { ChatIcon, DocumentsIcon } from "@/components/icons";
import { Stitch } from "@/components/stitch";
import { ThemeSwitch } from "@/components/theme-switch";
import { FRAME } from "@/lib/frame";
import { cn } from "@/lib/utils";

const PAGES = [
  { href: "/", label: "Chat", icon: ChatIcon },
  { href: "/documents", label: "Documents", icon: DocumentsIcon },
];

/**
 * The indigo bar at the top of every page: the name, links to the two pages
 * (the current one underlined with a turmeric stitch), and on the right the
 * page's own actions (e.g. "New chat") and the theme switch.
 * On phones the name shrinks to its medallion and the links drop their icons,
 * so "Chat" and "Documents" stay readable as words.
 */
export function SiteHeader({ actions }: { actions?: ReactNode }) {
  const pathname = usePathname();

  return (
    <header className="sticky top-0 z-20 bg-shell text-shell-foreground">
      <div className={cn(FRAME, "flex h-16 items-center gap-1")}>
        <Link
          href="/"
          className="mr-2 flex items-center gap-3 rounded-sm font-semibold tracking-[-0.01em] focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-turmeric sm:mr-8"
        >
          <BrandMark className="size-7" />
          <span className="max-sm:sr-only">ConstiChat</span>
        </Link>

        <nav aria-label="Pages" className="flex h-full items-stretch sm:gap-3">
          {PAGES.map(({ href, label, icon: Icon }) => {
            const current = pathname === href;
            return (
              <Link
                key={href}
                href={href}
                aria-current={current ? "page" : undefined}
                className={cn(
                  "relative flex items-center gap-2 px-2 text-sm transition-colors outline-none hover:text-shell-foreground sm:px-2.5",
                  "focus-visible:text-shell-foreground focus-visible:outline-2 focus-visible:-outline-offset-8 focus-visible:outline-turmeric",
                  current ? "text-shell-foreground" : "text-shell-muted",
                )}
              >
                <Icon className="size-[1.125rem] max-sm:hidden" />
                {label}
                {current && (
                  // an <svg> doesn't stretch between left and right, so it gets an explicit width
                  <Stitch className="absolute bottom-3 left-2 w-[calc(100%-1rem)] [--stitch:var(--turmeric)] sm:left-2.5 sm:w-[calc(100%-1.25rem)]" />
                )}
              </Link>
            );
          })}
        </nav>

        <div className="ml-auto flex items-center gap-1">
          {actions}
          <ThemeSwitch />
        </div>
      </div>
    </header>
  );
}
