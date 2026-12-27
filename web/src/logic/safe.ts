/** Text from PDFs and letters is untrusted. Only these link schemes are ever made clickable. */
const SAFE_SCHEMES = new Set(["http:", "https:", "mailto:"]);

export function safeHref(raw: string): string | null {
  const href = raw.trim();
  if (!href) return null;
  // Same page or relative paths are fine; anything with a scheme must be on the list.
  if (/^(#|\/(?!\/)|\.\.?\/)/.test(href)) return href;
  try {
    const u = new URL(href);
    return SAFE_SCHEMES.has(u.protocol) ? u.href : null;
  } catch {
    return null;
  }
}
