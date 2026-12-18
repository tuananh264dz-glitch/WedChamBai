# PandaCode — backend, judge worker và frontend

PandaCode gồm backend API, judge worker riêng và frontend React. Giao diện gồm đăng nhập, danh sách/lọc bài, đề bài + trình soạn code, bài nộp, thống kê, bảng xếp hạng và quản trị bài/testcase. Navbar có chế độ sáng/tối; lựa chọn được lưu trong trình duyệt. Tài khoản cũ và submissions được giữ nguyên qua migration. Người dùng có thể tự tạo tài khoản bằng email và mật khẩu hoặc đăng nhập bằng Google; admin là tài khoản đã xác thực có email khớp `ADMIN_EMAIL`.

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

Trang đề có **Xuất bài ZIP** theo định dạng import (`problem.json`, `statement.md`, `tests/1.in`, `tests/1.out`...) và **Xuất đề ra PDF** qua hộp thoại in của trình duyệt; CSS in chỉ giữ nội dung đề và ví dụ.

### Quản lý testcase

Trong **Quản trị → chọn bài → Testcase**, bạn có thể xem danh sách, sửa input/output, thêm hoặc xóa test, đổi thứ tự, đặt điểm riêng và đánh dấu test ví dụ. Test được sửa hoặc thêm bằng tay mang nguồn `manual` và `locked=true`; import ZIP mang nguồn `import`. Thay đổi nội dung luôn tạo object theo SHA-256; object cũ chỉ được xóa sau khi không còn testcase nào tham chiếu.

Mỗi testcase tối đa 20 MB tính cả input và output. File lớn hơn 100 KB chỉ hiện 100 KB đầu; dùng nút tải xuống hoặc thay bằng file để thao tác với toàn bộ nội dung. ZIP dùng các cặp file `1.in`, `1.out`, `2.in`, `2.out`... Tải ZIP toàn bộ hoặc tải ZIP mới lên để thay toàn bộ testcase. Sau khi chỉnh sửa, nút **Chấm lại các bài nộp cũ của bài này** đưa các bài nộp vào hàng đợi judge đang có. Mặc định bài chỉ có điểm khi đạt toàn bộ test. Trong **Quản trị → Đề bài → Cách tính điểm**, chọn chấm theo trọng số để nhận tổng điểm nhân với tỷ lệ trọng số test đạt trên tổng trọng số. Kỳ thi ICPC vẫn yêu cầu đúng toàn bộ. Thay đổi chỉ áp dụng cho lượt chấm mới và chấm lại. Điểm hồ sơ và trạng thái đã giải vẫn yêu cầu AC.

Migration `0003_testcase_editor` thêm metadata nguồn, khóa, ví dụ và điểm; testcase cũ giữ nguyên nội dung và nhận mặc định `import`, chưa khóa, không phải ví dụ, trọng số 1.

### Tự sinh testcase

Trong cùng tab **Testcase**, nhập lời giải mẫu đã kiểm tra và xác nhận, sau đó lưu generator Python. Nếu `.env` có `ANTHROPIC_API_KEY`, Claude có thể soạn code nháp; nếu không, giao diện cung cấp prompt để sao chép sang chatbot rồi dán code về. Mã chỉ được dùng sau khi bạn xem và xác nhận/lưu.

Generator đọc JSON từ stdin gồm `seed`, `groups`, `params`, `problem` và in JSON array gồm `group` và `input`. Generator chỉ tạo input. Judge chạy generator và lời giải mẫu trong sandbox không mạng, có timeout và giới hạn output; output do lời giải mẫu tạo. Có thể lưu brute-force tùy chọn để so sánh nhóm test nhỏ.

Kết quả là bản nháp để xem, sửa và bỏ test trước khi áp dụng. Test áp dụng mang nhãn **Tự sinh · cần kiểm tra**. Mỗi bài tối đa 30 test theo mặc định; cấu hình bằng `MAX_TESTCASES_PER_PROBLEM`. Migration `0004_testcase_generation` thêm lưu lời giải/generator và job `generate` dùng hàng đợi judge hiện có.

Validator tùy chọn là script Python đọc một input từ stdin và exit 0 nếu hợp lệ; test không hợp lệ vẫn ở bản nháp kèm cảnh báo. Brute-force không chạy được hoặc lệch kết quả cũng chỉ tạo cảnh báo để bạn xem. Migration `0005_optional_input_validator` lưu validator cùng generator.

### Góc học tập và Trợ giảng Panda

Mở **Học tập** tại `/learn`. Lộ trình nhóm theo thẻ của bài có test, trong phạm vi người học được xem. Mỗi ngày theo giờ Việt Nam, lần mở đầu tiên sẽ cố định một bài cho tài khoản đó trong bảng `daily_challenges`. Bài đạt AC có thời điểm nộp trong ngày sẽ hoàn thành thử thách. Nộp lại bài đã giải từ trước vẫn được tính. Mục thành tích có mốc 1, 7 và 30 thử thách. Chuỗi thử thách được tính riêng với chuỗi nộp bài trên hồ sơ.

Ba bài gợi ý ưu tiên bài còn dang dở, độ khó và độ tương đồng TF-IDF với tối đa bốn bài đã luyện gần đây. Những bài thuộc kỳ thi đang diễn ra hoặc lượt thi ảo hiện tại của người học được loại khỏi gợi ý và trợ giảng.

Mở **Trợ giảng Panda** trên trang nộp bài luyện tập. Mặc định, máy chủ PandaCode tra cứu hướng dẫn theo từ khóa, mã lỗi và thẻ bài. Nếu chọn phân tích code, máy chủ kiểm tra một số mẫu thường gặp, không thực thi mã trong chức năng này. Đây là gợi ý để tự kiểm chứng.

Để bật Claude cho các bài công khai, đặt `ANTHROPIC_API_KEY` và `ANTHROPIC_MODEL` trong `.env` trên máy chủ, sau đó chạy `docker compose up -d --no-deps --force-recreate backend` và `docker compose restart frontend` để Nginx nhận lại địa chỉ backend. Người học phải chọn Claude để gửi yêu cầu ra ngoài và tích chọn riêng nếu muốn kèm code. Yêu cầu gồm đề công khai, câu hỏi, ngôn ngữ và verdict gần nhất. Không gửi test ẩn hay lời giải mẫu của quản trị viên. Giới hạn mỗi tài khoản một yêu cầu Claude mỗi 20 giây. Phí API phụ thuộc vào tài khoản Anthropic của máy chủ.

### Phân tích bài nộp và thi ảo

Trong trang kết quả, chọn **Thời gian** hoặc **Bộ nhớ** để xem từng test. Với bài AC đã được phép đối chiếu, hai biểu đồ dùng tối đa 500 bài AC khác gần nhất cùng đề, ngôn ngữ và số test, bỏ qua bài thi chưa kết thúc. Tỷ lệ chỉ tính phần trăm bài có chỉ số cao hơn. Tải máy và thay đổi nội dung test có thể ảnh hưởng số liệu.

Sau khi kỳ thi kết thúc, mở **Thi ảo**. Mỗi tài khoản có một lượt theo thời lượng gốc và cần quyền luyện tập toàn bộ đề. Máy chủ lưu mốc kết thúc, không cho đặt lại bằng cách tải lại trang. Chỉ bài gửi qua liên kết **Làm bài** của lượt thi mới vào bảng ảo. Các lượt này cũng là bài luyện tập, không tham gia xếp hạng chính thức hoặc rating.

Quản trị viên mở **Rà soát code** trong kỳ thi và chọn đề. Hệ thống lấy tối đa 100 bài AC chính thức gần nhất, một bài mới nhất mỗi người, so sánh cùng ngôn ngữ. Công cụ loại bớt chú thích, chuẩn hóa tên, đo độ tương đồng Jaccard trên các nhóm 8 token liên tiếp, tối đa 4.000 token trong 64.000 ký tự đầu. Bỏ qua bài dưới 40 token. Hiển thị tối đa 30 cặp từ 65% để đọc thủ công. Mẫu code chung có thể làm tỷ lệ tăng. Không có hình phạt tự động.

### Viết và thử lời giải

Trang nộp bài mở với mã mẫu C++17 mỗi lần truy cập. Code đang viết chỉ tồn tại khi còn ở trang này. Ctrl + Space mở gợi ý, Ctrl + Enter chạy lần lượt tối đa 5 test với khoảng cách tối thiểu 3 giây giữa các yêu cầu. Chọn đối chiếu để xem tối đa 10 dòng khác nhau.

### Hiệu năng máy chấm

Khi nhận bài, mỗi tiến trình ước lượng số test song song từ tải CPU trung bình một phút và RAM khả dụng của máy Docker. Hàng đợi ưu tiên tác vụ chờ từ 60 giây, tiếp đến bài thuộc kỳ thi đang diễn ra. Trong cùng nhóm ưu tiên dưới 60 giây, người chưa có bài đang chấm được xét trước. Thời gian biên dịch và chạy test được ghi trong log judge. Để đo tải riêng, chạy `python scripts/load_judge.py` khi máy rảnh. Kịch bản tạo dự án Compose tạm, nộp ba đợt 10, 50 và 100 bài Python với một test mỗi bài rồi dọn dự án thử nghiệm.


Docker Compose mặc định chạy hai tiến trình chấm độc lập trên cùng máy. Đặt `JUDGE_REPLICAS=1` trong `.env` để giảm tải rồi chạy `docker compose up -d backend judge`. Các giới hạn bên dưới áp dụng riêng cho từng tiến trình. Trang quản trị hiển thị CPU và RAM của máy Linux chạy Docker cùng thời gian trung bình tối đa 30 bài chấm gần nhất. Thời gian chờ ước tính dựa vào số tác vụ phía trước, số tiến trình cấu hình và thời gian trung bình này.

Mỗi test chạy trong một container riêng. Máy chấm trả kết quả theo thứ tự test. Docker Compose nhận các biến sau từ `.env`.

- `JUDGE_JOBS_PER_WORKER=1` là số bài mỗi tiến trình nhận đồng thời. Hai tiến trình cùng đặt giá trị 5 có thể nhận 10 bài. Mỗi tiến trình chỉ dùng một vòng lặp lấy bài từ hàng đợi.
- `JUDGE_TEST_WORKERS=3` giới hạn số test chạy đồng thời trong một bài. Đặt bằng 1 để chạy tuần tự.
- `JUDGE_TEST_MEMORY_MB=1024` là ngân sách RAM cho các sandbox đang chạy trong một tiến trình, bao gồm cả biên dịch. Số sandbox tối đa bằng giá trị lớn hơn giữa `JUDGE_TEST_WORKERS` và `JUDGE_JOBS_PER_WORKER`. Nếu một sandbox yêu cầu nhiều hơn ngân sách, nó chạy một mình trong tiến trình đó. Cần dành thêm bộ nhớ cho Docker, dữ liệu test, API và tiến trình chấm.
- `POLL_INTERVAL_SECONDS=0.5` là thời gian chờ giữa hai lần hỏi hàng đợi khi không có bài.

Máy Docker có 12 CPU logic và khoảng 7,4 GiB RAM với các đề 256 MiB có thể dùng cấu hình sau trong `.env` để chấm 10 bài đồng thời.

```dotenv
JUDGE_REPLICAS=2
JUDGE_JOBS_PER_WORKER=5
JUDGE_TEST_MEMORY_MB=1280
```

Kiểm tra tải bằng `py scripts/load_judge.py --ten --cases 3 --language cpp17` hoặc thay `cpp17` bằng `python3`. Lệnh tạo dự án Compose và cơ sở dữ liệu riêng, dùng chung CPU và RAM với web nên chạy vào lúc ít người dùng. Kết quả gồm thời gian nhận bài, thời gian trả đủ kết quả và số bài đang chấm cao nhất.

Áp dụng cho máy chấm bằng `docker compose up -d --no-deps --build judge` khi hàng đợi trống. Sau khi đổi số lượt chấm, cập nhật cả backend trong đợt bảo trì để trang theo dõi và thời gian ước tính dùng cấu hình mới. Khởi động lại backend sẽ làm hết hiệu lực các mã OTP đang chờ. Để đo trên PowerShell khi máy rảnh, chạy `Get-Content -Raw scripts/smoke_judge.py | docker compose exec -T judge python -`. Phép đo dùng Docker thật với dữ liệu mẫu trong bộ nhớ và không tạo bài nộp trên web.

### Trạng thái người dùng

Trong **Quản trị → Người dùng**, quản trị viên có thể tìm theo tên, xem thời điểm hoạt động gần nhất và lọc tài khoản đang hoạt động. Bảng cập nhật mỗi 15 giây khi đang mở. Mỗi tài khoản chỉ được tính một lần dù mở nhiều tab.

Khi tab đang hiển thị, ứng dụng gửi tín hiệu lúc mở trang, quay lại tab hoặc khi có thao tác nhấn phím, nhấn chuột, chạm hay cuộn. Ứng dụng không gửi nội dung thao tác và giới hạn một tín hiệu mỗi 30 giây trên mỗi tab. Đăng xuất làm mất trạng thái trực tuyến ngay trên máy chủ. Sau 90 giây không nhận tín hiệu, máy chủ coi tài khoản là ngoại tuyến, kể cả khi người dùng đang đọc đề mà không thao tác.

Trạng thái trực tuyến nằm trong bộ nhớ của một tiến trình API. Sau khi khởi động lại, trạng thái được cập nhật khi có tín hiệu mới. Thời điểm gần nhất lưu trong cơ sở dữ liệu được làm mới tối đa một lần mỗi phút và khi đăng xuất.

### Trang kết quả chấm trực tiếp

Sau khi nộp, PandaCode mở trang `/submissions/{id}` ngay. Trang nhận thông báo SSE khi tiến độ thay đổi và chuyển sang kiểm tra mỗi giây nếu mất kết nối SSE. Tổng điểm mỗi bài mặc định 100, có thể đổi trong **Quản trị → chọn bài**. Kết quả của testcase ví dụ có thể mở để xem input và output đối chiếu; mã nguồn thô có số dòng, tô màu cú pháp và nút copy.

Migration `0006_live_submission_results` bổ sung tiến độ, output của test ví dụ và tổng điểm cấu hình được; submission cũ giữ nguyên điểm hiện có.

### Hồ sơ và lịch hoạt động

Trang `/user/:username` hiển thị điểm tốt nhất theo bài, ngày hoạt động, huy hiệu, heatmap và lịch sử rating. Email chỉ hiện với chủ tài khoản; bio và avatar sửa trong Cài đặt. Dữ liệu ngày dùng múi giờ `Asia/Ho_Chi_Minh` trong `daily_stats`.

Migration `0007_daily_profile_stats` thêm aggregate theo ngày và backfill từ submissions cũ.

### Cài đặt hồ sơ và hình nền

Mở **Cài đặt** để cập nhật tên hiển thị, email, giới thiệu và ảnh đại diện. Ảnh upload tối đa 2 MB, được chuẩn hóa sang WebP; avatar tối đa 256 px. Có ba nền có sẵn (gradient tre, rừng tre SVG, nền đêm) hoặc tải ảnh cá nhân tối đa 2 MB, tự nén WebP và thu nhỏ còn tối đa 1920 px chiều rộng. Tùy chọn nền và hồ sơ lưu trong bảng `settings`; ảnh được đặt dưới `STORAGE_DIR/avatars` và `STORAGE_DIR/backgrounds`, nên nằm trong backup cùng object testcase.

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

Judge hỗ trợ C17, C# (Mono 6.12), C++17, Python 3 và Java theo `judge/languages.yml`. Mỗi submission chạy trong container riêng: không mạng, root filesystem chỉ đọc, user không phải root, giới hạn CPU/RAM/process, timeout mỗi test và thư mục `/tmp` tạm. Kết quả so sánh bỏ khoảng trắng cuối dòng. Đây vẫn là sandbox dựa trên Docker, không phải biên giới bảo mật tuyệt đối.

Judge cần quyền truy cập Docker daemon/socket; quyền này gần tương đương quyền quản trị máy chạy daemon. Chỉ bật worker trên máy/VPS bạn kiểm soát. Hệ thống hỗ trợ tài khoản owner và thành viên, nhưng chỉ nên chạy judge cho các tài khoản bạn kiểm soát. Submissions không được coi là an toàn để mở cho công chúng tùy ý.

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

Để bật worker sau đó, chạy `docker compose up -d judge`. Mặc định mỗi judge kiểm tra hàng đợi sau 0,5 giây khi rảnh. Nó tải/cache mỗi object testcase theo hash; image `mono:6.12`, `python:3.12-slim`, `gcc:14-bookworm` và `eclipse-temurin:21-jdk` được tải khi ngôn ngữ đó có bài cần chấm lần đầu. Cache nằm trong volume `judge-cache`.

Giao diện sẽ ở `http://localhost:5173` (có thể đổi bằng `WEB_PORT`); API ở `http://localhost:8000`; Swagger UI ở `http://localhost:8000/docs`. Frontend phục vụ SPA và proxy `/api` nội bộ tới backend. Đăng ký bằng **Tạo tài khoản**: nhập họ tên, email, tên đăng nhập và tự chọn mật khẩu (ít nhất 8 ký tự); tài khoản được tạo ngay, không cần Gmail, OTP hay mật khẩu gửi qua email. Mật khẩu được băm trước khi lưu. Email chỉ cần xác thực nếu muốn nhận quyền admin qua `ADMIN_EMAIL`; SMTP chỉ dùng cho bước xác thực email tùy chọn. DB và object storage được lưu trong volume `oj-data`. Migration được áp dụng tự động lúc khởi động backend. Backend chỉ chạy **1 uvicorn worker**, vì giới hạn đăng ký theo IP được giữ trong bộ nhớ. Để dừng:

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

## Tạo tài khoản

Trong trang đăng nhập, chọn **Tạo tài khoản**, điền họ tên, email, tên đăng nhập và mật khẩu riêng (ít nhất 8 ký tự), rồi bấm **Tạo tài khoản**. Sau khi thấy thông báo thành công, chuyển về tab **Đăng nhập** và dùng tên đăng nhập hoặc email cùng mật khẩu vừa đặt. Không cần cấu hình Gmail hoặc OTP để tạo tài khoản. Mỗi IP được giới hạn 5 lần đăng ký trong một phút; email/tên đăng nhập đã dùng sẽ báo lỗi.

## Thử API bằng curl

Các lệnh dưới đây dùng cú pháp Bash/Git Bash. Tạo tài khoản trong giao diện và dùng mật khẩu bạn đã tự đặt để đăng nhập.

```bash
curl http://localhost:8000/health
curl -c cookies.txt -s http://localhost:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"identifier":"email-hoac-username","password":"mat-khau-cua-ban"}'
curl -b cookies.txt http://localhost:8000/api/auth/me
curl -b cookies.txt http://localhost:8000/api/problems
```

Người chưa đăng nhập nhận `401`. Tài khoản thường gọi API ghi quản trị nhận `403`. Nộp bài luôn gắn với tài khoản lấy từ cookie phiên. Người đã đăng nhập có thể xem mã nguồn của mọi bài nộp mà họ có quyền xem, kể cả khi chưa AC. Chỉ chủ bài nộp hoặc admin xem được nhật ký chấm. `/api/internal/*` vẫn dùng `JUDGE_SECRET` riêng cho worker.

Trong trang **Quản trị**, trường **Quyền xem bài** cho phép chọn Công khai, Riêng tư hoặc Nhóm. Bài riêng được loại khỏi danh sách, tìm kiếm, bài nộp và thống kê công khai. Bài nhóm chỉ hiển thị với thành viên; bài chuyển sang riêng tư nếu nhóm bị xóa.

Mục **Nhóm của tôi** cho phép thành viên xem nhóm, rời nhóm; chỉ tài khoản admin đã xác thực email mới có thể tạo, sửa, xóa nhóm và quản lý thành viên. Chọn nhóm ở form quản trị bài để chia sẻ nội dung.

Migration `0010_users_and_visibility` giữ owner cũ, gắn bài nộp cũ với owner và chuyển thống kê ngày thành dữ liệu theo tài khoản; `0011_groups` tạo bảng nhóm và thành viên; `0012_accounts_attempts` thêm xác thực email, thứ tự lần nộp và lịch sử rating mà không xóa submission cũ.

## Endpoint chính

| Method | Path | Mục đích |
|---|---|---|
| `POST` | `/api/auth/login` | Đăng nhập, đặt cookie phiên HttpOnly |
| `GET` | `/api/auth/me` | Tài khoản hiện tại và cờ admin động |
| `POST` | `/api/auth/register` | Tạo tài khoản với mật khẩu do người dùng tự chọn |
| `POST` | `/api/auth/google` | Xác minh Google ID token |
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
| `GET` | `/api/submissions/{id}/attempts` | Các lần nộp của cùng user và bài |
| `GET` | `/api/profile` | Thống kê hồ sơ và huy hiệu |
| `GET` | `/api/stats/activity?from=&to=` | Hoạt động từng ngày theo Asia/Ho_Chi_Minh |
| `GET` | `/api/stats/points-history?from=&to=` | Điểm tích lũy theo ngày |
| `GET/PATCH` | `/api/settings` and `/api/settings/background` | Đọc cài đặt, chọn preset nền |
| `PATCH` | `/api/settings/profile` | Cập nhật tên, email và giới thiệu |
| `POST` | `/api/settings/profile/avatar` | Tải avatar và nén WebP |
| `POST` | `/api/settings/background-image` | Tải ảnh nền và nén WebP |
| `POST` | `/api/internal/jobs/claim` | Claim job với lease 5 phút |
| `POST` | `/api/internal/jobs/{id}/heartbeat` | Gia hạn lease job đang chạy thêm 5 phút |
| `GET` | `/api/internal/testcases/{hash}` | Tải object testcase theo hash |
| `POST` | `/api/internal/jobs/{id}/result` | Gửi verdict và kết quả từng test |

## Schema và lưu trữ

Migration `0001_initial` tạo `problems`, `testcases`, `submissions`, `submission_code`, `submission_results`, `jobs`, `settings` cùng index theo slug, bài, verdict, thời điểm và hash. Code nén gzip được tách khỏi bảng submissions để danh sách nhẹ. Log mỗi test bị cắt ở 4 KB. Xóa đề đã có submission bị từ chối để giữ lịch sử toàn vẹn.

Judge đã được kiểm tra end-to-end qua Compose cho C++17, Python 3 và Java. Các verdict AC, WA, TLE, MLE, RE và CE đều được kích hoạt thử; kết quả lưu thời gian/bộ nhớ từng test, còn code lỗi và log được cắt ở 4 KB.

PDF mẫu dùng để kiểm tra luồng import: `examples/sample_problem.pdf`. Sau khi đăng nhập ở frontend, mở **IMPORT PDF**, chọn file mẫu rồi bấm **Trích xuất văn bản** để copy prompt. Nếu đặt `ANTHROPIC_API_KEY` trong `.env` và khởi động lại backend, nút **Phân tích bằng Claude** sẽ tạo bản nháp trực tiếp. Không có key thì có thể dán JSON chatbot vào cùng trang; mọi JSON đều được kiểm định và xem trước trước khi tạo bài. Với bài chưa có testcase, Claude có thể gợi ý generator Python, lời giải tham chiếu và cặp test để tải thành ZIP. Chúng được đánh dấu chưa kiểm chứng; hệ thống không chạy code đó tự động, và bạn cần tự rà soát trước khi tải vào judge.

Nếu tách judge khỏi Compose, chạy image worker ở máy/VPS có Docker và đặt `BACKEND_URL`, `JUDGE_SECRET`, `JUDGE_CACHE_DIR`, cùng mount Docker socket. Backend SQLite và file testcase cần được backup đồng bộ. Các gói miễn phí có thể thay đổi hạn mức/chính sách; không có cam kết rằng một VPS luôn miễn phí hoặc luôn bật.
`SECRET_KEY` (hoặc legacy `AUTH_SECRET`) cần ít nhất 32 ký tự. SMTP dùng `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`. Google cần `GOOGLE_CLIENT_ID` và `VITE_GOOGLE_CLIENT_ID`. Trên production HTTPS, bật `COOKIE_SECURE=true`.


## Kiểm tra tải cho lớp 10 người

Trên máy Docker Desktop có 12 CPU logic và khoảng 7,4 GiB RAM dành cho Docker, cấu hình đã thử là `JUDGE_REPLICAS=2`, `JUDGE_JOBS_PER_WORKER=5`, `JUDGE_TEST_WORKERS=3`, `JUDGE_TEST_MEMORY_MB=1280`. Hai worker có thể nhận tổng cộng 10 bài. Số test thực thi cùng lúc còn phụ thuộc vào giới hạn bộ nhớ và CPU. Chỉ chạy một tiến trình API để các kết nối theo dõi tiến độ nhận được thông báo.

Chạy khi máy rảnh vì các container thử nghiệm dùng chung CPU, RAM và Docker daemon với web đang chạy.

```powershell
.venv/Scripts/python.exe scripts/load_judge.py --contest --cases 5 --language cpp17
```

Lệnh tạo một dự án Compose và volume riêng, mô phỏng 10 tài khoản đăng ký thi, đọc đề, nộp bài Echo, theo dõi kết quả và xem bảng xếp hạng. Script kiểm tra mỗi bài chỉ được nhận chấm một lần và cả 50 kết quả đều AC, rồi dọn volume thử nghiệm. `accepted_s` là thời gian nhận đủ bài và `all_AC_s` tính từ lúc bắt đầu nộp đến khi tất cả bài đều AC. Phép đo gọi API nội bộ, chưa tính đường truyền của học sinh. Hãy thử thêm với số test sát đề thực tế trước kỳ thi.
