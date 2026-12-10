"use client";

import { useRouter, useSearchParams } from "next/navigation";
import type { SortOrder } from "@/lib/jobs";

type SortSelectProps = {
  sort: SortOrder;
  hasFeatured: boolean;
};

/**
 * Sleek, unobtrusive date sort control aligned with the job count header.
 */
export function SortSelect({ sort, hasFeatured }: SortSelectProps) {
  const router = useRouter();
  const searchParams = useSearchParams();

  function handleChange(nextSort: SortOrder) {
    const params = new URLSearchParams(searchParams.toString());
    if (nextSort === "newest") {
      params.delete("sort");
    } else {
      params.set("sort", nextSort);
    }
    const qs = params.toString();
    router.replace(qs ? `/?${qs}#jobs` : "/#jobs", { scroll: false });
  }

  return (
    <label className="inline-flex items-center gap-1.5 text-xs text-slate-500">
      <span className="sr-only">Sort jobs by date</span>
      <svg
        aria-hidden="true"
        viewBox="0 0 16 16"
        fill="none"
        className="h-3.5 w-3.5 text-slate-400"
      >
        <path
          d="M3 4.5h10M5 8h6M7 11.5h2"
          stroke="currentColor"
          strokeWidth="1.4"
          strokeLinecap="round"
        />
      </svg>
      <select
        name="sort"
        value={sort}
        onChange={(e) =>
          handleChange(e.target.value === "oldest" ? "oldest" : "newest")
        }
        className="sleek-select cursor-pointer rounded-md border border-transparent bg-transparent py-0.5 pr-1 text-xs font-medium text-slate-600 transition hover:border-slate-200 hover:bg-white hover:text-slate-900 focus:border-slate-300 focus:bg-white focus:outline-none"
      >
        <option value="newest">
          {hasFeatured ? "Featured · Newest first" : "Newest first"}
        </option>
        <option value="oldest">
          {hasFeatured ? "Featured · Oldest first" : "Oldest first"}
        </option>
      </select>
    </label>
  );
}
