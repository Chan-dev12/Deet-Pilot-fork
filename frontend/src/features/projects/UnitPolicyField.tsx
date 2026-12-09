import type { HpMeans } from "@/api/types";
import { FormField, Select } from "@/components/ui";

export const HP_OPTIONS: { value: HpMeans | ""; label: string }[] = [
  { value: "", label: "Not set — bare HP stays ambiguous (not converted)" },
  { value: "mechanical", label: "Mechanical horsepower (hp)" },
  { value: "electrical", label: "Electrical horsepower" },
  { value: "metric", label: "Metric horsepower (PS)" },
];

export function hpLabel(value: HpMeans | null | undefined): string {
  return HP_OPTIONS.find((o) => o.value === (value ?? ""))?.label ?? String(value);
}

/** Project unit policy: what a bare "HP" means in this project's documents (D9, DA-015). */
export function UnitPolicyField({
  value,
  onChange,
  disabled,
}: {
  value: HpMeans | null;
  onChange: (value: HpMeans | null) => void;
  disabled?: boolean;
}) {
  return (
    <FormField
      label="Unit policy: bare “HP” means"
      hint={
        <>
          <strong>DA-015.</strong> A power value written only as “HP” is ambiguous. When this is not set,
          such values are kept as stated, flagged and never converted. Bare gpm and an unstated pressure
          basis always stay ambiguous.
        </>
      }
    >
      {(props) => (
        <Select
          {...props}
          value={value ?? ""}
          disabled={disabled}
          onChange={(e) => onChange((e.target.value || null) as HpMeans | null)}
        >
          {HP_OPTIONS.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </Select>
      )}
    </FormField>
  );
}
