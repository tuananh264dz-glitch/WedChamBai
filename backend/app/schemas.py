from datetime import datetime
import re
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class LoginRequest(BaseModel):
    username: str | None = Field(default=None, min_length=1, max_length=254)
    identifier: str | None = Field(default=None, min_length=1, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class AccountRegistrationRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=80)
    email: str = Field(min_length=5, max_length=254)
    username: str = Field(min_length=3, max_length=32, pattern=r"^[a-z0-9_]+$")
    password: str = Field(min_length=8, max_length=72)

    @field_validator("email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        value = value.strip().lower()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", value):
            raise ValueError("Email chưa đúng định dạng.")
        return value

    @field_validator("full_name")
    @classmethod
    def valid_full_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Họ và tên không được để trống.")
        return value


class GoogleLogin(BaseModel):
    credential: str = Field(min_length=20)


class EmailVerificationCode(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    code: str = Field(pattern=r"^\d{6}$")


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=40, pattern=r"^[a-zA-Z0-9_-]+$")
    display_name: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=8, max_length=256)


class GroupCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class GroupUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class GroupMemberAdd(BaseModel):
    username: str = Field(min_length=1, max_length=40)


class ProfileUpdate(BaseModel):
    country: str | None = None
    school: str | None = None
    organization: str | None = None
    display_name: str = Field(min_length=1, max_length=80)
    email: str = Field(default="", max_length=254)
    bio: str = Field(default="", max_length=1000)


class PasswordUpdate(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=8, max_length=256)


class BackgroundUpdate(BaseModel):
    preset: Literal["bamboo-gradient", "bamboo-forest", "night", "custom"]


class ProblemCreate(BaseModel):
    slug: str = Field(min_length=1, max_length=120, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    title: str = Field(min_length=1, max_length=300)
    statement_md: str = ""
    input_format: str = ""
    output_format: str = ""
    constraints: str = ""
    time_limit_ms: int = Field(default=1000, ge=1, le=600000)
    memory_limit_mb: int = Field(default=256, ge=1, le=65536)
    weighted_scoring: bool = False
    total_points: float = Field(default=100, gt=0, le=1_000_000)
    visibility: Literal["public", "private", "group"] = "public"
    group_id: int | None = None
    samples: list[dict[str, str]] = Field(default_factory=list)
    difficulty: str | None = None
    tags: list[str] = Field(default_factory=list)


class PdfTextResponse(BaseModel):
    filename: str
    page_count: int
    extracted_text: str
    prompt: str
    likely_scanned: bool


class DraftTest(BaseModel):
    input: str = Field(max_length=20 * 1024 * 1024)
    output: str = Field(max_length=20 * 1024 * 1024)


class ProblemWithTests(ProblemCreate):
    testcases: list[DraftTest] = Field(default_factory=list)


class PdfAiResponse(BaseModel):
    drafts: list[ProblemWithTests]
    model: str


class PdfDraftsInput(BaseModel):
    drafts: list[dict]


class BulkProblemPreview(BaseModel):
    problem: ProblemCreate
    testcase_count: int


class BulkImportPreview(BaseModel):
    problems: list[BulkProblemPreview]
    total_testcases: int
    conflicts: list[str] = Field(default_factory=list)


class BulkImportResult(BaseModel):
    imported_count: int
    testcase_count: int
    slugs: list[str]


class TestGenerationInput(BaseModel):
    problem: ProblemCreate
    testcase_count: int = Field(default=5, ge=1, le=20)


class GeneratedTestcase(BaseModel):
    input: str
    output: str


class TestGenerationResponse(BaseModel):
    solution_python: str
    generator_python: str
    testcases: list[GeneratedTestcase] = Field(min_length=1, max_length=20)
    model: str
    ai_generated: bool = True
    verified: bool = False
    warning: str = "Mã và testcase do AI sinh, chưa được chạy hoặc kiểm chứng. Hãy rà soát trước khi sử dụng."


class ProblemUpdate(BaseModel):
    slug: str | None = Field(default=None, min_length=1, max_length=120, pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
    title: str | None = Field(default=None, min_length=1, max_length=300)
    statement_md: str | None = None
    input_format: str | None = None
    output_format: str | None = None
    constraints: str | None = None
    time_limit_ms: int | None = Field(default=None, ge=1, le=600000)
    memory_limit_mb: int | None = Field(default=None, ge=1, le=65536)
    weighted_scoring: bool = False
    total_points: float | None = Field(default=None, gt=0, le=1_000_000)
    samples: list[dict[str, str]] | None = None
    difficulty: str | None = None
    tags: list[str] | None = None
    visibility: Literal["public", "private", "group"] | None = None
    group_id: int | None = None


class TestcaseCreate(DraftTest):
    weight: float = Field(default=1.0, gt=0, le=10000)
    is_sample: bool = False


class TestcaseUpdate(BaseModel):
    input: str | None = Field(default=None, max_length=20 * 1024 * 1024)
    output: str | None = Field(default=None, max_length=20 * 1024 * 1024)
    weight: float = Field(default=1.0, gt=0, le=10000)
    is_sample: bool = False


class TestcaseOrder(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=10000)


class GenerationSolutionInput(BaseModel):
    role: Literal["reference", "brute"]
    language: Literal["cpp17", "python3", "java", "c", "csharp"]
    code: str = Field(min_length=1, max_length=100_000)


class GeneratorInput(BaseModel):
    code: str = Field(min_length=1, max_length=100_000)
    params: dict = Field(default_factory=dict)
    validator_code: str | None = Field(default=None, max_length=100_000)


class GenerationRunInput(BaseModel):
    seed: int = Field(default=1, ge=0, le=2**63 - 1)
    groups: dict[Literal["small", "boundary", "random", "special"], int] = Field(
        default_factory=lambda: {"small": 2, "boundary": 2, "random": 4, "special": 2})


class GeneratedDraftTest(BaseModel):
    input: str = Field(max_length=20 * 1024 * 1024)
    output: str = Field(max_length=20 * 1024 * 1024)
    group: Literal["small", "boundary", "random", "special"] = "random"
    keep: bool = True


class ApplyGenerationInput(BaseModel):
    tests: list[GeneratedDraftTest] = Field(min_length=1, max_length=1000)


class GenerationJobResult(BaseModel):
    tests: list[GeneratedDraftTest] = Field(default_factory=list, max_length=1000)
    warning: str = Field(default="", max_length=2000)
    error: str = Field(default="", max_length=2000)


class ProblemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    slug: str
    title: str
    statement_md: str
    input_format: str
    output_format: str
    constraints: str
    time_limit_ms: int
    memory_limit_mb: int
    weighted_scoring: bool = False
    total_points: float = 100
    owner_id: int = 1
    visibility: str = "public"
    group_id: int | None = None
    samples: list[dict[str, str]]
    difficulty: str | None
    tags: list[str]
    testcase_count: int = 0
    solvers_count: int = 0
    submission_count: int = 0
    accepted_submissions: int = 0
    ac_rate: float = 0
    created_at: datetime
    updated_at: datetime


class SubmissionCreate(BaseModel):
    virtual_slug: str | None = None
    contest_slug: str | None = None
    problem_slug: str
    language: Literal["cpp17", "python3", "java", "c", "csharp"]
    code: str = Field(min_length=1, max_length=1_000_000)


class TestResultInput(BaseModel):
    test_idx: int = Field(ge=1)
    verdict: Literal["AC", "WA", "TLE", "MLE", "RE", "CE", "OLE"]
    time_ms: int | None = Field(default=None, ge=0)
    memory_kb: int | None = Field(default=None, ge=0)
    log: str = ""
    sample_input: str | None = Field(default=None, max_length=100_000)
    sample_expected: str | None = Field(default=None, max_length=100_000)
    sample_actual: str | None = Field(default=None, max_length=100_000)
    sample_truncated: bool = False


class JobProgressInput(BaseModel):
    phase: Literal["COMPILING", "TESTING"]
    current_test: int = Field(default=0, ge=0)
    test_result: TestResultInput | None = None


class JobFailureInput(BaseModel):
    error: str = Field(default="", max_length=2000)


class JudgeResultInput(BaseModel):
    verdict: Literal["AC", "WA", "TLE", "MLE", "RE", "CE", "OLE"]
    score: float = Field(ge=0, le=1_000_000)
    time_ms: int | None = Field(default=None, ge=0)
    memory_kb: int | None = Field(default=None, ge=0)
    results: list[TestResultInput] = Field(default_factory=list)
