import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Clock3, HardDrive, FileCode2 } from "lucide-react";
import PageHeading from "../components/PageHeading";
import Loading from "../components/Loading";
import VerdictBadge from "../components/VerdictBadge";
import { getSubmission } from "../lib/api";
import type { SubmissionDetail } from "../lib/types";

export default function SubmissionDetailPage() {
  const { id = "0" } = useParams();
  const [submission, setSubmission] = useState<SubmissionDetail | null>(null);
  const [error, setError] = useState("");

  useEffect(() => { getSubmission(Number(id), true).then(setSubmission).catch(e => setError(e instanceof Error ? e.message : "Không tìm thấy bài nộp")); }, [id]);

  if (error) return <div className="error-card">{error}</div>;
  if (!submission) return <Loading label="Đang tải bài nộp..." />;

  return <>
    <PageHeading title={`Bài nộp #${submission.id}`} actions={<Link className="secondary-button" to="/submissions"><ArrowLeft size={16} /> Danh sách bài nộp</Link>} />
    <div className="submission-detail-card">
      <div className="detail-result-head"><div><Link to={`/problem/${submission.problem_slug}`}>{submission.problem_title ?? submission.problem_slug}</Link><span className="muted">Nộp lúc {new Date(submission.created_at).toLocaleString("vi-VN")}</span></div><VerdictBadge verdict={submission.verdict} /></div>
      <div className="detail-metrics"><span><Clock3 size={16} /> {submission.time_ms ?? "—"} ms</span><span><HardDrive size={16} /> {submission.memory_kb ?? "—"} KB</span><span><FileCode2 size={16} /> {submission.language}</span><b>{submission.score.toFixed(2)} điểm</b></div>
      <h2>Kết quả từng test</h2>
      <div className="test-result-table"><div className="test-result-header"><span>Test</span><span>Verdict</span><span>Thời gian</span><span>Bộ nhớ</span><span>Log</span></div>
        {submission.results?.map(r => <div className="test-result-line" key={r.test_idx}><span>Test {r.test_idx}</span><VerdictBadge verdict={r.verdict} /><span>{r.time_ms ?? "—"} ms</span><span>{r.memory_kb ?? "—"} KB</span><pre>{r.log || "—"}</pre></div>)}
      </div>
      {submission.code && <><h2 className="source-heading">Mã nguồn</h2><pre className="source-code">{submission.code}</pre></>}
      {!submission.code && <div className="muted">Không có mã nguồn.</div>}
    </div>
  </>;
}
