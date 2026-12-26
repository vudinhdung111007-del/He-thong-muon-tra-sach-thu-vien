# Đóng gói website thành một image, máy nào có Docker cũng chạy y như nhau. Chạy cùng MySQL: xem compose.yaml.
FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    TZ=Asia/Ho_Chi_Minh \
    THUVIEN_HOST=0.0.0.0

WORKDIR /srv

# Cài thư viện trước, chép code sau: sửa code thì Docker dùng lại lớp thư viện, không phải tải lại.
COPY requirements.txt .
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt

COPY app app
COPY csdl csdl

# Không chạy bằng root: lỡ website có lỗ hổng thì kẻ tấn công cũng không sửa được gì trong container.
USER nobody

EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=30s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/login', timeout=2)"]

CMD ["python", "-m", "app"]
