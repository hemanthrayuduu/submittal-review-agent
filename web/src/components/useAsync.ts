import { useCallback, useEffect, useState } from "react";

export type Async<T> =
  | { state: "loading" }
  | { state: "error"; message: string }
  | { state: "ready"; data: T };

/** Runs a loader when the key changes. reload() runs it again; set(data) replaces the result. */
export function useAsync<T>(load: () => Promise<T>, key: string): { value: Async<T>; reload: () => void; set: (d: T) => void } {
  const [value, setValue] = useState<Async<T>>({ state: "loading" });
  const [tick, setTick] = useState(0);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const loader = useCallback(load, [key]);
  useEffect(() => {
    let live = true;
    setValue((v) => (v.state === "ready" && tick > 0 ? v : { state: "loading" }));
    loader().then(
      (data) => { if (live) setValue({ state: "ready", data }); },
      (e: unknown) => { if (live) setValue({ state: "error", message: e instanceof Error ? e.message : "Something went wrong." }); },
    );
    return () => { live = false; };
  }, [loader, tick]);
  return { value, reload: () => setTick((t) => t + 1), set: (data) => setValue({ state: "ready", data }) };
}
