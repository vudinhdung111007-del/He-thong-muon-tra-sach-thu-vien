# Hệ thống quản lý mượn trả sách thư viện

Website theo quy trình phục vụ bạn đọc mượn tài liệu (QT.03.TV.DV), đủ 7 use case: xuất trình thẻ (UC-01), tra cứu tài liệu (UC-02), viết phiếu yêu cầu (UC-03), vào kho tìm tài liệu (UC-04), làm thủ tục cho mượn (UC-05), trả tài liệu (UC-06), đăng nhập (UC-07).

## Chạy

1. Cài [Python](https://www.python.org/downloads/) 3.11 trở lên, lúc cài đánh dấu ô "Add python.exe to PATH".
2. Giải nén cả thư mục, bấm đúp `chay.bat`. Lần đầu cần Internet để cài thư viện, khoảng một phút. Trình duyệt tự mở <http://127.0.0.1:8000>.
3. Muốn dừng thì bấm Ctrl+C trong cửa sổ đen.

Windows có thể hỏi vì file tải từ mạng: chọn "More info" rồi "Run anyway". Muốn xem trước thì mở `chay.bat` bằng Notepad.

macOS, Linux:

```
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m app --open
```

### Chạy bằng Docker

Máy có [Docker](https://docs.docker.com/get-started/get-docker/) thì không phải cài Python hay MySQL. Website và MySQL 8.4 cùng lên bằng một lệnh.

1. Chép `.env.example` thành `.env`, bỏ dấu `#` và điền `THUVIEN_DB_PASSWORD`, `THUVIEN_SECRET_KEY`.
2. Chạy `docker compose up --build`, chờ dòng "Uvicorn running" rồi mở <http://127.0.0.1:8000>.
3. Dừng bằng Ctrl+C. Dữ liệu nằm trong volume của Docker nên lần sau chạy lại vẫn còn. Xóa sạch để làm lại từ đầu: `docker compose down --volumes`.

## Tài khoản mẫu

Mật khẩu của mọi tài khoản là `thuvien123`. Tên người và dữ liệu đều tự đặt.

| Đăng nhập | Vai trò |
| --- | --- |
| `SV001` | Bạn đọc, nhóm sinh viên |
| `TV001` | Cán bộ thư viện (CBTV) |
| `TV002` | Cán bộ thư viện, đồng thời là bạn đọc |

## Thử trong mười phút

Một cuốn sách đi trọn các bước của quy trình. Mở hai cửa sổ để khỏi đăng xuất qua lại: cửa sổ thường cho bạn đọc, cửa sổ ẩn danh cho CBTV. Các số trong bảng đúng với dữ liệu mẫu còn mới, nên nếu đã thử trước đó thì nạp lại (xem "Làm lại từ đầu").

| Ai | Làm | Sẽ thấy |
| --- | --- | --- |
| Khách | Tìm theo Mã học phần `PTTK`, bấm Xem ở The Unified Modeling Language User Guide, thêm `CN000203` | 3 nhan đề. `CN000204` dán dấu đỏ nên không mượn về được |
| Khách | Tìm nhan đề `clean code`, thêm `TK000303`, bấm Gửi phiếu | Phải đăng nhập. Vào bằng `SV001` thì phiếu vẫn còn nguyên |
| `SV001` | Bấm Gửi phiếu. Bỏ cuốn bị chỉ ra rồi gửi lại | `TK000303` bị từ chối vì đã đủ 3/3 sách tham khảo, tính cả cuốn đang chờ. Lần sau thành phiếu số 5 |
| `TV001` | Mở trang Vào kho tìm tài liệu, bấm Đã lấy ở `TK000309`. Mở phiếu 5, bấm Đã lấy | Hai phiếu lần lượt sang "Sẵn sàng nhận". `SV001` tải lại trang Phiếu yêu cầu của tôi thì thấy lời mời đến nhận |
| `TV001` | Bấm Hủy phiếu ở phiếu 3 | Hỏi lại một lần, rồi `CN000205` trở lại sẵn sàng |
| `TV001` | Bấm Ghi mượn ở phiếu 5, kiểm tra thẻ `SV001`, bấm Ghi mượn | Danh sách có sẵn `CN000203`. Ghi xong thì phiếu 5 tự đóng |
| `TV001` | Mở trang Trả tài liệu, tìm `CN000203`, xác nhận | Hiện người đang mượn, rồi báo đã nhận trả |

Ở quầy, mượn thẳng không qua phiếu: đăng nhập `TV001`, mở trang Làm thủ tục cho mượn.

| Làm | Sẽ thấy |
| --- | --- |
| Kiểm tra `SV003`, rồi `SV004` | Thẻ hết hạn, thẻ bị khóa: dừng ngay ở bước kiểm tra |
| Kiểm tra `GV001`, thêm `GT000107`, bấm Ghi mượn | Quy định không nêu số ngày cho cán bộ, nên phải nhập hạn trả hoặc chọn không giới hạn |

Tài liệu của API ở <http://127.0.0.1:8000/docs> (trang này cần Internet).

## Đổi cấu hình

Chép `.env.example` thành `.env` rồi sửa. Không có `.env` thì website dùng SQLite, theo ngày thật.

| Biến | Nghĩa | Mặc định |
| --- | --- | --- |
| `THUVIEN_DATABASE_URL` | Nơi chứa dữ liệu | File `thu_vien.db` trong thư mục này |
| `THUVIEN_SECRET_KEY` | Khóa ký cookie đăng nhập | Sinh mới mỗi lần khởi động |
| `THUVIEN_TODAY` | Giả làm một ngày khác khi trình diễn | Ngày thật |
| `THUVIEN_PORT` | Cổng của website | 8000 |
| `THUVIEN_HOST` | Ai mở được website: `127.0.0.1` là chỉ máy này, `0.0.0.0` là cả mạng | `127.0.0.1` |
| `THUVIEN_DB_PASSWORD` | Mật khẩu MySQL khi chạy bằng Docker | Không có, phải đặt |
| `THUVIEN_COOKIE_SECURE` | Chỉ gửi cookie qua HTTPS | false |

**Dùng MySQL 8:** đặt `THUVIEN_DATABASE_URL=mysql+pymysql://root:mat_khau@127.0.0.1:3306/thu_vien` rồi chạy lại. Website tự tạo CSDL, 12 bảng từ `csdl/schema.sql` và dữ liệu mẫu.

**Làm lại từ đầu:** tắt website, chạy `.venv\Scripts\python -m app.setup_db --reset`. Lệnh này xóa hết 12 bảng của CSDL đang cấu hình rồi nạp lại dữ liệu mẫu.

**Đang có bản cũ:** giải nén vào thư mục khác, vì dữ liệu mẫu đã đổi.

## Kiểm thử

```
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m pytest
```

| Muốn biết | Lệnh, viết sau `.venv\Scripts\python -m` |
| --- | --- |
| Dòng code nào chưa test nào chạy qua | `pytest --cov` |
| Lỗi hay gặp, cách trình bày code | `ruff check .` và `ruff format --check .` |
| Chỗ dùng sai kiểu dữ liệu | `mypy` |

Test trình duyệt dùng Chrome hoặc Edge có sẵn trên máy. Muốn chạy thêm một lượt trên MySQL thì đặt biến `TEST_MYSQL_URL` trỏ vào một CSDL trống, xem đầu file `tests/conftest.py`.

Xem số đo tốc độ tra cứu với 10.000 bản (NFR-01): `.venv\Scripts\python -m pytest tests/test_speed.py -s`.

### GitHub Actions

Đưa cả thư mục này lên một repository GitHub thì mỗi lần push hoặc mở pull request, `.github/workflows/ci.yml` tự chạy: ruff, mypy, quét thư viện có lỗ hổng, toàn bộ test trên SQLite, MySQL 8.4 và trình duyệt, rồi dựng thử image Docker. Kết quả xem ở tab Actions. File `ci.yml` phải nằm ở gốc repository, nên đưa nội dung thư mục lên, đừng đưa cả thư mục bọc ngoài.

## Thư mục

| Chỗ | Việc |
| --- | --- |
| `app/catalog/` | Cụm Tài liệu: tra cứu |
| `app/request/` | Cụm Phiếu: viết phiếu yêu cầu, vào kho tìm tài liệu |
| `app/loan/` | Cụm Lượt mượn: xuất trình thẻ, làm thủ tục cho mượn, trả tài liệu |
| `app/policy/` | Cụm Quy định: hạn mức, số ngày mượn |
| `app/account/` | Cụm Người dùng: đăng nhập, bạn đọc, cán bộ thư viện |
| `app/rules.py` | Lending Rules: thẻ, bản tài liệu, hạn mức, hạn trả. Gửi phiếu và cho mượn dùng chung |
| `app/static/` | Trang HTML, CSS, JavaScript |
| `app/main.py`, `container.py`, `deps.py`, `pages.py`, `api_errors.py` | Ghép các phần lại, phân quyền, cách trả lời khi có lỗi |
| `csdl/` | `schema.sql` và `seed.sql` của bước thiết kế CSDL |
| `tests/` | Test, tên test và dòng đầu ghi mã AC hoặc nhánh use case |
| `Dockerfile`, `compose.yaml` | Đóng gói website, chạy cùng MySQL 8.4 |
| `.github/workflows/ci.yml` | Những gì GitHub tự kiểm tra sau mỗi lần push |

Mỗi cụm có cùng cách chia: `models.py` là entity class, `repository.py` đọc ghi CSDL, `service.py` giữ nghiệp vụ, `api.py` là REST API.
