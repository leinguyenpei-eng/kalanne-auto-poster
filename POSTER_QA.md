# POSTER QA — giọng văn 215 poster eligible (local, 2026-12-13)

Phương pháp: import `post.py` từ thư mục build, chạy `validate_content_bank` + `compose_book_message` (kèm thử slot 1/3/4/5) trên `/tmp/content_bank_real.json` (275 item), rồi quét body thật trong caption đã compose (giữa heading tên sách và footer `Read:`). Chỉ QA, không sửa `post.py`/bank, không đăng thật.

## Số liệu tổng

- Eligible: **215/275**. Loại: 48 `not_a_registry_book`, 7 held `the-winning-illusion`, 5 held `cracking-the-baccarat-code`. Audit failures: **0**.
- 16 sách active; nhiều nhất The Mindset You Inherited (31), Think Like a Stoic, Live Like One (28), The Resilience Equation (21), When Love Becomes Chains (20), The Geyser Effect (20).
- Body: ngắn nhất 103 ký tự, trung vị 204, dài nhất 404. Caption: 304–597/600 ký tự. **Không item nào body <40 ký tự.**
- **Không câu cụt do trim:** 0 caption chứa `…` cắt giữa câu (kể cả slot 4 story; dài nhất k002 = 597). Mọi body kết bằng `.` (54) hoặc `”` (161, chủ yếu câu tục ngữ đóng ngoặc — xem mục trình bày). Không body bắt đầu chữ thường, không dấu câu lệch khoảng trắng, không ngoặc/ngoặc kép mất cân bằng.
- **Không trùng body:** hash body chuẩn hoá (bỏ dấu câu, thường hoá) — 0 cặp trùng, kể cả khác sách; 0 cặp cùng sách trùng câu mở (>25 ký tự). Gần-trùng nằm ở câu đuôi mẫu, xem dưới.
- **Tên sách lặp:** tối đa 2 lần/caption (heading + 1 lần trong body ở k014 Borrowed Death, dạng cụm thường “one borrowed death”); 214 item chỉ 1 lần (heading). **0 item >2 lần** — parenthetical `(Tên sách)` trong bank đã được compose gỡ.

## Đạt — không phải bán hàng cứng

- Không giá/khuyến mãi/checkout/discount/order-mua: 0 item. `buy/order` chỉ xuất hiện 3 lần và đều là thành ngữ/nội dung, không phải kêu mua: k124 “Buy time honestly”, k239 tục ngữ “Sell the faraway brother, buy the neighbour near”, k084 “Recovery has an order” (thứ tự).
- `$` chỉ 1 item: k120 “$1 a day at 5% becomes $1,577.50 in 30 years — the SEC's own example” (ví dụ bài học, không phải giá sách). `%` còn ở k123 “Practice is only about 12% of the difference” (nội dung nghiên cứu). Giữ cả hai.
- Không dấu chấm than nào trong 215 body; giọng nhìn chung điềm, hợp thương hiệu.

## Không đạt giọng văn — vấn đề hệ thống: câu mẫu “What you get:”

Đây là lỗi giọng chính, không phải lỗi từng item:

- **199/215 body (92,6%) chứa câu “What you get: …”** — câu chào hàng kiểu trang bán sách, lặp nguyên văn theo từng sách: The Mindset You Inherited 30 lần cùng một đuôi, Think Like a Stoic 25, When Love Becomes Chains 17, The Geyser Effect 17, The Resilience Equation 16, Quietly Rich 10, The Woman He Cannot Possess 9, Burned Out and Still Standing 9, Hired by Friday 8, In Sync With Yourself 6, The Three Non-Negotiables 6, Metabolic Sabotage 5, The Time You Actually Control 5, The No You Keep 4, Borrowed Death 3 (cộng các biến thể “Read the article first” bên dưới). Đăng 3 poster/ngày thì người đọc sẽ thấy cùng một câu đuôi của một sách quay lại liên tục — cảm giác quảng cáo, trái giọng “thư viện sau bài hát”.
- 70/199 câu đuôi còn liệt kê tính năng bán hàng (“with worksheets”, “with a toolkit”, “14-day workbook”, “guide”, “novel”): k016–k021, k027, k051, k056, k059–k060, k084–k092, k099–k101, k118, k123 và phần lớn các item tục ngữ k162+.
- **Sửa bằng dữ liệu sẵn (không bịa chữ): cắt trọn câu “What you get: …”** khỏi body khi compose (cùng cơ chế `_clean_book_body` đã cắt câu giá) hoặc sửa bank. Phần còn lại đứng được: sau khi cắt, body trung vị còn 111 ký tự, chỉ 1 item <40 (k097 “Stop reacting. Start choosing.” = 30) và 40 item <80 — các item này vẫn là poster ngắn trọn nghĩa (heading + 1–2 câu + tục ngữ), không cần loại. 7 item mỏng nhất sau cắt để agent chính cân nhắc giữ-ngắn hay loại: k097 (30), k080 (44), k015 (45), k072 (46), k079 (47), k063 (48), k029 (49).
- 16 item story không có “What you get:” (k002, k007, k008, k010, k012, k014, k016, k019, k020, k026, k028, k034, k067, k093, k096, k109) là mẫu giọng đúng — nhưng cả 16 đều kết bằng CTA chung **“Share this with a friend.”** Đề xuất cắt câu CTA này; phần còn lại trọn vẹn. 10 item trong số đó có “This book …” — giữ, tự nhiên.

## Item cụ thể cần sửa (cắt câu, không viết lại)

1. **“Read the article first … Read the article.” — 18 item:** k050, k051, k052, k053, k054, k056, k057, k058, k059, k117, k118, k119, k120, k121, k123, k124, k125, k126. Body vừa bảo “đọc bài viết trước” trong câu What-you-get, vừa kết “Read the article.” — hai CTA chồng nhau và “the article” không trỏ tới link riêng nào trong caption (footer là trang sách). Cắt cả hai câu; phần bài học/tục ngữ còn lại đứng được (vd k120 còn ví dụ $1/ngày + tục ngữ “Góp gió thành bão”).
2. **Lặp câu trong cùng body — 3 item:** k054 lặp nguyên hai câu mở (“Some things are in your control. Most are not.” ×2) trông như lỗi nhân đôi dữ liệu — cắt lần lặp thứ hai. k014 (“A death cannot be cancelled.” đầu + cuối) và k096 (“You cannot control all your time.” đầu + gần cuối) đọc như điệp khúc có chủ ý — giữ được, hoặc cắt lần sau nếu muốn gọn; không bắt buộc.
3. **“six-figure business” — 6 item:** k021, k090, k091, k092, k191, k235. Bốn item đầu có câu đỡ “No income promised.”; **k191 và k235 không có** — hứa hẹn thu nhập đứng một mình. Cắt câu What-you-get (mục trên) là hết; nếu không cắt hệ thống thì ít nhất loại/sửa k191, k235.
4. **Trình bày tục ngữ — 156 item** có nhãn `Vietnamese proverb: “…”` nằm inline cuối body và **không có dấu chấm sau ngoặc đóng** (161 body kết bằng `”`). Nhất quán trong nội bộ nhưng khác 54 body kết bằng `.`. Đề xuất compose thêm `.` sau câu tục ngữ, hoặc để nguyên — quyết định trình bày, không phải lỗi nội dung. Chính tả Anh-Anh (neighbour k239, honoured k194, cancelled k014/k015/k081–k083) nhất quán, giữ.

## Đề xuất loại item

- **Không item nào bắt buộc loại vì giọng/cụt/trùng** nếu áp hai cắt hệ thống: (a) câu “What you get: …”, (b) “Read the article first/Read the article.” và “Share this with a friend.”
- Nếu **không** cắt hệ thống, cân nhắc loại trước: **k191, k235** (six-figure không câu đỡ) và **k054** (nhân đôi câu mở) — hoặc sửa tay 3 item này trong bank bằng cách cắt câu như trên.
- 7 item mỏng sau cắt (k097, k080, k015, k072, k079, k063, k029) là ứng viên loại *tuỳ chọn* nếu agent chính đặt ngưỡng body tối thiểu; theo QA này chúng vẫn trọn nghĩa, giữ được.
