import { describe, expect, it } from "vitest";
import { quoteLeft, startZoom } from "./view";

type Box = [number, number, number, number];
const line: Box[] = [[0.2, 0.5, 0.6, 0.52]];
const row: Box[] = [[0.1, 0.5, 0.25, 0.52], [0.55, 0.5, 0.88, 0.52]]; // a label, and its number at the far side of a table

describe("where a document opens", () => {
  it("is larger on a phone, and follows the window when that changes", () => {
    expect(startZoom(390, 334, line)).toBe(2);
    expect(startZoom(1024, 630, line)).toBe(1.25);
  });
  it("gets smaller for a wide table row, but stays readable", () => {
    expect(startZoom(1300, 430, [[0.05, 0, 0.2, 0], [0.7, 0, 0.95, 0]])).toBe(1);
    expect(startZoom(390, 334, row)).toBe(1.5);
  });
  it("leaves room for the clause number", () => expect(quoteLeft(line, 1000, 700)).toBe(144));
  it("shows the number when it cannot show the label too", () => {
    const page = 501, pane = 334, left = quoteLeft(row, page, pane);
    expect(left).toBeLessThanOrEqual(row[1]![0] * page);
    expect(left + pane).toBeGreaterThanOrEqual(row[1]![2] * page);
  });
  it("starts a long sentence at its first word", () => expect(quoteLeft([[0.1, 0, 0.9, 0]], 668, 334)).toBeLessThan(0.1 * 668));
});
