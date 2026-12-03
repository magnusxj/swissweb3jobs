import { NextResponse } from "next/server";

const NOTIFY_EMAIL = "contact@swissweb3jobs.ch";
const FROM_EMAIL =
  process.env.MAIL_FROM?.trim() || "Swiss Web3 Jobs <onboarding@resend.dev>";

type PendingJobData = {
  listingId: string;
  title: string;
  company: string;
  website: string;
  location: string;
  employmentType: string;
  apply: string;
  description: string;
  billingEmail: string;
};

const RATE_LIMIT_WINDOW_MS = 10 * 60 * 1000;
const RATE_LIMIT_MAX = 3;
const ipSubmissions = new Map<string, number[]>();

function getClientIp(request: Request): string {
  const forwarded = request.headers.get("x-forwarded-for");
  if (forwarded) {
    const first = forwarded.split(",")[0]?.trim();
    if (first) return first;
  }
  return request.headers.get("x-real-ip")?.trim() || "unknown";
}

function isRateLimited(ip: string): boolean {
  const now = Date.now();
  const cutoff = now - RATE_LIMIT_WINDOW_MS;
  const recent = (ipSubmissions.get(ip) ?? []).filter((ts) => ts > cutoff);

  if (recent.length >= RATE_LIMIT_MAX) {
    ipSubmissions.set(ip, recent);
    return true;
  }

  recent.push(now);
  ipSubmissions.set(ip, recent);
  return false;
}

type Payload = {
  title?: unknown;
  company?: unknown;
  website?: unknown;
  location?: unknown;
  employment_type?: unknown;
  apply?: unknown;
  description?: unknown;
  billing_email?: unknown;
  company_fax?: unknown;
  loaded_at?: unknown;
};

function text(value: unknown, max: number): string {
  return String(value ?? "").trim().slice(0, max);
}

function isEmail(value: string): boolean {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value);
}

function isHttpUrl(value: string): boolean {
  try {
    const url = new URL(value);
    return url.protocol === "http:" || url.protocol === "https:";
  } catch {
    return false;
  }
}

function withProtocol(value: string): string {
  if (!value) return "";
  return isHttpUrl(value) ? value : `https://${value}`;
}

function createListingId(): string {
  return `SW3-${Date.now().toString(36).toUpperCase()}`;
}

function emailSubject(data: PendingJobData): string {
  return `[Neues Inserat] ${data.company} - ${data.title} (${data.listingId})`;
}

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

function emailText(data: PendingJobData): string {
  return [
    "Neues Job-Inserat über Swiss Web3 Jobs",
    "",
    `Listing ID: ${data.listingId}`,
    `Firma: ${data.company}`,
    `Website: ${data.website}`,
    `Job-Titel: ${data.title}`,
    `Standort: ${data.location}`,
    `Pensum: ${data.employmentType}`,
    `Bewerbungslink / E-Mail: ${data.apply}`,
    `Rechnungs-E-Mail: ${data.billingEmail}`,
    "",
    "Beschreibung:",
    data.description,
    "",
    "JSON:",
    JSON.stringify(data),
  ].join("\n");
}

function emailHtml(data: PendingJobData): string {
  const row = (label: string, value: string) =>
    `<tr><td style="padding:4px 12px 4px 0;font-weight:600;vertical-align:top">${label}</td><td style="padding:4px 0">${escapeHtml(value)}</td></tr>`;
  const description = escapeHtml(data.description).replace(/\n/g, "<br />");
  const jsonBlock = escapeHtml(JSON.stringify(data));

  return `<!doctype html>
<html><body style="font-family:system-ui,sans-serif;color:#0f172a">
  <h2 style="margin:0 0 12px">Neues Job-Inserat</h2>
  <table style="border-collapse:collapse;font-size:14px">
    ${row("Listing ID", data.listingId)}
    ${row("Firma", data.company)}
    ${row("Website", data.website)}
    ${row("Job-Titel", data.title)}
    ${row("Standort", data.location)}
    ${row("Pensum", data.employmentType)}
    ${row("Bewerbungslink / E-Mail", data.apply)}
    ${row("Rechnungs-E-Mail", data.billingEmail)}
  </table>
  <h3 style="margin:20px 0 8px">Beschreibung</h3>
  <p style="font-size:14px;line-height:1.6;white-space:normal">${description}</p>
  <h3 style="margin:20px 0 8px">JSON</h3>
  <pre style="font-size:12px;background:#f1f5f9;padding:12px;border-radius:6px;overflow-x:auto"><code>${jsonBlock}</code></pre>
</body></html>`;
}

function confirmationSubject(data: PendingJobData): string {
  return `Submission received: ${data.title} (${data.listingId})`;
}

function confirmationText(data: PendingJobData): string {
  return [
    "Hello,",
    "",
    "Thank you for submitting your job listing on Swiss Web3 Jobs.",
    "",
    `Listing ID: ${data.listingId}`,
    `Job Title: ${data.title}`,
    `Company: ${data.company}`,
    "",
    "Your submission will be reviewed and published shortly after approval.",
    "",
    "Best regards,",
    "Swiss Web3 Jobs",
  ].join("\n");
}

function confirmationHtml(data: PendingJobData): string {
  return `<!doctype html>
<html><body style="font-family:system-ui,sans-serif;color:#0f172a">
  <p>Hello,</p>
  <p>Thank you for submitting your job listing on Swiss Web3 Jobs.</p>
  <ul style="font-size:14px;line-height:1.6">
    <li><strong>Listing ID:</strong> ${escapeHtml(data.listingId)}</li>
    <li><strong>Job Title:</strong> ${escapeHtml(data.title)}</li>
    <li><strong>Company:</strong> ${escapeHtml(data.company)}</li>
  </ul>
  <p>Your submission will be reviewed and published shortly after approval.</p>
  <p>Best regards,<br />Swiss Web3 Jobs</p>
</body></html>`;
}

async function sendResendEmail(
  apiKey: string,
  payload: Record<string, unknown>,
  logPrefix: string,
): Promise<boolean> {
  try {
    const response = await fetch("https://api.resend.com/emails", {
      method: "POST",
      headers: {
        Authorization: `Bearer ${apiKey}`,
        "Content-Type": "application/json",
      },
      body: JSON.stringify(payload),
    });

    if (!response.ok) {
      const detail = await response.text().catch(() => "");
      console.error(
        `${logPrefix} Resend failed (${response.status}): ${detail}`,
      );
      return false;
    }

    return true;
  } catch (error) {
    console.error(`${logPrefix} Resend request failed:`, error);
    return false;
  }
}

/**
 * Verschickt die Inseratsdaten per Resend an den Admin sowie eine
 * Eingangsbestätigung an den Einreicher. Fehlt der API-Key oder schlägt der
 * Versand fehl, landen die Daten als Backup im Server-Log – der Kunde wird
 * nie blockiert.
 */
async function emailPendingJob(data: PendingJobData): Promise<void> {
  const apiKey = process.env.RESEND_API_KEY?.trim();

  if (!apiKey) {
    console.log("[PENDING_JOB_EMAIL_BACKUP]", JSON.stringify(data));
    return;
  }

  const adminSent = await sendResendEmail(
    apiKey,
    {
      from: FROM_EMAIL,
      to: [NOTIFY_EMAIL],
      reply_to: data.billingEmail,
      subject: emailSubject(data),
      text: emailText(data),
      html: emailHtml(data),
    },
    "[PENDING_JOB_EMAIL]",
  );

  if (!adminSent) {
    console.log("[PENDING_JOB_EMAIL_BACKUP]", JSON.stringify(data));
  }

  await sendResendEmail(
    apiKey,
    {
      from: FROM_EMAIL,
      to: [data.billingEmail],
      subject: confirmationSubject(data),
      text: confirmationText(data),
      html: confirmationHtml(data),
    },
    "[PENDING_JOB_CONFIRMATION_EMAIL]",
  );
}

export async function POST(request: Request) {
  if (isRateLimited(getClientIp(request))) {
    return NextResponse.json(
      { error: "Too many submissions. Please try again later." },
      { status: 429 },
    );
  }

  let payload: Payload;
  try {
    payload = (await request.json()) as Payload;
  } catch {
    return NextResponse.json({ error: "Invalid request body." }, { status: 400 });
  }

  const honeypot = text(payload.company_fax, 200);
  const loadedAt = Number(payload.loaded_at);
  const tooFast = !Number.isFinite(loadedAt) || Date.now() - loadedAt < 3000;

  if (honeypot.length > 0 || tooFast) {
    return NextResponse.json(
      { success: true, listingId: createListingId() },
      { status: 201 },
    );
  }

  const title = text(payload.title, 160);
  const company = text(payload.company, 120);
  const website = withProtocol(text(payload.website, 200));
  const location = text(payload.location, 80);
  const employmentType = text(payload.employment_type, 80);
  const apply = text(payload.apply, 300);
  const description = text(payload.description, 4000);
  const billingEmail = text(payload.billing_email, 160).toLowerCase();

  const errors: Record<string, string> = {};
  if (title.length < 3) errors.title = "Please enter a job title.";
  if (company.length < 2) errors.company = "Please enter the company name.";
  if (!website || !isHttpUrl(website)) {
    errors.website = "Please enter a valid company website URL.";
  }
  if (!location) errors.location = "Please select a location.";
  if (!employmentType) {
    errors.employment_type = "Please select employment type and workload.";
  }
  if (!apply || (!isEmail(apply) && !isHttpUrl(withProtocol(apply)))) {
    errors.apply = "Please provide a valid application link or email.";
  }
  if (description.length < 100) {
    errors.description = "Please enter at least 100 characters of description.";
  }
  if (!billingEmail || !isEmail(billingEmail)) {
    errors.billing_email = "Please enter a valid billing email.";
  }

  if (Object.keys(errors).length > 0) {
    return NextResponse.json(
      { error: "Please check your input.", errors },
      { status: 400 },
    );
  }

  const listingId = createListingId();
  const data: PendingJobData = {
    listingId,
    title,
    company,
    website,
    location,
    employmentType,
    apply,
    description,
    billingEmail,
  };

  await emailPendingJob(data);

  return NextResponse.json({ success: true, listingId }, { status: 201 });
}
