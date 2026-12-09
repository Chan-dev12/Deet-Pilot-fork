import { ApiError, errorMessage } from "@/api/client";
import { Alert } from "@/components/ui";

/** Renders a failed request: RFC 9457 title/detail and, for gate failures, the blockers list. */
export function ProblemAlert({ error, title }: { error: unknown; title?: string }) {
  if (!error) return null;
  const blockers = error instanceof ApiError ? error.blockers : [];
  return (
    <Alert tone="bad" title={title ?? "The request was refused"}>
      <p>{errorMessage(error)}</p>
      {blockers.length > 0 && (
        <ul className="mt-1 list-disc pl-4">
          {blockers.map((b, i) => (
            <li key={`${b.code}-${i}`}>{b.message}</li>
          ))}
        </ul>
      )}
    </Alert>
  );
}
