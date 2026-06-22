import { useEffect, useRef, useState } from "react";
import { api, type CleanupPreview } from "../api";

export default function CleanupStep({
  onBack,
  onDone,
}: {
  onBack: () => void;
  onDone: (jobId: string) => void;
}) {
  const [preview, setPreview] = useState<CleanupPreview | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [applying, setApplying] = useState(false);
  const [skipBulk, setSkipBulk] = useState(false);
  const [loading, setLoading] = useState(true);
  const timer = useRef<number | null>(null);

  // verify=null uses the server default (require bulk); skipBulk -> verify=false (delete all).
  const verify = skipBulk ? false : null;

  const loadPreview = (v: boolean | null) => {
    setLoading(true);
    setErr(null);
    setConfirm(false);
    api
      .cleanupPreview(v)
      .then(setPreview)
      .catch((e: any) => setErr(e.message ?? String(e)))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadPreview(null);
    return () => {
      if (timer.current) window.clearInterval(timer.current);
    };
  }, []);

  const toggleSkipBulk = (checked: boolean) => {
    setSkipBulk(checked);
    loadPreview(checked ? false : null);
  };

  const apply = async () => {
    setApplying(true);
    setErr(null);
    try {
      const { job_id } = await api.cleanupApply(false, verify);
      timer.current = window.setInterval(async () => {
        try {
          const s = await api.cleanupStatus(job_id);
          if (s.status === "done") {
            if (timer.current) window.clearInterval(timer.current);
            onDone(job_id);
          } else if (s.status === "error") {
            if (timer.current) window.clearInterval(timer.current);
            setErr(s.error ?? "Cleanup failed");
            setApplying(false);
          }
        } catch (e: any) {
          if (timer.current) window.clearInterval(timer.current);
          setErr(e.message ?? String(e));
          setApplying(false);
        }
      }, 1500);
    } catch (e: any) {
      setErr(e.message ?? String(e));
      setApplying(false);
    }
  };

  return (
    <section className="card">
      <h2>Preview &amp; confirm</h2>

      <label className="row">
        <input
          type="checkbox"
          checked={skipBulk}
          disabled={loading || applying}
          onChange={(e) => toggleSkipBulk(e.target.checked)}
        />
        Delete <strong>all</strong> mail from these senders (skip the bulk-mail safety
        check)
      </label>
      <p className="muted" style={{ marginTop: 0 }}>
        By default only “bulk” senders (newsletters/promotions, detected via mail headers)
        are cleaned, so a personal email is never deleted by mistake. Tick this if a sender
        you chose was skipped even though it’s junk.
      </p>

      {loading && <p>Calculating preview…</p>}
      {err && <p className="error">{err}</p>}

      {!loading && preview && (
       <>
      <p>
        This will move <strong>{preview.would_trash.toLocaleString()}</strong> messages
        (~{preview.est_size_human}) from {preview.per_sender.length} senders to{" "}
        <strong>Trash</strong> (recoverable). Only mail older than{" "}
        {preview.older_than_days} days is touched.
      </p>
      {preview.skipped_no_unsub.length > 0 && (
        <p className="muted">
          {preview.skipped_no_unsub.length} sender(s) skipped as not bulk:{" "}
          {preview.skipped_no_unsub.map((s) => s.address).join(", ")}. Tick the box above to
          include them.
        </p>
      )}
      <div className="tablewrap">
        <table>
          <thead>
            <tr>
              <th>Sender</th>
              <th>Messages</th>
              <th>Approx size</th>
            </tr>
          </thead>
          <tbody>
            {preview.per_sender.map((s) => (
              <tr key={s.address}>
                <td>{s.address}</td>
                <td>{s.count}</td>
                <td>{s.est_size_human}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <label className="row">
        <input
          type="checkbox"
          checked={confirm}
          onChange={(e) => setConfirm(e.target.checked)}
        />
        I understand this moves the mail above to Trash.
      </label>
       </>
      )}

      <div className="actions">
        <button className="btn" onClick={onBack} disabled={applying}>
          Back
        </button>
        <button
          className="btn primary"
          onClick={apply}
          disabled={!confirm || applying || loading || !preview || preview.would_trash === 0}
        >
          {applying ? "Cleaning up…" : "Move to Trash"}
        </button>
      </div>
    </section>
  );
}
