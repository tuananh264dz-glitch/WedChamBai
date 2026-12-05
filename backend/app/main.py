import gzip
import base64
import asyncio
import io
import json
import re
import shutil
import stat
import unicodedata
import urllib.error
import urllib.request
import zipfile
from pathlib import PurePosixPath
from datetime import datetime, timedelta, timezone

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
import pymupdf
from starlette.background import BackgroundTask
from sqlalchemy import or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import engine, get_db
from app.backup import create_backup_archive
from app.models import (GenerationRun, Generator, Job, Problem, Solution, Submission,
                        SubmissionCode, SubmissionResult, Testcase)
from app.schemas import (JudgeResultInput, LoginRequest, ProblemCreate, ProblemResponse,
                         ProblemUpdate, PdfAiResponse, PdfDraftsInput, PdfTextResponse,
                         BulkImportPreview, BulkImportResult, BulkProblemPreview,
                         SubmissionCreate, TestGenerationInput, TestGenerationResponse, TokenResponse,
                         TestcaseCreate, TestcaseUpdate, TestcaseOrder, GenerationSolutionInput,
                         GeneratorInput, GenerationRunInput, ApplyGenerationInput, GenerationJobResult)
from app.security import create_access_token, require_judge, require_owner
from app.storage import get_object, put_object

MAX_TESTCASE_BYTES = 20 * 1024 * 1024
TESTCASE_PREVIEW_BYTES = 100 * 1024

settings = get_settings()
app = FastAPI(title="Online Judge API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[x.strip() for x in settings.cors_origins.split(",") if x.strip()],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/admin/backup")
def download_backup(_owner=Depends(require_owner)):
    try:
        work_dir, archive_path, _manifest = create_backup_archive(engine, settings.storage_dir)
    except ValueError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    filename = f"online-judge-backup-{datetime.now(timezone.utc):%Y%m%d-%H%M%S-utc}.zip"
    return FileResponse(
        archive_path, filename=filename, media_type="application/zip",
        background=BackgroundTask(shutil.rmtree, work_dir, ignore_errors=True),
    )


@app.post("/api/auth/login", response_model=TokenResponse)
def login(data: LoginRequest):
    import hmac
    if not hmac.compare_digest(data.password, settings.admin_password):
        raise HTTPException(status_code=401, detail="Invalid password")
    return {"access_token": create_access_token(), "token_type": "bearer"}


def pdf_prompt(extracted_text: str) -> str:
    return f'''Bạn hãy trích xuất một hoặc nhiều đề bài lập trình từ tài liệu dưới đây.
Chỉ trả về JSON hợp lệ, không markdown, theo dạng {{"problems":[{{...}}]}}.
Mỗi đề có đúng các trường: title, slug, statement_md, input_format, output_format,
constraints, time_limit_ms, memory_limit_mb, samples, difficulty, tags.
slug dùng chữ thường ASCII, số và dấu gạch nối. time_limit_ms và memory_limit_mb là số nguyên.
samples là mảng {{"input":"...","output":"...","explanation":"..."}}.
Chỉ chép ví dụ có trong tài liệu; không tự bịa ví dụ hay thông tin còn thiếu. Dùng chuỗi rỗng,
1000 ms, 256 MB, [] và null cho các mục không nêu. statement_md giữ nguyên nội dung đề,
có thể dùng Markdown và LaTeX. Tách từng bài thành một phần tử riêng.

TÀI LIỆU:
<document>
{extracted_text}
</document>'''


def parse_json_response(raw: str):
    fenced = re.search(r"```(?:json)?\s*(.*?)```", raw, flags=re.IGNORECASE | re.DOTALL)
    candidate = fenced.group(1).strip() if fenced else raw.strip()
    decoder = json.JSONDecoder()
    starts = [index for index in (candidate.find("{"), candidate.find("[")) if index >= 0]
    if not starts:
        raise ValueError("Claude không trả về JSON")
    value, _ = decoder.raw_decode(candidate[min(starts):])
    return value


def slug_from_title(title: str) -> str:
    title = title.replace("đ", "d").replace("Đ", "D")
    ascii_title = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_title).strip("-")
    return slug[:110].rstrip("-") or "problem"


def validate_pdf_drafts(drafts: list[dict]) -> list[ProblemCreate]:
    if not drafts:
        raise ValueError("Cần ít nhất một đề bài")
    validated = []
    seen_slugs = set()
    for index, raw_draft in enumerate(drafts, start=1):
        if not isinstance(raw_draft, dict):
            raise ValueError(f"Mục thứ {index} không phải object")
        draft = dict(raw_draft)
        title = str(draft.get("title", "")).strip()
        draft["slug"] = slug_from_title(str(draft.get("slug") or title))
        if draft["slug"] in seen_slugs:
            draft["slug"] = f"{draft['slug']}-{index}"
        seen_slugs.add(draft["slug"])
        draft.setdefault("statement_md", "")
        draft.setdefault("samples", [])
        draft["samples"] = [
            {**sample, "explanation": sample.get("explanation") or ""}
            for sample in draft["samples"] if isinstance(sample, dict)
        ]
        validated.append(ProblemCreate.model_validate(draft))
    return validated


@app.post("/api/import/pdf/validate", response_model=PdfAiResponse)
def validate_imported_drafts(data: PdfDraftsInput, _owner=Depends(require_owner)):
    try:
        drafts = validate_pdf_drafts(data.drafts)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"JSON không đúng schema bài tập: {exc}") from exc
    return PdfAiResponse(drafts=drafts, model="manual")


async def read_pdf_upload(file: UploadFile) -> tuple[bytes, pymupdf.Document]:
    if file.content_type not in ("application/pdf", "application/octet-stream") and not (file.filename or "").lower().endswith(".pdf"):
        raise HTTPException(status_code=415, detail="Chỉ hỗ trợ file PDF")
    content = await file.read(settings.max_pdf_bytes + 1)
    if len(content) > settings.max_pdf_bytes:
        raise HTTPException(status_code=413, detail="PDF vượt quá giới hạn 15 MB")
    if not content.startswith(b"%PDF-"):
        raise HTTPException(status_code=400, detail="File tải lên không phải PDF hợp lệ")
    try:
        document = pymupdf.open(stream=content, filetype="pdf")
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Không đọc được PDF (có thể file bị lỗi hoặc đặt mật khẩu)") from exc
    if document.page_count < 1:
        document.close()
        raise HTTPException(status_code=400, detail="PDF không có trang")
    if document.needs_pass:
        document.close()
        raise HTTPException(status_code=400, detail="PDF đang được bảo vệ bằng mật khẩu")
    if document.page_count > settings.max_pdf_pages:
        document.close()
        raise HTTPException(status_code=413, detail=f"PDF tối đa {settings.max_pdf_pages} trang")
    return content, document


@app.post("/api/import/pdf/extract", response_model=PdfTextResponse)
async def extract_pdf(file: UploadFile = File(...), _owner=Depends(require_owner)):
    _, document = await read_pdf_upload(file)
    try:
        text_content = "\n\n".join(f"--- Trang {i + 1} ---\n{page.get_text()}" for i, page in enumerate(document))
        text_content = text_content[:180_000]
        return PdfTextResponse(
            filename=file.filename or "document.pdf", page_count=document.page_count,
            extracted_text=text_content, prompt=pdf_prompt(text_content),
            likely_scanned=len(text_content.strip()) < 80,
        )
    finally:
        document.close()


@app.post("/api/import/pdf/claude", response_model=PdfAiResponse)
async def import_pdf_with_claude(file: UploadFile = File(...), _owner=Depends(require_owner)):
    if not settings.anthropic_api_key:
        raise HTTPException(status_code=503, detail="Chưa cấu hình ANTHROPIC_API_KEY; dùng chế độ Copy prompt và dán JSON để import thủ công.")
    pdf_bytes, document = await read_pdf_upload(file)
    page_count = document.page_count
    document.close()
    request_body = {
        "model": settings.anthropic_model,
        "max_tokens": 12000,
        "messages": [{"role": "user", "content": [
            {"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
             "data": base64.b64encode(pdf_bytes).decode("ascii")}},
            {"type": "text", "text": pdf_prompt("Claude đọc trực tiếp nội dung và hình ảnh trong PDF đính kèm. Hãy trích xuất đủ các đề bài trong tài liệu.")},
        ]}],
    }
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages", data=json.dumps(request_body).encode("utf-8"),
        headers={"content-type": "application/json", "x-api-key": settings.anthropic_api_key,
                 "anthropic-version": "2023-06-01"}, method="POST",
    )
    def call_anthropic():
        with urllib.request.urlopen(req, timeout=120) as response:
            return json.loads(response.read())

    try:
        result = await asyncio.to_thread(call_anthropic)
    except urllib.error.HTTPError as exc:
        detail = exc.read(2000).decode("utf-8", errors="replace")
        raise HTTPException(status_code=502, detail=f"Claude API trả lỗi {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise HTTPException(status_code=502, detail="Không kết nối được Claude API hoặc yêu cầu quá thời gian.") from exc
    text_blocks = [block.get("text", "") for block in result.get("content", []) if block.get("type") == "text"]
    try:
        payload = parse_json_response("\n".join(text_blocks))
        drafts = payload.get("problems") if isinstance(payload, dict) else payload
        if not isinstance(drafts, list) or not drafts:
            raise ValueError("JSON cần có mảng problems với ít nhất một bài")
        validated = validate_pdf_drafts(drafts)
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Không phân tích/kiểm định được JSON Claude trả về: {exc}") from exc
    return PdfAiResponse(drafts=validated, model=result.get("model", settings.anthropic_model))


@app.post("/api/import/pdf/generate-tests", response_model=TestGenerationResponse)
async def generate_test_suggestions(data: TestGenerationInput, _owner=Depends(require_owner)):
    if not settings.anthropic_api_key:
        raise HTTPException(status_code=503, detail="Cần cấu hình ANTHROPIC_API_KEY để sinh gợi ý testcase.")
    problem = data.problem.model_dump()
    prompt = f'''Tạo tài liệu gợi ý test cho bài lập trình sau. Chỉ trả JSON hợp lệ với đúng các khóa:
solution_python (lời giải tham chiếu Python 3), generator_python (script Python 3 deterministic in
đúng {data.testcase_count} test input ra stdout; ghi chú ngắn cách chạy trong comment), testcases
(mảng các object input/output, tối đa {data.testcase_count} cặp đại diện).
Đề bài JSON:
{json.dumps(problem, ensure_ascii=False)}
Không tuyên bố test đã được xác minh. Không đưa vào code thao tác filesystem ngoài stdout.
'''
    request_body = {
        "model": settings.anthropic_model,
        "max_tokens": 12000,
        "messages": [{"role": "user", "content": prompt}],
    }
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages", data=json.dumps(request_body).encode("utf-8"),
        headers={"content-type": "application/json", "x-api-key": settings.anthropic_api_key,
                 "anthropic-version": "2023-06-01"}, method="POST",
    )

    def call_anthropic():
        with urllib.request.urlopen(req, timeout=120) as response:
            return json.loads(response.read())

    try:
        result = await asyncio.to_thread(call_anthropic)
    except urllib.error.HTTPError as exc:
        detail = exc.read(2000).decode("utf-8", errors="replace")
        raise HTTPException(status_code=502, detail=f"Claude API trả lỗi {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise HTTPException(status_code=502, detail="Không kết nối được Claude API hoặc yêu cầu quá thời gian.") from exc
    blocks = [part.get("text", "") for part in result.get("content", []) if part.get("type") == "text"]
    try:
        payload = parse_json_response("\n".join(blocks))
        if len(payload.get("generator_python", "")) > 100_000 or len(payload.get("solution_python", "")) > 100_000:
            raise ValueError("Mã do AI trả về vượt quá 100 KB")
        return TestGenerationResponse(
            solution_python=payload["solution_python"],
            generator_python=payload["generator_python"],
            testcases=payload["testcases"],
            model=result.get("model", settings.anthropic_model),
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Claude trả về gợi ý test không đúng schema: {exc}") from exc


def problem_dict(problem: Problem, testcase_count: int) -> dict:
    samples = json.loads(problem.samples_json)
    for testcase in sorted((test for test in problem.testcases if test.is_sample), key=lambda item: item.idx):
        input_text = get_object(testcase.in_hash)
        output_text = get_object(testcase.out_hash)
        if input_text is not None and output_text is not None:
            samples.append({"input": input_text.decode("utf-8", errors="replace"),
                            "output": output_text.decode("utf-8", errors="replace")})
    return {
        "id": problem.id, "slug": problem.slug, "title": problem.title,
        "statement_md": problem.statement_md, "input_format": problem.input_format,
        "output_format": problem.output_format, "constraints": problem.constraints,
        "time_limit_ms": problem.time_limit_ms, "memory_limit_mb": problem.memory_limit_mb,
        "samples": samples, "difficulty": problem.difficulty,
        "tags": json.loads(problem.tags_json), "testcase_count": testcase_count,
        "created_at": problem.created_at, "updated_at": problem.updated_at,
    }


def get_problem_or_404(db: Session, slug: str) -> Problem:
    problem = db.scalar(select(Problem).where(Problem.slug == slug))
    if not problem:
        raise HTTPException(status_code=404, detail="Problem not found")
    return problem


def prune_testcase_objects(db: Session, hashes: set[str]) -> None:
    """Remove content-addressed files only after no testcase references them."""
    referenced = set(db.scalars(select(Testcase.in_hash).where(Testcase.in_hash.in_(hashes))).all())
    referenced.update(db.scalars(select(Testcase.out_hash).where(Testcase.out_hash.in_(hashes))).all())
    for digest in hashes - referenced:
        path = settings.storage_dir / digest[:2] / f"{digest}.gz"
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass


def testcase_dict(testcase: Testcase) -> dict:
    return {"id": testcase.id, "idx": testcase.idx, "source": testcase.source,
            "locked": testcase.locked, "is_sample": testcase.is_sample,
            "weight": testcase.weight, "size_bytes": testcase.size_bytes}


def generation_prompt(problem: Problem, kind: str, language: str = "python3") -> str:
    statement = {"title": problem.title, "statement_md": problem.statement_md,
                 "input_format": problem.input_format, "output_format": problem.output_format,
                 "constraints": problem.constraints}
    if kind == "solution":
        return (f"Viết lời giải đúng cho bài lập trình sau bằng {language}. Chỉ trả về mã nguồn "
                "trong một khối code, không đoán hoặc liệt kê output testcase. Lời giải đọc stdin "
                "và ghi stdout. Mã sẽ được người dùng xác nhận rồi chạy trong sandbox.\n\n"
                + json.dumps(statement, ensure_ascii=False, indent=2))
    return ("Viết generator testcase bằng Python 3. Generator đọc một JSON object từ stdin có "
            "seed (số nguyên), groups (số lượng cho small/boundary/random/special), params và "
            "problem. Dùng random.Random(seed) để tái lập. In đúng một JSON array ra stdout; "
            "mỗi phần tử là {\"group\": tên nhóm, \"input\": chuỗi input hoàn chỉnh}. Tạo đúng "
            "số lượng từng nhóm. Output testcase KHÔNG được generator tạo. Không dùng mạng hoặc "
            "filesystem; không ghi log ra stdout. Người dùng sẽ xem/sửa generator trước khi lưu.\n\n"
            + json.dumps(statement, ensure_ascii=False, indent=2))


def saved_solution(db: Session, problem_id: int, role: str) -> dict | None:
    row = db.scalar(select(Solution).where(Solution.problem_id == problem_id, Solution.role == role))
    if not row:
        return None
    return {"role": row.role, "language": row.language,
            "code": gzip.decompress(row.code_gz).decode("utf-8")}


def saved_generator(db: Session, problem_id: int) -> dict | None:
    row = db.scalar(select(Generator).where(Generator.problem_id == problem_id))
    if not row:
        return None
    return {"language": row.language, "code": gzip.decompress(row.code_gz).decode("utf-8"),
            "params": json.loads(row.params_json)}


@app.get("/api/problems", response_model=list[ProblemResponse])
def list_problems(q: str | None = None, cursor: int | None = Query(default=None, ge=0),
                  limit: int = Query(default=50, ge=1, le=100), db: Session = Depends(get_db),
                  _owner=Depends(require_owner)):
    query = select(Problem).order_by(Problem.id)
    if cursor is not None:
        query = query.where(Problem.id > cursor)
    if q:
        words = re.findall(r"[\w]+", q, flags=re.UNICODE)
        if words:
            match = " AND ".join(f'"{word.replace(chr(34), chr(34) * 2)}"' for word in words)
            matches = db.scalars(text("SELECT rowid FROM problem_fts WHERE problem_fts MATCH :match"),
                                 {"match": match}).all()
            query = query.where(or_(Problem.id.in_(matches), Problem.slug.ilike(f"%{q}%")))
    problems = db.scalars(query.limit(limit)).all()
    return [problem_dict(p, len(p.testcases)) for p in problems]


@app.post("/api/problems", response_model=ProblemResponse, status_code=201)
def create_problem(data: ProblemCreate, db: Session = Depends(get_db), _owner=Depends(require_owner)):
    problem = Problem(**data.model_dump(exclude={"samples", "tags"}),
                      samples_json=json.dumps(data.samples, ensure_ascii=False),
                      tags_json=json.dumps(data.tags, ensure_ascii=False))
    db.add(problem)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Problem slug already exists")
    db.refresh(problem)
    return problem_dict(problem, 0)


@app.get("/api/problems/{slug}", response_model=ProblemResponse)
def read_problem(slug: str, db: Session = Depends(get_db), _owner=Depends(require_owner)):
    problem = get_problem_or_404(db, slug)
    return problem_dict(problem, len(problem.testcases))


@app.patch("/api/problems/{slug}", response_model=ProblemResponse)
def update_problem(slug: str, data: ProblemUpdate, db: Session = Depends(get_db), _owner=Depends(require_owner)):
    problem = get_problem_or_404(db, slug)
    changes = data.model_dump(exclude_unset=True)
    if "samples" in changes:
        changes["samples_json"] = json.dumps(changes.pop("samples"), ensure_ascii=False)
    if "tags" in changes:
        changes["tags_json"] = json.dumps(changes.pop("tags"), ensure_ascii=False)
    for key, value in changes.items():
        setattr(problem, key, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Problem slug already exists")
    db.refresh(problem)
    return problem_dict(problem, len(problem.testcases))


@app.delete("/api/problems/{slug}", status_code=204)
def delete_problem(slug: str, db: Session = Depends(get_db), _owner=Depends(require_owner)):
    problem = get_problem_or_404(db, slug)
    if db.scalar(select(Submission.id).where(Submission.problem_id == problem.id).limit(1)):
        raise HTTPException(status_code=409, detail="Problem has submissions and cannot be deleted")
    db.delete(problem)
    db.commit()
    return Response(status_code=204)


@app.post("/api/problems/{slug}/testcases", status_code=201, include_in_schema=False)
@app.post("/api/problems/{slug}/testcases/zip", status_code=201)
async def upload_testcases(slug: str, archive: UploadFile = File(...), db: Session = Depends(get_db),
                           _owner=Depends(require_owner)):
    problem = get_problem_or_404(db, slug)
    content = await archive.read(settings.max_zip_bytes + 1)
    if len(content) > settings.max_zip_bytes:
        raise HTTPException(status_code=413, detail="ZIP exceeds size limit")
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as zf:
            files = {}
            total = 0
            for info in zf.infolist():
                if info.is_dir():
                    continue
                name = info.filename.replace("\\", "/").split("/")[-1]
                if name.startswith(".") or "/" in info.filename.strip("/") and ".." in info.filename.split("/"):
                    raise ValueError("unsafe archive path")
                if info.file_size > settings.max_zip_bytes:
                    raise ValueError("file too large")
                total += info.file_size
                if total > settings.max_zip_bytes:
                    raise ValueError("expanded ZIP exceeds size limit")
                files[name] = zf.read(info)
    except (zipfile.BadZipFile, ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=f"Invalid test ZIP: {exc}")
    pairs = {}
    for name, data in files.items():
        if name.endswith(".in") and name[:-3].isdigit():
            pairs.setdefault(int(name[:-3]), {})["in"] = data
        elif name.endswith(".out") and name[:-4].isdigit():
            pairs.setdefault(int(name[:-4]), {})["out"] = data
    if not pairs or any(set(pair) != {"in", "out"} for pair in pairs.values()):
        raise HTTPException(status_code=400, detail="ZIP must contain matching 1.in/1.out, 2.in/2.out files")
    if any(sum(len(content) for content in pair.values()) > MAX_TESTCASE_BYTES for pair in pairs.values()):
        raise HTTPException(status_code=413, detail="Mỗi testcase tối đa 20 MB tính cả Input và Output.")
    old_hashes = set()
    for old in db.scalars(select(Testcase).where(Testcase.problem_id == problem.id)).all():
        old_hashes.update((old.in_hash, old.out_hash))
    db.query(Testcase).filter(Testcase.problem_id == problem.id).delete(synchronize_session=False)
    for idx, pair in enumerate(sorted(pairs.items()), start=1):
        _, data = pair
        in_hash, out_hash = put_object(data["in"]), put_object(data["out"])
        db.add(Testcase(problem_id=problem.id, idx=idx, in_hash=in_hash, out_hash=out_hash,
                        size_bytes=len(data["in"]) + len(data["out"]), source="import"))
    db.commit()
    prune_testcase_objects(db, old_hashes)
    return {"problem_slug": slug, "testcase_count": len(pairs)}


@app.get("/api/problems/{slug}/testcases")
def list_testcases(slug: str, db: Session = Depends(get_db), _owner=Depends(require_owner)):
    problem = get_problem_or_404(db, slug)
    tests = db.scalars(select(Testcase).where(Testcase.problem_id == problem.id).order_by(Testcase.idx)).all()
    return [testcase_dict(test) for test in tests]


def testcase_or_404(db: Session, problem: Problem, idx: int) -> Testcase:
    testcase = db.scalar(select(Testcase).where(Testcase.problem_id == problem.id, Testcase.idx == idx))
    if not testcase:
        raise HTTPException(status_code=404, detail="Không tìm thấy testcase.")
    return testcase


@app.put("/api/problems/{slug}/testcases/order")
def reorder_testcases(slug: str, data: TestcaseOrder, db: Session = Depends(get_db), _owner=Depends(require_owner)):
    problem = get_problem_or_404(db, slug)
    tests = db.scalars(select(Testcase).where(Testcase.problem_id == problem.id)).all()
    by_id = {test.id: test for test in tests}
    if len(data.ids) != len(tests) or set(data.ids) != set(by_id):
        raise HTTPException(status_code=422, detail="Thứ tự phải chứa đủ mỗi testcase đúng một lần.")
    for order, test_id in enumerate(data.ids, start=1):
        by_id[test_id].idx = -order
    db.flush()
    for order, test_id in enumerate(data.ids, start=1):
        by_id[test_id].idx = order
    db.commit()
    return [testcase_dict(by_id[test_id]) for test_id in data.ids]


def testcase_content(testcase: Testcase, digest: str, field: str, preview: bool = True) -> tuple[str, bool, int]:
    content = get_object(digest)
    if content is None:
        raise HTTPException(status_code=500, detail=f"Không đọc được file {field} của testcase {testcase.idx}.")
    truncated = preview and len(content) > TESTCASE_PREVIEW_BYTES
    shown = content[:TESTCASE_PREVIEW_BYTES] if truncated else content
    return shown.decode("utf-8", errors="replace"), truncated, len(content)


@app.get("/api/problems/{slug}/testcases/{idx}")
def read_testcase(slug: str, idx: int, db: Session = Depends(get_db), _owner=Depends(require_owner)):
    problem = get_problem_or_404(db, slug)
    testcase = testcase_or_404(db, problem, idx)
    input_text, input_truncated, input_size = testcase_content(testcase, testcase.in_hash, "input")
    output_text, output_truncated, output_size = testcase_content(testcase, testcase.out_hash, "output")
    return {**testcase_dict(testcase), "input": input_text, "output": output_text,
            "input_truncated": input_truncated, "output_truncated": output_truncated,
            "input_size_bytes": input_size, "output_size_bytes": output_size}


@app.get("/api/problems/{slug}/testcases/{idx}/download")
def download_testcase_file(slug: str, idx: int, field: str = Query(pattern="^(input|output)$"),
                           db: Session = Depends(get_db), _owner=Depends(require_owner)):
    problem = get_problem_or_404(db, slug)
    testcase = testcase_or_404(db, problem, idx)
    digest = testcase.in_hash if field == "input" else testcase.out_hash
    content = get_object(digest)
    if content is None:
        raise HTTPException(status_code=500, detail=f"Không đọc được file {field} của testcase {idx}.")
    return Response(content, media_type="application/octet-stream",
                    headers={"Content-Disposition": f'attachment; filename="{idx}.{"in" if field == "input" else "out"}"'})


@app.post("/api/problems/{slug}/testcases/manual", status_code=201)
def create_testcase(slug: str, data: TestcaseCreate, db: Session = Depends(get_db), _owner=Depends(require_owner)):
    problem = get_problem_or_404(db, slug)
    next_idx = (db.scalar(select(Testcase.idx).where(Testcase.problem_id == problem.id).order_by(Testcase.idx.desc()).limit(1)) or 0) + 1
    input_bytes, output_bytes = data.input.encode("utf-8"), data.output.encode("utf-8")
    if len(input_bytes) + len(output_bytes) > MAX_TESTCASE_BYTES:
        raise HTTPException(status_code=413, detail="Mỗi testcase tối đa 20 MB tính cả Input và Output.")
    testcase = Testcase(problem_id=problem.id, idx=next_idx,
                        in_hash=put_object(input_bytes), out_hash=put_object(output_bytes),
                        size_bytes=len(input_bytes) + len(output_bytes), source="manual", locked=True,
                        is_sample=data.is_sample, weight=data.weight)
    db.add(testcase)
    db.commit()
    db.refresh(testcase)
    return testcase_dict(testcase)


@app.get("/api/problems/{slug}/generation/config")
def read_generation_config(slug: str, db: Session = Depends(get_db), _owner=Depends(require_owner)):
    problem = get_problem_or_404(db, slug)
    return {"reference": saved_solution(db, problem.id, "reference"),
            "brute": saved_solution(db, problem.id, "brute"),
            "generator": saved_generator(db, problem.id),
            "ai_available": bool(settings.anthropic_api_key),
            "max_testcases": settings.max_testcases_per_problem,
            "existing_testcases": len(problem.testcases)}


@app.put("/api/problems/{slug}/generation/solutions/{role}")
def save_generation_solution(slug: str, role: str, data: GenerationSolutionInput,
                             db: Session = Depends(get_db), _owner=Depends(require_owner)):
    if role not in {"reference", "brute"} or role != data.role:
        raise HTTPException(status_code=422, detail="Vai trò lời giải không hợp lệ.")
    problem = get_problem_or_404(db, slug)
    solution = db.scalar(select(Solution).where(Solution.problem_id == problem.id, Solution.role == role))
    if solution is None:
        solution = Solution(problem_id=problem.id, role=role, language=data.language,
                            code_gz=gzip.compress(data.code.encode("utf-8")))
        db.add(solution)
    else:
        solution.language, solution.code_gz = data.language, gzip.compress(data.code.encode("utf-8"))
    db.commit()
    return {"role": role, "language": data.language, "saved": True}


@app.delete("/api/problems/{slug}/generation/solutions/brute", status_code=204)
def delete_brute_solution(slug: str, db: Session = Depends(get_db), _owner=Depends(require_owner)):
    problem = get_problem_or_404(db, slug)
    db.query(Solution).filter(Solution.problem_id == problem.id, Solution.role == "brute").delete()
    db.commit()
    return Response(status_code=204)


@app.put("/api/problems/{slug}/generation/generator")
def save_generation_generator(slug: str, data: GeneratorInput,
                              db: Session = Depends(get_db), _owner=Depends(require_owner)):
    problem = get_problem_or_404(db, slug)
    generator = db.scalar(select(Generator).where(Generator.problem_id == problem.id))
    packed = gzip.compress(data.code.encode("utf-8"))
    params_json = json.dumps(data.params, ensure_ascii=False)
    if generator is None:
        generator = Generator(problem_id=problem.id, language="python3", code_gz=packed,
                              params_json=params_json)
        db.add(generator)
    else:
        generator.code_gz, generator.params_json = packed, params_json
    db.commit()
    return {"language": "python3", "saved": True}


@app.post("/api/problems/{slug}/generation/ai/{kind}")
async def generate_ai_code(slug: str, kind: str, language: str = "python3",
                           db: Session = Depends(get_db), _owner=Depends(require_owner)):
    if kind not in {"solution", "generator"}:
        raise HTTPException(status_code=404, detail="Loại mã AI không hợp lệ.")
    if kind == "solution" and language not in {"cpp17", "python3", "java"}:
        raise HTTPException(status_code=422, detail="Ngôn ngữ lời giải mẫu không được hỗ trợ.")
    problem = get_problem_or_404(db, slug)
    prompt = generation_prompt(problem, kind, language)
    if not settings.anthropic_api_key:
        return {"code": None, "prompt": prompt, "ai_available": False,
                "message": "Chưa có ANTHROPIC_API_KEY. Hãy sao chép prompt, dùng chatbot rồi dán mã vào để tự kiểm tra và xác nhận."}
    request_body = {"model": settings.anthropic_model, "max_tokens": 12000,
                    "messages": [{"role": "user", "content": prompt}]}
    req = urllib.request.Request(
        "https://api.anthropic.com/v1/messages", data=json.dumps(request_body).encode("utf-8"),
        headers={"content-type": "application/json", "x-api-key": settings.anthropic_api_key,
                 "anthropic-version": "2023-06-01"}, method="POST")
    try:
        result = await asyncio.to_thread(lambda: urllib.request.urlopen(req, timeout=120).read())
        response = json.loads(result)
        blocks = [part.get("text", "") for part in response.get("content", []) if part.get("type") == "text"]
        code = "\n".join(blocks).strip()
        code = re.sub(r"^```(?:python|py|cpp|c\+\+|java)?\s*|\s*```$", "", code, flags=re.IGNORECASE)
        if not code or len(code.encode("utf-8")) > 100_000:
            raise ValueError("Mã AI rỗng hoặc vượt quá 100 KB")
    except urllib.error.HTTPError as exc:
        detail = exc.read(2000).decode("utf-8", errors="replace")
        raise HTTPException(status_code=502, detail=f"Claude API trả lỗi {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise HTTPException(status_code=502, detail="Không kết nối được Claude API hoặc yêu cầu quá thời gian.") from exc
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"Claude không trả được mã hợp lệ: {exc}") from exc
    return {"code": code, "prompt": prompt, "ai_available": True,
            "message": "Mã AI chỉ là bản nháp. Hãy đọc/sửa và xác nhận trước khi chạy."}


@app.post("/api/problems/{slug}/generation/runs", status_code=202)
def create_generation_run(slug: str, data: GenerationRunInput,
                          db: Session = Depends(get_db), _owner=Depends(require_owner)):
    problem = get_problem_or_404(db, slug)
    reference = db.scalar(select(Solution).where(Solution.problem_id == problem.id, Solution.role == "reference"))
    generator = db.scalar(select(Generator).where(Generator.problem_id == problem.id))
    if not reference or not generator:
        raise HTTPException(status_code=409, detail="Hãy lưu và xác nhận lời giải mẫu, sau đó lưu generator trước khi chạy.")
    if any(count < 0 for count in data.groups.values()):
        raise HTTPException(status_code=422, detail="Số test mỗi nhóm không được âm.")
    total = sum(data.groups.values())
    if any(count > 1000 for count in data.groups.values()) or total > 1000:
        raise HTTPException(status_code=422, detail="Mỗi lượt sinh tối đa 1000 test; hãy giảm số lượng nhóm.")
    if total < 1:
        raise HTTPException(status_code=422, detail="Chọn ít nhất một testcase.")
    current_count = len(problem.testcases)
    available = max(0, settings.max_testcases_per_problem - current_count)
    if total > available:
        raise HTTPException(status_code=422, detail=f"Bài hiện có {current_count} test; chỉ còn chỗ cho {available} test (giới hạn {settings.max_testcases_per_problem}).")
    run_request = data.model_dump()
    run_request["max_tests"] = available
    run = GenerationRun(problem_id=problem.id, status="QUEUED",
                        request_json=json.dumps(run_request, ensure_ascii=False))
    db.add(run)
    db.flush()
    db.add(Job(job_type="generate", generation_run_id=run.id, status="QUEUED"))
    db.commit()
    return {"id": run.id, "status": run.status}


@app.get("/api/problems/{slug}/generation/runs/{run_id}")
def read_generation_run(slug: str, run_id: int, db: Session = Depends(get_db), _owner=Depends(require_owner)):
    problem = get_problem_or_404(db, slug)
    run = db.scalar(select(GenerationRun).where(GenerationRun.id == run_id, GenerationRun.problem_id == problem.id))
    if not run:
        raise HTTPException(status_code=404, detail="Không tìm thấy lượt sinh testcase.")
    return {"id": run.id, "status": run.status, "created_at": run.created_at,
            "tests": json.loads(run.tests_json), "warning": run.warning, "error": run.error}


@app.post("/api/problems/{slug}/generation/runs/{run_id}/apply")
def apply_generation_run(slug: str, run_id: int, data: ApplyGenerationInput,
                         db: Session = Depends(get_db), _owner=Depends(require_owner)):
    problem = get_problem_or_404(db, slug)
    run = db.scalar(select(GenerationRun).where(GenerationRun.id == run_id, GenerationRun.problem_id == problem.id))
    if not run or run.status != "DRAFT":
        raise HTTPException(status_code=409, detail="Lượt sinh chưa sẵn sàng để áp dụng.")
    if len(problem.testcases) + len(data.tests) > settings.max_testcases_per_problem:
        raise HTTPException(status_code=422, detail=f"Áp dụng vượt giới hạn {settings.max_testcases_per_problem} testcase cho bài.")
    idx = max((test.idx for test in problem.testcases), default=0) + 1
    additions = []
    for item in data.tests:
        input_bytes, output_bytes = item.input.encode("utf-8"), item.output.encode("utf-8")
        if len(input_bytes) + len(output_bytes) > MAX_TESTCASE_BYTES:
            raise HTTPException(status_code=413, detail="Mỗi testcase tối đa 20 MB tính cả Input và Output.")
        additions.append(Testcase(problem_id=problem.id, idx=idx, in_hash=put_object(input_bytes),
                                  out_hash=put_object(output_bytes), size_bytes=len(input_bytes) + len(output_bytes),
                                  source="generated", locked=False, is_sample=False, weight=1))
        idx += 1
    db.add_all(additions)
    run.status = "APPLIED"
    db.commit()
    return {"applied_count": len(additions), "testcase_count": len(problem.testcases) + len(additions)}


@app.put("/api/problems/{slug}/testcases/{idx}")
def update_testcase(slug: str, idx: int, data: TestcaseUpdate, db: Session = Depends(get_db), _owner=Depends(require_owner)):
    problem = get_problem_or_404(db, slug)
    testcase = testcase_or_404(db, problem, idx)
    input_bytes = data.input.encode("utf-8") if data.input is not None else None
    output_bytes = data.output.encode("utf-8") if data.output is not None else None
    current_input = input_bytes if input_bytes is not None else (get_object(testcase.in_hash) or b"")
    current_output = output_bytes if output_bytes is not None else (get_object(testcase.out_hash) or b"")
    if len(current_input) + len(current_output) > MAX_TESTCASE_BYTES:
        raise HTTPException(status_code=413, detail="Mỗi testcase tối đa 20 MB tính cả Input và Output.")
    old_hashes = {testcase.in_hash, testcase.out_hash}
    if input_bytes is not None:
        testcase.in_hash = put_object(input_bytes)
    if output_bytes is not None:
        testcase.out_hash = put_object(output_bytes)
    testcase.size_bytes = len(get_object(testcase.in_hash) or b"") + len(get_object(testcase.out_hash) or b"")
    testcase.source, testcase.locked = "manual", True
    testcase.weight, testcase.is_sample = data.weight, data.is_sample
    db.commit()
    prune_testcase_objects(db, old_hashes)
    return testcase_dict(testcase)


@app.post("/api/problems/{slug}/testcases/{idx}/file")
async def replace_testcase_file(slug: str, idx: int, field: str = Query(pattern="^(input|output)$"),
                                file: UploadFile = File(...), db: Session = Depends(get_db),
                                _owner=Depends(require_owner)):
    problem = get_problem_or_404(db, slug)
    testcase = testcase_or_404(db, problem, idx)
    content = await file.read(MAX_TESTCASE_BYTES + 1)
    other_hash = testcase.out_hash if field == "input" else testcase.in_hash
    if len(content) + len(get_object(other_hash) or b"") > MAX_TESTCASE_BYTES:
        raise HTTPException(status_code=413, detail="Mỗi testcase tối đa 20 MB tính cả Input và Output.")
    old_hashes = {testcase.in_hash, testcase.out_hash}
    if field == "input":
        testcase.in_hash = put_object(content)
    else:
        testcase.out_hash = put_object(content)
    testcase.size_bytes = (len(get_object(testcase.in_hash) or b"") + len(get_object(testcase.out_hash) or b""))
    testcase.source, testcase.locked = "manual", True
    db.commit()
    prune_testcase_objects(db, old_hashes)
    return testcase_dict(testcase)


@app.delete("/api/problems/{slug}/testcases/{idx}", status_code=204)
def delete_testcase(slug: str, idx: int, db: Session = Depends(get_db), _owner=Depends(require_owner)):
    problem = get_problem_or_404(db, slug)
    testcase = testcase_or_404(db, problem, idx)
    old_hashes = {testcase.in_hash, testcase.out_hash}
    db.delete(testcase)
    db.flush()
    remaining = db.scalars(select(Testcase).where(Testcase.problem_id == problem.id).order_by(Testcase.idx)).all()
    for order, item in enumerate(remaining, start=1):
        item.idx = -order
    db.flush()
    for order, item in enumerate(remaining, start=1):
        item.idx = order
    db.commit()
    prune_testcase_objects(db, old_hashes)
    return Response(status_code=204)


@app.get("/api/problems/{slug}/testcases.zip")
def download_testcase_zip(slug: str, db: Session = Depends(get_db), _owner=Depends(require_owner)):
    problem = get_problem_or_404(db, slug)
    tests = db.scalars(select(Testcase).where(Testcase.problem_id == problem.id).order_by(Testcase.idx)).all()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for test in tests:
            for suffix, digest in (("in", test.in_hash), ("out", test.out_hash)):
                content = get_object(digest)
                if content is None:
                    raise HTTPException(status_code=500, detail=f"Không đọc được testcase {test.idx}.")
                archive.writestr(f"{test.idx}.{suffix}", content)
    return Response(buffer.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="{slug}-testcases.zip"'})


@app.post("/api/problems/{slug}/rejudge")
def rejudge_problem(slug: str, db: Session = Depends(get_db), _owner=Depends(require_owner)):
    problem = get_problem_or_404(db, slug)
    submissions = db.scalars(select(Submission).where(Submission.problem_id == problem.id)).all()
    queued = 0
    for submission in submissions:
        job = db.scalar(select(Job).where(Job.submission_id == submission.id))
        if not job:
            db.add(Job(submission_id=submission.id, status="QUEUED", locked_at=None))
        else:
            job.status, job.locked_at = "QUEUED", None
        db.query(SubmissionResult).filter(SubmissionResult.submission_id == submission.id).delete()
        submission.verdict, submission.score = "QUEUED", 0
        submission.time_ms, submission.memory_kb = None, None
        queued += 1
    db.commit()
    return {"queued_count": queued}


def parse_problem_zip(content: bytes) -> list[tuple[ProblemCreate, list[tuple[bytes, bytes]]]]:
    if len(content) > settings.max_zip_bytes:
        raise HTTPException(status_code=413, detail="ZIP vượt quá giới hạn 50 MB")
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            files: dict[str, bytes] = {}
            expanded_size = 0
            for info in archive.infolist():
                if info.is_dir():
                    continue
                name = info.filename.replace("\\", "/")
                path = PurePosixPath(name)
                if name.startswith("/") or re.match(r"^[A-Za-z]:", name) or ".." in path.parts:
                    raise ValueError(f"Đường dẫn không an toàn: {name}")
                if stat.S_ISLNK(info.external_attr >> 16):
                    raise ValueError(f"Không nhận symlink trong ZIP: {name}")
                normalized = path.as_posix()
                if normalized in files:
                    raise ValueError(f"File bị lặp trong ZIP: {normalized}")
                if info.file_size > settings.max_zip_bytes:
                    raise ValueError(f"File vượt giới hạn: {normalized}")
                expanded_size += info.file_size
                if expanded_size > settings.max_zip_bytes:
                    raise ValueError("Dung lượng giải nén vượt quá giới hạn 50 MB")
                files[normalized] = archive.read(info)
    except (zipfile.BadZipFile, ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=400, detail=f"ZIP không hợp lệ: {exc}") from exc

    metadata_paths = sorted(path for path in files if PurePosixPath(path).name == "problem.json")
    if not metadata_paths:
        raise HTTPException(status_code=422, detail="ZIP cần có thư mục bài chứa problem.json, statement.md và tests/")

    result: list[tuple[ProblemCreate, list[tuple[bytes, bytes]]]] = []
    slugs: set[str] = set()
    for metadata_path in metadata_paths:
        base = PurePosixPath(metadata_path).parent
        folder = "" if base.as_posix() == "." else base.as_posix()
        statement_path = f"{folder}/statement.md" if folder else "statement.md"
        tests_path = f"{folder}/tests" if folder else "tests"
        if statement_path not in files:
            raise HTTPException(status_code=422, detail=f"Thiếu {statement_path}")
        try:
            metadata = json.loads(files[metadata_path].decode("utf-8-sig"))
            metadata["statement_md"] = files[statement_path].decode("utf-8-sig")
            problem = ProblemCreate.model_validate(metadata)
        except (UnicodeDecodeError, json.JSONDecodeError, TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=f"Metadata lỗi ở {metadata_path}: {exc}") from exc
        if problem.slug in slugs:
            raise HTTPException(status_code=422, detail=f"Slug bị lặp trong ZIP: {problem.slug}")
        slugs.add(problem.slug)

        pairs: dict[int, dict[str, bytes]] = {}
        prefix = f"{tests_path}/"
        for member_path, data in files.items():
            if not member_path.startswith(prefix):
                continue
            member = PurePosixPath(member_path)
            if member.parent.as_posix() != tests_path:
                raise HTTPException(status_code=422, detail=f"Testcase phải nằm trực tiếp trong {tests_path}/: {member_path}")
            if member.name.endswith(".in") and member.name[:-3].isdigit():
                idx, extension = int(member.name[:-3]), "in"
            elif member.name.endswith(".out") and member.name[:-4].isdigit():
                idx, extension = int(member.name[:-4]), "out"
            else:
                raise HTTPException(status_code=422, detail=f"Tên test phải theo dạng 1.in/1.out: {member_path}")
            if idx < 1 or extension in pairs.setdefault(idx, {}):
                raise HTTPException(status_code=422, detail=f"Chỉ số test không hợp lệ hoặc bị lặp: {member_path}")
            pairs[idx][extension] = data
        if not pairs or any(set(pair) != {"in", "out"} for pair in pairs.values()):
            raise HTTPException(status_code=422, detail=f"{problem.slug}: tests/ cần có các cặp 1.in/1.out, 2.in/2.out...")
        if sorted(pairs) != list(range(1, len(pairs) + 1)):
            raise HTTPException(status_code=422, detail=f"{problem.slug}: chỉ số testcase cần liên tục bắt đầu từ 1")
        testcases = [(pairs[idx]["in"], pairs[idx]["out"]) for idx in sorted(pairs)]
        result.append((problem, testcases))
    return result


async def read_bulk_archive(archive: UploadFile) -> list[tuple[ProblemCreate, list[tuple[bytes, bytes]]]]:
    content = await archive.read(settings.max_zip_bytes + 1)
    return parse_problem_zip(content)


@app.post("/api/import/problems/zip/preview", response_model=BulkImportPreview)
async def preview_problem_zip(archive: UploadFile = File(...), db: Session = Depends(get_db),
                              _owner=Depends(require_owner)):
    problems = await read_bulk_archive(archive)
    slugs = [problem.slug for problem, _ in problems]
    conflicts = db.scalars(select(Problem.slug).where(Problem.slug.in_(slugs))).all()
    previews = [BulkProblemPreview(problem=problem, testcase_count=len(testcases))
                for problem, testcases in problems]
    return BulkImportPreview(problems=previews,
                             total_testcases=sum(item.testcase_count for item in previews),
                             conflicts=list(conflicts))


@app.post("/api/import/problems/zip", response_model=BulkImportResult, status_code=201)
async def import_problem_zip(archive: UploadFile = File(...), db: Session = Depends(get_db),
                             _owner=Depends(require_owner)):
    imported = await read_bulk_archive(archive)
    slugs = [problem.slug for problem, _ in imported]
    conflicts = db.scalars(select(Problem.slug).where(Problem.slug.in_(slugs))).all()
    if conflicts:
        raise HTTPException(status_code=409, detail=f"Slug đã tồn tại, không import bài nào: {', '.join(conflicts)}")
    try:
        for problem_data, testcases in imported:
            problem = Problem(**problem_data.model_dump(exclude={"samples", "tags"}),
                              samples_json=json.dumps(problem_data.samples, ensure_ascii=False),
                              tags_json=json.dumps(problem_data.tags, ensure_ascii=False))
            db.add(problem)
            db.flush()
            for index, (input_bytes, output_bytes) in enumerate(testcases, start=1):
                db.add(Testcase(problem_id=problem.id, idx=index,
                                in_hash=put_object(input_bytes), out_hash=put_object(output_bytes),
                                size_bytes=len(input_bytes) + len(output_bytes)))
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Slug đã tồn tại; không import bài nào.") from exc
    except Exception:
        db.rollback()
        raise
    return BulkImportResult(imported_count=len(imported),
                            testcase_count=sum(len(tests) for _, tests in imported), slugs=slugs)


@app.post("/api/submissions", status_code=202)
def create_submission(data: SubmissionCreate, db: Session = Depends(get_db), _owner=Depends(require_owner)):
    problem = get_problem_or_404(db, data.problem_slug)
    if not problem.testcases:
        raise HTTPException(status_code=409, detail="Problem has no testcases")
    submission = Submission(problem_id=problem.id, language=data.language, verdict="QUEUED")
    submission.code = SubmissionCode(code_gz=gzip.compress(data.code.encode("utf-8")))
    db.add(submission)
    db.flush()
    db.add(Job(submission_id=submission.id))
    db.commit()
    return {"id": submission.id, "verdict": submission.verdict, "created_at": submission.created_at}


@app.get("/api/submissions")
def list_submissions(cursor: int | None = Query(default=None, ge=0), limit: int = Query(default=50, ge=1, le=100),
                     problem_slug: str | None = None, verdict: str | None = None,
                     language: str | None = None, db: Session = Depends(get_db), _owner=Depends(require_owner)):
    query = select(Submission).join(Problem).order_by(Submission.id.desc())
    if cursor is not None:
        query = query.where(Submission.id < cursor)
    if problem_slug:
        query = query.where(Problem.slug == problem_slug)
    if verdict:
        query = query.where(Submission.verdict == verdict.upper())
    if language:
        query = query.where(Submission.language == language)
    return [{"id": s.id, "problem_slug": s.problem.slug, "problem_title": s.problem.title,
             "language": s.language, "verdict": s.verdict, "score": s.score,
             "time_ms": s.time_ms, "memory_kb": s.memory_kb, "created_at": s.created_at}
            for s in db.scalars(query.limit(limit)).all()]


@app.get("/api/submissions/{submission_id}")
def read_submission(submission_id: int, include_code: bool = False, db: Session = Depends(get_db),
                    _owner=Depends(require_owner)):
    s = db.get(Submission, submission_id)
    if not s:
        raise HTTPException(status_code=404, detail="Submission not found")
    result = {"id": s.id, "problem_slug": s.problem.slug, "language": s.language, "verdict": s.verdict,
              "score": s.score, "time_ms": s.time_ms, "memory_kb": s.memory_kb,
              "created_at": s.created_at,
              "results": [{"test_idx": r.test_idx, "verdict": r.verdict, "time_ms": r.time_ms,
                           "memory_kb": r.memory_kb, "log": r.log} for r in sorted(s.results, key=lambda x: x.test_idx)]}
    if include_code and s.code:
        result["code"] = gzip.decompress(s.code.code_gz).decode("utf-8")
    return result


def require_judge_header(authorization: str | None = Header(default=None)):
    require_judge(authorization)


@app.post("/api/internal/jobs/claim")
def claim_job(db: Session = Depends(get_db), _judge=Depends(require_judge_header)):
    now = datetime.now(timezone.utc)
    # BEGIN IMMEDIATE serializes claims so two workers cannot lease the same job.
    if db.bind.dialect.name == "sqlite":
        db.connection().exec_driver_sql("BEGIN IMMEDIATE")
    job = db.scalar(select(Job).where(or_(Job.status == "QUEUED", (Job.status == "RUNNING") & (Job.locked_at < now - timedelta(minutes=5))))
                    .order_by(Job.id).limit(1))
    if not job:
        db.commit()
        return {"job": None}
    job.status, job.locked_at = "RUNNING", now
    if job.job_type == "generate":
        run = db.get(GenerationRun, job.generation_run_id)
        if not run:
            job.status = "DONE"
            db.commit()
            return {"job_id": job.id, "job_type": "generate", "generation_run_id": None}
        problem = db.get(Problem, run.problem_id)
        reference = db.scalar(select(Solution).where(Solution.problem_id == problem.id, Solution.role == "reference"))
        generator = db.scalar(select(Generator).where(Generator.problem_id == problem.id))
        brute = db.scalar(select(Solution).where(Solution.problem_id == problem.id, Solution.role == "brute"))
        if not reference or not generator:
            db.commit()
            return {"job_id": job.id, "job_type": "generate", "generation_run_id": run.id, "invalid": True}
        run.status = "RUNNING"
        db.commit()
        return {"job_id": job.id, "job_type": "generate", "generation_run_id": run.id,
                "problem": {"slug": problem.slug, "title": problem.title, "statement_md": problem.statement_md,
                            "input_format": problem.input_format, "output_format": problem.output_format,
                            "constraints": problem.constraints, "time_limit_ms": problem.time_limit_ms,
                            "memory_limit_mb": problem.memory_limit_mb},
                "request": json.loads(run.request_json), "generator": {
                    "language": generator.language, "code": gzip.decompress(generator.code_gz).decode("utf-8"),
                    "params": json.loads(generator.params_json)},
                "reference": {"language": reference.language, "code": gzip.decompress(reference.code_gz).decode("utf-8")},
                "brute": ({"language": brute.language, "code": gzip.decompress(brute.code_gz).decode("utf-8")}
                          if brute else None)}
    submission = db.get(Submission, job.submission_id)
    submission.verdict = "RUNNING"
    db.commit()
    problem = submission.problem
    return {"job_id": job.id, "job_type": "submission", "submission_id": submission.id,
            "problem": {"slug": problem.slug, "time_limit_ms": problem.time_limit_ms,
                        "memory_limit_mb": problem.memory_limit_mb},
            "language": submission.language, "code": gzip.decompress(submission.code.code_gz).decode("utf-8"),
            "testcases": [{"idx": t.idx, "in_hash": t.in_hash, "out_hash": t.out_hash, "weight": t.weight}
                          for t in sorted(problem.testcases, key=lambda x: x.idx)]}


@app.post("/api/internal/jobs/{job_id}/generation-result")
def report_generation_result(job_id: int, data: GenerationJobResult,
                             db: Session = Depends(get_db), _judge=Depends(require_judge_header)):
    job = db.get(Job, job_id)
    if not job or job.job_type != "generate" or job.status != "RUNNING" or not job.generation_run_id:
        raise HTTPException(status_code=404, detail="Generation job không còn chạy.")
    run = db.get(GenerationRun, job.generation_run_id)
    if data.error:
        run.status, run.error, run.tests_json = "FAILED", data.error[:2000], "[]"
    elif not data.tests:
        run.status, run.error = "FAILED", "Generator không sinh testcase nào."
    else:
        for test in data.tests:
            if len(test.input.encode("utf-8")) + len(test.output.encode("utf-8")) > MAX_TESTCASE_BYTES:
                raise HTTPException(status_code=413, detail="Mỗi testcase tối đa 20 MB tính cả Input và Output.")
        run.status, run.error = "DRAFT", ""
        run.tests_json = json.dumps([item.model_dump() for item in data.tests], ensure_ascii=False)
        run.warning = data.warning[:2000]
    job.status = "DONE"
    db.commit()
    return {"job_id": job.id, "run_id": run.id, "status": run.status}


@app.get("/api/internal/testcases/{digest}")
def download_testcase(digest: str, _judge=Depends(require_judge_header)):
    content = get_object(digest)
    if content is None:
        raise HTTPException(status_code=404, detail="Testcase object not found")
    return Response(content=content, media_type="application/octet-stream", headers={"ETag": f'"{digest}"'})


@app.post("/api/internal/jobs/{job_id}/result")
def report_result(job_id: int, data: JudgeResultInput, db: Session = Depends(get_db),
                  _judge=Depends(require_judge_header)):
    job = db.get(Job, job_id)
    if not job or job.status != "RUNNING":
        raise HTTPException(status_code=404, detail="Running job not found")
    submission = db.get(Submission, job.submission_id)
    if len(data.results) > 10000:
        raise HTTPException(status_code=413, detail="Too many test results")
    valid_indices = set(db.scalars(select(Testcase.idx).where(Testcase.problem_id == submission.problem_id)).all())
    supplied_indices = [item.test_idx for item in data.results]
    if len(set(supplied_indices)) != len(supplied_indices) or any(idx not in valid_indices for idx in supplied_indices):
        raise HTTPException(status_code=422, detail="Test results contain duplicate or unknown test indices")
    db.query(SubmissionResult).filter(SubmissionResult.submission_id == submission.id).delete()
    for item in data.results:
        db.add(SubmissionResult(submission_id=submission.id, test_idx=item.test_idx, verdict=item.verdict,
                                time_ms=item.time_ms, memory_kb=item.memory_kb, log=item.log[:4096]))
    submission.verdict, submission.score = data.verdict, data.score
    submission.time_ms, submission.memory_kb = data.time_ms, data.memory_kb
    job.status = "DONE"
    db.commit()
    return {"job_id": job.id, "submission_id": submission.id, "verdict": submission.verdict}


@app.post("/api/internal/jobs/{job_id}/heartbeat")
def heartbeat_job(job_id: int, db: Session = Depends(get_db), _judge=Depends(require_judge_header)):
    job = db.get(Job, job_id)
    if not job or job.status != "RUNNING":
        raise HTTPException(status_code=404, detail="Running job not found")
    job.locked_at = datetime.now(timezone.utc)
    db.commit()
    return {"job_id": job.id, "lease_until": job.locked_at + timedelta(minutes=5)}


@app.get("/api/internal/jobs/{job_id}")
def read_internal_job(job_id: int, db: Session = Depends(get_db), _judge=Depends(require_judge_header)):
    job = db.get(Job, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return {"id": job.id, "submission_id": job.submission_id, "status": job.status, "locked_at": job.locked_at}
