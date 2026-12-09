import { useState, type FormEvent } from "react";
import { errorMessage } from "@/api/client";
import { useCreateEquipment } from "@/api/hooks";
import type { Equipment } from "@/api/types";
import { Alert, Button, FormField, Input } from "@/components/ui";

export function CreateEquipmentForm({
  projectId,
  onCreated,
}: {
  projectId: string;
  onCreated: (equipment: Equipment) => void;
}) {
  const create = useCreateEquipment(projectId);
  const [tag, setTag] = useState("");
  const [service, setService] = useState("");

  function submit(event: FormEvent) {
    event.preventDefault();
    create.mutate(
      { tag: tag.trim(), service: service.trim() || undefined },
      {
        onSuccess: (eq) => {
          setTag("");
          setService("");
          onCreated(eq);
        },
      },
    );
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <p className="text-xs text-muted">Equipment type: centrifugal pump (the only type in this MVP).</p>
      <FormField label="Equipment tag" required hint="For example P-101.">
        {(props) => <Input {...props} value={tag} onChange={(e) => setTag(e.target.value)} required />}
      </FormField>
      <FormField label="Service">
        {(props) => <Input {...props} value={service} onChange={(e) => setService(e.target.value)} />}
      </FormField>
      {create.error && <Alert tone="bad">{errorMessage(create.error)}</Alert>}
      <div className="flex justify-end">
        <Button type="submit" loading={create.isPending} disabled={!tag.trim()}>
          Add equipment
        </Button>
      </div>
    </form>
  );
}
