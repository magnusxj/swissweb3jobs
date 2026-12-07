"use client";

import { useState, useEffect } from "react";
import Link from "next/link";
import { PostJobButton } from "./PostJobButton";
import { Bookmark, Bell } from "lucide-react";

export function Navbar() {
  const [isOpen, setIsOpen] = useState(false);
  const [bookmarkCount, setBookmarkCount] = useState(0);
  const [alertOpen, setAlertOpen] = useState(false);

  useEffect(() => {
    const checkBookmarks = () => {
      try {
        const saved = localStorage.getItem("sw3_bookmarks");
        if (saved) {
          const ids = JSON.parse(saved);
          setBookmarkCount(Array.isArray(ids) ? ids.length : 0);
        }
      } catch (e) {}
    };
    checkBookmarks();
    window.addEventListener("storage", checkBookmarks);
    // Custom event to update counter when a bookmark is added/removed in the same window
    window.addEventListener("sw3_bookmarks_changed", checkBookmarks);
    return () => {
      window.removeEventListener("storage", checkBookmarks);
      window.removeEventListener("sw3_bookmarks_changed", checkBookmarks);
    };
  }, []);

  return (
    <>
      <header className="sticky top-0 z-40 border-b border-white/10 bg-[#1E1633]">
        <div className="mx-auto flex w-full max-w-5xl items-center justify-between gap-2 px-4 py-3">
          <div className="flex min-w-0 items-center gap-3">
            <Link href="/" className="flex items-center focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white rounded-md">
              <img src="/logo.svg" alt="Swiss Web3 Jobs" className="h-8 w-auto shrink-0" />
            </Link>
          </div>
          <div className="flex items-center gap-3">
            <PostJobButton />
            <button
              onClick={() => setIsOpen(true)}
              className="flex h-10 w-10 items-center justify-center rounded-lg border border-white/10 text-white transition-colors hover:bg-white/10 focus-visible:outline-2 focus-visible:outline-white"
              aria-label="Open Menu"
            >
              <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-6 w-6">
                <path strokeLinecap="round" strokeLinejoin="round" d="M4 6h16M4 12h16M4 18h16" />
              </svg>
            </button>
          </div>
        </div>
      </header>

      {/* Slide-Over Drawer */}
      {isOpen && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <div className="absolute inset-0 bg-black/50 transition-opacity" onClick={() => setIsOpen(false)}></div>
          <div className="relative flex w-72 md:w-80 flex-col justify-between border-l border-white/10 bg-[#1E1633] p-6 shadow-2xl transition-transform">
            <div>
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-bold text-white">Menu</h2>
                <button
                  onClick={() => setIsOpen(false)}
                  className="rounded-lg p-2 text-slate-400 transition-colors hover:bg-white/10 hover:text-white"
                >
                  <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="h-5 w-5">
                    <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                  </svg>
                </button>
              </div>
              <nav className="mt-8 flex flex-col gap-4">
                <Link
                  href="/?bookmarked=true#jobs"
                  onClick={() => setIsOpen(false)}
                  className="flex items-center gap-3 px-3 py-3 rounded-lg text-slate-200 hover:text-white hover:bg-white/5 transition-colors font-medium text-base"
                >
                  <Bookmark className="w-5 h-5 text-slate-300" />
                  Saved Jobs
                  {bookmarkCount > 0 && (
                    <span className="bg-[#D97706]/20 text-[#D97706] px-2 py-0.5 rounded text-xs ml-auto font-bold">
                      {bookmarkCount}
                    </span>
                  )}
                </Link>
                <button
                  onClick={() => {
                    setIsOpen(false);
                    setAlertOpen(true);
                  }}
                  className="flex items-center gap-3 px-3 py-3 rounded-lg text-slate-200 hover:text-white hover:bg-white/5 transition-colors font-medium text-base text-left w-full"
                >
                  <Bell className="w-5 h-5 text-slate-300" />
                  Set up Job Alert
                </button>
              </nav>
            </div>
            
            <div className="border-t border-white/10 pt-6">
              <p className="px-3 text-xs font-semibold uppercase tracking-wider text-slate-500">For employers</p>
              <div className="mt-3 flex flex-col gap-2">
                <Link
                  href="/post-a-job"
                  onClick={() => setIsOpen(false)}
                  className="rounded-lg px-3 py-2 text-sm text-slate-300 transition-colors hover:bg-white/5 hover:text-white"
                >
                  + Post a job
                </Link>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Alert Modal */}
      {alertOpen && <JobAlertModal onClose={() => setAlertOpen(false)} />}
    </>
  );
}

const ALERT_CATEGORIES = [
  "Dev & Smart Contracts",
  "Legal & Compliance",
  "Banking & Finance",
  "Marketing & BD",
] as const;

const ALERT_LOCATIONS = [
  "Zug",
  "Zurich",
  "Geneva",
  "Lausanne",
  "Remote (Switzerland)",
  "Hybrid",
] as const;

function togglePill(list: string[], value: string): string[] {
  return list.includes(value)
    ? list.filter((item) => item !== value)
    : [...list, value];
}

function JobAlertModal({ onClose }: { onClose: () => void }) {
  const [email, setEmail] = useState("");
  const [categories, setCategories] = useState<string[]>([]);
  const [locations, setLocations] = useState<string[]>([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);

    try {
      const response = await fetch("/api/job-alerts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, categories, locations }),
      });

      if (!response.ok) {
        const body = (await response.json().catch(() => null)) as { error?: string } | null;
        setError(body?.error || "Could not save your job alert. Please try again.");
        return;
      }

      setSuccess(true);
      setTimeout(() => {
        onClose();
      }, 2200);
    } catch {
      setError("Network error. Please try again.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
      <div className="absolute inset-0 bg-black/60 transition-opacity" onClick={onClose}></div>
      <div className="relative w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl">
        {success ? (
          <div className="py-8 text-center">
            <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-emerald-100">
              <svg className="h-6 w-6 text-emerald-600" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth="2">
                <path strokeLinecap="round" strokeLinejoin="round" d="M5 13l4 4L19 7" />
              </svg>
            </div>
            <h3 className="mt-4 text-lg font-bold text-slate-900">Job alert activated!</h3>
            <p className="mt-1 text-sm text-slate-500">
              We&apos;ll notify you when matching Web3 roles go live.
            </p>
          </div>
        ) : (
          <>
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-bold text-slate-900">Never miss a Web3 role</h2>
              <button type="button" onClick={onClose} className="text-slate-400 hover:text-slate-600" aria-label="Close">
                <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                  <path strokeLinecap="round" strokeLinejoin="round" d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            </div>
            <form onSubmit={handleSubmit} className="mt-5 flex flex-col gap-4">
              <div>
                <label className="sr-only" htmlFor="alert-email">Email address</label>
                <input
                  id="alert-email"
                  type="email"
                  required
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  placeholder="Your email address"
                  className="w-full rounded-xl border border-slate-200 px-4 py-3 text-sm text-slate-900 outline-none focus:border-slate-400"
                />
              </div>
              <div>
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">Categories</span>
                  <span className="text-xs text-slate-400">
                    {categories.length === 0 ? "All categories" : `${categories.length} selected`}
                  </span>
                </div>
                <div className="flex flex-wrap gap-2">
                  {ALERT_CATEGORIES.map((item) => {
                    const active = categories.includes(item);
                    return (
                      <button
                        key={item}
                        type="button"
                        aria-pressed={active}
                        onClick={() => setCategories((prev) => togglePill(prev, item))}
                        className={`rounded-full border px-3 py-1.5 text-xs font-medium transition-colors ${
                          active
                            ? "border-[#D97706] bg-[#D97706] text-[#1E1633]"
                            : "border-slate-200 bg-slate-50 text-slate-700 hover:border-slate-300 hover:bg-slate-100"
                        }`}
                      >
                        {item}
                      </button>
                    );
                  })}
                </div>
              </div>
              <div>
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">Locations</span>
                  <span className="text-xs text-slate-400">
                    {locations.length === 0 ? "All locations" : `${locations.length} selected`}
                  </span>
                </div>
                <div className="flex flex-wrap gap-2">
                  {ALERT_LOCATIONS.map((item) => {
                    const active = locations.includes(item);
                    return (
                      <button
                        key={item}
                        type="button"
                        aria-pressed={active}
                        onClick={() => setLocations((prev) => togglePill(prev, item))}
                        className={`rounded-full border px-3 py-1.5 text-xs font-medium transition-colors ${
                          active
                            ? "border-[#D97706] bg-[#D97706] text-[#1E1633]"
                            : "border-slate-200 bg-slate-50 text-slate-700 hover:border-slate-300 hover:bg-slate-100"
                        }`}
                      >
                        {item}
                      </button>
                    );
                  })}
                </div>
              </div>
              {error && (
                <p className="rounded-lg bg-red-50 px-3 py-2 text-xs font-medium text-red-700">
                  {error}
                </p>
              )}
              <button
                type="submit"
                disabled={submitting}
                className="mt-2 w-full rounded-xl bg-[#D97706] py-3 text-sm font-semibold text-[#1E1633] transition-colors hover:bg-[#B45309] hover:text-white disabled:cursor-not-allowed disabled:opacity-60"
              >
                {submitting ? "Saving..." : "Save Job Alert"}
              </button>
            </form>
          </>
        )}
      </div>
    </div>
  );
}
