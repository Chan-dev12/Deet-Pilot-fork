import { useSelection } from "@/app/context";
import { ExportButton } from "./ExportButton";

/** Clarification + deviation registers workbook for the selected equipment (hidden without one). */
export function RegistersExport() {
  const { equipmentId } = useSelection();
  if (!equipmentId) return null;
  return (
    <ExportButton
      path={`/equipment/${equipmentId}/registers/export`}
      fallbackName="Registers.xlsx"
      label="Export registers (Excel)"
      size="md"
    />
  );
}
