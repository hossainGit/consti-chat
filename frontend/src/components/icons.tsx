import type { SVGProps } from "react";

import { cn } from "@/lib/utils";

/*
 * ConstiChat's own icons: one 20-unit grid, one stroke weight, round ends.
 * They are always decorative (aria-hidden); the control beside or around
 * them carries the words.
 */

type IconProps = SVGProps<SVGSVGElement>;

function Icon({ className, children, ...props }: IconProps) {
  return (
    <svg
      viewBox="0 0 20 20"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.6}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={cn("size-4 shrink-0", className)}
      {...props}
    >
      {children}
    </svg>
  );
}

/** A speech shape: the Chat page. */
export function ChatIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M4 4.5h12A1.5 1.5 0 0 1 17.5 6v7a1.5 1.5 0 0 1-1.5 1.5H9.5l-4 3v-3H4A1.5 1.5 0 0 1 2.5 13V6A1.5 1.5 0 0 1 4 4.5Z" />
    </Icon>
  );
}

/** A page with a folded corner: the Documents page. */
export function DocumentsIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M5 2.5h6.5l4 4V16a1.5 1.5 0 0 1-1.5 1.5H5A1.5 1.5 0 0 1 3.5 16V4A1.5 1.5 0 0 1 5 2.5Z" />
      <path d="M11.5 2.5v4h4M6.5 10.5h6M6.5 13.5h4" />
    </Icon>
  );
}

/** A blank sheet with a plus: start a new chat. */
export function NewChatIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M10 3.5H5A1.5 1.5 0 0 0 3.5 5v10A1.5 1.5 0 0 0 5 16.5h10a1.5 1.5 0 0 0 1.5-1.5v-5" />
      <path d="M15.5 2.5v5M13 5h5" />
    </Icon>
  );
}

export function CopyIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <rect x="7" y="7" width="10.5" height="10.5" rx="1.5" />
      <path d="M13 7V4A1.5 1.5 0 0 0 11.5 2.5h-7A1.5 1.5 0 0 0 3 4v7a1.5 1.5 0 0 0 1.5 1.5H7" />
    </Icon>
  );
}

export function CheckIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="m4 10.5 3.5 3.5L16 5.5" />
    </Icon>
  );
}

export function TrashIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M3.5 5.5h13M8 5.5v-2h4v2M5 5.5l.8 10.6a1.5 1.5 0 0 0 1.5 1.4h5.4a1.5 1.5 0 0 0 1.5-1.4L15 5.5M8.5 8.5v6M11.5 8.5v6" />
    </Icon>
  );
}

export function CloseIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="m5 5 10 10M15 5 5 15" />
    </Icon>
  );
}

/** An arrow rising out of a tray: add files. */
export function UploadIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M10 13V3.5M6 7.5l4-4 4 4M3.5 12.5v2a2 2 0 0 0 2 2h9a2 2 0 0 0 2-2v-2" />
    </Icon>
  );
}

/** A filled square: stop the answer. */
export function StopIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <rect x="5" y="5" width="10" height="10" rx="1.5" fill="currentColor" stroke="none" />
    </Icon>
  );
}

/** The kantha diamond with a mark in it: something went wrong. */
export function AlertIcon(props: IconProps) {
  return (
    <Icon {...props}>
      <path d="M10 2.5 17.5 10 10 17.5 2.5 10Z" />
      <path d="M10 6.75v4M10 13.5v.01" />
    </Icon>
  );
}

/**
 * The theme switch: the kantha diamond open (day), filled (night), or half
 * filled (auto: follow the device).
 */
export function ThemeIcon({ mode, ...props }: IconProps & { mode: "auto" | "light" | "dark" }) {
  return (
    <Icon {...props}>
      {mode !== "light" && (
        <path
          d={mode === "dark" ? "M10 2.5 17.5 10 10 17.5 2.5 10Z" : "M10 2.5 2.5 10 10 17.5Z"}
          fill="currentColor"
          stroke="none"
        />
      )}
      <path d="M10 2.5 17.5 10 10 17.5 2.5 10Z" />
    </Icon>
  );
}
