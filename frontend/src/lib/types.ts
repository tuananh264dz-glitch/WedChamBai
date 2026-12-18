export type CommentTarget = "problem" | "blog";
export type CommentItem = {
  id: number; parent_id: number | null; username: string; body_md: string;
  is_spoiler: boolean; deleted: boolean; created_at: string; edited_at: string | null;
};
export type BlogInput = { title: string; body_md: string; tags: string[]; published: boolean };
export type BlogSummary = Omit<BlogInput, "body_md"> & {
  id: number; author: string; score: number; created_at: string; updated_at: string; can_edit: boolean;
};
export type BlogPost = BlogSummary & { body_md: string; my_vote: number };
export type CursorPage<T> = { items: T[]; next_cursor: number | null };

export type ContestPhase = "running" | "upcoming" | "ended";
export type ContestProblem = { total_points?: number; attempts?: number | null; accepted?: number | null; problem_id: number; label: string; position: number; slug: string; title: string };
export type ContestInput = {
  slug: string; title: string; description_md: string; rule: "icpc" | "ioi";
  start_at: string; end_at: string; freeze_at: string | null;
  group_id: number | null; hide_problems: boolean;
};
export type Contest = ContestInput & {
  participants?: number; group_name?: string | null;
  id: number; server_now: string; registered: boolean; frozen: boolean; unfrozen: boolean; finalized: boolean;
};
export type ContestBoard = {
  problems: { problem_id: number; label: string; total_points: number; accepted: number; first_seconds: number | null }[]; more: boolean; frozen: boolean; rule: Contest["rule"];
  rows: { username: string; display_name: string; organization: string | null; rating: number | null; rank: number; solved: number; score: number; penalty: number;
    cells: Record<number, { seconds: number | null; minutes: number | null; wrong: number; pending: number; score: number }> }[];
};

export type Problem = {
  id: number;
  slug: string;
  title: string;
  statement_md: string;
  input_format: string;
  output_format: string;
  constraints: string;
  time_limit_ms: number;
  memory_limit_mb: number;
  total_points: number;
  weighted_scoring?: boolean;
  owner_id?: number;
  visibility: "public" | "private" | "group";
  group_id?: number | null;
  samples: { input: string; output: string; explanation?: string }[];
  difficulty: string | null;
  tags: string[];
  testcase_count: number;
  solved_by_user?: boolean;
  solvers_count?: number;
  submission_count?: number;
  accepted_submissions?: number;
  ac_rate?: number;
  created_at: string;
  updated_at: string;
};

export type GroupSummary = { id: number; name: string; owner_id: number; owner_username: string; role: string | null; member_count: number };
export type GroupDetails = GroupSummary & {
  members: { username: string; display_name: string; role: "owner" | "member" }[];
  problems: { slug: string; title: string; visibility: string }[];
};

export type Submission = {
  can_view_code?: boolean;
  id: number;
  problem_slug: string;
  problem_title?: string;
  username?: string;
  language: string;
  verdict: string;
  score: number;
  total_points: number;
  passed_tests: number;
  is_first_ac?: boolean;
  attempt_no?: number;
  progress_phase: "QUEUED" | "COMPILING" | "TESTING" | "DONE";
  current_test: number;
  total_tests: number;
  time_ms: number | null;
  memory_kb: number | null;
  created_at: string;
  results?: { test_idx: number; verdict: string; time_ms: number | null; memory_kb: number | null; log: string; score: number; max_score: number | null; sample_input?: string | null; sample_expected?: string | null; sample_actual?: string | null; sample_truncated?: boolean }[];
  code?: string;
};

export type SubmissionDetail = Submission & {
  virtual_slug?: string | null;
  queue?: { ahead: number; queued: number; eta: number | null };
  contest_slug?: string | null;
  results: NonNullable<Submission["results"]>;
  code?: string;
};

export type ProblemMe = {
  username: string;
  display_name: string;
  status: "none" | "attempted" | "accepted";
  attempts: number;
  best_score: number;
  total_points: number;
  last_verdict: string | null;
  last_submission_id: number | null;
};

export type AcceptedSolution = {
  submission_id: number;
  username: string;
  display_name: string;
  language: Language;
  time_ms: number | null;
  memory_kb: number | null;
  created_at: string;
};

export type RankingScope = "rating" | "points" | "month" | "week";
export type RankingRow = {
  rank: number; username: string; display_name: string; avatar_url: string | null;
  rating: number | null; value: number;
};
export type RankingPageData = { items: RankingRow[]; me: RankingRow | null; page: number; limit: number; total: number };

export type ProfileFields = { country: string | null; school: string | null; organization: string | null };
export type ProfilePerson = { username: string; display_name: string; avatar_url: string | null; rating: number | null };
export type SolvedData = {
  items: { slug: string; title: string; difficulty: string | null; tags: string[]; first_ac_at: string }[];
  tag_totals: Record<string, number>;
};
export type ProfileSummary = ProfileFields & {
  created_at: string;
  last_active_at: string | null;
  followers_count: number;
  following_count: number;
  is_following: boolean;
  blogs_count: number;
  contribution: { blogs: number; comments: number; blog_score: number };
  username: string;
  display_name: string;
  email: string | null;
  bio: string;
  avatar_url: string | null;
  solved_problems: number;
  total_points: number;
  total_submissions: number;
  acceptance_rate: number;
  activity_days: number;
  current_streak: number;
  longest_streak: number;
  rank: number;
  contests: number;
  rating: number | null;
  rating_rank: number | null;
  min_rating: number | null;
  max_rating: number | null;
  total_last_year: number;
  rating_history: { contest_name: string; rating: number; created_at: string;
    contest_id: number | null; rank: number | null; delta: number | null }[];
  badges: { id: string; title: string; icon: string; description: string; earned: boolean;
    current: number; target: number; progress: number }[];
};
export type AppearanceSettings = {
  background_preset: "bamboo-gradient" | "bamboo-forest" | "night" | "custom";
  background_url: string | null;
};
export type ActivityDay = { date: string; submissions: number; accepted: number; points_gained: number };
export type PointHistoryDay = { date: string; total_points: number };

export type RunResult = {
  id: number;
  status: "QUEUED" | "RUNNING" | "DONE";
  verdict: "OK" | "CE" | "RE" | "TLE" | "MLE" | null;
  stdout: string;
  stderr: string;
  time_ms: number | null;
  memory_kb: number | null;
};

export const languageNames = { cpp17: "C++17", c: "C (C17)", csharp: "C#", python3: "Python 3", java: "Java" } as const;
export type Language = keyof typeof languageNames;
export function isLanguage(value: string | null): value is Language {
  return value !== null && Object.prototype.hasOwnProperty.call(languageNames, value);
}
export function languageLabel(value: string) { return isLanguage(value) ? languageNames[value] : value; }

export type ProblemInput = Omit<Problem, "id" | "testcase_count" | "created_at" | "updated_at">;
export type PdfExtraction = { filename: string; page_count: number; extracted_text: string; prompt: string; likely_scanned: boolean };
export type DraftTest = { input: string; output: string };
export type PdfDraftsResponse = { drafts: (ProblemInput & { testcases: DraftTest[] })[]; model: string };
export type GeneratedTests = { solution_python: string; generator_python: string; testcases: { input: string; output: string }[]; model: string; ai_generated: boolean; verified: boolean; warning: string };
export type BulkImportPreview = { problems: { problem: ProblemInput; testcase_count: number }[]; total_testcases: number; conflicts: string[] };
export type BulkImportResult = { imported_count: number; testcase_count: number; slugs: string[] };
