import { describe, expect, it } from "vitest";
import { readFiltersParam, readSelectionParam, writeFiltersParam } from "./screenerUrl";

describe("screener URL state", () => {
  const rule = { id: "a", field: "rel_volume", operator: "gte", value: 2 };

  it("round-trips filters through the f parameter", () => {
    const search = `?f=${encodeURIComponent(String(writeFiltersParam([rule])))}`;
    expect(readFiltersParam(search)).toEqual([rule]);
  });

  it("distinguishes an absent parameter from an empty one", () => {
    expect(readFiltersParam("?universe=US_EQUITIES")).toBeNull();
    expect(readFiltersParam("?f=%5B%5D")).toEqual([]);
    // No filters means no parameter at all, so a clean URL stays clean.
    expect(writeFiltersParam([])).toBeNull();
  });

  it("ignores a malformed link instead of applying part of it", () => {
    expect(readFiltersParam("?f=not-json")).toBeNull();
    expect(readFiltersParam(`?f=${encodeURIComponent(JSON.stringify({ id: "a" }))}`)).toBeNull();
    expect(readFiltersParam(`?f=${encodeURIComponent(JSON.stringify([{ id: "a", field: "price" }]))}`)).toBeNull();
    expect(readFiltersParam(`?f=${encodeURIComponent(JSON.stringify([{ ...rule, value: [] }]))}`)).toBeNull();
    expect(readFiltersParam(`?f=${encodeURIComponent(JSON.stringify([{ ...rule, value: {} }]))}`)).toBeNull();
    expect(readFiltersParam(`?f=${encodeURIComponent(JSON.stringify([{ ...rule, operator: "" }]))}`)).toBeNull();
  });

  it("accepts list values and reads a selection", () => {
    const listRule = { id: "b", field: "sector", operator: "in", value: ["Tech", "Energy"] };
    expect(readFiltersParam(`?f=${encodeURIComponent(JSON.stringify([listRule]))}`)).toEqual([listRule]);
    expect(readSelectionParam("?sel=AAPL")).toBe("AAPL");
    expect(readSelectionParam("?sel=")).toBeNull();
    expect(readSelectionParam("")).toBeNull();
  });
});
