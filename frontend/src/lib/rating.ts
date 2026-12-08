export function ratingColor(value: number) {
  if (value < 1200) return "#808080";
  if (value < 1400) return "#008000";
  if (value < 1600) return "#03a89e";
  if (value < 1900) return "#0000ff";
  if (value < 2100) return "#aa00aa";
  return "#ff8c00";
}

export function ratingDelta(delta?: number | null) {
  return delta == null ? "" : ` (${delta > 0 ? "+" : ""}${delta})`;
}
