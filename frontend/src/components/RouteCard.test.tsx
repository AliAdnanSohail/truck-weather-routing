import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { route } from "../test/fixtures";
import RouteCard from "./RouteCard";

describe("RouteCard", () => {
  it("summarises time, distance and risk exposure", () => {
    render(<RouteCard route={route()} selected={false} onSelect={vi.fn()} />);
    expect(screen.getByText("2h 00m")).toBeInTheDocument();
    expect(screen.getByText(/100 mi · arrive/)).toBeInTheDocument();
    expect(screen.getByText("Recommended")).toBeInTheDocument();
    expect(screen.queryByText("Fastest")).not.toBeInTheDocument();
    expect(screen.getByText("15 mi")).toBeInTheDocument(); // severe miles
    expect(screen.getByText("25 mi")).toBeInTheDocument(); // high miles
    expect(screen.getByText("0.95")).toBeInTheDocument();
    expect(screen.getByRole("img")).toHaveAccessibleName(/Severe 15 miles/);
    expect(screen.queryByText("No Travel")).not.toBeInTheDocument();
  });

  it("flags No Travel miles when there are any", () => {
    const stats = {
      miles_by_level: { low: 60, moderate: 0, high: 0, severe: 0, no_travel: 40 },
      average_risk: 1.6,
      worst_level: "no_travel" as const,
    };
    render(<RouteCard route={route({ stats })} selected={false} onSelect={vi.fn()} />);
    expect(screen.getByText("40 mi")).toBeInTheDocument();
    expect(screen.getAllByText("No Travel")).toHaveLength(2); // stat label + worst-level pill
  });

  it("reports selection with the route id", async () => {
    const onSelect = vi.fn();
    render(<RouteCard route={route({ id: "C" })} selected onSelect={onSelect} />);
    const card = screen.getByRole("button");
    expect(card).toHaveAttribute("aria-pressed", "true");
    await userEvent.click(card);
    expect(onSelect).toHaveBeenCalledWith("C");
  });
});
