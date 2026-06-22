export default function Stepper({ steps, current }: { steps: string[]; current: number }) {
  return (
    <ol className="stepper">
      {steps.map((s, i) => (
        <li key={s} className={i === current ? "active" : i < current ? "done" : ""}>
          <span className="num">{i + 1}</span>
          {s}
        </li>
      ))}
    </ol>
  );
}
