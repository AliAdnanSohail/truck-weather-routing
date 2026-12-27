import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { route } from "../test/fixtures";
import CheckpointList from "./CheckpointList";

describe("CheckpointList", () => {
  it("lists every checkpoint with its place on the route, weather and risk", () => {
    render(<CheckpointList route={route()} onFocus={vi.fn()} />);
    const rows = screen.getAllByRole("listitem");
    expect(rows).toHaveLength(3);
    expect(within(rows[0]).getByText("Start")).toBeInTheDocument();
    expect(within(rows[1]).getByText("Mile 50")).toBeInTheDocument();
    expect(within(rows[1]).getByText("Severe")).toBeInTheDocument();
    expect(within(rows[1]).getByText(/Rain · 47 mph · rain 0.12/)).toBeInTheDocument();
    expect(within(rows[2]).getByText("Arrive")).toBeInTheDocument();
  });

  it("asks the map to focus the clicked checkpoint", async () => {
    const onFocus = vi.fn();
    render(<CheckpointList route={route()} onFocus={onFocus} />);
    await userEvent.click(screen.getByText("Mile 50"));
    expect(onFocus).toHaveBeenCalledWith(1);
  });
});
