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
  samples: { input: string; output: string; explanation?: string }[];
  difficulty: string | null;
  tags: string[];
  testcase_count: number;
  created_at: string;
  updated_at: string;
};

export type Submission = {
  id: number;
  problem_slug: string;
  problem_title?: string;
  language: string;
  verdict: string;
  score: number;
  time_ms: number | null;
  memory_kb: number | null;
  created_at: string;
  results?: { test_idx: number; verdict: string; time_ms: number | null; memory_kb: number | null; log: string }[];
  code?: string;
};

export type SubmissionDetail = Submission & {
  results: NonNullable<Submission["results"]>;
  code?: string;
};

export type Language = "cpp17" | "python3" | "java";

export type ProblemInput = Omit<Problem, "id" | "testcase_count" | "created_at" | "updated_at">;
export type PdfExtraction = { filename: string; page_count: number; extracted_text: string; prompt: string; likely_scanned: boolean };
export type PdfDraftsResponse = { drafts: ProblemInput[]; model: string };
export type GeneratedTests = { solution_python: string; generator_python: string; testcases: { input: string; output: string }[]; model: string; ai_generated: boolean; verified: boolean; warning: string };
export type BulkImportPreview = { problems: { problem: ProblemInput; testcase_count: number }[]; total_testcases: number; conflicts: string[] };
export type BulkImportResult = { imported_count: number; testcase_count: number; slugs: string[] };
