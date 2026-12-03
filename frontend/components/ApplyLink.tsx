"use client";

import type { ReactNode } from "react";
import { track } from "@vercel/analytics";

interface ApplyLinkProps {
  href: string;
  target?: string;
  className?: string;
  company: string;
  jobTitle: string;
  slug: string;
  children: ReactNode;
}

/**
 * Externer Bewerbungs-Link mit Vercel Analytics Event-Tracking (`apply_click`)
 * sowie dauerhaftem Server-Tracking über `/api/track-apply`.
 */
export function ApplyLink({
  href,
  target,
  className,
  company,
  jobTitle,
  slug,
  children,
}: ApplyLinkProps) {
  const handleClick = () => {
    track("apply_click", { company, jobTitle, slug });

    const payload = JSON.stringify({ company, jobTitle, slug });
    const sent =
      typeof navigator !== "undefined" &&
      typeof navigator.sendBeacon === "function" &&
      navigator.sendBeacon(
        "/api/track-apply",
        new Blob([payload], { type: "application/json" }),
      );

    if (!sent) {
      void fetch("/api/track-apply", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: payload,
        keepalive: true,
      }).catch(() => {});
    }
  };

  return (
    <a
      href={href}
      target={target}
      rel="noopener noreferrer nofollow"
      className={className}
      onClick={handleClick}
    >
      {children}
    </a>
  );
}