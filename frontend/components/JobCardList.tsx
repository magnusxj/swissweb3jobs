"use client";

import { useState, useEffect, useMemo } from "react";
import Link from "next/link";
import { JobCard } from "@/components/JobCard";
import type { Job } from "@/lib/jobs";

type SortOption = "newest" | "company";

function jobTimestamp(job: Job): number {
  const raw = job.posted_at || job.created_at;
  if (!raw) return 0;
  const parsed = Date.parse(raw);
  return Number.isNaN(parsed) ? 0 : parsed;
}

export function JobCardList({
  jobs,
  bookmarkedFilter,
}: {
  jobs: Job[];
  bookmarkedFilter: boolean;
}) {
  const [bookmarkedIds, setBookmarkedIds] = useState<number[]>([]);
  const [isMounted, setIsMounted] = useState(false);
  const [sortBy, setSortBy] = useState<SortOption>("newest");

  useEffect(() => {
    setIsMounted(true);
    const load = () => {
      try {
        const saved = localStorage.getItem("sw3_bookmarks");
        if (saved) {
          const ids = JSON.parse(saved);
          if (Array.isArray(ids)) setBookmarkedIds(ids);
        }
      } catch {}
    };
    load();
    window.addEventListener("sw3_bookmarks_changed", load);
    return () => window.removeEventListener("sw3_bookmarks_changed", load);
  }, []);

  const visibleJobs = useMemo(() => {
    const filtered =
      bookmarkedFilter && isMounted
        ? jobs.filter((j) => bookmarkedIds.includes(j.id))
        : [...jobs];

    if (sortBy === "company") {
      return filtered.sort((a, b) => {
        const compCmp = a.company.localeCompare(b.company, "en", {
          sensitivity: "base",
        });
        if (compCmp !== 0) return compCmp;
        return a.title.localeCompare(b.title, "en", { sensitivity: "base" });
      });
    }

    return filtered.sort((a, b) => {
      const featDiff = (b.is_featured ?? 0) - (a.is_featured ?? 0);
      if (featDiff !== 0) return featDiff;
      const timeDiff = jobTimestamp(b) - jobTimestamp(a);
      if (timeDiff !== 0) return timeDiff;
      return b.id - a.id;
    });
  }, [jobs, bookmarkedFilter, isMounted, bookmarkedIds, sortBy]);

  if (visibleJobs.length === 0) {
    return (
      <div className="mt-4 rounded-xl border border-dashed border-slate-300 bg-white px-6 py-14 text-center">
        <p className="text-sm font-medium text-slate-700">
          {bookmarkedFilter ? "No saved jobs yet." : "No jobs match these filters."}
        </p>
        <p className="mt-1 text-sm text-slate-500">
          {bookmarkedFilter
            ? "Click the bookmark icon on a job to save it."
            : "Try a shorter keyword or reset the filters."}
        </p>
        {bookmarkedFilter && (
          <Link
            href="/#jobs"
            className="mt-4 inline-block px-4 py-2 bg-[#231b42] text-white rounded-lg text-sm font-semibold hover:bg-slate-800 transition"
          >
            Show all jobs
          </Link>
        )}
      </div>
    );
  }

  return (
    <>
      <div className="mt-3 flex items-center justify-end">
        <label htmlFor="job-sort" className="mr-2 text-xs font-medium text-slate-500">
          Sort
        </label>
        <select
          id="job-sort"
          aria-label="Sort jobs"
          value={sortBy}
          onChange={(e) => setSortBy(e.target.value as SortOption)}
          className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 shadow-xs outline-none transition hover:border-slate-300 focus:border-slate-400"
        >
          <option value="newest">Newest first</option>
          <option value="company">Company A–Z</option>
        </select>
      </div>

      <div className="mt-2.5 grid gap-2">
        {visibleJobs.map((job) => (
          <JobCard key={job.id} job={job} />
        ))}
      </div>
    </>
  );
}