import type { Ref } from "react";

export type RowDetailItem = { key: string; label: string; value: string; detail: string };

/**
 * A row's visible values with the provenance of each one. The grid's `title` tooltips need a hover, which a
 * keyboard or touch operator does not have, so the same detail is offered here as ordinary text.
 */
export function ScreenerRowDetail({ symbol, items, onClose, dialogRef }: {
  symbol: string;
  items: RowDetailItem[];
  onClose: () => void;
  dialogRef: Ref<HTMLDivElement>;
}) {
  return <div className="screener-modal-backdrop" onPointerDown={(event) => { if (event.target === event.currentTarget) onClose(); }}>
    <div className="screener-save-dialog screener-row-detail" role="dialog" aria-modal="true"
      aria-label={`Row detail for ${symbol}`} ref={dialogRef}
      onKeyDown={(event) => { if (event.key === "Escape") { event.stopPropagation(); onClose(); } }}>
      <h2>{symbol}</h2>
      <p className="screener-row-detail-note">Every visible column with its value, source, state and basis, readable without a hover.</p>
      <dl className="screener-row-detail-list">
        {items.map((item) => <div key={item.key}>
          <dt>{item.label}</dt>
          <dd><strong>{item.value}</strong><small>{item.detail}</small></dd>
        </div>)}
      </dl>
      <div className="screener-popover-actions"><button type="button" onClick={onClose}>Close</button></div>
    </div>
  </div>;
}
