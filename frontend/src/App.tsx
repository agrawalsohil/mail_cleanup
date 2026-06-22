import { useEffect, useState } from "react";
import { api, type Me } from "./api";
import Login from "./components/Login";
import Stepper from "./components/Stepper";
import AccountStep from "./components/AccountStep";
import ScanStep from "./components/ScanStep";
import DeleteListStep from "./components/DeleteListStep";
import CleanupStep from "./components/CleanupStep";
import ReportStep from "./components/ReportStep";
import "./styles.css";

const STEPS = ["Account", "Scan", "Delete list", "Cleanup", "Report"];

export default function App() {
  const [me, setMe] = useState<Me | null>(null);
  const [loading, setLoading] = useState(true);
  const [step, setStep] = useState(0);
  const [scanJobId, setScanJobId] = useState<string | null>(null);
  const [cleanupJobId, setCleanupJobId] = useState<string | null>(null);

  useEffect(() => {
    api
      .me()
      .then(setMe)
      .catch(() => setMe(null))
      .finally(() => setLoading(false));
  }, []);

  if (loading)
    return (
      <main className="container">
        <p>Loading…</p>
      </main>
    );
  if (!me) return <Login />;

  const logout = async () => {
    await api.logout();
    setMe(null);
  };

  const restart = () => {
    setScanJobId(null);
    setCleanupJobId(null);
    setStep(0);
  };

  return (
    <main className="container">
      <header className="topbar">
        <h1>Gmail Cleanup</h1>
        <div className="account">
          {me.email} ·{" "}
          <button onClick={logout} className="link">
            Sign out
          </button>
        </div>
      </header>
      <Stepper steps={STEPS} current={step} />

      {step === 0 && <AccountStep onNext={() => setStep(1)} />}
      {step === 1 && (
        <ScanStep jobId={scanJobId} setJobId={setScanJobId} onNext={() => setStep(2)} />
      )}
      {step === 2 && (
        <DeleteListStep onBack={() => setStep(1)} onNext={() => setStep(3)} />
      )}
      {step === 3 && (
        <CleanupStep
          onBack={() => setStep(2)}
          onDone={(id) => {
            setCleanupJobId(id);
            setStep(4);
          }}
        />
      )}
      {step === 4 && cleanupJobId && (
        <ReportStep jobId={cleanupJobId} onRestart={restart} />
      )}
    </main>
  );
}
