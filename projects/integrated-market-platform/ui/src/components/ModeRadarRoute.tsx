import { lazy } from "react";
import type { RadarPageProps } from "./radar/RadarPage";
import type { Mode } from "./mode-session/types";

const RadarPage = lazy(() =>
  import("./radar/RadarPage").then((module) => ({ default: module.RadarPage })),
);

type Props = Omit<RadarPageProps, "mode"> & {
  mode: Mode;
};

export function ModeRadarRoute({ mode, ...actions }: Props) {
  return <RadarPage mode={mode} {...actions} />;
}
