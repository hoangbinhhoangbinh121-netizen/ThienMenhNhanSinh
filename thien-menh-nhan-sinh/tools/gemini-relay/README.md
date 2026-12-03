# gemini-relay

Relay Gemini API chạy trên Vercel, ghim vùng Singapore (sin1).

1. Đẩy thư mục này lên một repo GitHub (private cũng được).
2. Vercel → Add New → Project → import repo → Deploy (không cần cấu hình gì thêm).
3. Lấy domain, ví dụ https://ten-project.vercel.app
4. Trong .env của bot đặt:
   GEMINI_BASE_URL=https://ten-project.vercel.app/v1beta
5. Restart bot.
