import { useState, type FormEvent } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { ApiError, errorMessage } from "@/api/client";
import { useLogin } from "@/api/hooks";
import { Alert, Button, Card, FormField, Input } from "@/components/ui";

function safeNext(next: string | null): string {
  // Only same-app relative paths; never redirect off-site.
  return next && next.startsWith("/") && !next.startsWith("//") && !next.startsWith("/login") ? next : "/";
}

export function LoginPage() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const login = useLogin();
  const navigate = useNavigate();
  const [params] = useSearchParams();

  function submit(event: FormEvent) {
    event.preventDefault();
    login.mutate(
      { username: username.trim(), password },
      { onSuccess: () => navigate(safeNext(params.get("next")), { replace: true }) },
    );
  }

  const error = login.error
    ? login.error instanceof ApiError && login.error.status === 401
      ? "Incorrect username or password."
      : errorMessage(login.error)
    : null;

  return (
    <div className="flex min-h-full items-center justify-center bg-slate-100 p-6">
      <Card className="w-full max-w-sm">
        <form onSubmit={submit} className="space-y-4 p-6">
          <div>
            <h1 className="text-lg font-semibold text-ink">DataSheet Pilot</h1>
            <p className="text-sm text-muted">Sign in with your local account.</p>
          </div>
          <FormField label="Username" required>
            {(props) => (
              <Input
                {...props}
                autoComplete="username"
                autoFocus
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                required
              />
            )}
          </FormField>
          <FormField label="Password" required>
            {(props) => (
              <Input
                {...props}
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
              />
            )}
          </FormField>
          {error && <Alert tone="bad">{error}</Alert>}
          <Button type="submit" className="w-full" loading={login.isPending}>
            Sign in
          </Button>
          <p className="text-xs text-muted">
            Accounts are created by an administrator with{" "}
            <code className="rounded bg-slate-100 px-1">python -m app.cli create-user</code>. There are no
            default passwords.
          </p>
        </form>
      </Card>
    </div>
  );
}
