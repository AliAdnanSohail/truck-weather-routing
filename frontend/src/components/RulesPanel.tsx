import { memo } from "react";

import { RISK_COLOR, RISK_LABEL, RISK_ORDER } from "../lib/risk";

const ROWS = [
  { name: "Wind (mph)", bands: ["< 25", "25–34", "35–44", "45–54", "≥ 55"] },
  { name: "Rain (in/hr)", bands: ["< 0.10", "0.10–0.25", "0.25–0.50", "0.50–1.00", "> 1.00"] },
  { name: "Snow (in/hr)", bands: ["< 0.5", "0.5–1.0", "1.0–2.0", "2.0–3.0", "> 3.0"] },
];

/**
 * The scoring rules, so a driver can see exactly why a stretch was flagged.
 * Display copy of the brief's table; backend/planner/risk.py is what is enforced.
 */
export default memo(function RulesPanel() {
  return (
    <details className="rules">
      <summary>How risk is scored</summary>
      <div className="rules-scroll">
        <table>
          <thead>
            <tr>
              <th />
              {RISK_ORDER.map((level) => (
                <th key={level} style={{ color: RISK_COLOR[level] }}>
                  {RISK_LABEL[level]}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {ROWS.map((row) => (
              <tr key={row.name}>
                <th scope="row">{row.name}</th>
                {row.bands.map((band) => (
                  <td key={band}>{band}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul>
        <li>A checkpoint takes the worst of its wind, rain and snow levels.</li>
        <li>Wind 45–54 mph with a load over 30,000 lb → No Travel.</li>
        <li>Wind 35–44 mph with a load over 40,000 lb → Severe.</li>
        <li>
          Routes are ranked by fewest Severe miles, then fewest High miles, then lowest average
          risk, then shortest travel time. No Travel miles are compared before anything else.
        </li>
      </ul>
    </details>
  );
});
