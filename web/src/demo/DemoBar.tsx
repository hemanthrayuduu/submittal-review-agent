import { REPO } from "./links";
import { startOver } from "./request";

export function DemoBar() {
  return (
    <span className="promise demo-bar">
      <span>Recorded demo with made-up products. Your decisions stay in this browser.</span>
      <button className="link" onClick={startOver}>Start over</button>
      <a href={REPO}>Code</a>
    </span>
  );
}
