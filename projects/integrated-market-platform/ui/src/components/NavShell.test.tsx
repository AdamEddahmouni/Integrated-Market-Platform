import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { NavShell } from "./NavShell";

describe("NavShell", () => {
  it("renders only the three primary destinations", () => {
    render(<NavShell active="screener" onSelect={() => undefined} />);
    const nav = screen.getByRole("navigation", { name: "Primary" });
    expect(nav).toHaveClass("imp-primary-nav");
    expect(screen.getAllByRole("button").map((button) => button.textContent)).toEqual([
      "Screener",
      "Portfolio",
      "Research",
    ]);
    for (const removed of ["Command", "Radar", "Workspace", "Lab", "Control", "Settings", "Diagnostics"]) {
      expect(screen.queryByRole("button", { name: removed })).not.toBeInTheDocument();
    }
  });

  it("marks the active panel and delegates selection", () => {
    const onSelect = vi.fn();
    render(<NavShell active="portfolio" onSelect={onSelect} />);
    expect(screen.getByRole("button", { name: "Portfolio" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Screener" })).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(screen.getByRole("button", { name: "Research" }));
    expect(onSelect).toHaveBeenCalledWith("research");
  });
});
