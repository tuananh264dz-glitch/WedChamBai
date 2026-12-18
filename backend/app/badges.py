BADGES = [
    ("first-ac", "AC đầu tiên", "CheckCircle", "Giải đúng bài tập đầu tiên.", "solved", 1),
    *[(f"solved-{n}", f"Giải {n} bài", "Trophy", f"Giải đúng {n} bài khác nhau.", "solved", n)
      for n in (10, 25, 50, 100, 300, 500, 1000)],
    *[(f"streak-{n}", f"Chuỗi {n} ngày", "Flame", f"Nộp bài {n} ngày liên tiếp.", "streak", n)
      for n in (3, 7, 30, 100)],
    ("submissions-100", "Bền bỉ", "Send", "Nộp 100 bài giải.", "submissions", 100),
    *[(f"contests-{n}", f"{n} kỳ thi", "Medal", f"Tham gia {n} kỳ thi được tính rating.", "contests", n)
      for n in (1, 10)],
    *[(f"rating-{n}", f"Rating {n}", "TrendingUp", f"Từng đạt rating từ {n} trở lên.", "rating", n)
      for n in (1600, 1900)],
    *[(f"blogs-{n}", f"{n} bài blog", "BookOpen", f"Đăng công khai {n} bài blog.", "blogs", n)
      for n in (1, 10)],
    ("followers-10", "Kết nối", "Users", "Có 10 người theo dõi.", "followers", 10),
]


def evaluate(**metrics):
    result = []
    for key, title, icon, description, metric, target in BADGES:
        current = metrics[metric]
        result.append({"id": key, "title": title, "icon": icon, "description": description,
                       "earned": current >= target, "current": current, "target": target,
                       "progress": min(1, max(0, current / target))})
    return result
