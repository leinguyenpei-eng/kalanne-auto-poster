# HOOK QA — kalanne-auto-poster-combine (local, 2026-12-13)

Phạm vi: 79 songs trong `video_bank.json` — 75 có hook (gồm 1 bài disabled: When You Win the Lottery, hold `lottery_theme`), 4 enabled thiếu hook. Chỉ QA, không sửa `video_bank.json`/`post.py`.

## Kết luận nhanh

- **Nguyên văn: 75/75 hook khớp chính xác từng ký tự** với một dòng trọn vẹn trong file `hook_source` (đường dẫn hiện tại trong bank là `evidence/lyrics/…` tương đối thư mục build; đã đối chiếu 75 file này giống hệt bản `your_files/…` cùng tên). Không hook nào sai chính tả so với nguồn — mọi dấu câu/chữ thường lạ đều là nguyên văn file lyric, không tự sửa.
- **Không file lyric nào ghi nhãn chorus/verse/điệp khúc** (0/75). “Điệp khúc” ở đây suy từ khối dòng lặp lại nguyên văn trong file; cột “Lặp” là số lần dòng hook xuất hiện.
- **Đề xuất đổi 18/75** — chỉ khi hook hiện tại nằm ngoài khối lặp (hoặc cụt/trùng tên bài) và câu thay thế nguyên văn nằm trong khối lặp rõ ràng. 57 giữ.
- **Ngoặc kép:** `compose_music_message`/`compose_book_reel_message` bọc hook bằng `“…”` qua `_quoted_hook` (trừ khi hook đã bắt đầu bằng `“` hoặc `"`). **0/75 hook tự chứa ngoặc kép đôi** (`"`/`“`/`”`) nên không có cảnh `“…”…”` lồng nhau. 15 hook chứa dấu nháy đơn/apostrophe (`'`/`’`, vd `I'm`, `'Cause`) — đó là chính tả lyric, bọc ngoài vẫn đọc ổn, không cần đổi. Câu đề xuất mới cũng không chứa ngoặc kép đôi.
- Lưu ý trình bày còn lại (giữ nguyên văn, không đề xuất đổi): 5 hook kết bằng `...`/`…` (Đợi Tâm Bình, Giao thiệp với đời, Vùng An Toàn Đau Đổ, Cấp Độ Năm, The Art of Loving — Hoa Sen đã đề xuất đổi), 1 hook kết bằng dấu phẩy (Silver Windowpane), 1 hook bắt đầu “But” (Static on the Line). Trong `“…”` chúng hơi cụt nhưng là nguyên văn và không có câu điệp khúc rõ hơn.
- 5 hook trùng nguyên tên bài (Hai Đời Lệch Nhau, Yêu Em Trước Đã, Ocean on Hold, Same Mug on the Shelf, Im lặng, rồi thôi): caption sẽ có tên bài hai dòng liên tiếp. Giữ 4 bài vì đó là câu điệp khúc lặp nhiều nhất; riêng Same Mug đề xuất đổi vì có câu lặp 11x thay thế.

## Bảng 75 hook

| # | Bài | id | Hook (cũ → mới nếu đổi) | Lặp | Nguyên văn | Quyết định | Lý do |
|---|---|---|---|---|---|---|---|
| 1 | Clock Out For Me | `sdaWGABHBMU` | ~~Clock in, get paid!~~ → Clock in for the money, clock out for me! | 1x | ✓ | ĐỔI | hook hiện tại là câu mở 1x; câu thay thế là đầu khối điệp khúc lặp 3x, chứa tên bài |
| 2 | Có Lẽ Không Đủ Yêu | `Frx9fPh5xNw` | Có lẽ không đủ yêu, nên anh mới dễ dàng bị cám dỗ | 2x | ✓ | Giữ | nguyên văn, trong khối lặp 2x (điệp khúc ngầm) |
| 3 | Here and Now | `5DUbayOJBYI` | ~~And that is where the anxiety begins~~ → Right here, right now, just be | 1x | ✓ | ĐỔI | hook hiện tại bắt đầu bằng “And”, thuộc verse 1x; câu thay thế trong khối lặp 2x, chứa tên bài |
| 4 | Sự Thật Khi Chẳng Có Gì | `dTuuj15SQeQ` | ~~Anh đi qua phố xá khi trong tay chưa có gì~~ → Không lợi ích đứng giữa — ta mới thấy lòng người! | 1x | ✓ | ĐỔI | hook hiện tại là câu mở 1x; câu thay thế là luận điểm của khối lặp 2x |
| 5 | Tỉnh Mộng | `NNgg44V2ErE` | Sự thay đổi của anh, làm em giật mình tỉnh mộng | 2x | ✓ | Giữ | nguyên văn, trong khối lặp 2x (điệp khúc ngầm) |
| 6 | Cold Coffee | `VDGMy1yX_PQ` | My coffee's cold, my hands are too | 1x | ✓ | Giữ | 1x nhưng là hình ảnh tên bài; khối lặp toàn mảnh câu cụt, không hơn |
| 7 | Kẻ Không Cần Ồn Ào | `Sztbl59o5uU` | Có những kẻ, họ không cần ồn ào. | 1x | ✓ | Giữ | không có khối lặp; câu mở là luận điểm tên bài |
| 8 | Hai Đời Lệch Nhau | `6qc2OH_-rAE` | Hai đời lệch nhau | 6x | ✓ | Giữ | nguyên văn, trong khối lặp 6x (điệp khúc ngầm) |
| 9 | Mưa Trên Mái Tôn | `NEJ2aRRskDo` | ~~Mùi mưa còn vương trên tóc~~ → Mưa rơi trên mái tôn | 1x | ✓ | ĐỔI | hook hiện tại 1x; câu thay thế là tên bài trong khối lặp 3x |
| 10 | Way Up High | `rK8tSIPAxrQ` | Your love's got me high, looking down on the world. | 2x | ✓ | Giữ | nguyên văn, trong khối lặp 2x (điệp khúc ngầm) |
| 11 | Im Lặng Là Lời Chia Tay | `NENlia-Jh6s` | ~~Nhớ ngày đầu, điện thoại rung không nghỉ~~ → Đàn ông đôi khi không nói lời chia tay | 1x | ✓ | ĐỔI | hook hiện tại là chi tiết mở bài 1x; câu thay thế mở khối lặp 2x và sát tên bài |
| 12 | Lặng Lẽ Buông | `2_58jJMQZlU` | Lại một lần nữa, em đứng trước vực sâu | 1x | ✓ | Giữ | không có khối lặp rõ; câu mở đắt |
| 13 | Yêu Em Trước Đã | `Jg2qRmu2Jnk` | Yêu em trước đã | 11x | ✓ | Giữ | nguyên văn, trong khối lặp 11x (điệp khúc ngầm) |
| 14 | Gathering Years | `L6g5hvYqq_E` | Gathering years, one little piece at a time | 3x | ✓ | Giữ | nguyên văn, trong khối lặp 3x (điệp khúc ngầm) |
| 15 | Trạm Dừng Trưởng Thành | `1r6P4j1y0uA` | Anh có thể là trạm dừng chân, nhưng em là người lữ khách | 1x | ✓ | Giữ | không có khối lặp; câu này là luận điểm tên bài |
| 16 | Fouquet and Galileo | `opn79chUljs` | He built a palace, he threw a giant ball | 1x | ✓ | Giữ | không có khối lặp; câu mở kể chuyện rõ nhất |
| 17 | Ocean on Hold | `zq5lPT4Z5OE` | Ocean on hold | 3x | ✓ | Giữ | nguyên văn, trong khối lặp 3x (điệp khúc ngầm) |
| 18 | Almost Married | `ITOPtf5RBoM` | The coffee’s cold, the sun is hitting the porch | 1x | ✓ | Giữ | 1x câu mở hình ảnh đắt; khối lặp không có câu tên bài rõ hơn |
| 19 | Hoa Sen Giữa Trời Mây | `E6DjlLurbrI` | ~~Có những ngày ta nhận ra...~~ → Thanh lọc năng lượng, trả lại bình an. | 1x | ✓ | ĐỔI | hook hiện tại mơ hồ, kết bằng “...”; câu thay thế là câu trọn trong khối lặp 3x |
| 20 | Đợi Tâm Bình | `EH-884XE3Bs` | Đợi tâm bình để nhận biết sâu sâu... | 2x | ✓ | Giữ | nguyên văn, trong khối lặp 2x (điệp khúc ngầm) |
| 21 | Tiền ở đâu Tâm ở đó | `p0KSLFLflGQ` | ~~Rằng tiền để ở đâu, thì tâm trí đặt ở đó.~~ → Tiền để ở đâu, thì tâm anh ở đó! | 1x | ✓ | ĐỔI | hook hiện tại là biến thể 1x; câu thay thế là câu tên bài trong khối lặp 2x |
| 22 | Still The Same Pull | `L34NBIgaf04` | ~~pulled by the same ground~~ → Still the same pull | 2x | ✓ | ĐỔI | hook hiện tại viết thường, là mảnh câu; câu thay thế là tên bài lặp 6x (+6x biến thể thường) |
| 23 | Motivation | `zxCy_zzeUCY` | ~~Motivation goes~~ → Discipline stays | 7x | ✓ | ĐỔI | “Motivation goes” đứng một mình cụt nghĩa; câu đối của điệp khúc lặp 7x đứng được một mình và là luận điểm |
| 24 | Cảm thông | `6iH08IaFcoE` | Một cái ôm siết chặt, một ánh mắt cảm thông đúng lúc | 2x | ✓ | Giữ | nguyên văn, trong khối lặp 2x (điệp khúc ngầm) |
| 25 | Khi cuộc đời muốn ta lớn | `pbzJeYw4DNQ` | ~~Khi cuộc sống muốn đổi thay một người từ trong sâu thẳm~~ → Khi cuộc đời muốn ta lớn lên | 1x | ✓ | ĐỔI | hook hiện tại 1x, dài; câu thay thế là câu tên bài mở khối lặp 2x |
| 26 | Sau cơn mưa | `f_cvxRbqmM8` | ~~Chiều ngả nghiêng vệt nắng cuối đường~~ → Vì sau cơn mưa trời lại sáng tươi! | 1x | ✓ | ĐỔI | hook hiện tại là cảnh mở 1x; câu thay thế là câu tên bài trong khối lặp 2x |
| 27 | Tên cũ | `32rbcUnJejk` | ~~Tôi gỡ tóc ra khỏi móc cũ~~ → Tôi bỏ lại tên cũ | 1x | ✓ | ĐỔI | hook hiện tại là chi tiết mở 1x; câu thay thế lặp 12x, chứa tên bài |
| 28 | Sáu Tháng Đã Tái Sinh | `ReV276Sav30` | ~~Có bao giờ ta tự hỏi giữa những ngày dài vội vã~~ → Sáu tháng lột xác toàn diện, đổi lấy một đời tự do! | 1x | ✓ | ĐỔI | hook hiện tại là câu hỏi chung 1x; câu thay thế chốt khối lặp 2x |
| 29 | Giao thiệp với đời | `LAGjeauHwtg` | Giao thiệp với đời, tâm thế thản nhiên... | 1x | ✓ | Giữ | không có khối lặp; câu chốt tên bài (dấu … nguyên văn) |
| 30 | Đá ngầm | `5JCGSrU2i88` | Vĩnh viễn như đá ngầm, mặc gió dập mưa sa | 2x | ✓ | Giữ | nguyên văn, trong khối lặp 2x (điệp khúc ngầm) |
| 31 | Em Vẫn Ổn | `ICOQrw_27gE` | ~~Lại một buổi sáng em thức dậy một mình~~ → Em vẫn ổn — dù đêm qua em đã khóc một mình | 1x | ✓ | ĐỔI | hook hiện tại là câu mở 1x; câu thay thế mở khối lặp 3x, đắt nhất bài |
| 32 | Thứ Tha | `15HOT6EBmjU` | Ta đi qua những ngày mưa bão | 1x | ✓ | Giữ | không có khối lặp rõ; câu mở giữ |
| 33 | The Quiet Way He Loves Her | `yKLo-pjcgPw` | Yeah, I need the quiet way he loves her | 3x | ✓ | Giữ | nguyên văn, trong khối lặp 3x (điệp khúc ngầm) |
| 34 | Silver Windowpane | `RkK6TcFc2Qg` | Listen to the silver on the windowpane, | 1x | ✓ | Giữ | không có khối lặp; hình ảnh tên bài — lưu ý kết bằng dấu phẩy nguyên văn, trong ngoặc kép sẽ hơi cụt |
| 35 | Out of Your Control | `SqcclmVafwU` | Yeah, I'm out of your control. | 4x | ✓ | Giữ | nguyên văn, trong khối lặp 4x (điệp khúc ngầm) |
| 36 | Smart Talk | `8W0W4y54Uis` | The world outside is turning the volume too high | 1x | ✓ | Giữ | không có khối lặp; câu mở giữ |
| 37 | The Art of Less | `S7obRFSsrwU` | Cause the less you hold, the higher you fly | 2x | ✓ | Giữ | nguyên văn, trong khối lặp 2x (điệp khúc ngầm) |
| 38 | Tiny Stone | `abDYWVpu1mU` | I'm just a tiny stone beside your way | 1x | ✓ | Giữ | không có khối lặp; câu tên bài giữ |
| 39 | Static on the Line | `UkGZOv47NVg` | But it's static on the line | 1x | ✓ | Giữ | bắt đầu bằng “But” nhưng là câu tên bài; câu lặp duy nhất không hơn |
| 40 | Vùng An Toàn Đau Đổ | `_W8u2n7v0pk` | Biết là đau... sao vẫn không thể buông? | 1x | ✓ | Giữ | câu hỏi mở đắt; khối lặp không rõ hơn hẳn |
| 41 | Cấp Độ Năm | `H8zosRjbcb8` | Có bao giờ em tự hỏi giữa dòng người xuôi ngược… | 1x | ✓ | Giữ | câu hỏi mở; khối lặp không có câu đứng một mình tốt hơn |
| 42 | The Art of Loving | `A8lHCanuhSw` | Let the art of loving grow inside... | 1x | ✓ | Giữ | câu chốt tên bài; câu luận điểm trong khối lặp chứa ngoặc kép thẳng, sẽ xung đột bọc “…” |
| 43 | When You Win the Lottery | `T3ZmCU38Kjk` | Six golden numbers, glowing on the screen | 1x | ✓ | Giữ | câu mở hình ảnh rõ (bài đang disabled/hold lottery_theme) |
| 44 | Same Person | `VRnqrBImyrs` | I'm still the same person in the same car | 1x | ✓ | Giữ | câu tên bài, đứng một mình tốt |
| 45 | Stepping Off the Board | `Qlf9hzaJ1nI` | Baby, I’m stepping off the board. | 2x | ✓ | Giữ | nguyên văn, trong khối lặp 2x (điệp khúc ngầm) |
| 46 | The Blueprint | `lFattAmo6Zs` | The blueprint is ready, don't fall behind. | 2x | ✓ | Giữ | nguyên văn, trong khối lặp 2x (điệp khúc ngầm) |
| 47 | Hold Your Shadow | `IamMe8RTjkM` | I hold your shadow | 8x | ✓ | Giữ | nguyên văn, trong khối lặp 8x (điệp khúc ngầm) |
| 49 | Lối Đi Nào Cho Anh | `r0zd_RVlUR8` | Ngày anh đi, anh chọn rời đi rất vội | 2x | ✓ | Giữ | nguyên văn, trong khối lặp 2x (điệp khúc ngầm) |
| 50 | Carry What We Were | `7D-q2zUI51I` | I can carry what we were | 3x | ✓ | Giữ | nguyên văn, trong khối lặp 3x (điệp khúc ngầm) |
| 52 | One Percent Better | `PKiNn2X-pWE` | One percent better, is the only way. | 2x | ✓ | Giữ | nguyên văn, trong khối lặp 2x (điệp khúc ngầm) |
| 53 | Choose | `pc81WzJTCeM` | I choose the quiet | 7x | ✓ | Giữ | nguyên văn, trong khối lặp 7x (điệp khúc ngầm) |
| 54 | Golden No-Throne | `6bzDt2ZRPw4` | From the adversity, I built a golden throne | 1x | ✓ | Giữ | không có khối lặp; câu luận điểm giữ |
| 55 | Maybe It's Okay | `3hVDvUABHvk` | Maybe it's okay to just sit here | 2x | ✓ | Giữ | nguyên văn, trong khối lặp 2x (điệp khúc ngầm) |
| 56 | Paper Cup Heart | `3vXCawACymo` | ~~In my paper cup heart~~ → First love, first flood | 1x | ✓ | ĐỔI | hook hiện tại là mảnh giới từ cụt; câu thay thế lặp 11x |
| 57 | Quietly, My Dear | `RN8cDkJ1RTY` | ~~I know the shape of your laugh~~ → I love you quietly | 1x | ✓ | ĐỔI | hook hiện tại đẹp nhưng 1x; câu thay thế lặp 12x, sát tên bài |
| 58 | Same Mug on the Shelf | `CgpWB6DNuFo` | ~~Same mug on the shelf~~ → The silence got loud | 1x | ✓ | ĐỔI | hook hiện tại trùng nguyên tên bài ở dòng trên trong caption; câu thay thế lặp 11x |
| 59 | Mạnh mẽ cô đơn | `TrVsUYAzJrk` | Ai cũng bảo tôi mạnh mẽ, và tôi cứ cười để họ tin là thế. | 1x | ✓ | Giữ | câu mở là luận điểm mạnh nhất, dù 1x |
| 60 | Your Ego Costs Too Much | `TzwwxdLhHVM` | I'm taking my heart back, 'cause your ego costs too much | 2x | ✓ | Giữ | nguyên văn, trong khối lặp 2x (điệp khúc ngầm) |
| 61 | Ai cũng mong có hạnh phúc | `iNypPZu_zEw` | Ai cũng mong có hạnh phúc, phải không anh? | 3x | ✓ | Giữ | nguyên văn, trong khối lặp 3x (điệp khúc ngầm) |
| 62 | Business Analyst | `PPjqicERwUo` | The screen is a vibrant static of numbers and lies | 1x | ✓ | Giữ | chỉ một câu lặp (“The core.”) không dùng được; câu mở giữ |
| 64 | Mưa Vệt Dài | `Wlt4VqDBhUw` | Mưa vẽ từng vệt dài trên kính | 1x | ✓ | Giữ | hình ảnh tên bài; khối lặp không rõ hơn hẳn |
| 65 | Im lặng cho đời nó êm | `q7tesqa26RI` | Chỉ cần im lặng cho đời nó êm! | 2x | ✓ | Giữ | nguyên văn, trong khối lặp 2x (điệp khúc ngầm) |
| 66 | Tạm Biệt Phiên Bản Ngây Thơ | `quZ4fmgMfGw` | Tạm biệt anh, phiên bản ngây thơ ngày xưa của em. | 1x | ✓ | Giữ | câu chốt tên bài, đắt |
| 67 | Accessible | `9A-0GtF6f5w` | You came back 'cause I was accessible! | 2x | ✓ | Giữ | nguyên văn, trong khối lặp 2x (điệp khúc ngầm) |
| 68 | Bông Hoa Nở Chậm | `q0_Q8XvlXac` | ~~Em đến rất khẽ~~ → Yêu là học cách nâng niu | 1x | ✓ | ĐỔI | hook hiện tại là câu mở 1x; câu thay thế là luận điểm lặp 3x (không lấy “Giữ em nhé” 16x vì quá ngắn/chung) |
| 70 | Chẳng Thể Là Chúng Ta | `ZLkNgqzJAx0` | Thành phố lên đèn, dòng người lướt nhanh qua kẽ tay | 1x | ✓ | Giữ | không có khối lặp; cảnh mở giữ |
| 71 | Half A Century With You | `1_J5t0JHbnk` | The greatest luck I’ve found in all my life | 1x | ✓ | Giữ | câu luận điểm giữ, dù 1x |
| 72 | Head Up, Ahh | `FCcIHYb7cIw` | Keep your head up. | 1x | ✓ | Giữ | câu tên bài, mệnh lệnh rõ |
| 73 | Im lặng, rồi thôi | `dzkkC1KJpNc` | Im lặng, rồi thôi | 12x | ✓ | Giữ | nguyên văn, trong khối lặp 12x (điệp khúc ngầm) |
| 74 | Nước chảy lá môn | `MGZjBhR03e4` | Nước chảy lá môn cứ để trôi qua đừng đem bình yên đổi lấy | 2x | ✓ | Giữ | nguyên văn, trong khối lặp 2x (điệp khúc ngầm) |
| 75 | Still Hurricane | `OCKq4qzGDzU` | A still hurricane. | 1x | ✓ | Giữ | câu tên bài chốt bài, không có khối lặp |
| 76 | Still Yours | `WKosy4VW6Gc` | 'Cause I'm still yours, if you're still mine. | 2x | ✓ | Giữ | nguyên văn, trong khối lặp 2x (điệp khúc ngầm) |
| 77 | The Mirror Inside | `PKIQWIQDXgM` | You don't need a mountain, you don't need a sign | 1x | ✓ | Giữ | câu mở luận điểm; câu khối lặp bắt đầu bằng “Because” cụt hơn |
| 78 | What Am I Applying For | `e7r8oJ7hUmo` | Tell me, what am I even applying for? | 2x | ✓ | Giữ | nguyên văn, trong khối lặp 2x (điệp khúc ngầm) |
| 79 | Yêu để buông | `0ZLGkRDSRr8` | Có ai trong số họ từng yêu ai rồi buông tay không | 1x | ✓ | Giữ | câu hỏi mở đắt; khối lặp không rõ hơn hẳn |

## 4 bài enabled thiếu hook — tìm nguồn trong ~/workspace

| Bài | id | Nguồn lyric tìm thấy | Đề xuất |
|---|---|---|---|
| Peaceful Harbor | `_uUpN0tmqRA` | `your_files/Peaceful_Harbor_lyrics.txt` (giống hệt bản trong `goals/lyric-video-queue/files/` và `lyricvid/peacefulharbor/`) | **Thêm hook** “Gentleness will always win over sharp words” — câu trong khối điệp khúc lặp 2x, trọn nghĩa. (Câu tên bài “Be a peaceful harbor, no need to carry every load” chỉ 1x ở cuối.) |
| The Quiet Master | `H8q_etQAa-o` | `goals/lyric-video-queue/files/The_Quiet_Master_lyrics.txt` (không có trong `your_files/`) | **Thêm hook** “The quietest heart is the one that's most loud.” — câu chốt khối điệp khúc lặp 2x, đắt nhất bài. |
| I Stopped Explaining Myself | `GClF40qp9Xg` | `your_files/I_Stopped_Explaining_Myself_lyric.txt` (lưu ý: `_lyric`, không phải `_lyrics`; giống hệt bản trong `goals/lyric-video-queue/files/`) | **Thêm hook** “I said what I said, and now I’m through.” — trong điệp khúc lặp 3x, trọn câu (câu tên bài “…to you,” kết bằng dấu phẩy). Giữ nguyên dấu `’` như file. |
| Calgary — Hẹn Ngày Gặp Lại | `GlsrFryRXD4` | **Không có** file lyric/timed nào trong workspace (chỉ có thumbnail; `channel-rebuild/automation/manifest.json` ghi “No local lyric/karaoke/Short files”, `chorus_cards_20.md` ghi không có timed lyric file) | **Giữ trần (bare caption)** — không bịa hook. Chỉ thêm khi Trang cấp lyric hoặc có file timed đã kiểm chứng; không lấy chữ từ nghe máy/transcript chưa xác nhận. |

Khi áp 3 hook mới: copy file nguồn vào `evidence/lyrics/` theo đúng tên trong patch dưới đây để `hook_source` trỏ vào thư mục build như 75 bài kia (hiện 3 file này chưa có trong `evidence/lyrics/`).

## Patch JSON đề xuất (agent chính áp — 18 đổi + 3 thêm)

```json
[
  {
    "id": "sdaWGABHBMU",
    "title": "Clock Out For Me",
    "hook_old": "Clock in, get paid!",
    "hook_new": "Clock in for the money, clock out for me!",
    "hook_source": "evidence/lyrics/Clock_Out_For_Me_lyrics.txt"
  },
  {
    "id": "5DUbayOJBYI",
    "title": "Here and Now",
    "hook_old": "And that is where the anxiety begins",
    "hook_new": "Right here, right now, just be",
    "hook_source": "evidence/lyrics/Here_and_Now_lyrics.txt"
  },
  {
    "id": "dTuuj15SQeQ",
    "title": "Sự Thật Khi Chẳng Có Gì",
    "hook_old": "Anh đi qua phố xá khi trong tay chưa có gì",
    "hook_new": "Không lợi ích đứng giữa — ta mới thấy lòng người!",
    "hook_source": "evidence/lyrics/Su_That_Khi_Chang_Co_Gi_lyrics.txt"
  },
  {
    "id": "NEJ2aRRskDo",
    "title": "Mưa Trên Mái Tôn",
    "hook_old": "Mùi mưa còn vương trên tóc",
    "hook_new": "Mưa rơi trên mái tôn",
    "hook_source": "evidence/lyrics/Mua_Tren_Mai_Ton_lyrics.txt"
  },
  {
    "id": "NENlia-Jh6s",
    "title": "Im Lặng Là Lời Chia Tay",
    "hook_old": "Nhớ ngày đầu, điện thoại rung không nghỉ",
    "hook_new": "Đàn ông đôi khi không nói lời chia tay",
    "hook_source": "evidence/lyrics/Im_Lang_La_Loi_Chia_Tay_lyrics.txt"
  },
  {
    "id": "E6DjlLurbrI",
    "title": "Hoa Sen Giữa Trời Mây",
    "hook_old": "Có những ngày ta nhận ra...",
    "hook_new": "Thanh lọc năng lượng, trả lại bình an.",
    "hook_source": "evidence/lyrics/Hoa_Sen_Giua_Troi_May_lyrics.txt"
  },
  {
    "id": "p0KSLFLflGQ",
    "title": "Tiền ở đâu Tâm ở đó",
    "hook_old": "Rằng tiền để ở đâu, thì tâm trí đặt ở đó.",
    "hook_new": "Tiền để ở đâu, thì tâm anh ở đó!",
    "hook_source": "evidence/lyrics/Tien_O_Dau_Tam_O_Do_lyrics.txt"
  },
  {
    "id": "L34NBIgaf04",
    "title": "Still The Same Pull",
    "hook_old": "pulled by the same ground",
    "hook_new": "Still the same pull",
    "hook_source": "evidence/lyrics/Still_The_Same_Pull_lyrics.txt"
  },
  {
    "id": "zxCy_zzeUCY",
    "title": "Motivation",
    "hook_old": "Motivation goes",
    "hook_new": "Discipline stays",
    "hook_source": "evidence/lyrics/Motivation_lyrics.txt"
  },
  {
    "id": "pbzJeYw4DNQ",
    "title": "Khi cuộc đời muốn ta lớn",
    "hook_old": "Khi cuộc sống muốn đổi thay một người từ trong sâu thẳm",
    "hook_new": "Khi cuộc đời muốn ta lớn lên",
    "hook_source": "evidence/lyrics/Khi_Cuoc_Doi_Muon_Ta_Lon_lyrics.txt"
  },
  {
    "id": "f_cvxRbqmM8",
    "title": "Sau cơn mưa",
    "hook_old": "Chiều ngả nghiêng vệt nắng cuối đường",
    "hook_new": "Vì sau cơn mưa trời lại sáng tươi!",
    "hook_source": "evidence/lyrics/Sau_Con_Mua_lyrics.txt"
  },
  {
    "id": "32rbcUnJejk",
    "title": "Tên cũ",
    "hook_old": "Tôi gỡ tóc ra khỏi móc cũ",
    "hook_new": "Tôi bỏ lại tên cũ",
    "hook_source": "evidence/lyrics/Ten_Cu_lyrics.txt"
  },
  {
    "id": "ReV276Sav30",
    "title": "Sáu Tháng Đã Tái Sinh",
    "hook_old": "Có bao giờ ta tự hỏi giữa những ngày dài vội vã",
    "hook_new": "Sáu tháng lột xác toàn diện, đổi lấy một đời tự do!",
    "hook_source": "evidence/lyrics/Sau_Thang_Da_Tai_Sinh_lyrics.txt"
  },
  {
    "id": "ICOQrw_27gE",
    "title": "Em Vẫn Ổn",
    "hook_old": "Lại một buổi sáng em thức dậy một mình",
    "hook_new": "Em vẫn ổn — dù đêm qua em đã khóc một mình",
    "hook_source": "evidence/lyrics/Em_Van_On_lyrics.txt"
  },
  {
    "id": "3vXCawACymo",
    "title": "Paper Cup Heart",
    "hook_old": "In my paper cup heart",
    "hook_new": "First love, first flood",
    "hook_source": "evidence/lyrics/Paper_Cup_Heart_lyrics.txt"
  },
  {
    "id": "RN8cDkJ1RTY",
    "title": "Quietly, My Dear",
    "hook_old": "I know the shape of your laugh",
    "hook_new": "I love you quietly",
    "hook_source": "evidence/lyrics/Quietly_My_Dear_lyrics.txt"
  },
  {
    "id": "CgpWB6DNuFo",
    "title": "Same Mug on the Shelf",
    "hook_old": "Same mug on the shelf",
    "hook_new": "The silence got loud",
    "hook_source": "evidence/lyrics/Same_Mug_on_the_Shelf_lyrics.txt"
  },
  {
    "id": "q0_Q8XvlXac",
    "title": "Bông Hoa Nở Chậm",
    "hook_old": "Em đến rất khẽ",
    "hook_new": "Yêu là học cách nâng niu",
    "hook_source": "evidence/lyrics/Bong_Hoa_No_Cham_lyrics.txt"
  },
  {
    "id": "_uUpN0tmqRA",
    "title": "Peaceful Harbor",
    "hook_old": null,
    "hook_new": "Gentleness will always win over sharp words",
    "hook_source": "evidence/lyrics/Peaceful_Harbor_lyrics.txt",
    "source_found": "your_files/Peaceful_Harbor_lyrics.txt (= goals/lyric-video-queue/files/Peaceful_Harbor_lyrics.txt, = lyricvid/peacefulharbor/Peaceful_Harbor_lyrics.txt)"
  },
  {
    "id": "H8q_etQAa-o",
    "title": "The Quiet Master",
    "hook_old": null,
    "hook_new": "The quietest heart is the one that's most loud.",
    "hook_source": "evidence/lyrics/The_Quiet_Master_lyrics.txt",
    "source_found": "goals/lyric-video-queue/files/The_Quiet_Master_lyrics.txt"
  },
  {
    "id": "GClF40qp9Xg",
    "title": "I Stopped Explaining Myself",
    "hook_old": null,
    "hook_new": "I said what I said, and now I’m through.",
    "hook_source": "evidence/lyrics/I_Stopped_Explaining_Myself_lyric.txt",
    "source_found": "your_files/I_Stopped_Explaining_Myself_lyric.txt (= goals/lyric-video-queue/files/I_Stopped_Explaining_Myself_lyric.txt)"
  }
]
```

## Bổ sung vòng 10 (2026-12-13)

Năm hook trùng nguyên tên bài bị bỏ khi compose (caption trần lặng
lẽ) đã đổi sang câu điệp khúc kế tiếp, nguyên văn trong cùng file
`evidence/lyrics/…`, không bịa: Hai Đời Lệch Nhau → “Chạm rồi tan
mau”; Yêu Em Trước Đã → “Rồi hãy yêu ai”; Ocean on Hold → “Far
apart, still us”; Still The Same Pull → “We changed our names”;
Im lặng, rồi thôi → “Tình tan trước khi biết”. Validator từ vòng 10
chặn hook trùng tên bài. Calgary vẫn là caption trần duy nhất, có
`hook_decision` ghi rõ. Hiển thị hook: dấu chấm cuối câu bị bỏ trong
ngoặc kép (một kiểu cho EN/VI), `?`/`!` giữ nguyên; lyric lưu không
đổi.
