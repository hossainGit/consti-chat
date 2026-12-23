"use client";

import { useSyncExternalStore } from "react";

import { ThemeIcon } from "@/components/icons";
import { Button } from "@/components/ui/button";

/*
 * Three settings, chosen in turn: Auto (follow the device), Day and Night.
 * The choice is saved in localStorage as "light" or "dark"; Auto removes it.
 * The script in layout.tsx applies it before the first paint, and keeps
 * following the device while nothing is saved.
 */

type Mode = "auto" | "light" | "dark";

const NEXT: Record<Mode, Mode> = { auto: "light", light: "dark", dark: "auto" };
const LABEL: Record<Mode, string> = { auto: "Auto", light: "Day", dark: "Night" };
const CHANGED = "themechange"; // tells every switch on the page to re-read the setting

function readMode(): Mode {
  try {
    const saved = localStorage.getItem("theme");
    return saved === "light" || saved === "dark" ? saved : "auto";
  } catch {
    return "auto"; // storage blocked
  }
}

/** Set <html class="dark"> from the saved setting (or the device's, on Auto). */
function applyMode() {
  const mode = readMode();
  const dark = mode === "dark" || (mode === "auto" && matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.classList.toggle("dark", dark);
}

function saveMode(mode: Mode) {
  try {
    if (mode === "auto") localStorage.removeItem("theme");
    else localStorage.setItem("theme", mode);
  } catch {
    // storage blocked: nothing to remember the choice with
  }
  applyMode();
  window.dispatchEvent(new Event(CHANGED));
}

function subscribe(onChange: () => void) {
  // "storage" fires when another tab changes the setting.
  const onStorage = () => {
    applyMode();
    onChange();
  };
  window.addEventListener(CHANGED, onChange);
  window.addEventListener("storage", onStorage);
  return () => {
    window.removeEventListener(CHANGED, onChange);
    window.removeEventListener("storage", onStorage);
  };
}

/** The theme switch in the header. Below 360px it shows only its icon. */
export function ThemeSwitch() {
  // The server can't see localStorage, so it renders "Auto"; the browser then
  // shows the saved setting right after hydration.
  const mode = useSyncExternalStore(subscribe, readMode, () => "auto" as Mode);

  return (
    <Button
      variant="shell"
      size="sm"
      className="max-sm:px-2"
      onClick={() => saveMode(NEXT[mode])}
      title={mode === "auto" ? "Theme: Auto, following your device" : `Theme: ${LABEL[mode]}`}
    >
      <ThemeIcon mode={mode} className="size-[1.125rem]" />
      <span className="sr-only">Theme: </span>
      <span className="max-[360px]:sr-only">{LABEL[mode]}</span>
    </Button>
  );
}
