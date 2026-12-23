import { cn } from "@/lib/utils";

type Props = {
  vertical?: boolean;
  crawl?: boolean; // the dashes travel along the line, as if being sewn
  className?: string;
};

/**
 * A running stitch: a straight dashed thread with round ends, 3px thick.
 * Size it with the className (it fills its box along its length) and colour
 * it with --stitch, or let it take the --thread of the element it sits in.
 * Styles: .stitch and .stitch-crawl in globals.css.
 */
export function Stitch({ vertical = false, crawl = false, className }: Props) {
  return (
    <svg aria-hidden="true" className={cn("stitch", vertical ? "h-full w-[3px]" : "h-[3px] w-full", className)}>
      <line
        x1={1.5}
        y1={1.5}
        x2={vertical ? 1.5 : "100%"}
        y2={vertical ? "100%" : 1.5}
        className={crawl ? "stitch-crawl" : undefined}
      />
    </svg>
  );
}
