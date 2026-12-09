// Engineer comments and technical summary of the evaluation (PATCH; audited).
import { useEffect, useState, type FormEvent } from "react";
import { useUpdateTbe } from "@/api/hooks";
import type { Tbe } from "@/api/types";
import { usePermissions } from "@/app/auth";
import { ProblemAlert } from "@/components/common";
import { Alert, Button, FormField, Textarea } from "@/components/ui";

export function TbeTextForm({ tbe, equipmentId }: { tbe: Tbe; equipmentId: string }) {
  const { canEdit } = usePermissions();
  const update = useUpdateTbe(equipmentId);
  const editable = canEdit && tbe.state !== "approved";
  const [comments, setComments] = useState(tbe.engineer_comments ?? "");
  const [summary, setSummary] = useState(tbe.technical_summary ?? "");
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    setComments(tbe.engineer_comments ?? "");
    setSummary(tbe.technical_summary ?? "");
  }, [tbe.id, tbe.engineer_comments, tbe.technical_summary]);

  const dirty = comments !== (tbe.engineer_comments ?? "") || summary !== (tbe.technical_summary ?? "");

  function submit(event: FormEvent) {
    event.preventDefault();
    setSaved(false);
    update.mutate(
      { tid: tbe.id, body: { engineer_comments: comments, technical_summary: summary } },
      { onSuccess: () => setSaved(true) },
    );
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <div className="grid grid-cols-2 gap-4">
        <FormField label="Technical summary">
          {(props) => (
            <Textarea
              {...props}
              value={summary}
              readOnly={!editable}
              onChange={(e) => {
                setSaved(false);
                setSummary(e.target.value);
              }}
            />
          )}
        </FormField>
        <FormField label="Engineer comments">
          {(props) => (
            <Textarea
              {...props}
              value={comments}
              readOnly={!editable}
              onChange={(e) => {
                setSaved(false);
                setComments(e.target.value);
              }}
            />
          )}
        </FormField>
      </div>
      {editable && (
        <Button type="submit" variant="secondary" disabled={!dirty} loading={update.isPending}>
          Save text
        </Button>
      )}
      {saved && !dirty && <Alert tone="ok">Saved.</Alert>}
      {update.error && <ProblemAlert error={update.error} title="Text not saved" />}
    </form>
  );
}
