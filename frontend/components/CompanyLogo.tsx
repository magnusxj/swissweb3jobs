"use client";

import { useState } from "react";
import { companyLogoUrl } from "@/lib/company";

/**
 * Quadratisches Firmen-Logo mit scharfem Monogramm-Fallback:
 * Lokales Asset / Google-Favicon (sz=128); liefert Google nur die 16px-Standard-Weltkugel
 * oder schlägt der Load fehl, wird ein Monogramm-Badge angezeigt.
 */
export function CompanyLogo({
  company,
  domain,
}: {
  company: string;
  domain: string | null;
}) {
  const [failed, setFailed] = useState(false);

  const initials =
    company
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase() ?? "")
      .join("") || "?";

  return (
    <div
      aria-hidden="true"
      className="flex h-11 w-11 shrink-0 items-center justify-center overflow-hidden rounded-xl border border-slate-200/80 bg-white p-1.5 sm:h-12 sm:w-12"
    >
      {domain && !failed ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src={companyLogoUrl(domain)}
          alt=""
          width={128}
          height={128}
          loading="lazy"
          decoding="async"
          className="h-full w-full object-contain"
          onLoad={(e) => {
            const img = e.currentTarget;
            if (!domain.startsWith("/") && img.naturalWidth <= 16 && img.naturalHeight <= 16) {
              setFailed(true);
            }
          }}
          onError={() => setFailed(true)}
        />
      ) : (
        <span className="flex h-full w-full items-center justify-center rounded-lg bg-gradient-to-br from-[#231b42] to-[#3b2f6e] text-xs font-bold tracking-wider text-white sm:text-sm">
          {initials}
        </span>
      )}
    </div>
  );
}