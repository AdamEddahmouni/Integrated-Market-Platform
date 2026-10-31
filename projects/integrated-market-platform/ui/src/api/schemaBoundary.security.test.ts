import { describe, expect, it } from "vitest";
import { z } from "zod";
import { ConnectivitySchema } from "./screenerConnectivity";
import { OptionsSchema } from "./screenerOptions";
import { ScreenerFilterSchema } from "./screener";
import { OperationStatusSchema, UpdateStatusSchema } from "./schemas";

const edge = {
  edge_id: "e",
  from_node: "a",
  to_node: "b",
  relationship_type: "related",
  relationship_class: "STRUCTURAL" as const,
  basis: "fixture",
  definition_version: null,
  evidence_state: "UNKNOWN" as const,
  explanation: "because",
  provenance: { source: "fixture" },
};

describe("Zod 4 schema boundaries", () => {
  it("accepts a partial update and rejects the wrong types", () => {
    expect(UpdateStatusSchema.parse({ status: "current" })).toEqual({ status: "current" });
    expect(UpdateStatusSchema.safeParse({ status: "" }).success).toBe(true);
    expect(UpdateStatusSchema.safeParse({}).success).toBe(false);
    expect(UpdateStatusSchema.safeParse({ status: 1 }).success).toBe(false);
    expect(UpdateStatusSchema.safeParse({ status: "current", ahead: "3" }).success).toBe(false);
    expect(UpdateStatusSchema.safeParse({ status: "current", ahead: Number.NaN }).success).toBe(false);
    expect(UpdateStatusSchema.safeParse({ status: "current", ahead: Number.POSITIVE_INFINITY }).success).toBe(false);
  });

  it("drops unexpected update fields instead of keeping them", () => {
    expect(UpdateStatusSchema.parse({ status: "current", token: "secret" })).toEqual({ status: "current" });
  });

  it("rejects a true secrets_included flag on an operation status", () => {
    const valid = { operation_id: "op-1", status: "done", secrets_included: false as const };
    expect(OperationStatusSchema.parse(valid)).toMatchObject(valid);
    expect(OperationStatusSchema.safeParse({ ...valid, secrets_included: true }).success).toBe(false);
    expect(OperationStatusSchema.safeParse({ status: "done" }).success).toBe(false);
  });

  it("accepts screener filter values and rejects a malformed nested value", () => {
    expect(ScreenerFilterSchema.parse({ id: "px", field: "price", operator: "gte", value: 10 }).value).toBe(10);
    expect(ScreenerFilterSchema.parse({ id: "x", field: "symbol", operator: "eq", value: "AAPL" }).value).toBe("AAPL");
    expect(ScreenerFilterSchema.safeParse({ id: "x", field: "symbol", operator: "in", value: ["A", "B"] }).success).toBe(true);
    expect(ScreenerFilterSchema.safeParse({ id: "", field: "symbol", operator: "eq", value: "" }).success).toBe(true);
    expect(ScreenerFilterSchema.safeParse({ field: "symbol", operator: "eq", value: "AAPL" }).success).toBe(false);
    expect(
      ScreenerFilterSchema.safeParse({ id: "x", field: "symbol", operator: "eq", value: { nested: true } }).success,
    ).toBe(false);
    expect(ScreenerFilterSchema.safeParse({ id: "x", field: "price", operator: "gte", value: "10" }).success).toBe(true);
  });

  it("enforces the options expiration date format and numeric bounds", () => {
    const expiration = OptionsSchema.shape.expirations.element.shape.expiration;
    expect(expiration.parse("2026-10-31")).toBe("2026-10-31");
    expect(expiration.safeParse("").success).toBe(false);
    expect(expiration.safeParse("2026-10-3").success).toBe(false);
    expect(expiration.safeParse("10/31/2026").success).toBe(false);
    expect(expiration.safeParse("2026-10-31T00:00:00Z").success).toBe(false);

    const delta = OptionsSchema.shape.contracts.element.shape.delta;
    expect(delta.parse(1)).toBe(1);
    expect(delta.parse(-1)).toBe(-1);
    expect(delta.parse(null)).toBeNull();
    expect(delta.safeParse(1.1).success).toBe(false);
    expect(delta.safeParse(-1.1).success).toBe(false);
    expect(delta.safeParse("0.5").success).toBe(false);
  });

  it("rejects an oversized connectivity edge list", () => {
    const edges = ConnectivitySchema.shape.edges;
    const withinLimit = Array.from({ length: 24 }, (_, index) => ({ ...edge, edge_id: `e${index}` }));
    const overLimit = Array.from({ length: 25 }, (_, index) => ({ ...edge, edge_id: `e${index}` }));
    expect(edges.safeParse(withinLimit).success).toBe(true);
    expect(edges.safeParse(overLimit).success).toBe(false);
    expect(edges.safeParse([{ ...edge, relationship_class: "NOT_A_CLASS" }]).success).toBe(false);
    expect(edges.safeParse([{ ...edge, from_node: 1 }]).success).toBe(false);
  });

  it("rejects an oversized constrained string without accepting it", () => {
    const bounded = z.string().min(1).max(16);
    expect(bounded.safeParse("").success).toBe(false);
    expect(bounded.safeParse("A").success).toBe(true);
    expect(bounded.safeParse("A".repeat(16)).success).toBe(true);
    expect(bounded.safeParse("A".repeat(17)).success).toBe(false);
    const started = performance.now();
    expect(bounded.safeParse("A".repeat(2_000_000)).success).toBe(false);
    expect(performance.now() - started).toBeLessThan(1_500);
  });

  it("keeps string-keyed records and passthrough objects on their Zod 3 contracts", () => {
    const counts = z.record(z.string(), z.number().int().nonnegative());
    expect(counts.parse({ AAPL: 2 })).toEqual({ AAPL: 2 });
    expect(counts.safeParse({ AAPL: -1 }).success).toBe(false);
    expect(counts.safeParse({ AAPL: 1.5 }).success).toBe(false);
    expect(counts.safeParse({ AAPL: "2" }).success).toBe(false);

    const loose = z.object({ id: z.string().min(1) }).passthrough();
    expect(loose.parse({ id: "AAPL", extra: 1 })).toEqual({ id: "AAPL", extra: 1 });
    expect(loose.safeParse({ id: "" }).success).toBe(false);
    expect(loose.safeParse({}).success).toBe(false);

    const strict = z.object({ id: z.string().min(1) }).strict();
    expect(strict.safeParse({ id: "AAPL", extra: 1 }).success).toBe(false);
  });
});
