import fs from "node:fs";
import path from "node:path";
import Database from "better-sqlite3";

export type Job = {
  id: number;
  title: string;
  company: string;
  location: string;
  workplace_type: string | null;
  employment_type: string | null;
  tags: string | null;
  summary: string | null;
  source_url: string;
  apply_url: string;
  source_site: string;
  status: string;
  is_featured: number;
  posted_at: string | null;
  created_at: string;
  salary?: string | null;
  salary_min?: number | null;
  salary_max?: number | null;
  salary_currency?: string | null;
};

export type LocationFilter = "zuerich" | "zug" | "geneva" | "remote";
export type WorkplaceFilter = "Remote" | "Hybrid" | "On-site";
export type SortOrder = "newest" | "oldest";

export type JobFilters = {
  q: string;
  ort: LocationFilter | null;
  workplace: WorkplaceFilter | null;
  sort?: SortOrder;
};

/**
 * DB-Pfad robust auflösen: Next läuft je nach Vercel-Setup mit cwd = frontend/
 * oder cwd = Repo-Root. Darum alle plausiblen Layouts durchprobieren.
 *
 * Reihenfolge:
 * 1. JOBS_DB_PATH (z. B. gemountetes Volume)
 * 2. <cwd>/data/jobs.db              (Vercel-Root = frontend, lokales Frontend)
 * 3. <cwd>/frontend/data/jobs.db     (Vercel-Root = Repo-Root)
 * 4. <cwd>/../data/jobs.db           (lokales Monorepo: Scraper-DB)
 * 5. <cwd>/../frontend/data/jobs.db  (Monorepo, Build aus Unterordner)
 *
 * Fehlt die Datei, liefern die Queries eine leere Liste statt eines Crashes.
 */
function resolveDbPath(): string | null {
  const projectRoot = process.cwd();
  const candidates: string[] = [];

  const fromEnv = process.env.JOBS_DB_PATH?.trim();
  if (fromEnv) candidates.push(path.resolve(fromEnv));

  candidates.push(
    path.join(projectRoot, "data", "jobs.db"),
    path.join(projectRoot, "frontend", "data", "jobs.db"),
    path.join(projectRoot, "..", "data", "jobs.db"),
    path.join(projectRoot, "..", "frontend", "data", "jobs.db"),
  );

  const found = candidates.find((candidate) => {
    try {
      // Nur echte, nicht-leere Dateien akzeptieren (0-Byte-Artefakte ignorieren).
      return fs.statSync(candidate).isFile() && fs.statSync(candidate).size > 0;
    } catch {
      return false;
    }
  });

  if (found) {
    console.log(
      `[jobs] Using DB at: ${found} (${fs.statSync(found).size} bytes, cwd: ${projectRoot})`,
    );
  } else {
    console.warn(
      `[jobs] Keine jobs.db gefunden. cwd: ${projectRoot}. Geprüft: ${candidates.join(", ")}`,
    );
  }

  return found ?? null;
}

const DB_PATH = resolveDbPath();

const globalForDb = globalThis as unknown as {
  __jobsDb?: Database.Database;
};

function db(): Database.Database | null {
  if (globalForDb.__jobsDb) return globalForDb.__jobsDb;
  if (!DB_PATH) return null;

  try {
    globalForDb.__jobsDb = new Database(DB_PATH, {
      readonly: true,
      fileMustExist: true,
    });
  } catch (error) {
    console.warn(
      `[jobs] Datenbank konnte nicht geöffnet werden (${DB_PATH}):`,
      error instanceof Error ? error.message : error,
    );
    return null;
  }

  return globalForDb.__jobsDb;
}

/**
 * Lesezugriff defensiv kapseln: ein fehlendes/beschädigtes DB-Bundle darf
 * niemals eine SSR-Route (oder den Proxy) mit 500 crashen.
 */
function queryAll<T>(sql: string, ...params: (string | number)[]): T[] {
  const database = db();
  if (!database) return [];

  try {
    const rows = database.prepare(sql).all(...params) as T[];
    console.log(`[jobs] query -> ${rows.length} rows (${DB_PATH})`);
    return rows;
  } catch (error) {
    console.warn(
      `[jobs] Query fehlgeschlagen (${DB_PATH ?? "keine DB"}):`,
      error instanceof Error ? error.message : error,
    );
    return [];
  }
}

function queryOne<T>(sql: string, ...params: (string | number)[]): T | null {
  const database = db();
  if (!database) return null;

  try {
    const row = (database.prepare(sql).get(...params) as T | undefined) ?? null;
    console.log(
      `[jobs] queryOne -> ${row ? "1 row" : "0 rows"} (${DB_PATH})`,
    );
    return row;
  } catch (error) {
    console.warn(
      `[jobs] Query fehlgeschlagen (${DB_PATH ?? "keine DB"}):`,
      error instanceof Error ? error.message : error,
    );
    return null;
  }
}

const LOCATION_SQL: Record<LocationFilter, string> = {
  zuerich: "(location LIKE '%Zürich%' OR location LIKE '%Zurich%')",
  zug: "location LIKE '%Zug%'",
  geneva:
    "(location LIKE '%Genève%' OR location LIKE '%Geneva%' OR location LIKE '%Genf%')",
  remote: "(workplace_type = 'Remote' OR location LIKE '%Remote%')",
};

export function getJobs(filters: JobFilters): Job[] {
  const where: string[] = [
    "COALESCE(status, 'active') != 'archived'",
    "(posted_at IS NULL OR posted_at >= date('now', '-180 days'))",
  ];
  const params: (string | number)[] = [];

  if (filters.ort) {
    where.push(LOCATION_SQL[filters.ort]);
  }

  if (filters.workplace) {
    where.push("workplace_type = ?");
    params.push(filters.workplace);
  }

  const q = filters.q.trim();
  if (q) {
    where.push("(title LIKE ? OR company LIKE ? OR tags LIKE ?)");
    const like = `%${q}%`;
    params.push(like, like, like);
  }

  const dir = filters.sort === "oldest" ? "ASC" : "DESC";
  const sql = `
    SELECT * FROM jobs
    WHERE ${where.join(" AND ")}
    ORDER BY is_featured DESC, COALESCE(posted_at, created_at) ${dir}, id ${dir}
  `;

  return queryAll<Job>(sql, ...params);
}

/** Alle aktiven Inserate – Basis für Sitemap und Detailseiten. */
export function getActiveJobs(): Job[] {
  return queryAll<Job>(
    `SELECT * FROM jobs
     WHERE status = 'active'
       AND (posted_at IS NULL OR posted_at >= date('now', '-180 days'))
     ORDER BY COALESCE(posted_at, created_at) DESC, id DESC`,
  );
}

/** Alle Inserate inkl. archivierter – für Detailseiten und Prerendering. */
export function getAllJobs(): Job[] {
  return queryAll<Job>(
    `SELECT * FROM jobs
     ORDER BY COALESCE(posted_at, created_at) DESC, id DESC`,
  );
}

/**
 * Ein Inserat anhand des ID-Suffix im Slug ("defi-engineer-2").
 * Archivierte Inserate bleiben abrufbar, damit alte Links nicht ins 404 laufen.
 */
export function getJobBySlug(slug: string): Job | null {
  const match = /-(\d+)$/.exec(slug);
  if (!match) return null;

  const id = Number(match[1]);
  if (!Number.isInteger(id)) return null;

  return queryOne<Job>(`SELECT * FROM jobs WHERE id = ?`, id);
}

export function parseFilters(searchParams: {
  [key: string]: string | string[] | undefined;
}): JobFilters {
  const one = (value: string | string[] | undefined) =>
    (Array.isArray(value) ? value[0] : value)?.trim() ?? "";

  const ort = one(searchParams.ort);
  const workplace = one(searchParams.workplace);
  const sort = one(searchParams.sort);

  return {
    q: one(searchParams.q).slice(0, 100),
    ort:
      ort === "zuerich" || ort === "zug" || ort === "geneva" || ort === "remote"
        ? ort
        : null,
    workplace:
      workplace === "Remote" ||
      workplace === "Hybrid" ||
      workplace === "On-site"
        ? workplace
        : null,
    sort: sort === "oldest" ? "oldest" : "newest",
  };
}

export function relativeDate(value: string | null): string {
  if (!value) return "";

  const then = new Date(value.includes("T") ? value : value.replace(" ", "T") + "Z");
  const ms = then.getTime();
  if (Number.isNaN(ms)) return "";

  const days = Math.floor((Date.now() - ms) / 86_400_000);

  if (days <= 0) return "heute";
  if (days === 1) return "gestern";
  if (days < 7) return `vor ${days} Tagen`;
  if (days < 14) return "vor 1 Woche";
  if (days < 31) return `vor ${Math.floor(days / 7)} Wochen`;
  if (days < 60) return "vor 1 Monat";
  if (days < 365) return `vor ${Math.floor(days / 30)} Monaten`;
  if (days < 730) return "vor 1 Jahr";
  return `vor ${Math.floor(days / 365)} Jahren`;
}
