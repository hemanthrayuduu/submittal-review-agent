import { lazy, Suspense } from "react";
import { DEMO } from "./client";
import { Loading } from "./components/States";
import { NoUploads } from "./demo/NoUploads";
import { Shell } from "./components/Shell";
import { useRoute } from "./router";
import { EvalsScreen } from "./screens/EvalsScreen";
import { NewProjectScreen } from "./screens/NewProjectScreen";
import { NewReviewScreen } from "./screens/NewReviewScreen";
import { ProjectScreen } from "./screens/ProjectScreen";
import { ProjectsScreen } from "./screens/ProjectsScreen";
import { ReviewRoute } from "./screens/ReviewRoute";

const StartScreen = DEMO ? lazy(() => import("./demo/StartScreen")) : null;

function Screen({ route }: { route: string[] }) {
  const [a, b, c] = route;
  if (!a && StartScreen) return <Suspense fallback={<div className="page"><Loading what="Loading" /></div>}><StartScreen /></Suspense>;
  if (!a) return <ProjectsScreen />;
  if (DEMO && a === "projects" && (b === "new" || c === "new-review")) return <NoUploads />;
  if (a === "projects" && b === "new") return <NewProjectScreen />;
  if (a === "projects" && b && c === "new-review") return <NewReviewScreen projectId={b} key={b} />;
  if (a === "projects" && b) return <ProjectScreen id={b} key={b} />;
  if (a === "reviews" && b) return <ReviewRoute id={b} letter={c === "letter"} key={`${b}/${c ?? ""}`} />;
  if (a === "evals") return <EvalsScreen />;
  return (
    <div className="page"><div className="state panel"><h2>Page not found</h2><p><a href="#/">Go to projects</a></p></div></div>
  );
}

export function App() {
  const route = useRoute();
  return <Shell route={route}><Screen route={route} /></Shell>;
}
