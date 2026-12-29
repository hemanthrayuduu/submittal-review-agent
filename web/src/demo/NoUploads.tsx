import { href } from "../router";
import { REPO } from "./links";

export function NoUploads() {
  return (
    <div className="page"><div className="state panel">
      <h2>The demo cannot read new files</h2>
      <p>It shows reviews that were recorded earlier. To check your own spec and data sheets, <a href={`${REPO}#try-it`}>run the app on your computer</a>.</p>
      <p><a href={href()}>Go to the recorded reviews</a></p>
    </div></div>
  );
}
