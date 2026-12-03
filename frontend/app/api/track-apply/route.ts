import { NextResponse } from "next/server";
import {
  FROM_EMAIL,
  NOTIFY_EMAIL,
  escapeHtml,
  sendResendEmail,
  text,
} from "@/lib/email";

type Payload = {
  company?: unknown;
  jobTitle?: unknown;
  slug?: unknown;
};

type ApplyClickData = {
  company: string;
  jobTitle: string;
  slug: string;
  timestamp: string;
  jobUrl: string;
};

function sanitizeSlug(raw: unknown): string {
  return text(raw, 200).replace(/[^a-zA-Z0-9_-]/g, "");
}

function buildEmailText(data: ApplyClickData): string {
  return [
    "Neuer Apply-Klick auf Swiss Web3 Jobs",
    "",
    `Firma: ${data.company}`,
    `Jobtitel: ${data.jobTitle}`,
    `Zeitstempel: ${data.timestamp}`,
    `Link: ${data.jobUrl}`,
  ].join("\n");
}

function buildEmailHtml(data: ApplyClickData): string {
  const row = (label: string, value: string) =>
    `<tr><td style="padding:4px 12px 4px 0;font-weight:600;vertical-align:top">${label}</td><td style="padding:4px 0">${value}</td></tr>`;

  return `<!doctype html>
<html><body style="font-family:system-ui,sans-serif;color:#0f172a">
  <h2 style="margin:0 0 12px">Neuer Apply-Klick</h2>
  <table style="border-collapse:collapse;font-size:14px">
    ${row("Firma", escapeHtml(data.company))}
    ${row("Jobtitel", escapeHtml(data.jobTitle))}
    ${row("Zeitstempel", escapeHtml(data.timestamp))}
    ${row("Link", `<a href="${escapeHtml(data.jobUrl)}">${escapeHtml(data.jobUrl)}</a>`)}
  </table>
</body></html>`;
}

export async function POST(request: Request) {
  let payload: Payload;
  try {
    payload = (await request.json()) as Payload;
  } catch {
    return NextResponse.json({ error: "Invalid request body." }, { status: 400 });
  }

  const company = text(payload.company, 120);
  const jobTitle = text(payload.jobTitle, 160);
  const slug = sanitizeSlug(payload.slug);

  if (!company || !jobTitle || !slug) {
    return NextResponse.json(
      { error: "Missing required tracking fields." },
      { status: 400 },
    );
  }

  console.log(
    `[APPLY_CLICK] company=${company} | jobTitle=${jobTitle} | slug=${slug}`,
  );

  const data: ApplyClickData = {
    company,
    jobTitle,
    slug,
    timestamp: new Date().toISOString(),
    jobUrl: `https://swissweb3jobs.ch/jobs/${slug}`,
  };

  try {
    const apiKey = process.env.RESEND_API_KEY?.trim();
    if (apiKey) {
      await sendResendEmail(
        apiKey,
        {
          from: FROM_EMAIL,
          to: [NOTIFY_EMAIL],
          subject: `[Apply-Klick] ${data.company} – ${data.jobTitle}`,
          text: buildEmailText(data),
          html: buildEmailHtml(data),
        },
        "[APPLY_CLICK_EMAIL]",
      );
    }
  } catch (error) {
    console.error("[APPLY_CLICK_EMAIL] Unexpected error:", error);
  }

  return NextResponse.json({ ok: true }, { status: 200 });
}