import type { ReactNode } from "react";
import type { UseQueryResult } from "@tanstack/react-query";
import { errorMessage } from "@/api/client";
import { Alert, Button, PageLoading } from "@/components/ui";

/**
 * Renders loading and error states for a query; calls `children` with the data once loaded.
 * Use for page-level data so every page handles failures the same way.
 */
export function QueryState<T>({
  query,
  children,
  loadingLabel,
}: {
  query: UseQueryResult<T>;
  children: (data: T) => ReactNode;
  loadingLabel?: string;
}) {
  if (query.isPending) return <PageLoading label={loadingLabel} />;
  if (query.isError) {
    return (
      <Alert tone="bad" title="Could not load data">
        <p>{errorMessage(query.error)}</p>
        <Button size="sm" variant="secondary" className="mt-2" onClick={() => void query.refetch()}>
          Try again
        </Button>
      </Alert>
    );
  }
  return <>{children(query.data)}</>;
}
