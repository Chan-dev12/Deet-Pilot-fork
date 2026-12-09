// Spreadsheet view of a parsed xlsx document (GET /documents/{did}/content), with the source cell
// highlighted and scrolled into view. Cells are shown verbatim as parsed.
import { useEffect, useMemo, useRef, useState } from "react";
import type { ContentCell, DocumentContent } from "@/api/types";
import { Tabs } from "@/components/ui";
import { cn } from "@/lib/cn";
import { columnLetter } from "./lib";

const MAX_ROWS = 1000;
const MAX_COLS = 52;

export function SheetGrid({
  content,
  sheet,
  cell,
}: {
  content: DocumentContent;
  /** Sheet of the highlighted source cell, if any. */
  sheet: string | null;
  /** A1 reference of the highlighted source cell, if any. */
  cell: string | null;
}) {
  const sheets = content.sheets.length > 0 ? content.sheets : ["Sheet"];
  const [active, setActive] = useState<string>(sheet ?? sheets[0] ?? "Sheet");
  const highlightRef = useRef<HTMLTableCellElement>(null);

  // Follow the selected field to its sheet.
  useEffect(() => {
    if (sheet) setActive(sheet);
  }, [sheet, cell]);

  const grid = useMemo(() => {
    const map = new Map<string, ContentCell>();
    let maxRow = -1;
    let maxCol = -1;
    for (const row of content.rows) {
      if (content.sheets.length > 0 && row.sheet !== active) continue;
      for (const c of row.cells) {
        const r = c.location.row_index;
        const k = c.location.col_index;
        if (r === null || k === null) continue;
        map.set(`${r}:${k}`, c);
        maxRow = Math.max(maxRow, r);
        maxCol = Math.max(maxCol, k);
      }
    }
    return { map, rows: maxRow + 1, cols: maxCol + 1 };
  }, [content, active]);

  useEffect(() => {
    highlightRef.current?.scrollIntoView({ block: "center", inline: "center" });
  }, [active, cell, grid]);

  const rowCount = Math.min(grid.rows, MAX_ROWS);
  const colCount = Math.min(grid.cols, MAX_COLS);
  const truncated = grid.rows > MAX_ROWS || grid.cols > MAX_COLS;
  const isHighlight = (c: ContentCell | undefined) =>
    !!c && !!cell && c.location.cell === cell && (sheet === null || c.location.sheet === sheet);

  return (
    <div className="flex min-h-0 flex-col">
      {sheets.length > 1 && (
        <Tabs
          label="Worksheets"
          items={sheets.map((s) => ({ key: s, label: s }))}
          value={active}
          onChange={setActive}
        />
      )}
      {truncated && (
        <p className="px-2 py-1 text-xxs text-muted">
          Showing the first {rowCount} rows and {colCount} columns of this sheet.
        </p>
      )}
      {grid.rows === 0 ? (
        <p className="p-4 text-sm text-muted">This sheet has no parsed cells.</p>
      ) : (
        <div className="max-h-[60vh] overflow-auto border-t border-line">
          <table className="border-collapse font-mono text-xxs" aria-label={`Worksheet ${active}`}>
            <thead className="sticky top-0 z-10 bg-slate-100">
              <tr>
                <th scope="col" className="sticky left-0 z-20 border border-slate-300 bg-slate-100 px-1">
                  <span className="sr-only">Row</span>
                </th>
                {Array.from({ length: colCount }, (_, k) => (
                  <th
                    key={k}
                    scope="col"
                    className="border border-slate-300 px-1 font-semibold text-slate-600"
                  >
                    {columnLetter(k)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {Array.from({ length: rowCount }, (_, r) => (
                <tr key={r}>
                  <th
                    scope="row"
                    className="sticky left-0 border border-slate-300 bg-slate-100 px-1 text-right font-semibold text-slate-600"
                  >
                    {r + 1}
                  </th>
                  {Array.from({ length: colCount }, (_, k) => {
                    const c = grid.map.get(`${r}:${k}`);
                    const hit = isHighlight(c);
                    return (
                      <td
                        key={k}
                        ref={hit ? highlightRef : undefined}
                        title={c ? `${c.label ?? ""} ${c.text}`.trim() : undefined}
                        aria-current={hit ? "location" : undefined}
                        className={cn(
                          "max-w-48 truncate border border-slate-200 px-1 py-0.5 whitespace-nowrap",
                          hit
                            ? "bg-amber-100 font-semibold text-ink outline-2 -outline-offset-2 outline-amber-600"
                            : "text-slate-800",
                        )}
                      >
                        {c?.text ?? ""}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
