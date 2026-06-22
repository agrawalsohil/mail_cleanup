import { useEffect, useRef, useState } from "react";
import { api, type ScanStatus, type SenderCount } from "../api";

export default function ScanStep({
  jobId,
  setJobId,
  onNext,
}: {
  jobId: string | null;
  setJobId: (id: string) => void;
  onNext: () => void;
}) {
  const [status, setStatus] = useState<ScanStatus | null>(null);
  const [senders, setSenders] = useState<SenderCount[] | null>(null);
  const [preselected, setPreselected] = useState(0);
  const [err, setErr] = useState<string | null>(null);
  const timer = useRef<number | null>(null);

  const start = async () => {
    setErr(null);
    setSenders(null);
    setStatus(null);
    try {
      const { job_id } = await api.startScan();
      setJobId(job_id);
    } catch (e: any) {
      setErr(e.message ?? String(e));
    }
  };

  useEffect(() => {
    if (!jobId || senders) return;
    const poll = async () => {
      try {
        const s = await api.scanStatus(jobId);
        setStatus(s);
        if (s.status === "done") {
          const r = await api.scanResult(jobId);
          setSenders(r.senders);
          setPreselected(r.preselected_count);
        } else if (s.status === "error") {
          setErr(s.error ?? "Scan failed");
        }
      } catch (e: any) {
        setErr(e.message ?? String(e));
      }
    };
    void poll();
    timer.current = window.setInterval(poll, 2000);
    return () => {
      if (timer.current) window.clearInterval(timer.current);
    };
  }, [jobId, senders]);

  return (
    <section className="card">
      <h2>Scan inbox</h2>
      {err && <p className="error">{err}</p>}
      {!jobId && (
        <button className="btn primary" onClick={start}>
          Start scan
        </button>
      )}
      {jobId && !senders && (
        <div>
          <p>Scanning your mailbox… {status ? `${status.progress}%` : ""}</p>
          <progress max={100} value={status?.progress ?? 0} />
        </div>
      )}
      {senders && jobId && (
        <div>
          <p>
            <strong>{senders.length.toLocaleString()}</strong> senders found.
          </p>
          {preselected > 0 && (
            <p className="muted">
              {preselected} sender{preselected === 1 ? "" : "s"} pre-selected from your
              previous choices (pre-ticked as <em>Delete? = yes</em> in the Excel).
            </p>
          )}
          <div className="tablewrap">
            <table>
              <thead>
                <tr>
                  <th>Sender</th>
                  <th>Messages</th>
                </tr>
              </thead>
              <tbody>
                {senders.slice(0, 200).map((s) => (
                  <tr key={s.address}>
                    <td>{s.address}</td>
                    <td>{s.count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="actions">
            <a className="btn" href={api.scanExportUrl(jobId)}>
              Download Excel
            </a>
            <button className="btn primary" onClick={onNext}>
              Next: choose senders
            </button>
          </div>
        </div>
      )}
    </section>
  );
}
