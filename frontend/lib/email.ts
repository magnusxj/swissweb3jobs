export const NOTIFY_EMAIL = "contact@swissweb3jobs.ch";
export const FROM_EMAIL =
  process.env.MAIL_FROM?.trim() || "Swiss Web3 Jobs <onboarding@resend.dev>";

export function getClientIp(request: Request): string {
  const forwarded = request.headers.get("x-forwarded-for");
  if (forwarded) {
    const first = forwarded.split(",")[0]?.trim();
    if (first) return first;
  }
  return request.headers.get("x-real-ip")?.trim() || "unknown";
}

export function createRateLimiter(windowMs: number, maxRequests: number) {
  const ipSubmissions = new Map<string, number[]>();

  return function isRateLimited(ip: string): boolean {
    const now = Date.now();
    const cutoff = now - windowMs;
    const recent = (ipSubmissions.get(ip) ?? []).filter((ts) => ts > cutoff);

    if (recent.length >= maxRequests) {
      ipSubmissions.set(ip, recent);
      return true;
    }

    recent.push(now);
    ipSubmissions.set(ip, recent);
    return false;
  };
}

export function text(value: unknown, max: number): string {
  return String(value ?? "").trim().slice(0, max);
}

export function isEmail(value: string): boolean {
  return /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(value);
}

export function escapeHtml(value: string): string {
  return value
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

export async function sendResendEmail(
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