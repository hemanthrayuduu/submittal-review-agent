/** A thin track from 0 to 1 with a dot at the value and a pale bar for the spread across repeats. Words carry the number. */
export function Meter({ value, min, max }: { value: number; min?: number; max?: number }) {
  const pct = (n: number) => `${Math.min(100, Math.max(0, n * 100))}%`;
  return (
    <span className="meter" aria-hidden="true">
      {min !== undefined && max !== undefined && <span className="meter-range" style={{ left: pct(min), width: `${Math.max(1, (max - min) * 100)}%` }} />}
      <span className="meter-dot" style={{ left: pct(value) }} />
    </span>
  );
}
