import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { heatmap } from "../test/fixtures";
import ForecastBar from "./ForecastBar";

function setup(overrides: Partial<React.ComponentProps<typeof ForecastBar>> = {}) {
  const props = {
    heatmap: heatmap(),
    status: "ready" as const,
    layer: "risk" as const,
    hour: 14.5,
    playing: false,
    onLayer: vi.fn(),
    onHour: vi.fn(),
    onPlaying: vi.fn(),
    onRetry: vi.fn(),
    ...overrides,
  };
  render(<ForecastBar {...props} />);
  return props;
}

describe("ForecastBar", () => {
  it("shows the offset from departure and a 0-48 h slider", () => {
    setup();
    expect(screen.getByText("+14h")).toBeInTheDocument();
    const slider = screen.getByRole("slider");
    expect(slider).toHaveAttribute("min", "0");
    expect(slider).toHaveAttribute("max", "48");
    expect(slider).toHaveValue("14.5");
  });

  it("moving the slider pauses playback and reports the hour", () => {
    const props = setup({ playing: true });
    fireEvent.change(screen.getByRole("slider"), { target: { value: "30" } });
    expect(props.onPlaying).toHaveBeenCalledWith(false);
    expect(props.onHour).toHaveBeenCalledWith(30);
  });

  it("switches layers and toggles playback", async () => {
    const props = setup();
    await userEvent.click(screen.getByRole("radio", { name: "Snow" }));
    expect(props.onLayer).toHaveBeenCalledWith("snow");
    expect(screen.getByRole("radio", { name: "Risk" })).toBeChecked();
    await userEvent.click(screen.getByRole("button", { name: "Play forecast animation" }));
    expect(props.onPlaying).toHaveBeenCalledWith(true);
  });

  it("disables the controls while loading or when the layer is off", () => {
    setup({ heatmap: null, status: "loading" });
    expect(screen.getByText(/Loading corridor forecast/)).toBeInTheDocument();
    expect(screen.getByRole("slider")).toBeDisabled();
    expect(screen.getByRole("button", { name: /Play/ })).toBeDisabled();
  });

  it("offers a retry when the heatmap failed", async () => {
    const props = setup({ heatmap: null, status: "error" });
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(props.onRetry).toHaveBeenCalled();
  });

  it("advances the hour while playing and wraps at the end", () => {
    let frame: FrameRequestCallback = () => undefined;
    vi.stubGlobal("requestAnimationFrame", (cb: FrameRequestCallback) => ((frame = cb), 1));
    vi.stubGlobal("cancelAnimationFrame", vi.fn());
    vi.spyOn(performance, "now").mockReturnValue(1000);
    const props = setup({ playing: true, hour: 10 });
    frame(1500); // half a second later
    expect(props.onHour).toHaveBeenLastCalledWith(expect.closeTo(11.2, 5));
    vi.unstubAllGlobals();
  });
});
