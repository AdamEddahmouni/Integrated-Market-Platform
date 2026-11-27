import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { NavShell } from "./NavShell";

describe("NavShell", () => {
  it("orders the Paper workflow from command through research", () => {
    render(<NavShell active="command" onSelect={() => undefined} mode="PAPER" />);
    const nav = screen.getByRole("navigation", { name: "Primary" });
    expect(nav).toHaveClass("imp-primary-nav");
    expect(screen.getAllByRole("button").map((button) => button.textContent)).toEqual([
      "Command",
      "Screener",
      "Workspace",
      "Activity",
      "Portfolio",
      "Research",
    ]);
    for (const secondary of ["Radar", "Lab", "Control", "Settings", "Diagnostics"]) {
      expect(screen.queryByRole("button", { name: secondary })).not.toBeInTheDocument();
    }
  });

  it("keeps observational modes focused on analysis rather than Paper-only activity", () => {
    render(<NavShell active="screener" onSelect={() => undefined} mode="LIVE" />);
    expect(screen.getAllByRole("button").map((button) => button.textContent)).toEqual([
      "Screener",
      "Workspace",
      "Portfolio",
      "Research",
    ]);
    expect(screen.queryByRole("button", { name: "Command" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Activity" })).not.toBeInTheDocument();
  });

  it("marks the active destination and delegates selection", () => {
    const onSelect = vi.fn();
    render(<NavShell active="portfolio" onSelect={onSelect} mode="PAPER" />);
    expect(screen.getByRole("button", { name: "Portfolio" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Screener" })).toHaveAttribute("aria-pressed", "false");
    fireEvent.click(screen.getByRole("button", { name: "Research" }));
    expect(onSelect).toHaveBeenCalledWith("research");
  });
});
