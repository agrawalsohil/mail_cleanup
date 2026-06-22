import { useState } from "react";
import { api, type DeleteListPreview } from "../api";

export default function DeleteListStep({
  onBack,
  onNext,
}: {
  onBack: () => void;
  onNext: () => void;
}) {
  const [text, setText] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<DeleteListPreview | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setErr(null);
    setBusy(true);
    try {
      const form = new FormData();
      if (file) {
        form.append("file", file);
      } else if (text.trim()) {
        form.append("text", text);
      } else {
        setErr("Paste addresses or choose a file.");
        return;
      }
      setPreview(await api.submitDeleteList(form));
    } catch (e: any) {
      setErr(e.message ?? String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="card">
      <h2>Choose senders to delete</h2>
      <p className="muted">
        Paste addresses, or upload the .xlsx you downloaded (fill the “Delete? (yes)”
        column) or a .txt list.
      </p>
      <textarea
        rows={6}
        placeholder="one@example.com, two@example.com"
        value={text}
        onChange={(e) => setText(e.target.value)}
      />
      <div className="row">
        <input
          type="file"
          accept=".txt,.xlsx,.csv"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
        />
        <button className="btn" onClick={submit} disabled={busy}>
          {busy ? "Parsing…" : "Parse list"}
        </button>
      </div>
      {err && <p className="error">{err}</p>}
      {preview && (
        <div className="preview">
          <p>
            <strong>{preview.count}</strong> valid addresses
            {preview.invalid.length ? `, ${preview.invalid.length} ignored` : ""}.
          </p>
          {preview.sample.length > 0 && (
            <ul>
              {preview.sample.map((a) => (
                <li key={a}>{a}</li>
              ))}
            </ul>
          )}
          {preview.invalid.length > 0 && (
            <p className="error">Ignored: {preview.invalid.join(", ")}</p>
          )}
        </div>
      )}
      <div className="actions">
        <button className="btn" onClick={onBack}>
          Back
        </button>
        <button
          className="btn primary"
          onClick={onNext}
          disabled={!preview || preview.count === 0}
        >
          Next: preview cleanup
        </button>
      </div>
    </section>
  );
}
