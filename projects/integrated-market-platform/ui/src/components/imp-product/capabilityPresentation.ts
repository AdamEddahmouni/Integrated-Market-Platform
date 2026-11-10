import type { CapabilityState } from "../../api/schemas";
import { humanizeEnum } from "../../state/semanticState";
import { WORKSPACE_LANE_REGISTRY } from "../workspace-module-shared/laneRegistry";

export type CapabilityTone = "ok" | "warn" | "blocked";

/** Fail-closed: unknown states render as blocked. */
export function capabilityTone(state: string | undefined): CapabilityTone {
  const normalized = (state ?? "").toUpperCase();
  if (["READY", "AVAILABLE", "ENABLED", "AUTHORIZED", "PASS"].includes(normalized)) {
    return "ok";
  }
  if (["DEGRADED", "LIMITED", "PARTIAL", "WARN", "WARNING"].includes(normalized)) {
    return "warn";
  }
  return "blocked";
}

export function formatCapabilityId(capabilityId: string): string {
  const lane = capabilityId.replace(/^whale\./, "").replace(/_/g, "-");
  const match = WORKSPACE_LANE_REGISTRY.find((item) => lane === item.id || lane.startsWith(`${item.id}-`));
  if (match && lane === match.id) return match.label;
  if (match) return `${match.label} · ${humanizeEnum(lane.slice(match.id.length + 1).replace(/-/g, "_"))}`;
  return humanizeEnum(capabilityId.replace(/[.-]/g, "_"));
}

export type CapabilityPresentation = {
  capability: CapabilityState;
  tone: CapabilityTone;
  label: string;
};

export function presentCapabilityStates(states: CapabilityState[]): CapabilityPresentation[] {
  return states.map((capability) => ({
    capability,
    tone: capabilityTone(capability.state),
    label: formatCapabilityId(capability.capability_id),
  }));
}
