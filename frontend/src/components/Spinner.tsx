export function Spinner() {
  return (
    <div
      className="spinner"
      style={{
        width: 20,
        height: 20,
        border: "3px solid lightgray",
        borderTop: "3px solid blue",
        borderRadius: "50%",
        animation: "spin 1s linear infinite",
      }}
    />
  );
}
export function SpinnerRow() {
  return (
    <div className="spinner-row">
      <Spinner />
    </div>
  );
}

export function SkeletonRows({ count = 4 }: { count?: number }) {
  return (
    <div role="status" aria-label="Loading">
      {Array.from({ length: count }).map((_, i) => (
        <div key={i} className="skeleton-row" style={{ width: `${85 - i * 8}%` }} />
      ))}
    </div>
  );
}

export function StatusLine({ text }: { text: string }) {
  return (
    <div className="status-line">
      <Spinner />
      <span>{text}</span>
    </div>
  );
}
