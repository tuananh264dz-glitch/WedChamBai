import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { getSubmission } from "../lib/api";
import { lineDiff } from "../lib/lineDiff";
import "./ComparePage.css";

export default function ComparePage() {
  const [params] = useSearchParams();
  const a = Number(params.get("a")), b = Number(params.get("b"));
  return <Comparison key={a + ":" + b} a={a} b={b} />;
}

function Comparison({ a, b }: { a: number; b: number }) {
  const [diff, setDiff] = useState<ReturnType<typeof lineDiff>>();
  const [error, setError] = useState("");
  useEffect(() => {
    if (![a, b].every(id => Number.isSafeInteger(id) && id > 0) || a === b) {
      setError("Hãy chọn hai bài nộp khác nhau.");
      return;
    }
    let active = true;
    Promise.all([getSubmission(a, true), getSubmission(b, true)]).then(([before, after]) => {
      if (!active) return;
      if (before.code == null || after.code == null) throw new Error("Không có mã nguồn để so sánh.");
      setDiff(lineDiff(before.code, after.code));
    }).catch(e => { if (active) setError(e instanceof Error ? e.message : "Không tải được mã nguồn."); });
    return () => { active = false; };
  }, [a, b]);

  return <section className="compare-page">
    <h1>So sánh mã nguồn</h1>
    {error ? <p role="alert" className="form-error">{error}</p> : !diff ? <p>Đang tải mã nguồn…</p> :
      <div className="compare-scroll" tabIndex={0}>
        <table><thead><tr>{[a, b].map(id => <th key={id}><Link to={`/submissions/${id}`}>Bài nộp #{id}</Link></th>)}</tr></thead>
          <tbody>{diff.rows.map((row, index) => <tr key={index}>
            {(["left", "right"] as const).map(side => {
              const line = row[side];
              const mark = row.changed ? side === "left" ? "−" : "+" : "";
              return <td key={side} className={line != null && row.changed ? side : ""}>
                {line != null && <div><span>{line + 1} {mark}</span><code>{diff[side][line]}</code></div>}
              </td>;
            })}
          </tr>)}</tbody>
        </table>
      </div>}
  </section>;
}
