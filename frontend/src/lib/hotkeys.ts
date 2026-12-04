"use client";

import { useEffect } from "react";

export interface HotkeyBinding {
  key: string; // e.g. "F2", "F4", "F9", "F10", "k"
  ctrl?: boolean;
  handler: () => void;
}

export function useHotkeys(bindings: HotkeyBinding[]) {
  useEffect(() => {
    const onKeyDown = (ev: KeyboardEvent) => {
      for (const b of bindings) {
        const keyMatches = ev.key.toLowerCase() === b.key.toLowerCase();
        const ctrlMatches = Boolean(b.ctrl) === (ev.ctrlKey || ev.metaKey);
        if (keyMatches && ctrlMatches) {
          ev.preventDefault();
          b.handler();
          return;
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [bindings]);
}
