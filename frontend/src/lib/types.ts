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
  results?: { test_idx: number; verdict: string; time_ms: number | null; memory_kb: number | null; log: string; score: number; max_score: number; sample_input?: string | null; sample_expected?: string | null; sample_actual?: string | null; sample_truncated?: boolean }[];
  code?: string;
};

export type SubmissionDetail = Submission & {
  results: NonNullable<Submission["results"]>;
  code?: string;
};

export type ProfileSummary = {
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
  min_rating: number | null;
  max_rating: number | null;
  total_last_year: number;
  rating_history: { contest_name: string; rating: number; created_at: string }[];
  badges: { id: string; title: string; earned: boolean }[];
};
export type AppearanceSettings = {
  background_preset: "bamboo-gradient" | "bamboo-forest" | "night" | "custom";
  background_url: string | null;
};
export type ActivityDay = { date: string; submissions: number; accepted: number; points_gained: number };
export type PointHistoryDay = { date: string; total_points: number };

export type Language = "cpp17" | "python3" | "java";

export type ProblemInput = Omit<Problem, "id" | "testcase_count" | "created_at" | "updated_at">;
export type PdfExtraction = { filename: string; page_count: number; extracted_text: string; prompt: string; likely_scanned: boolean };
export type PdfDraftsResponse = { drafts: ProblemInput[]; model: string };
export type GeneratedTests = { solution_python: string; generator_python: string; testcases: { input: string; output: string }[]; model: string; ai_generated: boolean; verified: boolean; warning: string };
export type BulkImportPreview = { problems: { problem: ProblemInput; testcase_count: number }[]; total_testcases: number; conflicts: string[] };
export type BulkImportResult = { imported_count: number; testcase_count: number; slugs: string[] };
