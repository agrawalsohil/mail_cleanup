import { useEffect, useState } from "react";
import { api, ApiError, type Account } from "../api";

export default function AccountStep({ onNext }: { onNext: () => void }) {
  const [acct, setAcct] = useState<Account | null>(null);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    api
      .account()
      .then(setAcct)
      .catch((e) => setErr(e instanceof ApiError ? e.message : String(e)));
  }, []);

  if (err) return <section className="card"><p className="error">{err}</p></section>;
  if (!acct) return <section className="card"><p>Loading account…</p></section>;

  return (
    <section className="card">
      <h2>Confirm mailbox</h2>
      <p>
        You're about to clean: <strong>{acct.email}</strong>
      </p>
      <p className="muted">
        {acct.messages_total?.toLocaleString() ?? "?"} messages ·{" "}
        {acct.threads_total?.toLocaleString() ?? "?"} threads
      </p>
      <div className="actions">
        <button className="btn primary" onClick={onNext}>
          Continue
        </button>
      </div>
    </section>
  );
}
