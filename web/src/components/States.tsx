import type { ReactNode } from "react";

export function Loading({ what = "Loading" }: { what?: string }) {
  return <div className="state" role="status"><span className="spinner" aria-hidden="true" />{what}</div>;
}

export function ErrorBox({ title = "Something went wrong", message, onRetry }: { title?: string; message: string; onRetry?: () => void }) {
  return (
    <div className="state error" role="alert">
      <h2>{title}</h2>
      <p>{message}</p>
      {onRetry && <button className="btn" onClick={onRetry}>Try again</button>}
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="state panel"><h2>{title}</h2>{children}</div>;
}
