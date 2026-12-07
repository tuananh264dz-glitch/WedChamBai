import { Check, CircleX, Clock3, LoaderCircle, X } from "lucide-react";

const names: Record<string, string> = {
  AC: "AC", WA: "WA", TLE: "TLE", MLE: "MLE", RE: "RE", CE: "CE", OLE: "OLE", SE: "SE",
  QUEUED: "Đang chờ", RUNNING: "Đang chấm",
};
const details: Record<string, string> = {
  AC: "Kết quả đúng (AC)", WA: "Sai kết quả (WA)", TLE: "Quá thời gian (TLE)",
  MLE: "Quá bộ nhớ (MLE)", RE: "Lỗi khi chạy (RE)", CE: "Lỗi biên dịch (CE)", OLE: "Vượt output (OLE)",
  QUEUED: "Đang chờ", RUNNING: "Đang chấm", SE: "Lỗi hệ thống sau 3 lần thử (SE)",
};

export default function VerdictBadge({ verdict, detailed = false }: { verdict: string; detailed?: boolean }) {
  const cls = verdict.toLowerCase();
  const Icon = verdict === "AC" ? Check : verdict === "QUEUED" || verdict === "RUNNING" ? LoaderCircle : verdict === "TLE" ? Clock3 : verdict === "WA" || verdict === "RE" || verdict === "CE" || verdict === "MLE" ? X : CircleX;
  return <span className={`verdict verdict-${cls}`}><Icon size={14} className={verdict === "RUNNING" ? "spin" : ""} />{detailed ? details[verdict] ?? names[verdict] ?? verdict : names[verdict] ?? verdict}</span>;
}
