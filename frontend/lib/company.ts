/**
 * Firmen-Metadaten für Logo, Website und Karriereseite.
 *
 * Alle aktiven Arbeitgeber nutzen bevorzugt lokale High-Res-Assets aus
 * `public/logos/`. Für unbekannte Firmen wird eine Domain aus der
 * Bewerbungs-URL abgeleitet (ausser bei ATS/Jobboards -> Monogramm-Badge).
 */
type CompanyProfile = {
  domain?: string;
  careersUrl?: string;
  localLogo?: string;
  noLogo?: boolean;
};

const COMPANY_PROFILES: Record<string, CompanyProfile> = {
  dialectic: {
    domain: "dialectic.ch",
    careersUrl: "https://dialectic.com/jobs",
    localLogo: "/logos/dialectic.png",
  },
  "sygnum bank": {
    domain: "sygnum.com",
    careersUrl: "https://www.sygnum.com/careers-portal/",
    localLogo: "/logos/sygnum.svg",
  },
  "amina bank": {
    domain: "aminagroup.com",
    careersUrl: "https://www.aminagroup.com/careers/",
    localLogo: "/logos/amina.png",
  },
  "bitcoin suisse": {
    domain: "bitcoinsuisse.com",
    careersUrl: "https://www.bitcoinsuisse.com/careers",
    localLogo: "/logos/bitcoinsuisse.png",
  },
  "web3 foundation": {
    domain: "web3.foundation",
    careersUrl: "https://web3.foundation/careers/",
  },
  "dfinity foundation": {
    domain: "dfinity.org",
    careersUrl: "https://dfinity.org/careers/",
  },
  dfinity: {
    domain: "dfinity.org",
    careersUrl: "https://dfinity.org/careers/",
  },
  "taurus sa": {
    domain: "taurushq.com",
    careersUrl: "https://www.taurusgroup.ch/en/careers",
    localLogo: "/logos/taurus.png",
  },
  safe: {
    domain: "safe.global",
    careersUrl: "https://safe.global/careers",
  },
  "aleph zero foundation": {
    domain: "alephzero.org",
    careersUrl: "https://alephzero.org/careers",
  },
  obligate: {
    domain: "obligate.com",
    careersUrl: "https://www.obligate.com/careers",
  },
  "crypto finance ag": {
    domain: "cryptofinance.com",
    careersUrl: "https://www.cryptofinance.com/careers",
    localLogo: "/logos/cryptofinance.png",
  },
  swissborg: {
    domain: "swissborg.com",
    careersUrl: "https://swissborg.com/careers",
    localLogo: "/logos/swissborg.png",
  },
  youhodler: {
    domain: "youhodler.com",
    careersUrl: "https://www.youhodler.com/careers",
    localLogo: "/logos/youhodler.png",
  },
  lisk: {
    domain: "lisk.com",
    careersUrl: "https://lisk.com/careers",
    localLogo: "/logos/lisk.png",
  },
  swissquote: {
    domain: "swissquote.ch",
    careersUrl: "https://www.swissquote.com/en-ch/career",
    localLogo: "/logos/swissquote.png",
  },
  "cardano foundation": {
    domain: "cardanofoundation.org",
    careersUrl: "https://cardanofoundation.org/en/careers/",
    localLogo: "/logos/cardano.svg",
  },
  wyden: {
    domain: "wyden.io",
    careersUrl: "https://www.wyden.io/careers",
    localLogo: "/logos/wyden.png",
  },
  mathrix: {
    domain: "mathrix.com",
    careersUrl: "https://mathrix.com/careers",
    localLogo: "/logos/mathrix.png",
  },
  "ethereum foundation": {
    domain: "ethereum.org",
    careersUrl: "https://ethereum.org/en/community/get-involved/",
    localLogo: "/logos/ethereum.png",
  },
  fireblocks: {
    domain: "fireblocks.com",
    careersUrl: "https://www.fireblocks.com/careers/",
    localLogo: "/logos/fireblocks.svg",
  },
  copper: {
    domain: "copper.co",
    careersUrl: "https://copper.co/careers",
    localLogo: "/logos/copper.png",
  },
  ripple: {
    domain: "ripple.com",
    careersUrl: "https://ripple.com/careers/",
    localLogo: "/logos/ripple.svg",
  },
  swissblock: {
    domain: "swissblock.net",
    careersUrl: "https://www.swissblock.net/careers",
    localLogo: "/logos/swissblock.png",
  },
  chainsecurity: {
    domain: "chainsecurity.com",
    careersUrl: "https://www.chainsecurity.com/careers",
    localLogo: "/logos/chainsecurity.png",
  },
  "anapaya systems": {
    domain: "anapaya.net",
    careersUrl: "https://www.anapaya.net/careers",
    localLogo: "/logos/anapaya.png",
  },
  anapaya: {
    domain: "anapaya.net",
    careersUrl: "https://www.anapaya.net/careers",
    localLogo: "/logos/anapaya.png",
  },
  vontobel: {
    domain: "vontobel.com",
    careersUrl: "https://www.vontobel.com/en-ch/about-vontobel/careers/",
    localLogo: "/logos/vontobel.svg",
  },
  "julius bär": {
    domain: "juliusbaer.com",
    careersUrl: "https://www.juliusbaer.com/en/careers/",
    localLogo: "/logos/juliusbaer.png",
  },
  "julius baer": {
    domain: "juliusbaer.com",
    careersUrl: "https://www.juliusbaer.com/en/careers/",
    localLogo: "/logos/juliusbaer.png",
  },
  "pwc schweiz": {
    domain: "pwc.ch",
    careersUrl: "https://www.pwc.ch/en/careers.html",
    localLogo: "/logos/pwc.png",
  },
  postfinance: {
    domain: "postfinance.ch",
    careersUrl: "https://www.postfinance.ch/en/about-us/jobs-careers.html",
    localLogo: "/logos/postfinance.png",
  },
  "ey schweiz": {
    domain: "ey.com",
    careersUrl: "https://www.ey.com/en_ch/careers",
    localLogo: "/logos/ey.svg",
  },
};

/** Hosts, die nie die Firma selbst sind (ATS, Jobboards, Social). */
const JOB_BOARD_HOSTS = [
  "greenhouse.io",
  "grnh.se",
  "lever.co",
  "workday.com",
  "myworkdayjobs.com",
  "personio.de",
  "personio.com",
  "join.com",
  "onlyfy.jobs",
  "onlyfy.com",
  "salesforce-sites.com",
  "recruitee.com",
  "smartrecruiters.com",
  "workable.com",
  "breezy.hr",
  "ashbyhq.com",
  "rippling.com",
  "bamboohr.com",
  "icims.com",
  "swissdevjobs.ch",
  "linkedin.com",
  "indeed.com",
  "glassdoor.com",
];

function profileKey(company: string): string {
  return company.trim().toLowerCase();
}

function isJobBoardHost(hostname: string): boolean {
  return JOB_BOARD_HOSTS.some(
    (board) => hostname === board || hostname.endsWith(`.${board}`),
  );
}

function domainFromUrl(url: string | null | undefined): string | null {
  if (!url) return null;

  try {
    const hostname = new URL(url).hostname.replace(/^www\./, "");
    if (!hostname) return null;
    return isJobBoardHost(hostname) ? null : hostname;
  } catch {
    return null;
  }
}

/** Lokaler Logo-Pfad oder Domain für den Favicon-Abruf – null bedeutet Monogramm-Badge. */
export function companyDomain(
  company: string,
  applyUrl?: string | null,
  options?: { sourceUrl?: string | null; sourceSite?: string | null },
): string | null {
  const profile = COMPANY_PROFILES[profileKey(company)];
  if (profile?.noLogo) return null;
  if (profile?.localLogo) return profile.localLogo;
  if (profile?.domain) return profile.domain;

  const fromApply = domainFromUrl(applyUrl);
  if (fromApply) return fromApply;

  if (options?.sourceSite === "direct") {
    return domainFromUrl(options.sourceUrl);
  }

  return null;
}

/** Offizielle Karriereseite als Fallback für kaputte Bewerbungs-Links. */
export function companyCareersUrl(company: string): string | null {
  return COMPANY_PROFILES[profileKey(company)]?.careersUrl ?? null;
}

/** Logo-URL: lokales Asset aus /logos/, direkte Bild-URL oder Google S2 Favicon (sz=128). */
export function companyLogoUrl(domainOrUrl: string): string {
  if (domainOrUrl.startsWith("/") || domainOrUrl.startsWith("http://") || domainOrUrl.startsWith("https://")) {
    return domainOrUrl;
  }
  return `https://www.google.com/s2/favicons?domain=${encodeURIComponent(domainOrUrl)}&sz=128`;
}