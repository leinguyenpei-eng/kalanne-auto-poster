# 2 VIỆC NHỜ CLAUDE LÀM — CHO AUTO-POSTER KALANNE CHẠY

NHAT chỉ cần copy từng việc gửi cho Claude. Làm xong việc 1 + việc 2 thì kênh
Telegram @kalannestudio tự đăng 5 bài/ngày, không cần ai bấm nữa.

---

## VIỆC 1 — Đưa code auto-poster lên GitHub + bật Actions

**Mục đích:** code đăng bài tự động phải nằm trên GitHub thì GitHub Actions mới
chạy được mỗi ngày.

**Code ở đâu:** toàn bộ thư mục `workspace/kalanne/auto-poster/` trên máy Luna —
gồm `content_bank.json` (275 bài), `poster.py`, `post.py`, `README.md`,
`requirements.txt`, `state.json`, `assets/logo.jpg`, `.gitignore`,
`.github/workflows/post-daily.yml`, `proverbs-sources.md`.

**Claude làm:**
1. Tìm repo GitHub đã có: Luna đã kiểm tra tài khoản GitHub `leinguyenpei-eng`
   ngày 28/11/2026 — KHÔNG thấy repo tên `kalanne-auto-poster` (tìm thẳng cũng
   404). Nếu NHAT đã tạo repo tên khác thì dùng link repo NHAT gửi. Nếu chưa có
   repo nào thì TẠO MỚI: tên `kalanne-auto-poster`, public, branch `main`.
2. Upload toàn bộ thư mục `auto-poster/` ở trên lên gốc (root) của repo, giữ
   nguyên cấu trúc thư mục (đặc biệt `.github/workflows/post-daily.yml` phải nằm
   đúng chỗ thì Actions mới thấy).
3. Kiểm tra Secrets của repo (Settings → Secrets and variables → Actions) phải
   có đủ 2 cái: `TELEGRAM_BOT_TOKEN` và `TELEGRAM_CHANNEL` = `@kalannestudio`.
   NHAT nói token Telegram đã có trong repo rồi — Claude chỉ kiểm tra TÊN secret
   có hay không, KHÔNG được hỏi NHAT gửi giá trị token qua chat, KHÔNG được ghi
   giá trị token vào file hay tin nhắn.
4. Bật GitHub Actions cho repo (Settings → Actions → General → cho phép chạy).
5. Chạy thử: mở Actions → workflow "Post daily" → Run workflow 1 lần, xem chạy
   xanh hay đỏ. Nếu đỏ thì đọc log lỗi và sửa.

**Xong khi nào:** repo có đủ file + workflow chạy xanh + 1 bài test hiện lên
kênh Telegram @kalannestudio.

**Cần NHAT đưa:** link repo (nếu đã tạo rồi) — hoặc cho Claude tự tạo repo mới.

**Lưu ý:** Facebook CHƯA có token nên code sẽ tự bỏ qua Facebook, chỉ đăng
Telegram. Sau này có token Facebook Page thì thêm 2 secrets nữa
(`FACEBOOK_PAGE_ID`, `FACEBOOK_PAGE_ACCESS_TOKEN`) rồi bật lại — không cần sửa code.

---

## VIỆC 2 — Thêm bot Telegram làm admin của kênh @kalannestudio

**Mục đích:** bot phải là admin thì mới đăng bài lên kênh được. Kênh hiện chỉ có
1 admin (là NHAT) — sau việc này phải thành 2.

**Claude làm (hướng dẫn + kiểm tra):**
1. Hỏi NHAT tên bot là gì (dạng `@ten_bot` — bot NHAT tạo qua @BotFather, token
   của nó nằm trong secret `TELEGRAM_BOT_TOKEN` của repo). Luna KHÔNG biết tên
   bot — NHAT phải cho biết.
2. NHAT tự bấm trên điện thoại (30 giây, Claude không bấm hộ được vì kênh thuộc
   tài khoản Telegram của NHAT): mở Telegram → kênh **Kalanne by Le**
   (@kalannestudio, https://t.me/kalannestudio) → bấm tên kênh → **Channel
   Settings** → **Administrators** → **Add Admin** → tìm tên bot → thêm →
   bật quyền **Post Messages** → Save.
3. Claude kiểm tra lại: mở lại Administrators, bot phải có trong danh sách, số
   admin từ 1 thành 2.

**Xong khi nào:** bot có tên trong Administrators của kênh + có quyền Post
Messages. Bài test ở Việc 1 hiện lên kênh là bằng chứng cuối.

**Cần NHAT đưa:** tên bot (`@...`). Và NHAT tự bấm bước 2 trên điện thoại của mình.

---

## Thứ tự làm

Việc 1 trước (đưa code lên GitHub), việc 2 song song (thêm bot làm admin).
Cả 2 xong → chạy thử 1 bài → kênh bắt đầu tự đăng 5 bài/ngày theo lịch
(08:00, 10:30, 13:00, 15:30, 17:30 giờ Chicago).
