import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { searchPlaces } from "../lib/api";
import TripForm from "./TripForm";

vi.mock("../lib/api", () => ({ searchPlaces: vi.fn() }));
const search = vi.mocked(searchPlaces);

const OMAHA = { label: "Omaha, Nebraska, US", lat: 41.26, lon: -95.94 };
const TULSA = { label: "Tulsa, Oklahoma, US", lat: 36.15, lon: -95.99 };

beforeEach(() => {
  search.mockReset();
  search.mockImplementation(async (query) =>
    query.toLowerCase().startsWith("oma") ? [OMAHA] : query.toLowerCase().startsWith("tul") ? [TULSA] : [],
  );
});

describe("TripForm", () => {
  it("submits the example trip with the chosen load and interval", async () => {
    const onSubmit = vi.fn();
    render(<TripForm loading={false} onSubmit={onSubmit} />);
    await userEvent.click(screen.getByRole("button", { name: "Use example" }));
    await userEvent.click(screen.getByRole("button", { name: /Full/ }));
    await userEvent.click(screen.getByRole("radio", { name: "50 mi" }));
    await userEvent.click(screen.getByRole("button", { name: "Find safest route" }));

    await waitFor(() => expect(onSubmit).toHaveBeenCalledTimes(1));
    const request = onSubmit.mock.calls[0][0];
    expect(request.origin.label).toBe("Chicago, Illinois, US");
    expect(request.destination.label).toBe("Denver, Colorado, US");
    expect(request.load_weight_lb).toBe(44000);
    expect(request.sample_interval_miles).toBe(50);
    expect(new Date(request.departure_time).getTime()).toBeGreaterThan(Date.now());
    expect(search).not.toHaveBeenCalled(); // example places are already resolved
  });

  it("offers suggestions while typing and uses the picked place", async () => {
    const onSubmit = vi.fn();
    render(<TripForm loading={false} onSubmit={onSubmit} />);
    await userEvent.type(screen.getByLabelText("Origin"), "omaha");
    await userEvent.click(await screen.findByRole("option", { name: OMAHA.label }));
    expect(screen.getByLabelText("Origin")).toHaveValue(OMAHA.label);

    // Destination typed but not picked: the best match is looked up on submit.
    await userEvent.type(screen.getByLabelText("Destination"), "tulsa");
    await userEvent.click(screen.getByRole("button", { name: "Find safest route" }));
    await waitFor(() => expect(onSubmit).toHaveBeenCalled());
    expect(onSubmit.mock.calls[0][0].origin).toEqual(OMAHA);
    expect(onSubmit.mock.calls[0][0].destination).toEqual(TULSA);
  });

  it("supports keyboard selection of a suggestion", async () => {
    render(<TripForm loading={false} onSubmit={vi.fn()} />);
    const origin = screen.getByLabelText("Origin");
    await userEvent.type(origin, "oma");
    await screen.findByRole("option", { name: OMAHA.label });
    await userEvent.keyboard("{ArrowDown}{Enter}");
    expect(origin).toHaveValue(OMAHA.label);
    expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
  });

  it("explains what is missing instead of submitting", async () => {
    const onSubmit = vi.fn();
    render(<TripForm loading={false} onSubmit={onSubmit} />);
    await userEvent.click(screen.getByRole("button", { name: "Find safest route" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter an origin.");

    await userEvent.type(screen.getByLabelText("Origin"), "zzzzzz");
    await userEvent.type(screen.getByLabelText("Destination"), "tulsa");
    await userEvent.click(screen.getByRole("button", { name: "Find safest route" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(`Couldn't find "zzzzzz"`);

    await userEvent.clear(screen.getByLabelText("Load weight"));
    await userEvent.click(screen.getByRole("button", { name: "Find safest route" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Enter the load weight in pounds.");
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("swaps origin and destination", async () => {
    render(<TripForm loading={false} onSubmit={vi.fn()} />);
    await userEvent.click(screen.getByRole("button", { name: "Use example" }));
    await userEvent.click(screen.getByRole("button", { name: "Swap origin and destination" }));
    expect(screen.getByLabelText("Origin")).toHaveValue("Denver, Colorado, US");
    expect(screen.getByLabelText("Destination")).toHaveValue("Chicago, Illinois, US");
  });

  it("locks the buttons while a plan is loading", () => {
    render(<TripForm loading onSubmit={vi.fn()} />);
    expect(screen.getByRole("button", { name: /Planning/ })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Use example" })).toBeDisabled();
  });
});
