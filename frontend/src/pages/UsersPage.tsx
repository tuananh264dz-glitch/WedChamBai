import { useEffect, useState } from "react";
import { Medal, Search, ShieldCheck, Trophy, UsersRound } from "lucide-react";
import PageHeading from "../components/PageHeading";
import Loading from "../components/Loading";
import { getSubmissions } from "../lib/api";
import type { Submission } from "../lib/types";

export default function UsersPage() {
  const [submissions, setSubmissions] = useState<Submission[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  useEffect(() => { getSubmissions().then(setSubmissions).finally(() => setLoading(false)); }, []);
  const accepted = new Set(submissions.filter(s => s.verdict === "AC").map(s => s.problem_slug));
  const score = submissions.filter(s => s.verdict === "AC").reduce((sum, s) => sum + s.score, 0);

  return <>
    <PageHeading title="Bảng xếp hạng" subtitle="Thành tích luyện tập của chủ hệ thống." />
    <div className="tab-row ranking-tabs"><button className="selected"><UsersRound size={17} /> Bảng xếp hạng</button><button><Medal size={17} /> Đóng góp</button><button><Trophy size={17} /> Tổ chức</button><label className="ranking-search"><Search size={15} /><input value={search} onChange={e => setSearch(e.target.value)} placeholder="Tìm kiếm bằng username" /></label></div>
    {loading ? <Loading /> : <div className="table-scroll ranking-table-wrap"><table className="ranking-table"><thead><tr><th>Hạng</th><th>●</th><th>Tên truy cập</th><th>Điểm</th><th>Số bài</th></tr></thead><tbody>
      {"chủ hệ thống".includes(search.toLowerCase()) && <tr><td>1</td><td><span className="rating-dot">● 1200</span></td><td><b className="rank-name">chủ hệ thống</b><small>Chủ sở hữu Online Judge</small></td><td>{score.toFixed(2).replace(".", ",")}</td><td>{accepted.size}</td></tr>}
      {!search || "chủ hệ thống".includes(search.toLowerCase()) ? <tr className="personal-rank"><td colSpan={5}><ShieldCheck size={17} /> Chế độ một người dùng: bảng này chỉ hiển thị tài khoản chủ.</td></tr> : null}
    </tbody></table></div>}
  </>;
}
