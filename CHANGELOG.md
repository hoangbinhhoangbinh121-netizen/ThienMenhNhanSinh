# Changelog

## v3.0.0
- Thêm `envfile.py`: tự tạo `.env` đầy đủ biến khi chưa có; tự thêm biến còn thiếu khi đã có (không sửa dòng cũ); nạp vào môi trường (host ưu tiên hơn file, biến trống = chưa đặt).
- `config.py`: làm sạch giá trị (khoảng trắng, ngoặc kép), `GEMINI_API_KEY` số ít, nhiều key phân tách linh hoạt, bỏ tiền tố `models/`; `VERSION`.
- Gemini mặc định `gemini-3.6-flash` (2.0-flash đã ngừng).
- `database/db.py`: URL PostgreSQL mà thiếu `asyncpg` → tự dùng SQLite thay vì sập.
- `database/cache.py`: Redis không kết nối được → tự dùng cache bộ nhớ.
- `main.py`: log phiên bản + tóm tắt cấu hình, thông báo rõ khi thiếu token / thiếu key AI.
- Test mới: `tests/test_envfile.py`.

## v2
- Backend SQLite, nạp/xuất DB, emoji pixel-art.
