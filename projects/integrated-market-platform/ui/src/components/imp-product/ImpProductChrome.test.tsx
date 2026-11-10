import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ImpProductChrome } from "./ImpProductChrome";

vi.mock("../../api/hooks", () => ({
  usePaperPortfolioQuery: () => ({ data: undefined }),
  // The command search resolves tickers through this hook; a resolved result is what turns a typed
  // symbol into the verified Screen and Open workspace actions.
  useInstrumentSelectorQuery: (query: string) => ({
    data: query
      ? { results: [{ instrument_id: query.toUpperCase(), display_label: query.toUpperCase() }], total: 1 }
      : undefined,
    isLoading: false,
    isError: false,
  }),
}));

function renderChrome(overrides: Partial<Parameters<typeof ImpProductChrome>[0]> = {}) {
  const onSelectNav = vi.fn();
  const onOpenSettings = vi.fn();
  const onOpenDiagnostics = vi.fn();
  render(
    <MemoryRouter>
      <ImpProductChrome
        mode="DEMO"
        onUiMode={() => undefined}
        activeNav="screener"
        onSelectNav={onSelectNav}
        onOpenPanel={() => undefined}
        session={{ label: "Replay session", detail: "NYSE 09:31 ET", tone: "replay" }}
        onOpenSettings={onOpenSettings}
        onOpenDiagnostics={onOpenDiagnostics}
        topStack={<div>stack</div>}
        {...overrides}
      >
        <main id="imp-main-content" tabIndex={-1}>
          <input id="screener-search-input" aria-label="Search instruments" />
          Workstation
        </main>
      </ImpProductChrome>
    </MemoryRouter>,
  );
  return { onSelectNav, onOpenSettings, onOpenDiagnostics };
}

describe("ImpProductChrome unified header", () => {
  beforeEach(() => {
    Object.defineProperty(window, "matchMedia", {
      writable: true,
      value: vi.fn().mockImplementation((query: string) => ({
        matches: false,
        media: query,
        onchange: null,
        addListener: vi.fn(),
        removeListener: vi.fn(),
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
        dispatchEvent: vi.fn(),
      })),
    });
  });

  it("renders exactly three primary destinations and no legacy sidebar", () => {
    renderChrome();
    const nav = screen.getByRole("navigation", { name: "Primary" });
    expect(within(nav).getAllByRole("button").map((button) => button.textContent)).toEqual([
      "Screener",
      "Portfolio",
      "Research",
    ]);
    expect(document.querySelector(".imp-product-sidebar")).toBeNull();
    expect(screen.queryByText("Command")).not.toBeInTheDocument();
    expect(screen.queryByText("Control")).not.toBeInTheDocument();
  });

  it("delegates primary navigation and header utilities", () => {
    const { onSelectNav, onOpenSettings, onOpenDiagnostics } = renderChrome();
    const nav = screen.getByRole("navigation", { name: "Primary" });
    fireEvent.click(within(nav).getByRole("button", { name: "Portfolio" }));
    expect(onSelectNav).toHaveBeenCalledWith("portfolio");

    fireEvent.click(screen.getByRole("button", { name: "Settings" }));
    expect(onOpenSettings).toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Diagnostics" }));
    expect(onOpenDiagnostics).toHaveBeenCalled();
  });

  it("shows session status and a Live-off execution posture", () => {
    renderChrome();
    expect(screen.getByRole("status", { name: "Market and session status" })).toHaveTextContent(
      "Replay session",
    );
    expect(screen.getByLabelText("Execution posture")).toHaveTextContent("Live off");
  });

  it("exposes a skip link, restoration affordance, and keyboard help", () => {
    const onRestore = vi.fn();
    renderChrome({
      restoration: { count: 2, onRestore, onDismiss: vi.fn() },
    });
    expect(screen.getByRole("link", { name: "Skip to main content" })).toHaveAttribute(
      "href",
      "#imp-main-content",
    );
    fireEvent.click(screen.getByRole("button", { name: "Restore windows" }));
    expect(onRestore).toHaveBeenCalled();

    fireEvent.keyDown(window, { key: "?" });
    const dialog = screen.getByRole("dialog", { name: "Keyboard shortcuts" });
    expect(within(dialog).getByRole("row", { name: /Ctrl\/Cmd\+K/ })).toBeInTheDocument();
    expect(within(dialog).getByRole("row", { name: /^\/ / })).toBeInTheDocument();
    fireEvent.keyDown(window, { key: "Escape" });
    expect(screen.queryByRole("dialog", { name: "Keyboard shortcuts" })).not.toBeInTheDocument();
  });

  it("focuses Screener search from / and global search from Ctrl+K, ignoring typing targets", () => {
    renderChrome();
    const screenerSearch = screen.getByRole("textbox", { name: "Search instruments" });
    const commandSearch = screen.getByRole("searchbox", {
      name: "Search symbols, panels, or tools",
    });

    fireEvent.keyDown(window, { key: "/" });
    expect(screenerSearch).toHaveFocus();

    screenerSearch.blur();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    expect(commandSearch).toHaveFocus();

    fireEvent.keyDown(commandSearch, { key: "/" });
    expect(commandSearch).toHaveFocus();
    expect(screenerSearch).not.toHaveFocus();
  });

  it("offers panel and symbol actions from the utility search without a Command page", () => {
    renderChrome();
    const search = screen.getByRole("searchbox");
    fireEvent.focus(search);
    const list = screen.getByRole("listbox", { name: "Search suggestions" });
    expect(within(list).getByRole("option", { name: /Portfolio/ })).toBeInTheDocument();
    expect(within(list).getByRole("option", { name: /Research/ })).toBeInTheDocument();

    fireEvent.change(search, { target: { value: "NVDA" } });
    expect(within(list).getByRole("option", { name: /Screen NVDA/ })).toBeInTheDocument();
    expect(within(list).getByRole("option", { name: /Open NVDA Workspace/ })).toBeInTheDocument();
  });
});
