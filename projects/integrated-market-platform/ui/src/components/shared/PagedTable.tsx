import { useState, type ReactNode } from "react";

const PAGE_SIZE = 50;

export function PagedTable<Row>({ rows, children }: {
  rows: readonly Row[];
  children: (pageRows: readonly Row[]) => ReactNode;
}) {
  const [page, setPage] = useState(0);
  const lastPage = Math.max(0, Math.ceil(rows.length / PAGE_SIZE) - 1);
  const activePage = Math.min(page, lastPage);
  const start = activePage * PAGE_SIZE;
  const end = Math.min(rows.length, start + PAGE_SIZE);

  return (
    <>
      <div className="imp-research-table-scroll">{children(rows.slice(start, end))}</div>
      {lastPage > 0 ? (
        <div className="imp-research-table-controls">
          <span aria-live="polite">Rows {start + 1}–{end} of {rows.length}</span>
          <button type="button" className="imp-shell-button" disabled={activePage === 0} onClick={() => setPage(activePage - 1)}>Previous rows</button>
          <button type="button" className="imp-shell-button" disabled={activePage === lastPage} onClick={() => setPage(activePage + 1)}>Next rows</button>
        </div>
      ) : null}
    </>
  );
}
