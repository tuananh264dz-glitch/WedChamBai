"""Short explanations for offline algorithm questions."""
import re
import unicodedata

NOTES = [
    ("bfs hàng đợi đường đi ngắn nhất đồ thị không trọng số",
     "BFS duyệt theo lớp. Đưa đỉnh nguồn vào hàng đợi với khoảng cách 0, đánh dấu khi đưa vào. Với cạnh có cùng chi phí, lần đầu gặp một đỉnh cho khoảng cách ngắn nhất. Danh sách kề tốn O(V + E) thời gian."),
    ("dfs đệ quy ngăn xếp thành phần liên thông đồ thị",
     "DFS đi sâu đến khi hết đỉnh chưa thăm rồi quay lui. Để đếm thành phần liên thông của đồ thị vô hướng, bắt đầu một DFS ở mỗi đỉnh chưa thăm. Nếu đường đi có thể rất dài, dùng ngăn xếp thay đệ quy."),
    ("dijkstra đường đi ngắn nhất có trọng số không âm hàng đợi ưu tiên",
     "Dijkstra luôn lấy đỉnh có khoảng cách tạm nhỏ nhất. Thử cập nhật từng hàng xóm bằng khoảng cách hiện tại cộng trọng số cạnh. Bỏ qua bản ghi cũ trong hàng đợi ưu tiên. Kiểm tra trước rằng không có cạnh âm."),
    ("dp quy hoạch động trạng thái công thức chuyển cơ sở",
     "Hãy viết rõ dp[i] biểu diễn gì. Liệt kê các lựa chọn cuối cùng dẫn tới i, rồi viết công thức từ trạng thái nhỏ hơn. Tự lập bảng với n từ 0 đến 4. Thời gian thường bằng số trạng thái nhân chi phí mỗi lần chuyển."),
    ("balo knapsack túi đồ 01 sức chứa trọng lượng",
     "Với balo 0/1, xét hai trường hợp lấy hoặc bỏ vật hiện tại. Khi dùng một mảng theo sức chứa, duyệt sức chứa giảm dần để không lấy lại chính vật đó trong cùng lượt."),
    ("lis dãy con tăng dài nhất lower bound",
     "Với dãy con tăng nghiêm ngặt, lưu phần tử cuối nhỏ nhất cho từng độ dài. Tìm vị trí đầu tiên có giá trị lớn hơn hoặc bằng phần tử mới rồi thay thế. Mảng này không nhất thiết là một dãy con của đầu vào."),
    ("tìm kiếm nhị phân binary search cận trái phải",
     "Kiểm tra tính đơn điệu trước. Với miền nửa mở [l, r), tìm vị trí đầu tiên đúng bằng cách đặt r = mid nếu đúng và l = mid + 1 nếu sai. Dừng khi l = r. Thử cả trường hợp không có đáp án."),
    ("tham lam greedy sắp xếp chứng minh",
     "Chọn một phương án tối ưu giả định rồi thử đổi lựa chọn đầu của nó thành lựa chọn tham lam. Nếu điểm không giảm và phần còn lại vẫn hợp lệ, hãy lặp lập luận này. Nếu không, tìm phản ví dụ nhỏ."),
    ("prefix sum tổng tiền tố truy vấn đoạn cộng dồn",
     "Đặt S[0] = 0 và S[i] là tổng i phần tử đầu. Với chỉ số từ 1, tổng đoạn [l, r] là S[r] − S[l−1]. Chuẩn bị O(n), mỗi truy vấn O(1). Kiểm tra tràn số khi cộng nhiều phần tử."),
    ("hai con trỏ cửa sổ trượt sliding window two pointers",
     "Duy trì một đoạn và cập nhật khi di chuyển hai đầu. Nếu mỗi đầu chỉ đi sang phải, tổng số bước là O(n). Với bài tổng đoạn có số âm, tổng có thể giảm khi mở rộng nên cần kiểm tra lại tính đơn điệu."),
    ("tràn số int long long overflow kiểu dữ liệu",
     "Ước lượng giá trị trung gian lớn nhất. Trong C++, nếu a và b là int thì long long x = a * b vẫn nhân bằng int. Hãy chuyển kiểu trước khi nhân, chẳng hạn 1LL * a * b, và kiểm tra giới hạn 64 bit."),
    ("tle độ phức tạp thời gian big o tối ưu",
     "Tính số phép toán ở dữ liệu lớn nhất. Hai vòng nối tiếp có chi phí cộng lại, hai vòng lồng nhau cần cộng số lượt của vòng trong theo từng lượt ngoài. Với n = 100.000, n² đạt 10 tỷ lượt. Tìm phép tính có thể tái sử dụng."),
    ("wa sai đáp án test biên",
     "So sánh với một cách vét cạn độc lập trên dữ liệu nhỏ. Khi gặp khác biệt, bỏ dần phần tử mà vẫn giữ lỗi. Kiểm tra biên rỗng, một phần tử, các giá trị bằng nhau và cách làm tròn nếu đề cho phép."),
    ("re lỗi runtime segmentation fault chỉ số mảng",
     "Kiểm tra mọi truy cập a[i−1] khi i = 0 và a[i+1] ở cuối mảng. Xem lại mẫu số bằng 0, ngăn xếp đệ quy và dữ liệu đầu vào thiếu phần tử."),
]


def normalize(text):
    plain = unicodedata.normalize("NFD", text.lower().replace("đ", "d"))
    return " ".join(re.findall("[a-z0-9]+", "".join(c for c in plain if not unicodedata.combining(c))))


def lookup(question, similarities):
    words = normalize(question).split()
    for token in words:
        if token in {"bfs", "dfs", "dijkstra", "lis", "knapsack", "tle", "wa", "re", "dp"}:
            return next(note for title, note in NOTES if token in normalize(title).split())
    query = " ".join(w for w in words if w not in {"la", "gi", "the", "nao", "minh", "voi", "cach", "lam", "sao", "hay", "ban"})
    texts = {i: normalize(title) for i, (title, _) in enumerate(NOTES)}
    scores = similarities({**texts, -1: query}, [-1])
    best = max(texts, key=scores.get)
    if scores[best] < .27:
        return "Chưa tìm thấy hướng dẫn phù hợp. Thử nêu tên thuật toán hoặc mã lỗi như BFS, DP, TLE hay WA."
    return NOTES[best][1]
