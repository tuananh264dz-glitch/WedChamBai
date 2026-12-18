import type { RankingPageData, RankingScope, Contest, ContestBoard, ContestInput, ContestPhase, ContestProblem } from "./types";
import type { BlogInput, BlogPost, BlogSummary, CommentItem, CommentTarget, CursorPage } from "./types";
import type { AcceptedSolution, ActivityDay, AppearanceSettings, BulkImportPreview, BulkImportResult, GeneratedTests, GroupDetails, GroupSummary, Language, PdfDraftsResponse, PdfExtraction, PointHistoryDay, Problem, ProblemInput, ProblemMe, ProfileSummary, RunResult, Submission, SubmissionDetail } from "./types";

const base = (import.meta.env.VITE_API_BASE as string | undefined) ?? "";

export type MemberPresence = { username: string; display_name: string; online: boolean; last_active_at: string | null };
export const reportActivity = () => request<void>("/api/presence", { method: "POST" });
export const getPresence = (signal: AbortSignal) =>
  request<MemberPresence[]>("/api/admin/presence", { signal, cache: "no-store" });

export const submissionEvents = (id: number) =>
  new EventSource(`${base}/api/submissions/${id}/events`, { withCredentials: true });

export const judgeStatus = () => request<{
  queued: number; running: number; capacity: number;
  seconds: number | null; cpu: number | null; ram: number | null;
}>("/api/admin/judge");

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !(init.body instanceof FormData)) headers.set("Content-Type", "application/json");
  const response = await fetch(`${base}${path}`, { ...init, headers, credentials: "include" });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const detail = errorMessage(body.detail);
    if (response.status === 401 && !path.startsWith("/api/auth/")) {
      window.dispatchEvent(new Event("pandacode-auth-expired"));
    }
    throw new Error(detail || `API lỗi (${response.status})`);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

function errorMessage(value: unknown): string {
  if (typeof value === "string") return value;
  if (Array.isArray(value)) return value.map(errorMessage).filter(Boolean).join("; ");
  if (value && typeof value === "object") {
    const item = value as Record<string, unknown>;
    if (typeof item.msg === "string") return item.msg;
    if (typeof item.message === "string") return item.message;
    return JSON.stringify(value);
  }
  return "";
}

export async function login(username: string, password: string) {
  return request<{ username: string; display_name: string; must_change_password: boolean }>("/api/auth/login", {
    method: "POST", body: JSON.stringify({ identifier: username, password }),
  });
}
export const getComments = (kind: CommentTarget, id: number, cursor?: number) =>
  request<CursorPage<CommentItem>>(`/api/comments?target_type=${kind}&target_id=${id}${cursor ? "&cursor=" + cursor : ""}`);
export const postComment = (target_type: CommentTarget, target_id: number, parent_id: number | null, body_md: string, is_spoiler: boolean) =>
  request<CommentItem>("/api/comments", { method: "POST", body: JSON.stringify({ target_type, target_id, parent_id, body_md, is_spoiler }) });
export const editComment = (id: number, body_md: string, is_spoiler: boolean) =>
  request<CommentItem>(`/api/comments/${id}`, { method: "PATCH", body: JSON.stringify({ body_md, is_spoiler }) });
export const deleteComment = (id: number) => request<void>(`/api/comments/${id}`, { method: "DELETE" });

export const getBlogs = (sort: "new" | "top", author: string, cursor?: number) =>
  request<CursorPage<BlogSummary>>(`/api/blogs?sort=${sort}&author=${encodeURIComponent(author)}${cursor ? "&cursor=" + cursor : ""}`);
export const getBlog = (id: number) => request<BlogPost>(`/api/blogs/${id}`);
export const saveBlog = (data: BlogInput, id?: number) =>
  request<{ id: number }>(id ? `/api/blogs/${id}` : "/api/blogs", { method: id ? "PATCH" : "POST", body: JSON.stringify(data) });
export const deleteBlog = (id: number) => request<void>(`/api/blogs/${id}`, { method: "DELETE" });
export const voteBlog = (id: number, value: 1 | -1) =>
  request<Pick<BlogPost, "score" | "my_vote">>(`/api/blogs/${id}/vote`, { method: "POST", body: JSON.stringify({ value }) });

const contestPath = (slug: string) => "/api/contests/" + encodeURIComponent(slug);
export const contestsPage = (page: number, status?: ContestPhase, q = "", publicOnly = false) =>
  request<{ items: Contest[]; more: boolean; total: number }>(`/api/contests?page=${page}&q=${encodeURIComponent(q)}&public_only=${publicOnly}${status ? "&status=" + status : ""}`);
export const getContest = (slug: string) => request<Contest>(contestPath(slug));
export const contestProblems = (slug: string) => request<ContestProblem[]>(contestPath(slug) + "/problems");
export const contestBoard = (slug: string, page: number, query = "") => request<ContestBoard>(contestPath(slug) + "/scoreboard?page=" + page + "&q=" + encodeURIComponent(query));
export const contestAction = (slug: string, action: "register" | "rejudge" | "unfreeze" | "finalize") =>
  request<{ queued_count?: number; rated_count?: number }>(contestPath(slug) + "/" + action, { method: "POST" });
export const saveContest = (data: ContestInput, problems: ContestProblem[], slug?: string) =>
  request<{ slug: string }>(slug ? contestPath(slug) : "/api/contests", {
    method: slug ? "PATCH" : "POST", body: JSON.stringify({ ...data, problems: problems.map(({ problem_id, label }, position) => ({ problem_id, label, position })) }),
  });
export const removeContest = (slug: string) => request<void>(contestPath(slug), { method: "DELETE" });

export const getAuthMe = () => request<AuthUser>("/api/auth/me");
export const logout = () => request<void>("/api/auth/logout", { method: "POST" });
export const registerAccount = (full_name: string, email: string, username: string, password: string) => request<{ message: string }>("/api/auth/register", { method: "POST", body: JSON.stringify({ full_name, email, username, password }) });
export const loginGoogle = (credential: string) => request<{ username: string }>("/api/auth/google", { method: "POST", body: JSON.stringify({ credential }) });
export const requestEmailVerification = () => request<{ message: string }>("/api/auth/verify-email", { method: "POST" });
export const confirmEmailVerification = (email: string, code: string) => request<{ email: string; is_admin: boolean }>("/api/auth/verify-email/confirm", { method: "POST", body: JSON.stringify({ email, code }) });
export type AuthUser = { id: number; username: string; display_name: string; email: string | null; avatar_url: string | null; must_change_password: boolean; is_admin: boolean };

export const getProblems = (q = "") => request<Problem[]>(`/api/problems?limit=100${q ? `&q=${encodeURIComponent(q)}` : ""}`);
export const getProblemPage = (params: { q: string; page: number; limit: number; sort: string; order: "asc" | "desc"; tag: string; difficulty: string; hideSolved: boolean }) => {
  const query = new URLSearchParams({ q: params.q, page: String(params.page), limit: String(params.limit), sort: params.sort, order: params.order, hide_solved: String(params.hideSolved) });
  if (params.tag) query.set("tag", params.tag);
  if (params.difficulty) query.set("difficulty", params.difficulty);
  return request<{ items: Problem[]; total: number; page: number; page_size: number }>(`/api/problems?${query}`);
};
const contestParam = (contest?: string) => contest ? "?contest=" + encodeURIComponent(contest) : "";
export const getProblem = (slug: string, contest?: string) => request<Problem>(`/api/problems/${encodeURIComponent(slug)}${contestParam(contest)}`);
export const getProblemMe = (slug: string, contest?: string) => request<ProblemMe>(`/api/problems/${encodeURIComponent(slug)}/me${contestParam(contest)}`);
export const getAcceptedSolutions = (slug: string) => request<AcceptedSolution[]>(`/api/problems/${encodeURIComponent(slug)}/solutions`);
export const getGroups = () => request<GroupSummary[]>("/api/groups");
export const createGroup = (name: string) => request<GroupSummary>("/api/groups", { method: "POST", body: JSON.stringify({ name }) });
export const getGroup = (id: number) => request<GroupDetails>(`/api/groups/${id}`);
export const renameGroup = (id: number, name: string) => request<GroupSummary>(`/api/groups/${id}`, { method: "PATCH", body: JSON.stringify({ name }) });
export const deleteGroup = (id: number) => request<void>(`/api/groups/${id}`, { method: "DELETE" });
export const addGroupMember = (id: number, username: string) => request<GroupDetails["members"][number]>(`/api/groups/${id}/members`, { method: "POST", body: JSON.stringify({ username }) });
export const removeGroupMember = (id: number, username: string) => request<void>(`/api/groups/${id}/members/${encodeURIComponent(username)}`, { method: "DELETE" });
export const leaveGroup = (id: number) => request<void>(`/api/groups/${id}/leave`, { method: "POST" });
export const getSubmissions = (params = "") => request<Submission[]>(`/api/submissions?limit=100${params}`);
export type LeaderboardEntry = { rank: number; username: string; display_name: string; is_owner: boolean; contribution: number; rating: number; points: number; solved: number };
export const getLeaderboard = () => request<LeaderboardEntry[]>("/api/leaderboard/members");
export const getRanking = (scope: RankingScope, page: number, groupId?: number) =>
  request<RankingPageData>(`/api/leaderboard?scope=${scope}&page=${page}&limit=50${groupId ? "&group_id=" + groupId : ""}`);
export const getProfile = () => request<ProfileSummary>("/api/profile");
export const getUserProfile = (username: string) => request<ProfileSummary>(`/api/users/${encodeURIComponent(username)}/profile`);
type ProfileForm = Pick<ProfileSummary, "display_name" | "email" | "bio" | "country" | "school" | "organization">;
export const getSolved = (name: string) =>
  request<import("./types").SolvedData>(`/api/profile/${encodeURIComponent(name)}/solved`);
export const setFollowing = (name: string, follow: boolean) =>
  request<Pick<ProfileSummary, "is_following" | "followers_count">>(`/api/users/${encodeURIComponent(name)}/follow`,
    { method: follow ? "POST" : "DELETE" });
export const getConnections = (name: string, kind: "followers" | "following", page: number) =>
  request<{ items: import("./types").ProfilePerson[]; more: boolean }>(`/api/users/${encodeURIComponent(name)}/${kind}?page=${page}`);
export const saveProfile = (data: ProfileForm) => request<ProfileForm>("/api/settings/profile", { method: "PATCH", body: JSON.stringify(data) });
export const changePassword = (current_password: string, new_password: string) => request<{ message: string }>("/api/settings/password", { method: "PATCH", body: JSON.stringify({ current_password, new_password }) });
export const uploadProfileAvatar = (file: File) => {
  const form = new FormData(); form.append("file", file);
  return request<{ avatar_url: string; size_bytes: number }>("/api/settings/profile/avatar", { method: "POST", body: form });
};
export const getAppearanceSettings = () => request<AppearanceSettings>("/api/settings");
export const saveBackgroundPreset = (preset: AppearanceSettings["background_preset"]) => request<AppearanceSettings>("/api/settings/background", { method: "PATCH", body: JSON.stringify({ preset }) });
export const uploadBackgroundImage = (file: File) => {
  const form = new FormData(); form.append("file", file);
  return request<AppearanceSettings & { size_bytes: number }>("/api/settings/background-image", { method: "POST", body: form });
};
export const getActivity = (from: string, to: string) => request<ActivityDay[]>(`/api/stats/activity?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`);
export const getUserActivity = (username: string, from: string, to: string) => request<ActivityDay[]>(`/api/users/${encodeURIComponent(username)}/activity?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`);
export const getUserPointsHistory = (username: string, from: string, to: string) => request<PointHistoryDay[]>(`/api/users/${encodeURIComponent(username)}/points-history?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`);
export const getPointsHistory = (from: string, to: string) => request<PointHistoryDay[]>(`/api/stats/points-history?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`);
export const getSubmission = (id: number, includeCode = false) => request<SubmissionDetail>(`/api/submissions/${id}${includeCode ? "?include_code=true" : ""}`);
export type SubmissionAttempt = { id: number; attempt_no: number; verdict: string; score: number; language: string; created_at: string };
export const getSubmissionAttempts = (id: number) => request<SubmissionAttempt[]>(`/api/submissions/${id}/attempts`);
export const createRun = (language: Language, code: string, input: string, signal: AbortSignal) =>
  request<{ id: number }>("/api/run", { method: "POST", body: JSON.stringify({ language, code, input }), signal });
export const getRun = (id: number, signal: AbortSignal) => request<RunResult>(`/api/run/${id}`, { signal });

export const submitCode = (problem_slug: string, language: Language, code: string, contest_slug?: string, virtual_slug?: string) =>
  request<{ id: number; verdict: string }>("/api/submissions", {
    method: "POST", body: JSON.stringify({ problem_slug, language, code, contest_slug, virtual_slug }),
  });

export const createProblem = (problem: Partial<Problem>) => request<Problem>("/api/problems", {
  method: "POST", body: JSON.stringify(problem),
});

export const updateProblem = (slug: string, patch: Partial<Problem>) => request<Problem>(`/api/problems/${encodeURIComponent(slug)}`, {
  method: "PATCH", body: JSON.stringify(patch),
});

export const deletionSummary = (slug: string) => request<{
  id: number; title: string; total: number; accepted: number; contests: number;
}>(`/api/problems/${encodeURIComponent(slug)}/deletion-summary`);
export const deleteProblem = (slug: string, id: number) =>
  request<void>(`/api/problems/${encodeURIComponent(slug)}?expected_id=${id}`, { method: "DELETE" });

export const uploadTestcases = (slug: string, file: File) => {
  const form = new FormData();
  form.append("archive", file);
  return request<{ testcase_count: number }>(`/api/problems/${encodeURIComponent(slug)}/testcases/zip`, { method: "POST", body: form });
};

export type TestcaseRow = { id: number; idx: number; source: "manual" | "generated" | "import"; locked: boolean; is_sample: boolean; weight: number; size_bytes: number };
export type TestcaseDetail = TestcaseRow & { input: string; output: string; input_truncated: boolean; output_truncated: boolean; input_size_bytes: number; output_size_bytes: number };
export type GenerationDraftTest = { input: string; output: string; group: "small" | "boundary" | "random" | "special"; keep: boolean };
export type GenerationConfig = { reference: { role: string; language: Language; code: string } | null; brute: { role: string; language: Language; code: string } | null; generator: { language: string; code: string; params: Record<string, unknown>; validator_code?: string | null } | null; ai_available: boolean; max_testcases: number; existing_testcases: number };
const problemTestcases = (slug: string) => `/api/problems/${encodeURIComponent(slug)}/testcases`;
export const getTestcases = (slug: string) => request<TestcaseRow[]>(problemTestcases(slug));
export const getTestcase = (slug: string, idx: number) => request<TestcaseDetail>(`${problemTestcases(slug)}/${idx}`);
export const addTestcase = (slug: string, data: Pick<TestcaseDetail, "input" | "output" | "weight" | "is_sample">) => request<TestcaseRow>(`${problemTestcases(slug)}/manual`, { method: "POST", body: JSON.stringify(data) });
export const saveTestcase = (slug: string, idx: number, data: { input?: string; output?: string; weight: number; is_sample: boolean }) => request<TestcaseRow>(`${problemTestcases(slug)}/${idx}`, { method: "PUT", body: JSON.stringify(data) });
export const deleteTestcase = (slug: string, idx: number) => request<void>(`${problemTestcases(slug)}/${idx}`, { method: "DELETE" });
export const reorderTestcases = (slug: string, ids: number[]) => request<TestcaseRow[]>(`${problemTestcases(slug)}/order`, { method: "PUT", body: JSON.stringify({ ids }) });
export const replaceTestcaseFile = (slug: string, idx: number, field: "input" | "output", file: File) => {
  const form = new FormData(); form.append("file", file);
  return request<TestcaseRow>(`${problemTestcases(slug)}/${idx}/file?field=${field}`, { method: "POST", body: form });
};

async function downloadFile(path: string, fallback: string) {
  const response = await fetch(`${base}${path}`, { credentials: "include" });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(errorMessage(body.detail) || `API lỗi (${response.status})`);
  }
  const blob = await response.blob();
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const filename = disposition.match(/filename="?([^";]+)"?/i)?.[1] ?? fallback;
  const url = URL.createObjectURL(blob); const link = document.createElement("a");
  link.href = url; link.download = filename; link.click(); window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
export const downloadTestcaseFile = (slug: string, idx: number, field: "input" | "output") => downloadFile(`${problemTestcases(slug)}/${idx}/download?field=${field}`, `${idx}.${field === "input" ? "in" : "out"}`);
export const downloadTestcasesZip = (slug: string) => downloadFile(`${problemTestcases(slug)}.zip`, `${slug}-testcases.zip`);
export const downloadProblemZip = (slug: string) => downloadFile(`/api/problems/${encodeURIComponent(slug)}/export.zip`, `${slug}.zip`);
export const rejudgeProblem = (slug: string) => request<{ queued_count: number }>(`/api/problems/${encodeURIComponent(slug)}/rejudge`, { method: "POST" });
const generationPath = (slug: string) => `/api/problems/${encodeURIComponent(slug)}/generation`;
export const getGenerationConfig = (slug: string) => request<GenerationConfig>(`${generationPath(slug)}/config`);
export const saveGenerationSolution = (slug: string, role: "reference" | "brute", language: Language, code: string) => request<{ saved: boolean }>(`${generationPath(slug)}/solutions/${role}`, { method: "PUT", body: JSON.stringify({ role, language, code }) });
export const deleteBruteSolution = (slug: string) => request<void>(`${generationPath(slug)}/solutions/brute`, { method: "DELETE" });
export const saveGenerator = (slug: string, code: string, params: Record<string, unknown>, validator_code?: string) => request<{ saved: boolean }>(`${generationPath(slug)}/generator`, { method: "PUT", body: JSON.stringify({ code, params, validator_code: validator_code || null }) });
export const generateAiCode = (slug: string, kind: "solution" | "generator", language: Language) => request<{ code: string | null; prompt: string; ai_available: boolean; message: string }>(`${generationPath(slug)}/ai/${kind}?language=${language}`, { method: "POST" });
export const createGenerationRun = (slug: string, seed: number, groups: Record<"small" | "boundary" | "random" | "special", number>) => request<{ id: number; status: string }>(`${generationPath(slug)}/runs`, { method: "POST", body: JSON.stringify({ seed, groups }) });
export const getGenerationRun = (slug: string, id: number) => request<{ id: number; status: string; tests: GenerationDraftTest[]; warning: string; error: string }>(`${generationPath(slug)}/runs/${id}`);
export const applyGenerationRun = (slug: string, id: number, tests: GenerationDraftTest[]) => request<{ applied_count: number; testcase_count: number }>(`${generationPath(slug)}/runs/${id}/apply`, { method: "POST", body: JSON.stringify({ tests }) });

function uploadBulkZip(path: string, file: File) {
  const form = new FormData();
  form.append("archive", file);
  return request<BulkImportPreview | BulkImportResult>(path, { method: "POST", body: form });
}
export const previewBulkZip = (file: File) => uploadBulkZip("/api/import/problems/zip/preview", file) as Promise<BulkImportPreview>;
export const importBulkZip = (file: File) => uploadBulkZip("/api/import/problems/zip", file) as Promise<BulkImportResult>;

export async function downloadBackup() {
  const response = await fetch(`${base}/api/admin/backup`, { credentials: "include" });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(errorMessage(body.detail) || `API lỗi (${response.status})`);
  }
  return response.blob();
}

function uploadPdf(path: string, file: File) {
  const form = new FormData();
  form.append("file", file);
  return request<PdfExtraction | PdfDraftsResponse>(path, { method: "POST", body: form });
}

export const extractPdf = (file: File) => uploadPdf("/api/import/pdf/extract", file) as Promise<PdfExtraction>;
export const importPdfWithClaude = (file: File) => uploadPdf("/api/import/pdf/claude", file) as Promise<PdfDraftsResponse>;
export const validatePdfDrafts = (drafts: unknown[]) => request<PdfDraftsResponse>("/api/import/pdf/validate", {
  method: "POST", body: JSON.stringify({ drafts }),
});
export const generateTestSuggestions = (problem: ProblemInput, testcase_count = 5) => request<GeneratedTests>("/api/import/pdf/generate-tests", {
  method: "POST", body: JSON.stringify({ problem, testcase_count }),
});

export type Metric = { value: number; width: number; counts: number[]; better: number };
export const getPerformance = (id: number) =>
  request<{ count: number; time: Metric | null; memory: Metric | null } | null>(`/api/submissions/${id}/performance`);
export const virtualBoard = (slug: string) => request<{
  end_at: string | null; server_now: string;
  tasks: { id: number; label: string; slug: string; title: string }[];
  rows: { rank: number; username: string; solved: number; score: number; penalty: number }[];
  entries: { id: number; problem_id: number; verdict: string; score: number }[];
}>(contestPath(slug) + "/virtual");
export const startVirtual = (slug: string) => request<{ end_at: string }>(contestPath(slug) + "/virtual", { method: "POST" });
export const reviewCode = (slug: string, id: number) => request<{
  compared: number; limited: boolean; matches: number;
  pairs: { a: number; b: number; left: string; right: string; language: string; percent: number }[];
}>(contestPath(slug) + "/similarity/" + id);

export type StudyTask = { id: number; slug: string; title: string; level: string | null; topic: string; solved: boolean; verdict: string | null };
export const getLearning = () => request<{
  day: string; daily: StudyTask | null; done: boolean; completed: number; streak: number;
  week: { day: string; done: boolean }[];
  recommendations: (StudyTask & { reason: string })[];
  tracks: { title: string; tip: string; solved: number; items: StudyTask[] }[];
}>("/api/learn");
const tutorPath = (slug: string) => "/api/learn/" + encodeURIComponent(slug) + "/tutor";
export const tutorStatus = (slug: string) => request<{ external: boolean }>(tutorPath(slug));
export const askTutor = (slug: string, data: {
  mode: "hint" | "complexity" | "debug"; language: Language; code: string; question: string; external: boolean;
}) => request<{ source: string; answer: string }>(tutorPath(slug), { method: "POST", body: JSON.stringify(data) });
