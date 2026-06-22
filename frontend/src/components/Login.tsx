import { api } from "../api";

export default function Login() {
  return (
    <main className="container center">
      <h1 style={{ color: "var(--brand)" }}>Gmail Cleanup</h1>
      <p className="muted">
        Sign in with Google to scan your inbox, review senders, and move unwanted mail to
        Trash.
      </p>
      <p>
        <a className="btn primary" href={api.loginUrl()}>
          Sign in with Google
        </a>
      </p>
    </main>
  );
}
