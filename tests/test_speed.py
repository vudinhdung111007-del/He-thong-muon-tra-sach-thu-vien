"""NFR-01: 95% lượt tra cứu trả kết quả trong 2 giây khi kho có 10.000 bản tài liệu.

Muốn xem số đo: python -m pytest -s tests/test_speed.py
"""

import random
from time import perf_counter

from app.catalog.models import Copy, SearchTerm, Title

TITLES, COPIES, SEARCHES = 4_000, 10_000, 120
TOPICS = ["cơ sở dữ liệu", "hướng đối tượng", "mạng máy tính", "xử lý tín hiệu", "điện tử", "viễn thông"]
FAMILIES = ["Nguyễn", "Trần", "Lê", "Phạm", "Hoàng", "Đỗ", "Vũ", "Đặng"]


def fill(db) -> None:
    """Thêm vào dữ liệu mẫu 4.000 nhan đề, 10.000 bản, 20.000 từ tra cứu. Lần chạy nào cũng y như nhau."""
    pick = random.Random(2026)
    titles, terms = [], []
    for number in range(1000, 1000 + TITLES):
        title = {
            "title_id": number,
            "name": f"{', '.join(pick.sample(TOPICS, 3))}, tập {number}".capitalize(),
            "type_code": pick.choice(["GT", "CN", "TK"]),
            "isbn": f"978{number:010}",
            "ddc": f"{pick.randint(0, 999):03}.{pick.randint(1, 99)}",
            "cutter": f"T{pick.randint(100, 999)}",
        }
        words = [
            ("author", f"{pick.choice(FAMILIES)} Văn {number}"),
            ("author", f"{pick.choice(FAMILIES)} Thị {number}"),
            ("keyword", f"{pick.choice(TOPICS)} {number}"),
            ("keyword", f"{pick.choice(TOPICS)} nâng cao {number}"),
            ("course", f"IT{pick.randint(1000, 1400)}"),
        ]
        titles.append(title)
        terms += [{"title_id": number, "kind": kind, "value": value} for kind, value in words]
    copies = [{"accession_no": f"ZZ{i:06}", "title_id": 1000 + i % TITLES} for i in range(COPIES)]
    with db.engine.begin() as connection:
        for table, rows in ((Title, titles), (SearchTerm, terms), (Copy, copies)):
            connection.execute(table.__table__.insert(), rows)


def test_searching_ten_thousand_copies(db, client):
    fill(db)
    pick = random.Random(7)
    typed = {
        "name": lambda: pick.choice(TOPICS),
        "author": lambda: pick.choice(FAMILIES),
        "keyword": lambda: pick.choice(TOPICS),
        "course": lambda: f"it{pick.randint(1000, 1400)}",
        "isbn": lambda: f"978{pick.randint(1000, 4999):010}",
        "ddc": lambda: str(pick.randint(1, 9)),
    }
    times, most_found = [], 0
    for i in range(SEARCHES):
        by = list(typed)[i % len(typed)]
        start = perf_counter()
        answer = client.get("/api/v1/titles", params={"by": by, "q": typed[by]()})
        times.append(perf_counter() - start)
        assert answer.status_code == 200
        most_found = max(most_found, answer.json()["total"])
    times.sort()
    ninety_five = times[SEARCHES * 95 // 100 - 1]
    print(
        f"\n{db.engine.name}: {SEARCHES} lượt, một nửa dưới {times[SEARCHES // 2] * 1000:.0f} ms, "
        f"95% dưới {ninety_five * 1000:.0f} ms, lâu nhất {times[-1] * 1000:.0f} ms, "
        f"lượt rộng nhất khớp {most_found} nhan đề"
    )
    assert most_found > 1000  # có cả lượt tìm ra rất nhiều nhan đề, không chỉ những lượt dễ
    assert ninety_five < 2
