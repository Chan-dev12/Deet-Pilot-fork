// Evidence for a compliance result: verbatim quote + document + location label (P1).
import type { Evidence } from "@/api/types";

export function EvidenceList({ evidence }: { evidence: Evidence[] }) {
  if (evidence.length === 0) return <span className="text-xs text-muted">No evidence found in the offer</span>;
  const [first, ...rest] = evidence;
  return (
    <div className="max-w-72 space-y-1 text-xs">
      {first && <EvidenceItem e={first} />}
      {rest.length > 0 && (
        <details>
          <summary className="cursor-pointer text-accent hover:underline">
            {rest.length} more evidence item{rest.length === 1 ? "" : "s"}
          </summary>
          <div className="mt-1 space-y-1">
            {rest.map((e, i) => (
              <EvidenceItem key={i} e={e} />
            ))}
          </div>
        </details>
      )}
    </div>
  );
}

function EvidenceItem({ e }: { e: Evidence }) {
  return (
    <div>
      <blockquote className="rounded border-l-2 border-slate-300 bg-slate-50 px-2 py-0.5 font-mono text-xxs whitespace-pre-wrap text-slate-800">
        {e.quote}
      </blockquote>
      <p className="mt-0.5 text-xxs text-muted">
        {e.document_name ?? "Offer document"} · {e.label ?? "location not recorded"}
      </p>
    </div>
  );
}
