# Online Judge — backend, judge worker và frontend

Hệ thống Online Judge một người dùng gồm backend API, judge worker riêng và frontend React. Giao diện gồm đăng nhập, danh sách/lọc bài, đề bài + trình soạn code, bài nộp, thống kê, bảng xếp hạng một người dùng và quản trị bài/testcase.

Trang `/admin/import` nhận PDF (tối đa 15 MB/50 trang), trích văn bản bằng PyMuPDF và đưa bản nháp vào bộ kiểm tra schema. Bạn có thể dùng Claude tùy chọn bằng cách đặt `ANTHROPIC_API_KEY`, hoặc copy prompt rồi dán JSON từ chatbot mà không cần API key. Claude nhận PDF gốc nên có thể đọc cả PDF scan; trích xuất cục bộ sẽ báo khi không có lớp văn bản. Kết quả luôn là bản xem trước nhiều bài để sửa trước khi lưu. PDF không cung cấp testcase; sau khi lưu cần tải ZIP testcase đã kiểm tra ở trang Quản trị. Gọi Claude có thể phát sinh phí API theo tài khoản Anthropic.

Trang Quản trị có mục import hàng loạt ZIP: mỗi thư mục con phải có `problem.json`, `statement.md` và `tests/1.in`, `tests/1.out` (có thể thêm cặp đánh số liên tục). Trang sẽ preview danh sách và slug trùng trước khi import. API từ chối toàn bộ gói nếu có bài hoặc testcase sai; việc ghi DB diễn ra trong một transaction, không tạo một phần danh sách.

ZIP ví dụ: `examples/bulk_import_sample.zip`. `problem.json` cần `slug` và `title`; các trường còn lại như `input_format`, `output_format`, `constraints`, `time_limit_ms`, `memory_limit_mb`, `samples`, `difficulty`, `tags` tuân theo schema API. `statement.md` là nội dung Markdown của đề. Tải ZIP từ frontend **Quản trị → Import hàng loạt từ ZIP** hoặc qua API:

```bash
curl -s -X POST http://localhost:8000/api/import/problems/zip/preview \
  -H "Authorization: Bearer $TOKEN" \
  -F 'archive=@examples/bulk_import_sample.zip'

curl -s -X POST http://localhost:8000/api/import/problems/zip \
  -H "Authorization: Bearer $TOKEN" \
  -F 'archive=@examples/bulk_import_sample.zip'
```

Trang Quản trị có nút **Tải bản sao lưu ZIP**. Backup dùng SQLite online backup API để lấy snapshot nhất quán khi dịch vụ đang chạy; ZIP chứa `database/online_judge.db`, toàn bộ `objects/`, `MANIFEST.json` và `RESTORE.md`. `.env`, mật khẩu, API key, Docker image và cache judge được loại khỏi archive. Giữ secrets `.env` riêng. Khi khôi phục, dừng Compose, giữ lại bản dữ liệu hiện tại, thay DB và thư mục object trong volume theo `RESTORE.md`, rồi khởi động backend để áp dụng migration.

### Quản lý testcase

Trong **Quản trị → chọn bài → Testcase**, bạn có thể xem danh sách, sửa input/output, thêm hoặc xóa test, đổi thứ tự, đặt điểm riêng và đánh dấu test ví dụ. Test được sửa hoặc thêm bằng tay mang nguồn `manual` và `locked=true`; import ZIP mang nguồn `import`. Thay đổi nội dung luôn tạo object theo SHA-256; object cũ chỉ được xóa sau khi không còn testcase nào tham chiếu.

Mỗi testcase tối đa 20 MB tính cả input và output. File lớn hơn 100 KB chỉ hiện 100 KB đầu; dùng nút tải xuống hoặc thay bằng file để thao tác với toàn bộ nội dung. ZIP dùng các cặp file `1.in`, `1.out`, `2.in`, `2.out`... Tải ZIP toàn bộ hoặc tải ZIP mới lên để thay toàn bộ testcase. Sau khi chỉnh sửa, nút **Chấm lại các bài nộp cũ của bài này** đưa các bài nộp vào hàng đợi judge đang có. Điểm submission được tính theo tổng trọng số testcase đã đạt.

Migration `0003_testcase_editor` thêm metadata nguồn, khóa, ví dụ và điểm; testcase cũ giữ nguyên nội dung và nhận mặc định `import`, chưa khóa, không phải ví dụ, trọng số 1.

### Tự sinh testcase

Trong cùng tab **Testcase**, phần **Tự sinh testcase** cần một lời giải mẫu đã được bạn xác nhận và generator Python đã lưu. Nếu có `ANTHROPIC_API_KEY`, Claude có thể viết bản nháp code; nếu không, nút AI đưa prompt để sao chép sang chatbot. Mã AI không được lưu hoặc chạy cho đến khi bạn xem và xác nhận/lưu.

Generator đọc một JSON object từ stdin (`seed`, `groups`, `params`, `problem`) và in JSON array gồm `{ "group": "small|boundary|random|special", "input": "..." }`. Generator chỉ tạo input. Judge chạy generator, rồi chạy lời giải mẫu cho từng input trong container riêng không có mạng; output của lời giải mẫu thành output testcase. Mỗi test tối đa 20 MB. Có thể lưu thêm brute-force để đối chiếu nhóm test nhỏ; sai khác sẽ hiện cảnh báo.

Kết quả là bản nháp: sửa input/output, bỏ test không muốn giữ, rồi chọn **Áp dụng**. Test áp dụng có nguồn `generated`, chưa khóa và được gắn nhãn cần kiểm tra. Test thêm hoặc sửa tay vẫn được giữ nguyên. Mặc định mỗi bài tối đa 30 testcase; cấu hình qua `MAX_TESTCASES_PER_PROBLEM`. Migration `0004_testcase_generation` lưu lời giải, generator, lượt sinh và cho phép loại job `generate` dùng hàng đợi judge hiện có.

Tải backup qua API (token lấy từ bước đăng nhập bên dưới):

```bash
curl -L http://localhost:8000/api/admin/backup \
  -H "Authorization: Bearer $TOKEN" \
  -o online-judge-backup.zip
```

## Kiến trúc

- `backend/`: FastAPI là chủ sở hữu duy nhất của SQLite và object storage.
- `frontend/`: React/Vite SPA, Nginx proxy API và phục vụ giao diện ở cổng 5173.
- `backend/migrations/`: schema do Alembic quản lý; container chạy `alembic upgrade head` khi khởi động.
- `storage/`: nội dung test `.in`/`.out` được gzip và đặt theo SHA-256, không nhúng vào DB.
- `jobs`: metadata hàng đợi trong SQLite. Judge claim job qua API, tải test theo SHA-256, cache cục bộ rồi gửi verdict qua API nội bộ. Worker không truy cập trực tiếp DB.
- SQLite bật WAL, foreign keys và busy timeout. Tìm kiếm tiêu đề/nội dung dùng FTS5. Danh sách dùng cursor theo ID, không dùng OFFSET.

Judge hỗ trợ C++17, Python 3 và Java theo `judge/languages.yml`. Mỗi submission chạy trong container riêng: không mạng, root filesystem chỉ đọc, user không phải root, giới hạn CPU/RAM/process, timeout mỗi test và thư mục `/tmp` tạm. Kết quả so sánh bỏ khoảng trắng cuối dòng. Đây vẫn là sandbox dựa trên Docker, không phải biên giới bảo mật tuyệt đối.

Judge cần quyền truy cập Docker daemon/socket; quyền này gần tương đương quyền quản trị máy chạy daemon. Chỉ bật worker trên máy/VPS bạn kiểm soát. Hệ thống dành cho một người dùng và submissions không được coi là an toàn để chạy worker cho công chúng.

## Chạy bằng Docker Compose

Cần Docker Engine/Desktop và Docker Compose. Tại thư mục repo:

```powershell
Copy-Item -Force .env.example .env
```

Sửa `.env`, đặt mật khẩu chủ hệ thống cùng hai secret ngẫu nhiên riêng biệt (mỗi secret tối thiểu 32 ký tự). Compose khởi động frontend, backend và judge; judge sẽ tự tải image sandbox cho ngôn ngữ ở lần chạy đầu, nên lần đầu có thể mất thêm thời gian.

```powershell
docker compose up --build -d
docker compose ps
docker compose logs -f judge
```

Trên Docker Desktop, bật Linux containers và WSL 2 engine. Compose mount `/var/run/docker.sock` vào worker để worker tạo sandbox container. Nếu chỉ muốn khởi chạy API và chưa muốn cấp Docker socket cho worker, chạy riêng backend:

```powershell
docker compose up --build -d backend
```

Để bật worker sau đó, chạy `docker compose up -d judge`. Khi chạy đầy đủ, judge tự polling queue mỗi 2 giây. Nó tải/cache mỗi object testcase theo hash; image `python:3.12-slim`, `gcc:14-bookworm` và `eclipse-temurin:21-jdk` được tải khi ngôn ngữ đó có bài cần chấm lần đầu. Cache nằm trong volume `judge-cache`.

Giao diện sẽ ở `http://localhost:5173` (có thể đổi bằng `WEB_PORT`); API ở `http://localhost:8000`; Swagger UI ở `http://localhost:8000/docs`. Frontend phục vụ SPA và proxy `/api` nội bộ tới backend. Đăng nhập bằng `ADMIN_PASSWORD` trong `.env`. DB và object storage được lưu trong volume `oj-data`. Migration được áp dụng tự động lúc khởi động backend. Để dừng:

```powershell
docker compose down
```

Để xóa cả DB, testcase, submissions và cache judge, cần chủ động xóa volume bằng `docker compose down -v`.

### Kiểm tra luồng chấm bài trong môi trường cô lập

Sau khi đã cấu hình `.env`, chạy lệnh sau trong PowerShell hoặc terminal tại thư mục repo:

```powershell
python scripts/smoke_e2e.py
```

Script tạo một Compose project và các volume riêng, chọn port backend tạm, tạo bài cộng hai số, tải lên hai testcase rồi nộp một lời giải đúng và một lời giải sai. Script kiểm tra `AC`/`WA`, sửa testcase, chấm lại hai bài nộp cũ và xác nhận kết quả đã đổi theo bộ test mới. Sau khi chạy xong, script dừng project và xóa các volume mà chính lượt kiểm tra đó tạo ra; dữ liệu của Compose project chính không bị đụng tới. Lần đầu chạy có thể cần tải image sandbox `python:3.12-slim`.

## Thử API bằng curl

Các lệnh dưới đây dùng cú pháp Bash/Git Bash. Thay mật khẩu theo `.env`.

```bash
curl http://localhost:8000/health

TOKEN=$(curl -s http://localhost:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"password":"replace-with-a-long-random-password"}' | jq -r .access_token)

curl -s http://localhost:8000/api/problems \
  -H "Authorization: Bearer $TOKEN"

curl -s http://localhost:8000/api/problems \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"slug":"sum-two","title":"Sum Two","statement_md":"Read two integers and print their sum.","input_format":"Two integers a and b.","output_format":"Print a+b.","constraints":"-10^9 <= a,b <= 10^9","time_limit_ms":1000,"memory_limit_mb":256,"samples":[{"input":"2 3","output":"5"}],"difficulty":"easy","tags":["math"]}'
```

Tạo ZIP có `1.in`, `1.out` (có thể có `2.in`, `2.out`...) rồi upload:

```bash
curl -s -X POST http://localhost:8000/api/problems/sum-two/testcases \
  -H "Authorization: Bearer $TOKEN" \
  -F 'archive=@tests.zip'
```

Khi service judge đang chạy, mỗi submission sẽ được chấm tự động. Các lệnh claim/tải dưới đây chỉ cần khi kiểm tra API nội bộ hoặc chạy worker tách rời:

```bash
curl -s -X POST http://localhost:8000/api/submissions \
  -H "Authorization: Bearer $TOKEN" -H 'Content-Type: application/json' \
  -d '{"problem_slug":"sum-two","language":"python3","code":"a,b=map(int,input().split()); print(a+b)"}'

curl -s http://localhost:8000/api/submissions -H "Authorization: Bearer $TOKEN"

curl -s -X POST http://localhost:8000/api/internal/jobs/claim \
  -H 'Authorization: Bearer replace-with-another-32-random-characters'

curl -o testcase.in http://localhost:8000/api/internal/testcases/SHA256_HASH \
  -H 'Authorization: Bearer replace-with-another-32-random-characters'
```

Khi judge hoàn thành, gửi `POST /api/internal/jobs/{job_id}/result` với cùng Bearer secret. Payload mẫu:

```json
{"verdict":"AC","score":100,"time_ms":3,"memory_kb":12000,"results":[{"test_idx":1,"verdict":"AC","time_ms":3,"memory_kb":12000,"log":""}]}
```

Lệnh claim trả cả mã nguồn và danh sách hash testcase. Endpoint testcase trả byte gốc để worker cache cục bộ theo hash. Các API dữ liệu `/api/*` yêu cầu access token chủ; `/api/auth/login` dùng mật khẩu trong `.env`, còn `/api/internal/*` dùng `JUDGE_SECRET`.

## Endpoint chính

| Method | Path | Mục đích |
|---|---|---|
| `POST` | `/api/auth/login` | Đổi mật khẩu `.env` lấy access token |
| `GET/POST` | `/api/problems` | Tìm/list có cursor và tạo đề |
| `GET/PATCH/DELETE` | `/api/problems/{slug}` | Đọc, sửa, xóa đề |
| `POST` | `/api/problems/{slug}/testcases` | Nhập test `.zip` |
| `POST` | `/api/import/problems/zip/preview` | Kiểm tra ZIP nhiều bài và báo slug trùng |
| `POST` | `/api/import/problems/zip` | Nhập toàn bộ ZIP hợp lệ theo transaction |
| `POST` | `/api/import/pdf/extract` | Trích văn bản PDF để tạo prompt thủ công |
| `POST` | `/api/import/pdf/validate` | Kiểm tra JSON nháp theo schema bài tập |
| `POST` | `/api/import/pdf/claude` | Phân tích PDF trực tiếp bằng Claude (API key tùy chọn) |
| `POST` | `/api/import/pdf/generate-tests` | Sinh gợi ý generator, lời giải và test chưa kiểm chứng |
| `GET` | `/api/admin/backup` | Tải ZIP snapshot SQLite + toàn bộ object testcase |
| `POST` | `/api/submissions` | Nhận code, lưu gzip và enqueue job |
| `GET` | `/api/submissions` | Lọc theo slug, verdict, ngôn ngữ; cursor pagination |
| `GET` | `/api/submissions/{id}` | Xem verdict từng test; `?include_code=true` để lấy code |
| `POST` | `/api/internal/jobs/claim` | Claim job với lease 5 phút |
| `POST` | `/api/internal/jobs/{id}/heartbeat` | Gia hạn lease job đang chạy thêm 5 phút |
| `GET` | `/api/internal/testcases/{hash}` | Tải object testcase theo hash |
| `POST` | `/api/internal/jobs/{id}/result` | Gửi verdict và kết quả từng test |

## Schema và lưu trữ

Migration `0001_initial` tạo `problems`, `testcases`, `submissions`, `submission_code`, `submission_results`, `jobs`, `settings` cùng index theo slug, bài, verdict, thời điểm và hash. Code nén gzip được tách khỏi bảng submissions để danh sách nhẹ. Log mỗi test bị cắt ở 4 KB. Xóa đề đã có submission bị từ chối để giữ lịch sử toàn vẹn.

Judge đã được kiểm tra end-to-end qua Compose cho C++17, Python 3 và Java. Các verdict AC, WA, TLE, MLE, RE và CE đều được kích hoạt thử; kết quả lưu thời gian/bộ nhớ từng test, còn code lỗi và log được cắt ở 4 KB.

PDF mẫu dùng để kiểm tra luồng import: `examples/sample_problem.pdf`. Sau khi đăng nhập ở frontend, mở **IMPORT PDF**, chọn file mẫu rồi bấm **Trích xuất văn bản** để copy prompt. Nếu đặt `ANTHROPIC_API_KEY` trong `.env` và khởi động lại backend, nút **Phân tích bằng Claude** sẽ tạo bản nháp trực tiếp. Không có key thì có thể dán JSON chatbot vào cùng trang; mọi JSON đều được kiểm định và xem trước trước khi tạo bài. Với bài chưa có testcase, Claude có thể gợi ý generator Python, lời giải tham chiếu và cặp test để tải thành ZIP. Chúng được đánh dấu chưa kiểm chứng; hệ thống không chạy code đó tự động, và bạn cần tự rà soát trước khi tải vào judge.

Nếu tách judge khỏi Compose, chạy image worker ở máy/VPS có Docker và đặt `BACKEND_URL`, `JUDGE_SECRET`, `JUDGE_CACHE_DIR`, cùng mount Docker socket. Backend SQLite và file testcase cần được backup đồng bộ. Các gói miễn phí có thể thay đổi hạn mức/chính sách; không có cam kết rằng một VPS luôn miễn phí hoặc luôn bật.
