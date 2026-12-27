import L from "leaflet";
import { useEffect, useRef } from "react";
import { useMap } from "react-leaflet";

import { writeScoreColor } from "../lib/risk";
import type { HeatmapLayer, HeatmapResponse } from "../types";

interface Props {
  heatmap: HeatmapResponse;
  layer: HeatmapLayer;
  hour: number;
}

/**
 * An ImageOverlay whose "image" is a <canvas> we own. Leaflet positions and
 * zoom-animates it like any image, and each new frame is a plain canvas draw:
 * no PNG encoding, no image decode, so scrubbing the slider stays smooth.
 */
interface OverlayInternals {
  _image: HTMLElement;
  _url: unknown;
  _zoomAnimated: boolean;
  options: L.ImageOverlayOptions;
}

const CanvasOverlay = L.ImageOverlay.extend({
  _initImage(this: OverlayInternals) {
    const canvas = (this._image = this._url as HTMLCanvasElement);
    L.DomUtil.addClass(canvas, "leaflet-image-layer");
    if (this._zoomAnimated) L.DomUtil.addClass(canvas, "leaflet-zoom-animated");
    if (this.options.className) L.DomUtil.addClass(canvas, this.options.className);
  },
}) as unknown as new (
  canvas: HTMLCanvasElement,
  bounds: L.LatLngBoundsExpression,
  options?: L.ImageOverlayOptions,
) => L.ImageOverlay;

interface Surface {
  overlay: L.ImageOverlay;
  cells: HTMLCanvasElement; // one pixel per grid cell
  screen: HTMLCanvasElement; // upscaled + blurred, shown on the map
  pixels: ImageData;
  scale: number;
}

export default function HeatmapOverlay({ heatmap, layer, hour }: Props) {
  const map = useMap();
  const surface = useRef<Surface | null>(null);

  // Build the canvases and the map layer once per heatmap.
  useEffect(() => {
    const { nx, ny, bounds } = heatmap.grid;
    const cells = document.createElement("canvas");
    cells.width = nx;
    cells.height = ny;
    const scale = Math.max(4, Math.min(16, Math.floor(1024 / Math.max(nx, ny))));
    const screen = document.createElement("canvas");
    screen.width = nx * scale;
    screen.height = ny * scale;
    const overlay = new CanvasOverlay(
      screen,
      [
        [bounds.south, bounds.west],
        [bounds.north, bounds.east],
      ],
      { pane: "heatmap", interactive: false, className: "heatmap-canvas" },
    ).addTo(map);
    surface.current = {
      overlay,
      cells,
      screen,
      scale,
      pixels: cells.getContext("2d")!.createImageData(nx, ny),
    };
    return () => {
      overlay.remove();
      surface.current = null;
    };
  }, [map, heatmap]);

  // Paint a frame whenever the layer or the slider changes.
  useEffect(() => {
    const s = surface.current;
    if (!s) return;
    const { nx } = heatmap.grid;
    const series = heatmap.layers[layer];
    const h0 = Math.min(heatmap.hours, Math.floor(hour));
    const h1 = Math.min(heatmap.hours, h0 + 1);
    const t = hour - h0;
    const data = s.pixels.data;
    data.fill(0);
    heatmap.cells.forEach(([ix, iy], c) => {
      // Blend the two surrounding hours so the animation has no hourly jumps.
      const score = (series[c][h0] * (1 - t) + series[c][h1] * t) / heatmap.score_scale;
      writeScoreColor(score, data, (iy * nx + ix) * 4);
    });
    s.cells.getContext("2d")!.putImageData(s.pixels, 0, 0);

    const ctx = s.screen.getContext("2d")!;
    ctx.clearRect(0, 0, s.screen.width, s.screen.height);
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = "high";
    ctx.filter = `blur(${(s.scale * 0.55).toFixed(1)}px)`; // hides the cell grid
    ctx.drawImage(s.cells, 0, 0, s.screen.width, s.screen.height);
    ctx.filter = "none";
  }, [heatmap, layer, hour]);

  return null;
}
