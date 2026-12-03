import { NextResponse } from "next/server";
import {
  FROM_EMAIL,
  NOTIFY_EMAIL,
  createRateLimiter,
  escapeHtml,
  getClientIp,
  isEmail,
  sendResendEmail,
  text,
} from "@/lib/email";

const ALERT_CONFIRMATION_FROM = "Swiss Web3 Jobs <contact@swissweb3jobs.ch>";
const isRateLimited = createRateLimiter(10 * 60 * 1000, 5);

type JobAlertData = {
  email: string;
  category: string;
  location: string;
  createdAt: string;
};

type Payload = {
  email?: unknown;
  category?: unknown;
  location?: unknown;
};

function alertSubject(data: JobAlertData): string {
  return `[Job Alert] ${data.email} - ${data.category} (${data.location})`;
}

function alertText(data: JobAlertData): string {
  return [
    "New Job Alert signup on Swiss Web3 Jobs",
    "",
    `Email: ${data.email}`,
    `Category: ${data.category}`,
    `Location: ${data.location}`,
    `Created at: ${data.createdAt}`,
    "",
    "JSON:",
    JSON.stringify(data),
  ].join("\n");
}

function alertHtml(data: JobAlertData): string {
  const row = (label: string, value: string) =>
    `<tr><td style="padding:4px 12px 4px 0;font-weight:600;vertical-align:top">${label}</td><td style="padding:4px 0">${escapeHtml(value)}</td></tr>`;

  return `<!doctype html>
<html><body style="font-family:system-ui,sans-serif;color:#0f172a">
  <h2 style="margin:0 0 12px">New Job Alert Signup</h2>
  <table style="border-collapse:collapse;font-size:14px">
    ${row("Email", data.email)}
    ${row("Category", data.category)}
    ${row("Location", data.location)}
    ${row("Created at", data.createdAt)}
  </table>
</body></html>`;
}

function confirmationSubject(): string {
  return "Your Swiss Web3 Jobs Alert is active";
}

function confirmationText(data: JobAlertData): string {
  return [
    "Hello,",
    "",
    "Your job alert on Swiss Web3 Jobs is now active. Here are your selected filters:",
    "",
    `- Category: ${data.category}`,
    `- Location: ${data.location}`,
    "",
    "Browse current roles anytime at: https://swissweb3jobs.ch",
    "",
    "To unsubscribe or update your alert, simply reply to this email.",
    "",
    "Best regards,",
    "Swiss Web3 Jobs",
  ].join("\n");
}

function confirmationHtml(data: JobAlertData): string {
  return `<!doctype html>
<html><body style="font-family:system-ui,sans-serif;color:#0f172a;line-height:1.6">
  <p>Hello,</p>
  <p>Your job alert on <strong>Swiss Web3 Jobs</strong> is now active. Here are your selected filters:</p>
  <ul style="font-size:14px;padding-left:20px">
    <li><strong>Category:</strong> ${escapeHtml(data.category)}</li>
    <li><strong>Location:</strong> ${escapeHtml(data.location)}</li>
  </ul>
  <p>Browse current roles anytime at <a href="https://swissweb3jobs.ch" style="color:#ea580c">https://swissweb3jobs.ch</a>.</p>
  <p style="font-size:13px;color:#475569">To unsubscribe or update your alert, simply reply to this email.</p>
  <p>Best regards,<br />Swiss Web3 Jobs</p>
</body></html>`;
}

/**
 * Sendet bei einer Job-Alert-Anmeldung zwei E-Mails per Resend:
 * 1. Benachrichtigung an contact@swissweb3jobs.ch
 * 2. Bestätigungs-E-Mail an den Abonnenten
 * Ohne RESEND_API_KEY oder bei einem Versandfehler landen die Daten als
 * Backup im Server-Log, sodass der Nutzer nicht blockiert wird.
 */
async function emailJobAlert(data: JobAlertData): Promise<void> {
  const apiKey = process.env.RESEND_API_KEY?.trim();

  if (!apiKey) {
    console.log("[JOB_ALERT_EMAIL_BACKUP]", JSON.stringify(data));
    return;
  }

  const adminSent = await sendResendEmail(
    apiKey,
    {
      from: FROM_EMAIL,
      to: [NOTIFY_EMAIL],
      reply_to: data.email,
      subject: alertSubject(data),
      text: alertText(data),
      html: alertHtml(data),
    },
    "[JOB_ALERT_EMAIL]",
  );

  if (!adminSent) {
    console.log("[JOB_ALERT_EMAIL_BACKUP]", JSON.stringify(data));
  }

  await sendResendEmail(
    apiKey,
    {
      from: ALERT_CONFIRMATION_FROM,
      to: [data.email],
      reply_to: NOTIFY_EMAIL,
      subject: confirmationSubject(),
      text: confirmationText(data),
      html: confirmationHtml(data),
    },
    "[JOB_ALERT_CONFIRMATION_EMAIL]",
  );
}

export async function POST(request: Request) {
  if (isRateLimited(getClientIp(request))) {
    return NextResponse.json(
      { error: "Too many requests. Please try again later." },
      { status: 429 },
    );
  }

  let payload: Payload;
  try {
    payload = (await request.json()) as Payload;
  } catch {
    return NextResponse.json({ error: "Invalid request body." }, { status: 400 });
  }

  const email = text(payload.email, 160).toLowerCase();
  const category = text(payload.category, 80) || "All categories";
  const location = text(payload.location, 80) || "All locations";

  if (!email || !isEmail(email)) {
    return NextResponse.json(
      { error: "Please enter a valid email address." },
      { status: 400 },
    );
  }

  await emailJobAlert({
    email,
    category,
    location,
    createdAt: new Date().toISOString(),
  });

  return NextResponse.json({ success: true }, { status: 201 });
}