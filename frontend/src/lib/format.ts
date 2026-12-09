// Display helpers. Engineering numbers are strings from the API and are shown verbatim:
// the frontend never does arithmetic on them (P2).

const dateTime = new Intl.DateTimeFormat(undefined, {
  year: "numeric",
  month: "short",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
});

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "–";
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : dateTime.format(d);
}

/** File size for display only (not an engineering value). */
export function formatBytes(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined) return "–";
  if (bytes < 1024) return `${bytes} B`;
  const kb = bytes / 1024;
  if (kb < 1024) return `${kb.toFixed(1)} KB`;
  return `${(kb / 1024).toFixed(1)} MB`;
}

/** "rated_flow" -> "Rated flow" for keys that have no display name in the payload. */
export function humanize(key: string | null | undefined): string {
  if (!key) return "–";
  const text = key.replace(/[_-]+/g, " ").trim();
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** Value + unit joined for display; returns "–" when there is no value. */
export function valueWithUnit(value: string | null | undefined, unit?: string | null): string {
  if (value === null || value === undefined || value === "") return "–";
  return unit ? `${value} ${unit}` : value;
}

export function dash(value: string | number | null | undefined): string {
  return value === null || value === undefined || value === "" ? "–" : String(value);
}
