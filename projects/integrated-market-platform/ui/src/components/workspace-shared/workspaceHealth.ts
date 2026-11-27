export function formatDataHealthLabel(context: {
  data_mode?: string;
  data_provider?: string | null;
} | undefined, controlledProjection = false) {
  if (!context) return "";
  if (controlledProjection || context.data_provider === "CONTROLLED_FIXTURE") return "CONTROLLED FIXTURE";
  if (context.data_mode === "LIVE_OBSERVATIONAL") {
    return `LIVE · ${context.data_provider ?? "MOOMOO"}`;
  }
  if (context.data_mode === "CAPTURE_REPLAY") {
    return "REPLAY · MOOMOO CAPTURE";
  }
  if (context.data_mode === "FIXTURE_REPLAY") return "RECORDED REPLAY";
  return context.data_mode?.replace(/_/g, " ") ?? "";
}
