import { useLocation } from "react-router-dom";
import { describeCapability } from "./capabilityModel";

/** The shell reads pathname, search, and hash on first paint. The same URL renders the same marker. */
export function ShellLocationMarker() {
  const location = useLocation();
  const described = describeCapability(location.pathname, location.search);
  return (
    <div
      data-testid="shell-location"
      data-platform-shell="open"
      data-capability={described.id ?? ""}
      data-instrument={described.instrumentId ?? ""}
      data-desk={described.query.desk ?? ""}
      data-q={described.query.q ?? ""}
      data-work={described.query.work ?? ""}
      data-attention={described.query.attention ?? ""}
      data-opportunity={described.query.opportunity ?? ""}
      data-claim={described.query.claim ?? ""}
      data-panel={described.query.panel ?? ""}
      data-hash={location.hash}
      hidden
    />
  );
}
