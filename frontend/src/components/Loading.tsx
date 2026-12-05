export default function Loading({ label = "Đang tải dữ liệu..." }: { label?: string }) {
  return <div className="loading"><span className="spinner" />{label}</div>;
}
