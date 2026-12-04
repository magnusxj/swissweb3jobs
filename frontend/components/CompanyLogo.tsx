"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { companyLogoUrl } from "@/lib/company";

/**
 * Quadratisches Firmen-Logo mit scharfem Monogramm-Fallback:
 * Quadratische App-Icons füllen den abgerundeten Container bündig aus;
 * breite/nicht-quadratische Wortmarken (z. B. SVG oder externe Kunden-URLs)
 * werden automatisch zentriert mit `object-contain` und leichtem Abstand gerendert.
 */
export function CompanyLogo({
  company,
  domain,
}: {
  company: string;
  domain: string | null;
}) {
  const [failed, setFailed] = useState(false);
  const [isWide, setIsWide] = useState(false);
  const imgRef = useRef<HTMLImageElement>(null);

  const evaluateImage = useCallback(
    (img: HTMLImageElement) => {
      if (
        domain &&
        !domain.startsWith("/") &&
        img.naturalWidth <= 16 &&
        img.naturalHeight <= 16
      ) {
        setFailed(true);
        return;
      }
      const maxDim = Math.max(img.naturalWidth, img.naturalHeight);
      if (
        maxDim > 0 &&
        Math.abs(img.naturalWidth - img.naturalHeight) > maxDim * 0.15
      ) {
        setIsWide(true);
      }
    },
    [domain],
  );

  useEffect(() => {
    const img = imgRef.current;
    if (img && img.complete && img.naturalWidth > 0) {
      evaluateImage(img);
    }
  }, [evaluateImage]);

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
      className={`flex h-11 w-11 shrink-0 items-center justify-center overflow-hidden rounded-xl border border-slate-200/70 bg-white sm:h-12 sm:w-12 ${
        isWide ? "p-1.5" : ""
      }`}
    >
      {domain && !failed ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          ref={imgRef}
          src={companyLogoUrl(domain)}
          alt=""
          width={128}
          height={128}
          loading="lazy"
          decoding="async"
          className={
            isWide
              ? "h-full w-full object-contain"
              : "h-full w-full object-cover"
          }
          onLoad={(e) => evaluateImage(e.currentTarget)}
          onError={() => setFailed(true)}
        />
      ) : (
        <span className="flex h-full w-full items-center justify-center bg-gradient-to-br from-[#231b42] to-[#3b2f6e] text-xs font-bold tracking-wider text-white sm:text-sm">
          {initials}
        </span>
      )}
    </div>
  );
}
