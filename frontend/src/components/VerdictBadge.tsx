import { Check, CircleX, Clock3, LoaderCircle, X } from "lucide-react";

const names: Record<string, string> = {
  AC: "AC", WA: "WA", TLE: "TLE", MLE: "MLE", RE: "RE", CE: "CE",
  QUEUED: "Đang chờ", RUNNING: "Đang chấm",
};

export default function VerdictBadge({ verdict }: { verdict: string }) {
  const cls = verdict.toLowerCase();
  const Icon = verdict === "AC" ? Check : verdict === "QUEUED" || verdict === "RUNNING" ? LoaderCircle : verdict === "TLE" ? Clock3 : verdict === "WA" || verdict === "RE" || verdict === "CE" || verdict === "MLE" ? X : CircleX;
  return <span className={`verdict verdict-${cls}`}><Icon size={14} className={verdict === "RUNNING" ? "spin" : ""} />{names[verdict] ?? verdict}</span>;
}
