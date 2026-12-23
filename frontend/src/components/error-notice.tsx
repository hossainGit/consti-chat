import { AlertIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

type Props = { message: string; onRetry?: () => void; className?: string };

/** A failure the reader should know about, with a way to try again. Madder: the error colour. */
export function ErrorNotice({ message, onRetry, className }: Props) {
  return (
    <div
      role="alert"
      className={cn(
        "flex items-start gap-3 rounded-lg border border-destructive/40 bg-destructive/8 px-4 py-3",
        className,
      )}
    >
      <AlertIcon className="mt-0.5 size-[1.125rem] text-destructive" />
      <div className="space-y-2.5 text-sm">
        <p>{message}</p>
        {onRetry && (
          <Button variant="outline" size="sm" onClick={onRetry}>
            Try again
          </Button>
        )}
      </div>
    </div>
  );
}
