/**
 * The logo: a kantha medallion, a turmeric square sewn around a thread-white
 * diamond. Made for the indigo header. Decorative: the name sits beside it.
 * app/icon.svg is the same drawing on an indigo tile, for the browser tab.
 */
export function BrandMark({ className }: { className?: string }) {
  return (
    <svg
      viewBox="0 0 30 30"
      fill="none"
      strokeWidth="2.4"
      strokeDasharray="3 2.4"
      strokeLinecap="round"
      aria-hidden="true"
      className={className}
    >
      <rect x="3" y="3" width="24" height="24" rx="3" className="stroke-turmeric" />
      <path d="M15 7 23 15 15 23 7 15Z" className="stroke-shell-foreground" />
    </svg>
  );
}
