import { useEffect, useState } from "react";
import { api, type LedgerEntry } from "../api";

export default function ReportStep({
  jobId,
  onRestart,
}: {
  jobId: string;
  onRestart: () => void;
}) {
  const [ledger, setLedger] = useState<LedgerEntry[]>([]);

  useEffect(() => {
    api
      .ledger()
      .then((r) => setLedger(r.totals))
      .catch(() => setLedger([]));
  }, []);

  return (
    <section className="card">
      <h2>Cleanup complete ✅</h2>
      <p>
        Matching mail was moved to <strong>Trash</strong> (recoverable for ~30 days).
        Download your report:
      </p>
      <div className="actions">
        <a className="btn" href={api.cleanupReportXlsxUrl(jobId)}>
          Report (Excel)
        </a>
        <a className="btn" href={api.cleanupReportPdfUrl(jobId)}>
          Report (PDF)
        </a>
      </div>
      {ledger.length > 0 && (
        <>
          <h3>Cumulative totals (all runs)</h3>
          <div className="tablewrap">
            <table>
              <thead>
                <tr>
                  <th>Sender</th>
                  <th>Total deleted</th>
                  <th>Runs</th>
                </tr>
              </thead>
              <tbody>
                {ledger.map((l) => (
                  <tr key={l.address}>
                    <td>{l.address}</td>
                    <td>{l.count}</td>
                    <td>{l.executions}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      <div className="actions">
        <button className="btn primary" onClick={onRestart}>
          Start over
        </button>
      </div>
    </section>
  );
}
