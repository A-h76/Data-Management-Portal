import { useState, type FormEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { confirmPasswordReset } from "../api/auth";
import { apiErrorMessage } from "../api/errors";
import { Spinner } from "../components/Spinner";

export function ResetPasswordPage() {
  const { uid, token } = useParams<{ uid: string; token: string }>();
  const navigate = useNavigate();
  const [password1, setPassword1] = useState("");
  const [password2, setPassword2] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (!uid || !token) {
      setError("Invalid or expired reset link.");
      return;
    }
    setSubmitting(true);
    try {
      await confirmPasswordReset(uid, token, password1, password2);
      navigate("/login");
    } catch (err) {
      setError(apiErrorMessage(err, "Invalid or expired reset link."));
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-card card">
        <h1>Reset password</h1>
        <form onSubmit={handleSubmit}>
          <div className="field">
            <label>New password</label>
            <input type="password" value={password1} onChange={(e) => setPassword1(e.target.value)} required />
          </div>
          <div className="field">
            <label>Confirm new password</label>
            <input type="password" value={password2} onChange={(e) => setPassword2(e.target.value)} required />
          </div>
          {error && <p className="error-text" role="alert">{error}</p>}
          <button type="submit" className="btn btn-primary btn-block" disabled={submitting}>
            {submitting && <Spinner />} Reset password
          </button>
        </form>
        <p className="text-muted" style={{ marginTop: 16 }}>
          <Link to="/login">Back to log in</Link>
        </p>
      </div>
    </div>
  );
}
