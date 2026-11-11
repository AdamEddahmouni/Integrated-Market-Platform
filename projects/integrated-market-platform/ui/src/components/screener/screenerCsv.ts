export type CsvCell = string | number | null | undefined;

function csvCell(value: CsvCell): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "number") return Number.isFinite(value) ? String(value) : "";
  // A leading =, +, -, @ would run as a formula when the file is opened in a spreadsheet.
  const text = /^[=+\-@\t\r]/.test(value) ? `'${value}` : value;
  return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

export function csvText(headers: string[], rows: CsvCell[][]): string {
  return [headers, ...rows].map((row) => row.map(csvCell).join(",")).join("\r\n") + "\r\n";
}

/** What the file actually contains: the loaded rows, and how many matched in total. */
export type CsvScope = { rows: number; total?: number | null };

export function csvFileName(universe: string, at: Date = new Date(), scope?: CsvScope): string {
  const stamp = at.toISOString().slice(0, 16).replace(/[-:]/g, "").replace("T", "-");
  const extent = scope
    ? `-loaded-${scope.rows}${scope.total != null && scope.total !== scope.rows ? `-of-${scope.total}` : ""}`
    : "";
  return `screener-${universe.toLowerCase().replace(/_/g, "-")}${extent}-${stamp}Z.csv`;
}

export function downloadCsv(name: string, text: string): void {
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url; link.download = name;
  document.body.appendChild(link); link.click(); link.remove();
  URL.revokeObjectURL(url);
}
