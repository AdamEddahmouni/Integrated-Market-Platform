import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { useState } from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { Link, MemoryRouter, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { describe, expect, it } from "vitest";

const APP_ORIGIN = "http://127.0.0.1:5173";

function LocationProbe() {
  const location = useLocation();
  return <output data-testid="location">{`${location.pathname}${location.search}`}</output>;
}

function NavigateButton({ to }: { to: string }) {
  const navigate = useNavigate();
  const [message, setMessage] = useState("");
  return (
    <>
      <button
        type="button"
        onClick={() => {
          try {
            navigate(to);
            setMessage("");
          } catch (error) {
            setMessage(error instanceof Error ? error.message : String(error));
          }
        }}
      >
        go
      </button>
      <output data-testid="nav-error">{message}</output>
    </>
  );
}

function assertSameOrigin(href: string | null) {
  expect(href).toBeTruthy();
  expect(new URL(href!, APP_ORIGIN).origin).toBe(APP_ORIGIN);
}

describe("React Router navigation boundaries", () => {
  it("renders the client with createRoot and does not hydrate serialized server errors", () => {
    const main = readFileSync(resolve(import.meta.dirname, "../main.tsx"), "utf8");
    const app = readFileSync(resolve(import.meta.dirname, "../App.tsx"), "utf8");
    expect(main).toContain("createRoot");
    expect(main).not.toContain("hydrateRoot");
    expect(`${main}\n${app}`).not.toContain("deserializeErrors");
    expect(app).toContain("<BrowserRouter>");
  });

  it("rejects a backslash destination instead of navigating externally", () => {
    render(
      <MemoryRouter initialEntries={["/workspace/AAPL"]}>
        <LocationProbe />
        <NavigateButton to={"\\\\evil.example\\phish"} />
      </MemoryRouter>,
    );
    fireEvent.click(screen.getByRole("button", { name: "go" }));
    expect(screen.getByTestId("nav-error").textContent).toMatch(/External navigation is not allowed/);
    expect(screen.getByTestId("location").textContent).toBe("/workspace/AAPL");
  });

  it("rejects a protocol-relative destination instead of navigating externally", () => {
    render(
      <MemoryRouter initialEntries={["/radar?desk=signals"]}>
        <LocationProbe />
        <NavigateButton to="//evil.example/phish" />
      </MemoryRouter>,
    );
    fireEvent.click(screen.getByRole("button", { name: "go" }));
    expect(screen.getByTestId("nav-error").textContent).toMatch(/External navigation is not allowed/);
    expect(screen.getByTestId("location").textContent).toBe("/radar?desk=signals");
  });

  it("rejects an explicit external URL from useNavigate", () => {
    render(
      <MemoryRouter initialEntries={["/portfolio"]}>
        <LocationProbe />
        <NavigateButton to="https://evil.example/phish" />
      </MemoryRouter>,
    );
    fireEvent.click(screen.getByRole("button", { name: "go" }));
    expect(screen.getByTestId("nav-error").textContent).toMatch(/External navigation is not allowed/);
    expect(screen.getByTestId("location").textContent).toBe("/portfolio");
  });

  it("does not follow a backslash link inside the application router", () => {
    render(
      <MemoryRouter initialEntries={["/workspace/AAPL?panel=squeeze"]}>
        <LocationProbe />
        <Link to={"\\\\evil.example\\phish"}>unsafe</Link>
      </MemoryRouter>,
    );
    fireEvent.click(screen.getByRole("link", { name: "unsafe" }));
    expect(screen.getByTestId("location").textContent).toBe("/workspace/AAPL?panel=squeeze");
  });

  it("keeps an encoded external-looking path on the application origin", () => {
    render(
      <MemoryRouter initialEntries={["/workspace/AAPL"]}>
        <LocationProbe />
        <NavigateButton to="/%2F%2Fevil.example/%5Cphish?panel=squeeze" />
        <Routes>
          <Route path="*" element={null} />
        </Routes>
      </MemoryRouter>,
    );
    fireEvent.click(screen.getByRole("button", { name: "go" }));
    assertSameOrigin(screen.getByTestId("location").textContent);
    expect(screen.getByTestId("location").textContent).toContain("panel=squeeze");
  });

  it("preserves the query string on an established workspace link", () => {
    render(
      <MemoryRouter initialEntries={["/radar?desk=signals"]}>
        <LocationProbe />
        <Routes>
          <Route path="/radar" element={<Link to="/workspace/AAPL?panel=squeeze">open</Link>} />
          <Route path="/workspace/:symbol" element={<p>workspace</p>} />
        </Routes>
      </MemoryRouter>,
    );
    const href = screen.getByRole("link", { name: "open" }).getAttribute("href");
    expect(href).toBe("/workspace/AAPL?panel=squeeze");
    fireEvent.click(screen.getByRole("link", { name: "open" }));
    expect(screen.getByTestId("location").textContent).toBe("/workspace/AAPL?panel=squeeze");
    expect(screen.getByText("workspace")).toBeTruthy();
  });

  it("does not let a relative parent traversal leave the application origin", () => {
    render(
      <MemoryRouter initialEntries={["/workspace/AAPL"]}>
        <Link to="../../\\evil.example">up</Link>
      </MemoryRouter>,
    );
    assertSameOrigin(screen.getByRole("link", { name: "up" }).getAttribute("href"));
  });

  it("still resolves lab and research sections against their parent paths", () => {
    function SectionRoutes({ root, section }: { root: string; section: string }) {
      return (
        <Routes>
          <Route
            path={`${root}/*`}
            element={
              <Routes>
                <Route path={section} element={<p>{`${root}/${section}`}</p>} />
                <Route path="*" element={<p>{`${root} overview`}</p>} />
              </Routes>
            }
          />
        </Routes>
      );
    }

    const { unmount } = render(
      <MemoryRouter initialEntries={["/lab/chart-lab"]}>
        <SectionRoutes root="/lab" section="chart-lab" />
      </MemoryRouter>,
    );
    expect(screen.getByText("/lab/chart-lab")).toBeTruthy();
    unmount();

    render(
      <MemoryRouter initialEntries={["/research/evidence?panel=squeeze_outcomes"]}>
        <SectionRoutes root="/research" section="evidence" />
      </MemoryRouter>,
    );
    expect(screen.getByText("/research/evidence")).toBeTruthy();
  });
});
