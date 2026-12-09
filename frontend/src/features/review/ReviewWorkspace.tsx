// Engineer Review workspace for one MDS revision: header, gate, split view (source | fields),
// validation and history.
import { useMemo, useState } from "react";
import { useRevision } from "@/api/hooks";
import type { Revision } from "@/api/types";
import { usePermissions } from "@/app/auth";
import { useSelection } from "@/app/context";
import { QueryState } from "@/components/QueryState";
import { Alert } from "@/components/ui";
import { FieldList } from "./FieldList";
import { GatePanel } from "./GatePanel";
import { HistoryPanel } from "./HistoryPanel";
import { RevisionHeader } from "./RevisionHeader";
import { SourceViewer } from "./SourceViewer";
import { ValidationPanel } from "./ValidationPanel";
import { allFields, canEditRevision, needsAttention, sourceDocuments } from "./lib";

function Workspace({ revision, onSwitch }: { revision: Revision; onSwitch: (rid: string) => void }) {
  const { canEdit } = usePermissions();
  const { equipmentId: selectedEquipment } = useSelection();
  const equipmentId = revision.equipment_id ?? selectedEquipment ?? "";
  const editable = canEditRevision(revision, canEdit);
  const fields = useMemo(() => allFields(revision), [revision]);
  const documents = useMemo(() => sourceDocuments(revision), [revision]);
  const [selectedKey, setSelectedKey] = useState<string | null>(
    () => (fields.find(needsAttention) ?? fields.find((f) => f.source) ?? fields[0])?.field_key ?? null,
  );
  const selected = fields.find((f) => f.field_key === selectedKey) ?? null;

  function selectField(key: string) {
    setSelectedKey(key);
    document.getElementById(`field-${key}`)?.scrollIntoView({ block: "nearest" });
  }

  return (
    <div className="space-y-4">
      <RevisionHeader revision={revision} equipmentId={equipmentId} onSwitch={onSwitch} />
      {revision.state === "draft" && !canEdit && (
        <Alert tone="info">You can view this draft. Editing needs the engineer role.</Alert>
      )}
      {revision.state !== "draft" && (
        <Alert tone="info">
          This revision is {revision.state.replace("_", " ")}; field values cannot be edited.
        </Alert>
      )}
      <GatePanel revision={revision} equipmentId={equipmentId} onSelectField={selectField} />
      <div className="grid grid-cols-[minmax(0,5fr)_minmax(0,6fr)] items-start gap-4">
        <div className="sticky top-4">
          <SourceViewer field={selected} documents={documents} />
        </div>
        <FieldList
          revision={revision}
          equipmentId={equipmentId}
          editable={editable}
          selectedKey={selectedKey}
          onSelect={setSelectedKey}
        />
      </div>
      <ValidationPanel revision={revision} equipmentId={equipmentId} editable={editable} />
      <HistoryPanel revisionId={revision.id} />
    </div>
  );
}

export function ReviewWorkspace({
  revisionId,
  onSwitch,
}: {
  revisionId: string;
  onSwitch: (rid: string) => void;
}) {
  const query = useRevision(revisionId);
  return (
    <QueryState query={query} loadingLabel="Loading revision…">
      {(rev) => <Workspace key={rev.id} revision={rev} onSwitch={onSwitch} />}
    </QueryState>
  );
}
