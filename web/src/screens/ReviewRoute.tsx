import { getReview } from "../client";
import { ErrorBox, Loading } from "../components/States";
import { useAsync } from "../components/useAsync";
import { LetterScreen } from "./LetterScreen";
import { LiveRunScreen } from "./LiveRunScreen";
import { ReviewScreen } from "./ReviewScreen";

/** Picks the screen from the review's status: live run while it works, the review once it waits or is decided. */
export function ReviewRoute({ id, letter }: { id: string; letter: boolean }) {
  const { value, reload } = useAsync(() => getReview(id), id);
  if (value.state === "loading") return <div className="page"><Loading what="Loading review" /></div>;
  if (value.state === "error") return <div className="page"><ErrorBox title="Could not load this review" message={value.message} onRetry={reload} /></div>;
  const r = value.data;
  if (letter) return <LetterScreen review={r} />;
  if (r.status === "waiting" || r.status === "decided") return <ReviewScreen key={r.id + r.status} review={r} />;
  return <LiveRunScreen key={r.id} review={r} onReload={reload} />;
}
