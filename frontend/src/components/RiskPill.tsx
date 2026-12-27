import { RISK_COLOR, RISK_LABEL } from "../lib/risk";
import type { RiskSlug } from "../types";

export default function RiskPill({ level, small }: { level: RiskSlug; small?: boolean }) {
  return (
    <span
      className={small ? "risk-pill small" : "risk-pill"}
      style={{ "--risk": RISK_COLOR[level] } as React.CSSProperties}
    >
      {RISK_LABEL[level]}
    </span>
  );
}
