# Thiên Mệnh Nhân Sinh (天命人生) – Discord Bot

Mô phỏng nhân sinh đa thế giới do AI dẫn dắt. Triển khai theo **Master Technical Design Document V2.0**.
Python 3.12+ · discord.py 2.x · SQLite (mặc định) hoặc PostgreSQL · Redis (tuỳ chọn) · Multi-provider AI (OpenAI, Gemini, DeepSeek, OpenAI-compatible tuỳ chỉnh).

## Chạy nhanh
```bash
cp .env.example .env            # (v3: bỏ qua bước này cũng được – bot tự tạo .env) điền DISCORD_TOKEN, ADMIN_IDS, API key AI
docker compose up -d --build    # bot + PostgreSQL + Redis
```
Chạy thủ công (không cần database server): `pip install -r requirements.txt && python main.py` – dữ liệu lưu trong **một file `data/tmns.db`** (SQLite), schema tự tạo khi khởi động.
Muốn dùng PostgreSQL: đặt `DATABASE_URL=postgresql://…` và `pip install -r requirements-postgres.txt`.

## Mới ở v3 – tự tạo `.env`, chạy được trên host nhỏ
* **Tự tạo / tự bổ sung `.env` khi khởi động** (`envfile.py`): chưa có file → tạo mới chỉ gồm các dòng `KEY=giá_trị` (không mô tả; ý nghĩa nằm trong bảng bên dưới); đã có file → chỉ **thêm biến còn thiếu** ở cuối, không sửa/xoá dòng của bạn. Lần đầu chạy chưa có token, bot ghi log hướng dẫn rồi dừng; mở `.env` (tab **Files** của host), điền `DISCORD_TOKEN` và `GEMINI_API_KEYS`, bấm Start lại.
* Biến đặt ở tab Startup/Variables của host được ưu tiên hơn `.env`; biến để trống được coi như chưa đặt. Tự bỏ khoảng trắng/dấu ngoặc kép thừa; chấp nhận cả `GEMINI_API_KEY` (số ít) và nhiều key cách nhau dấu phẩy/xuống dòng; `GEMINI_MODEL=models/gemini-…` được tự rút gọn.
* **v4: Gemini mặc định `gemini-4-hydrogen`, dự phòng `gemini-3.8-flash`, `gemini-3.7-flash`, `gemini-3.6-flash`, `gemini-3.5-flash-lite`.** `GEMINI_MODEL` nhận một hoặc nhiều model cách nhau dấu phẩy; model quá tải (503) thì thử ngay model kế tiếp, model 404 thì được nhớ và bỏ qua. `.env` đã có sẵn dòng `GEMINI_MODEL` thì bot KHÔNG tự sửa — hãy sửa tay.
* Các model Gemini có "suy nghĩ" tính token suy nghĩ chung với câu trả lời nên bot tự nâng sàn `maxOutputTokens` lên 16384 (tránh trả về rỗng). Muốn nhanh/rẻ hơn đặt `GEMINI_THINKING_LEVEL=low`; nếu API từ chối trường này, bot tự bỏ nó và thử lại.
* `DATABASE_URL` trỏ PostgreSQL mà chưa cài `asyncpg` → **tự dùng SQLite** `data/tmns.db` kèm cảnh báo (v2 bị sập với lỗi "Thiếu thư viện asyncpg").
* `REDIS_URL` đặt nhưng không kết nối được → tự dùng cache bộ nhớ. Mẫu `.env` mới để trống `REDIS_URL`.
* Khi khởi động bot in tóm tắt cấu hình (DB, provider AI + số key, Redis) – không bao giờ in token/key.

### Các biến trong `.env`
| Biến | Ý nghĩa |
|---|---|
| `DISCORD_TOKEN` | **Bắt buộc.** Token bot (Developer Portal → Bot → Reset Token). Không chia sẻ, không đưa lên GitHub |
| `ADMIN_IDS` | ID Discord quản trị viên, cách nhau dấu phẩy |
| `DEV_GUILD_ID` | ID server để sync lệnh tức thì khi thử nghiệm; trống = sync global |
| `DATABASE_URL` | `sqlite:///data/tmns.db` (mặc định) hoặc `postgresql://user:pass@host:5432/tmns` |
| `DB_RESTORE_URL` / `DB_RESTORE_MODE` | Link tải DB lúc khởi động; `missing` = chỉ khi chưa có file, `always` = ghi đè mỗi lần |
| `GITHUB_TOKEN` | Chỉ cần nếu DB nằm trong repo GitHub private |
| `REDIS_URL` | Trống = cache bộ nhớ |
| `AI_PROVIDERS` | Thứ tự dự phòng giữa các provider; provider chưa có key tự bị bỏ qua |
| `GEMINI_API_KEYS` | Key Gemini (aistudio.google.com/apikey); nhiều key cách nhau dấu phẩy |
| `GEMINI_MODEL` | Một hoặc nhiều model cách nhau dấu phẩy (xem danh sách tại ai.google.dev/gemini-api/docs/models) |
| `GEMINI_THINKING_LEVEL` | `low` / `medium` / `high` / `xhigh`; trống = mặc định của Google |
| `OPENAI_*`, `DEEPSEEK_*` | Key và model của từng provider |
| `CUSTOM_BASE_URL`, `CUSTOM_API_KEYS`, `CUSTOM_MODEL` | Provider tuỳ chỉnh (API tương thích OpenAI) |
| `AI_ROLE_PROVIDER` | Gán vai trò AI cho provider ưu tiên, ví dụ `narrative=gemini,npc=deepseek` |
| `AI_ALLOW_MOCK` | `true` = cho phép AI giả lập; trống = chỉ bật khi không có key nào |
| `STARTER_LINH_THACH`, `MIN_TURNS_FOR_REWARD`, `DAILY_REWARD_CAP` | Kinh tế Ngoại Giới |
| `LOG_LEVEL` | `DEBUG` / `INFO` / `WARNING` / `ERROR` |

## Lưu dữ liệu bằng file DB (SQLite) – v2
Không cần Postgres. Toàn bộ dữ liệu nằm trong `data/tmns.db`; file này được tạo tự động và có thể sao lưu / chuyển máy như một file bình thường.

| Việc cần làm | Cách làm |
|---|---|
| Sao lưu | `/admin backup` → bot gửi file `tmns_….db.gz` ngay trong Discord (lớn quá thì lưu ở `backups/`) |
| Nạp DB từ file | `/admin db_nap file:<đính kèm .db / .db.gz / .zip>` → xem thống kê, chạy lại với `xac_nhan:True` để ghi đè |
| Nạp DB từ link | `/admin db_tai link:<Google Drive / GitHub / link trực tiếp>` (cũng cần `xac_nhan:True`) |
| Tự nạp khi khởi động | đặt `DB_RESTORE_URL=<link>`; mặc định chỉ tải khi chưa có `data/tmns.db` |

* Link Google Drive phải chia sẻ **"Bất kỳ ai có đường liên kết"**; link GitHub dạng `…/blob/main/tmns.db` được tự đổi sang raw. Repo private: đặt `GITHUB_TOKEN`.
* Trước mỗi lần ghi đè, DB đang chạy được lưu vào `backups/`. File nạp vào được kiểm tra (đúng là SQLite, `integrity_check`, đúng DB của bot) trước khi dùng.
* Cả ba lệnh chỉ dành cho `ADMIN_IDS`. Đừng đưa file DB lên repo công khai: trong đó có dữ liệu người chơi.
* Chỉ chạy **một** tiến trình bot cho mỗi file DB.

* Chưa có API key AI → bot dùng **provider giả lập offline** (chỉ để dev/test). Có key → mock tự tắt (trừ khi `AI_ALLOW_MOCK=true`).
* Đặt `DEV_GUILD_ID` để lệnh xuất hiện ngay trong server thử nghiệm.
* Người chơi mới tự nhận `STARTER_LINH_THACH` (đúng 1 lần, idempotent).

## Kiểm thử
```bash
python -m unittest discover -s tests -t .                 # toàn bộ test (không cần mạng/Discord; gồm backend SQLite)
python -m unittest tests.test_wallet_db   # test ví với SQLite tạm; thêm TEST_DATABASE_URL=postgresql://... để chạy trên PostgreSQL thật
python scripts/simulate_offline.py [world_key] [số_lượt]  # mô phỏng nhiều lượt không cần Discord/DB
```

## Kiến trúc (khớp tài liệu gốc)
| Thư mục | Vai trò |
|---|---|
| `worlds/shared` | `WorldProfile`, `WorldAdapter`, **World Registry**, **Compatibility Engine**, ID vật phẩm có namespace, đồng bộ DB |
| `worlds/<world>/profile.py` | 9 thế giới: mortal, wuxia, cultivation, magic, fantasy, apocalypse, primordial, mythology, multiverse (thêm thế giới = thêm một gói, registry tự phát hiện) |
| `economy` | Linh Thạch chuẩn hoá (Hạ phẩm = 1), bảng giá + độ khó, **WalletService** (reserve → commit/rollback, idempotency), thưởng chống farm |
| `simulation` | **Time Engine** duy nhất, Validator, Resolver, World Event Engine, **Simulation Engine** |
| `ai` | API Manager: nhiều key, fallback, retry, rate limit, circuit breaker, token/cost tracking, health check; provider OpenAI-compat / Gemini / Mock |
| `narrative` `npc` `memory` `fate` | Narrative Director, NPC Brain, Memory Keeper (duy nhất), Fate Weaver + Causality Engine |
| `inheritance` `reincarnation`* | Kho Ngoại Giới, Legacy Extraction, thu hồi đúng một lần, Inheritance Loadout (*các hình thức chuyển thế nằm trong `simulation/engine.py`) |
| `cogs` `ui` `bot` | Lệnh Discord, embed/view dùng chung, composition root |
| `database` | `schema.sql` (toàn bộ bảng theo tài liệu), backend SQLite (`sqlite_db.py`, dịch SQL tự động) hoặc asyncpg/PostgreSQL, nạp/xuất DB (`dbsync.py`), cache Redis/bộ nhớ |

### Các quy tắc đã khóa – được thực thi ở đâu
* **Linh Thạch chỉ là tài nguyên Ngoại Giới**: ví ở `player_wallets`; tiền trong thế giới nằm ở `characters.wealth` theo `WorldProfile.currencies`. "Linh Thạch" của Tu Tiên Giới là tiền nội bộ riêng.
* **Không trừ tiền hai lần**: `idempotency_key UNIQUE`; `commit` chạy **cùng transaction** với việc tạo nhân sinh; bấm xác nhận lại trả nhân sinh cũ; giữ chỗ mồ côi được nhả khi khởi động.
* **AI chỉ đề xuất**: `ProposalValidator` cắt/bác bỏ (tiền tệ lạ, vật phẩm sai loại/quá phẩm, chỉ số bẩm sinh, thời gian vô lý, NPC không tồn tại, tiến cảnh giới ở thế giới không có sức mạnh…); xúc xắc (đột phá, nguy hiểm, tuổi thọ) do `Resolver` tung; mọi ghi DB nằm trong transaction của engine. Lỗi AI ⇒ lượt không được tính, không mất dữ liệu.
* **Vật phẩm có nguồn gốc thế giới**: ID dạng `cultivation:sword_001` / `wuxia:sword_001`.
* **Compatibility Engine**: Full / Partial / Chỉ tri thức / Chỉ ký ức / Không dùng được. Ví dụ: công pháp Đế phẩm vào Phàm Nhân Giới chỉ còn là tri thức; thể chất/huyết mạch vào phàm tục chỉ còn ký ức; tiền tệ không bao giờ xuyên thế giới.
* **Thu hồi di sản đúng một lần**: `UPDATE … WHERE status='available' RETURNING` + `UNIQUE(lifetime_id, source_uid)`; vật phẩm hủy/mất không thu hồi được; vật mang từ Ngoại Giới vào được trả lại hoặc đánh dấu thất lạc (không nhân bản).
* **Chống farm Linh Thạch**: cần ≥ `MIN_TURNS_FOR_REWARD` lượt, ≥ 5 phút tương tác thực, thưởng ≤ 60% chi phí × chất lượng, trần `DAILY_REWARD_CAP`/24h.

## Emoji pixel-art
38 emoji (PNG 128×128, nền trong suốt) cho mọi tính năng và 9 thế giới nằm ở `assets/emojis/` – xem `preview.png` (nền tối + nền sáng).
Nguồn là bảng ảnh `assets/source/emoji_sheet.png`; cắt lại bằng `python scripts/slice_emoji_sheet.py [bảng_mới.png]` (cần Pillow, numpy, scipy; thứ tự ô = danh sách `KEYS` trong script).
* Khi khởi động, bot tự tải những emoji còn thiếu lên làm **Application Emojis** (dùng được ở mọi server bot có mặt) và dùng trong embed; chưa tải được thì quay về emoji Unicode.
* Tải thủ công: `python scripts/upload_emojis.py`. Muốn **đổi hình** một emoji đã tải: xoá emoji cũ trong Developer Portal → Emojis rồi khởi động lại bot (bot chỉ tải cái còn thiếu).
* Thêm tính năng mới: thêm một ô vào bảng + một dòng vào `KEYS` và `FALLBACK` (`ui/icons.py`). Bản vẽ bằng code cũ còn ở `scripts/legacy_generate_emojis.py` (xuất ra `assets/emojis_procedural/`).

## Lệnh
Discord không cho gọi nhóm lệnh trơn, nên lệnh "gốc" của mỗi nhóm là subcommand `tongquan`/`sodu`:

`/nhansinh batdau|tieptuc|hanhdong|trangthai|lichsu|ketthuc` · `/ngoigioi tongquan|hoso|thanh_tuu|danh_hieu` · `/linhthach sodu|lichsu|thongke` ·
`/tangkinhcac` `/congphap danhsach|thongtin|linhngo` · `/thanthong danhsach|thongtin|trangthai` · `/vanbaocac` `/phapbao danhsach|thongtin|taisan` ·
`/disan tongquan|thuhoi|lichsu` `/truyenthua tongquan|cauhinh` · `/thegioi danhsach|thongtin|ban_do|lichsu|theluc|khuvuc` ·
`/admin ai|world|economy|item|technique|event|simulation|backup|db_nap|db_tai|statistics`

`/nhansinh batdau` có tham số `luan_hoi`: ngẫu nhiên · có ký ức · có thiên phú · thời đại khác · thế giới khác · có di sản (dùng bộ truyền thừa).

## Quyết định triển khai cần biết (tài liệu gốc để mở)
* Bắt đầu nhân sinh ở 6–8 tuổi (có ký ức) thay vì từ lúc sinh, để không tốn lượt cho giai đoạn sơ sinh; chỉnh bằng `rules["start_age"]` trong profile.
* Thế giới Thần Thoại thêm bậc 0 "Phàm Thể"; Đa Nguyên có hệ "Lữ hành giả" mặc định; Hồng Hoang/Thần Thoại/Đa Nguyên có tiền tệ nội bộ tối thiểu (tài liệu chỉ nêu tài nguyên) – đều sửa được trong `profile.py`.
* Hệ số độ khó (giá, số suất truyền thừa, thưởng, rủi ro) ở `economy/pricing.py`.
* Kết thúc chủ động = kết cục "Thất bại". Chưa triển khai: nhiệm vụ Ngoại Giới, bí cảnh Ngoại Giới, Admin Dashboard web (V2.0 – có thể bổ sung vào `achievements/` và `cogs/`).
* Khi đổi nội dung một World Profile, **tăng `version`**; registry ghi cảnh báo nếu nội dung đổi mà version giữ nguyên.
* Mã chưa được chạy với Discord thật trong môi trường tạo ra gói này. Backend SQLite đã được kiểm tra bằng test + mô phỏng đầy đủ 9 thế giới (tạo nhân sinh, chơi nhiều lượt, kết thúc, di sản, nạp DB); phần PostgreSQL giữ nguyên như bản đầu. Hãy chạy thử trên server riêng trước khi mở cho người chơi.
