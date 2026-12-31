"use client";

import type { MouseEvent, ReactNode } from "react";

/**
 * In-page navigation that scrolls smoothly without putting "#section" in the address bar.
 * The href stays a real anchor, so the link still works with JavaScript off.
 */
export function ScrollLink({
  to,
  className,
  children,
  label,
}: {
  /** Element id to scroll to; "top" scrolls to the top of the page. */
  to: string;
  className?: string;
  children: ReactNode;
  label?: string;
}) {
  function go(event: MouseEvent<HTMLAnchorElement>) {
    // Let modified clicks (new tab, etc.) behave as normal links.
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.button !== 0) return;
    event.preventDefault();
    if (to === "top") window.scrollTo({ top: 0, behavior: "smooth" });
    else document.getElementById(to)?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  return (
    <a href={to === "top" ? "/" : `#${to}`} onClick={go} className={className} aria-label={label}>
      {children}
    </a>
  );
}
