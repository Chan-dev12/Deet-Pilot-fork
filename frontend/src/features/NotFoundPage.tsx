import { Link } from "react-router";
import { Card, EmptyState } from "@/components/ui";

export function NotFoundPage() {
  return (
    <Card>
      <EmptyState
        title="Page not found"
        action={
          <Link to="/" className="text-sm font-medium text-accent hover:underline">
            Back to Dashboard
          </Link>
        }
      >
        The address does not match any section of DataSheet Pilot.
      </EmptyState>
    </Card>
  );
}
