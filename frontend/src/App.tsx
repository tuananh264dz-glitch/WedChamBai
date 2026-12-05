import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router-dom";
import SiteLayout from "./components/SiteLayout";
import LoginPage from "./pages/LoginPage";
import Loading from "./components/Loading";
import { useAuth } from "./lib/auth";

const AdminPage = lazy(() => import("./pages/AdminPage"));
const ImportPdfPage = lazy(() => import("./pages/ImportPdfPage"));
const ProblemDetailPage = lazy(() => import("./pages/ProblemDetailPage"));
const ProblemsPage = lazy(() => import("./pages/ProblemsPage"));
const StatsPage = lazy(() => import("./pages/StatsPage"));
const SubmissionDetailPage = lazy(() => import("./pages/SubmissionDetailPage"));
const SubmissionsPage = lazy(() => import("./pages/SubmissionsPage"));
const UsersPage = lazy(() => import("./pages/UsersPage"));

function RequireAuth() {
  const { token } = useAuth();
  return token ? <SiteLayout /> : <Navigate to="/login" replace />;
}

export default function App() {
  const { token } = useAuth();
  return <Suspense fallback={<main className="page-shell"><Loading /></main>}><Routes>
    <Route path="/login" element={token ? <Navigate to="/problems" replace /> : <LoginPage />} />
    <Route element={<RequireAuth />}>
      <Route index element={<Navigate to="/problems" replace />} />
      <Route path="/problems" element={<ProblemsPage />} />
      <Route path="/problem/:slug" element={<ProblemDetailPage />} />
      <Route path="/submissions" element={<SubmissionsPage />} />
      <Route path="/submissions/:id" element={<SubmissionDetailPage />} />
      <Route path="/users" element={<UsersPage />} />
      <Route path="/stats" element={<StatsPage />} />
      <Route path="/admin" element={<AdminPage />} />
      <Route path="/admin/import" element={<ImportPdfPage />} />
      <Route path="/contests" element={<Placeholder title="Các kỳ thi" />} />
      <Route path="/about" element={<Placeholder title="Về Online Judge" />} />
    </Route>
    <Route path="*" element={<Navigate to={token ? "/problems" : "/login"} replace />} />
  </Routes></Suspense>;
}

function Placeholder({ title }: { title: string }) {
  return <section className="panel placeholder-page"><h1>{title}</h1><p>Trang này sẽ được bổ sung ở giai đoạn tiếp theo.</p></section>;
}
