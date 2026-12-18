import { lazy, Suspense } from "react";
import { Navigate, Outlet, Route, Routes } from "react-router-dom";
import SiteLayout from "./components/SiteLayout";
import LoginPage from "./pages/LoginPage";
import ForcePasswordChangePage from "./pages/ForcePasswordChangePage";
import Loading from "./components/Loading";
import { useAuth } from "./lib/auth";

const LearnPage = lazy(() => import("./pages/LearnPage"));
const AdminPage = lazy(() => import("./pages/AdminPage"));
const ImportPdfPage = lazy(() => import("./pages/ImportPdfPage"));
const GroupsPage = lazy(() => import("./pages/GroupsPage"));
const ProblemDetailPage = lazy(() => import("./pages/ProblemDetailPage"));
const ProblemsPage = lazy(() => import("./pages/ProblemsPage"));
const ProfilePage = lazy(() => import("./pages/ProfilePage"));
const SettingsPage = lazy(() => import("./pages/SettingsPage"));
const StatsPage = lazy(() => import("./pages/StatsPage"));
const RankingPage = lazy(() => import("./pages/RankingPage"));
const ContestsPage = lazy(() => import("./pages/ContestsPage"));
const ContestPage = lazy(() => import("./pages/ContestPage"));
const AdminContestsPage = lazy(() => import("./pages/AdminContestsPage"));
const BlogsPage = lazy(() => import("./pages/BlogsPage"));
const BlogDetailPage = lazy(() => import("./pages/BlogDetailPage"));
const BlogEditorPage = lazy(() => import("./pages/BlogEditorPage"));
const ComparePage = lazy(() => import("./pages/ComparePage"));
const SubmissionDetailPage = lazy(() => import("./pages/SubmissionDetailPage"));
const SubmissionsPage = lazy(() => import("./pages/SubmissionsPage"));
const UsersPage = lazy(() => import("./pages/UsersPage"));

function RequireAuth() {
  const { user, ready } = useAuth();
  if (!ready) return <main className="page-shell"><Loading /></main>;
  return !user ? <Navigate to="/login" replace /> : user.must_change_password ? <Navigate to="/change-password" replace /> : <SiteLayout />;
}

function RequireAdmin() {
  const { user } = useAuth();
  return user?.is_admin ? <Outlet /> : <Navigate to="/problems" replace />;
}

export default function App() {
  const { user, ready } = useAuth();
  if (!ready) return <main className="page-shell"><Loading /></main>;
  return <Suspense fallback={<main className="page-shell"><Loading /></main>}><Routes>
    <Route element={<SiteLayout />}>
      <Route path="/login" element={user ? <Navigate to="/problems" replace /> : <LoginPage />} />
    </Route>
    <Route path="/change-password" element={!user ? <Navigate to="/login" replace /> : user.must_change_password ? <ForcePasswordChangePage /> : <Navigate to="/problems" replace />} />
    <Route element={<RequireAuth />}>
      <Route index element={<Navigate to="/problems" replace />} />
      <Route path="/learn" element={<LearnPage />} />
      <Route path="/problems" element={<ProblemsPage />} />
      <Route path="/problem/:slug/submit" element={<ProblemDetailPage submit />} />
      <Route path="/problem/:slug" element={<ProblemDetailPage />} />
      <Route path="/problems/:slug" element={<ProblemDetailPage />} />
      <Route path="/submissions" element={<SubmissionsPage />} />
      <Route path="/ranking" element={<RankingPage />} />
      <Route path="/contests" element={<ContestsPage />} />
      <Route path="/contests/:slug" element={<ContestPage />} />
      <Route path="/blogs" element={<BlogsPage />} />
      <Route path="/blogs/new" element={<BlogEditorPage />} />
      <Route path="/blogs/:id" element={<BlogDetailPage />} />
      <Route path="/blogs/:id/edit" element={<BlogEditorPage />} />
      <Route path="/compare" element={<ComparePage />} />
      <Route path="/submissions/:id" element={<SubmissionDetailPage />} />
      <Route path="/users" element={<UsersPage />} />
      <Route path="/groups" element={<GroupsPage />} />
      <Route path="/groups/:id" element={<GroupsPage />} />
      <Route path="/profile" element={<ProfilePage />} />
      <Route path="/user/:username" element={<ProfilePage />} />
      <Route path="/settings" element={<SettingsPage />} />
      <Route path="/stats" element={<StatsPage />} />
      <Route element={<RequireAdmin />}>
        <Route path="/admin/contests" element={<AdminContestsPage />} />
        <Route path="/admin" element={<AdminPage />} />
        <Route path="/admin/import" element={<ImportPdfPage />} />
      </Route>
      <Route path="/about" element={<Placeholder title="Về PandaCode" />} />
    </Route>
    <Route path="*" element={<Navigate to={user ? "/problems" : "/login"} replace />} />
  </Routes></Suspense>;
}

function Placeholder({ title }: { title: string }) {
  return <section className="panel placeholder-page"><h1>{title}</h1><p>Trang này sẽ được bổ sung ở giai đoạn tiếp theo.</p></section>;
}
