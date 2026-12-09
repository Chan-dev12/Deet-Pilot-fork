import { useState, type FormEvent } from "react";
import { errorMessage } from "@/api/client";
import { useCreateProject } from "@/api/hooks";
import type { HpMeans, Project } from "@/api/types";
import { Alert, Button, FormField, Input, Textarea } from "@/components/ui";
import { UnitPolicyField } from "./UnitPolicyField";

export function CreateProjectForm({ onCreated }: { onCreated: (project: Project) => void }) {
  const create = useCreateProject();
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [client, setClient] = useState("");
  const [description, setDescription] = useState("");
  const [hpMeans, setHpMeans] = useState<HpMeans | null>(null);

  function submit(event: FormEvent) {
    event.preventDefault();
    create.mutate(
      {
        code: code.trim(),
        name: name.trim(),
        client: client.trim() || undefined,
        description: description.trim() || undefined,
        settings: { hp_means: hpMeans },
      },
      {
        onSuccess: (project) => {
          setCode("");
          setName("");
          setClient("");
          setDescription("");
          setHpMeans(null);
          onCreated(project);
        },
      },
    );
  }

  return (
    <form onSubmit={submit} className="space-y-3">
      <div className="grid grid-cols-2 gap-3">
        <FormField label="Project code" required>
          {(props) => (
            <Input {...props} value={code} onChange={(e) => setCode(e.target.value)} required maxLength={64} />
          )}
        </FormField>
        <FormField label="Client">
          {(props) => <Input {...props} value={client} onChange={(e) => setClient(e.target.value)} />}
        </FormField>
      </div>
      <FormField label="Project name" required>
        {(props) => <Input {...props} value={name} onChange={(e) => setName(e.target.value)} required />}
      </FormField>
      <FormField label="Description">
        {(props) => (
          <Textarea {...props} value={description} onChange={(e) => setDescription(e.target.value)} />
        )}
      </FormField>
      <UnitPolicyField value={hpMeans} onChange={setHpMeans} />
      {create.error && <Alert tone="bad">{errorMessage(create.error)}</Alert>}
      <div className="flex justify-end">
        <Button type="submit" loading={create.isPending} disabled={!code.trim() || !name.trim()}>
          Create project
        </Button>
      </div>
    </form>
  );
}
