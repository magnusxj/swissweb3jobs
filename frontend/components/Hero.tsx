"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

const LOCATION_PILLS = [
  { label: "Zug", href: "/?ort=zug" },
  { label: "Zurich", href: "/?ort=zuerich" },
  { label: "Geneva", href: "/?ort=geneva" },
  { label: "Remote CH", href: "/?ort=remote" },
];

export type HeroPartner = {
  name: string;
  img: string | null;
};

function PartnerBadge({ partner }: { partner: HeroPartner }) {
  const [failed, setFailed] = useState(false);

  const initials =
    partner.name
      .split(/\s+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part[0]?.toUpperCase() ?? "")
      .join("") || "?";

  if (!partner.img || failed) {
    return (
      <span
        aria-hidden="true"
        className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-[#1E1633] text-[10px] font-bold tracking-wider text-white"
      >
        {initials}
      </span>
    );
  }

  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={partner.img}
      alt=""
      width={28}
      height={28}
      loading="lazy"
      decoding="async"
      className="h-7 w-7 shrink-0 rounded-sm object-contain"
      onLoad={(e) => {
        const img = e.currentTarget;
        if (!partner.img?.startsWith("/") && img.naturalWidth <= 16 && img.naturalHeight <= 16) {
          setFailed(true);
        }
      }}
      onError={() => setFailed(true)}
    />
  );
}

/**
 * Fullscreen-Hero der Startseite: bewusst flächig und ohne Muster.
 * Die Suche fokussiert per ⌘K/Ctrl+K.
 */
export function Hero({
  jobCount,
  teamCount,
  partners,
}: {
  jobCount: number;
  teamCount: number;
  partners: HeroPartner[];
}) {
  const repeatCount = Math.max(2, Math.ceil(24 / Math.max(1, partners.length)));
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        inputRef.current?.focus();
        inputRef.current?.select();
      }
    }

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const jobLabel =
    jobCount >= 10 ? `${Math.floor(jobCount / 10) * 10}+` : `${jobCount}`;

  return (
    <>
    <section className="relative overflow-hidden bg-[#1E1633] text-white">
      <svg
        aria-hidden="true"
        className="pointer-events-none absolute top-0 right-0 z-0 h-28 w-28 sm:h-40 sm:w-40 md:h-52 md:w-52"
        viewBox="0 0 220 220"
        fill="none"
      >
        <path d="M220 0 H0 A220 220 0 0 0 220 220 Z" fill="#D97706" />
      </svg>
      <svg
        aria-hidden="true"
        className="pointer-events-none absolute bottom-0 left-0 z-0 h-14 w-28 sm:h-20 sm:w-44 md:h-28 md:w-56"
        viewBox="0 0 240 120"
        fill="none"
      >
        <path d="M0 0 H180 A60 60 0 0 1 240 60 V120 H0 Z" fill="#D97706" />
      </svg>
      <div className="relative z-10 mx-auto flex w-full max-w-5xl flex-col px-4 pt-12 pb-20">
        <div className="flex flex-col items-center justify-center pt-8 pb-10 text-center">
          

          <h1 className="mt-6 max-w-3xl text-balance text-5xl font-extrabold tracking-tight text-white leading-none md:text-7xl">
            Find your role in Swiss Web3!
          </h1>

          <p className="mt-4 max-w-xl mx-auto text-pretty text-base leading-6 text-white/90 font-normal md:text-lg hidden md:block">
            Curated roles at FINMA-regulated digital asset banks, foundations, and protocols in Switzerland.
          </p>

          <form
            action="/"
            method="get"
            className="mt-10 mx-auto flex w-full max-w-2xl items-center gap-3 rounded-full bg-white h-14 md:h-16 px-6 shadow-lg"
          >
            <div className="relative flex min-w-0 flex-1 items-center">
              <svg
                aria-hidden="true"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="1.8"
                className="pointer-events-none absolute left-0 h-5 w-5 text-slate-700"
              >
                <circle cx="11" cy="11" r="7" />
                <path d="m20 20-3.5-3.5" strokeLinecap="round" />
              </svg>
              <label htmlFor="hero-search" className="sr-only">
                Search jobs
              </label>
              <input
                ref={inputRef}
                id="hero-search"
                type="search"
                name="q"
                placeholder="Role, company or keyword..."
                autoComplete="off"
                className="h-12 w-full min-w-0 bg-transparent pl-8 text-base text-slate-900 placeholder:text-slate-500 focus:outline-none"
              />
              
            </div>
            <button
              type="submit"
              className="shrink-0 rounded-full bg-[#D97706] px-7 py-3 text-sm font-semibold text-[#1E1633] transition-colors hover:bg-[#B45309] hover:text-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#D97706]"
            >
              Search
            </button>
          </form>

          

          
        </div>

        </div>
    </section>
    
    <div className="w-full overflow-hidden bg-white pt-6 pb-6 sm:pt-8 sm:pb-8 border-b border-slate-200">
      <div className="mx-auto w-full max-w-5xl px-4">
        <p className="text-center text-[10px] font-semibold uppercase tracking-[0.16em] text-slate-400 sm:text-[11px] mb-4">
          CURRENT OPEN ROLES ACROSS SWITZERLAND&apos;S WEB3 &amp; DIGITAL ASSET ECOSYSTEM
        </p>
      </div>

      <div className="relative w-full overflow-hidden py-2">
        <div className="pointer-events-none absolute inset-y-0 left-0 w-12 sm:w-20 bg-gradient-to-r from-white to-transparent z-10"></div>
        <div className="pointer-events-none absolute inset-y-0 right-0 w-12 sm:w-20 bg-gradient-to-l from-white to-transparent z-10"></div>

        <div className="flex w-max animate-marquee">
          {[0, 1].map((track) => (
            <div key={track} className="flex items-center gap-12 pr-12 shrink-0" aria-hidden={track === 1}>
              {Array.from({ length: repeatCount })
                .flatMap(() => partners)
                .map((partner, i) => (
                  <div key={`${track}-${partner.name}-${i}`} className="flex items-center gap-2.5 shrink-0">
                    <PartnerBadge partner={partner} />
                    <span className="text-base font-semibold whitespace-nowrap text-slate-800">{partner.name}</span>
                  </div>
                ))}
            </div>
          ))}
        </div>
      </div>
    </div>
    </>
  );
}
