import { Link } from "react-router-dom";

export function NotFoundPage() {
  return (
    <div className="auth-page">
      <div className="auth-card card" style={{ textAlign: "center" }}>
        <h1 style={{ fontSize: 56 }}>404</h1>
        <p className="text-muted" style={{ margin: "8px 0 20px" }}>
          The page you're looking for doesn't exist.
        </p>
        <Link to="/resources" className="btn btn-primary btn-block">
          Go back to Dashboard
        </Link>
      </div>
    </div>
  );
}
