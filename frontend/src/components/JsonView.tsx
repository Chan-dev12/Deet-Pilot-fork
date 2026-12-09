/** Read-only pretty-printed JSON (audit before/after, conversion records). */
export function JsonView({ value, label }: { value: unknown; label: string }) {
  return (
    <figure className="min-w-0">
      <figcaption className="mb-1 text-xxs font-semibold tracking-wide text-slate-500 uppercase">
        {label}
      </figcaption>
      {value === null || value === undefined ? (
        <p className="text-xs text-muted">–</p>
      ) : (
        <pre className="max-h-72 overflow-auto rounded bg-slate-900 p-2.5 text-xs leading-relaxed text-slate-100">
          {JSON.stringify(value, null, 2)}
        </pre>
      )}
    </figure>
  );
}
