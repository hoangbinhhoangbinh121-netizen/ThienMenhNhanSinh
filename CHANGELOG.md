# Changelog

## v4.0.0
- Sửa lỗi bấm "Xác nhận khởi tạo" lại sau khi AI lỗi bị `WalletError: Giao dịch này đã bị hoàn tác`: mỗi lần thử lại dùng khóa idempotency mới (`life:{token}:{n}`), Linh Thạch vẫn chỉ trừ khi tạo thành công.
- `ui/views.py`: lỗi ngoài dự kiến khi xác nhận không còn làm nút bị khóa; nút được bật lại và báo "Linh Thạch chưa bị trừ".
- Gemini: khi một model trả 500/502/503/504 (quá tải) thì thử ngay model dự phòng kế tiếp trong `GEMINI_MODEL`, không đánh dấu model chết; model 404 vẫn được nhớ và bỏ qua.
- Mặc định `GEMINI_MODEL=gemini-4-hydrogen,gemini-3.8-flash,gemini-3.7-flash,gemini-3.6-flash,gemini-3.5-flash-lite` (từ Gemini 4 Hydrogen xuống dần).
- Thêm `tools/gemini-relay` (relay Vercel vùng sin1) cho host bị Google chặn vùng (HTTP 400 "User location is not supported"). Đặt `GEMINI_BASE_URL=https://<project>.vercel.app/v1beta`.

## v3.0.3
- `.env` / `.env.example` chỉ còn các dòng `KEY=giá_trị` (bỏ mô tả, tiêu đề); mô tả chuyển sang bảng trong README. Biến tự thêm vào file cũ cũng không kèm chú thích.
- Mặc định Gemini đổi sang `gemini-3.6-flash,gemini-3.5-flash`; `GEMINI_MODEL` nhận danh sách dự phòng, model bị 404 tự chuyển sang model kế tiếp và được nhớ.
- Sàn `maxOutputTokens` áp dụng cho mọi model Gemini có suy nghĩ (không chỉ Gemini 4).

## v3.0.2
- Lỗi AI không còn bị nuốt: ghi log WARNING/ERROR ra console, `/admin ai` hiện số lỗi + "Lỗi gần nhất", health-check hiện tới 300 ký tự.
- Gemini: rút gọn thông báo lỗi của Google (lấy `error.message`); key sai (Google trả HTTP 400 "API key not valid") được coi như lỗi key → vô hiệu key, `/admin ai` hiện key 0/1.

## v3.0.1
- Mặc định `gemini-4-hydrogen`; thêm `GEMINI_THINKING_LEVEL` (tuỳ chọn, tự lùi nếu API từ chối).
- Provider Gemini: nâng sàn `maxOutputTokens` cho dòng gemini-4 (token suy nghĩ tính chung → cap nhỏ như 900 hoặc 20 của health-check sẽ trả về rỗng), bỏ qua phần `thought`, tính token suy nghĩ vào chi phí; giá ước tính $1.50/$7.50 mỗi 1M token.
- Test mới: `tests/test_gemini_provider.py`.

## v3.0.0
- Thêm `envfile.py`: tự tạo `.env` đầy đủ biến khi chưa có; tự thêm biến còn thiếu khi đã có (không sửa dòng cũ); nạp vào môi trường (host ưu tiên hơn file, biến trống = chưa đặt).
- `config.py`: làm sạch giá trị (khoảng trắng, ngoặc kép), `GEMINI_API_KEY` số ít, nhiều key phân tách linh hoạt, bỏ tiền tố `models/`; `VERSION`.
- Gemini 2.0-flash đã ngừng nên không còn là mặc định.
- `database/db.py`: URL PostgreSQL mà thiếu `asyncpg` → tự dùng SQLite thay vì sập.
- `database/cache.py`: Redis không kết nối được → tự dùng cache bộ nhớ.
- `main.py`: log phiên bản + tóm tắt cấu hình, thông báo rõ khi thiếu token / thiếu key AI.
- Test mới: `tests/test_envfile.py`.

## v2
- Backend SQLite, nạp/xuất DB, emoji pixel-art.
