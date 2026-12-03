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
 * Externer Bewerbungs-Link mit Vercel Analytics Event-Tracking (`apply_click`).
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
  return (
    <a
      href={href}
      target={target}
      rel="noopener noreferrer nofollow"
      className={className}
      onClick={() => {
        track("apply_click", { company, jobTitle, slug });
      }}
    >
      {children}
    </a>
  );
}
