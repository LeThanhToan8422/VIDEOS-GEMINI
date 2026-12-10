# COLAI 's Finance — Production Rules (áp dụng cho MỌI video từ Tập 02 trở đi)

> Nguồn: góp ý của chủ kênh sau khi xem Tập 01 (4 tỷ). **Tập 01 giữ nguyên, không làm lại.**
> AI Agent PHẢI đọc file này trước khi chia storyboard cho bất kỳ video mới nào.

## Quy tắc 1 — Không có bất kỳ dấu ấn Gemini / Veo nào trong video
- Không có ngôi sao 4 cánh (sparkle), logo Gemini, chữ "Veo" ở bất kỳ góc nào hay giữa khung hình.
- Trong **mọi prompt** ảnh (Nano Banana 3) và clip (Veo): luôn có `NO four-point star sparkles, NO floating star icons, NO Gemini sparkle, NO watermark` (đã khóa trong `brand/style_prompts.json`).
- Khi dựng: `render_engine.py` mặc định crop overscan `1.07x` để loại dấu ở **mép/góc** khung, rồi che bằng huy hiệu `COLAI 's FINANCE`.
- ⚠️ Overscan chỉ xử lý được dấu ở **góc/mép**. Ngôi sao nằm giữa khung (do AI vẽ vào cảnh) thì phải **tạo lại ảnh/clip** — luôn xem lại frame đầu của từng clip Veo trước khi dựng.
- Kiểm tra bắt buộc trước khi giao video: xem lại góc dưới phải và vùng nền bên phải MC ở mỗi clip Veo.

## Quy tắc 2 — Hình ảnh phải khớp từng đoạn thoại, không lặp, không giữ 1 ảnh quá lâu
- **Mỗi 1–2 câu thoại = 1 cảnh = 1 ảnh riêng khớp đúng nội dung đang đọc.** Nhắc tới đi chợ → cảnh chợ; lạm phát → giỏ hàng/hóa đơn; sửa máy lạnh → thợ sửa; pháp lý → hồ sơ/sổ hồng…
- **Độ dài cảnh mục tiêu 5–9 giây, tối đa ~10 giây.** Video 12 phút ≈ 100–130 cảnh (Tập 01 chỉ có 45 cảnh, nhiều cảnh kéo dài 30–48 giây → bị chê là ít/lặp).
- Một đoạn thoại dài (>10s) phải **tách thành nhiều cảnh** trong storyboard (mỗi cảnh có `narration` riêng; TTS đọc theo từng cảnh).
- Không dùng lại cùng một ảnh cho 2 cảnh khác nhau. Infographic dài thì tách thành nhiều thẻ nhỏ xuất hiện lần lượt, không để 1 bảng đứng 40 giây.
- Ảnh nền B-roll (0 tín dụng Nano Banana 3) làm nhiều; clip Veo (10 tín dụng) chỉ dùng cho cảnh MC + cảnh đinh (12–16 clip/tập).

## Quy tắc 3 — Video phải hấp dẫn hơn: chuyển cảnh, camera, đồ họa, âm thanh
Các trường mới trong `storyboard.json` (đã được `render_engine.py` v2 hỗ trợ):
- `"transition"`: `"crossfade"` | `"slide_left"` | `"dip_black"` | `"cut"` — **xen kẽ đa dạng**, không dùng 1 kiểu cho cả video. Nên: `slide_left` khi đổi mục/ý mới, `dip_black` khi sang Phần mới, `crossfade` trong cùng ý, `cut` cho nhịp nhanh.
- `"banner"`: thanh tiêu đề trượt vào ở dưới trái (tên Phần / ý chính) — dùng ở cảnh đầu mỗi Phần.
- `"callout"`: thẻ số nổi bật trượt vào góc trên trái (ví dụ `4 TỶ × 6% = 240 TRIỆU/NĂM`) — dùng khi đọc con số quan trọng.
- `"camera"`: luân phiên `zoom_in` / `zoom_out` / `pan_lr` / `pan_rl` / `skyline_glide` / `infographic_2col`; **không để 2 cảnh liền nhau cùng preset**.
- Âm thanh: whoosh khi chuyển cảnh + chime khi banner/callout xuất hiện (tự động mix dưới giọng đọc).
- Hook 15–20 giây đầu phải mạnh: câu hỏi/nghịch lý + hình ảnh chuyển nhanh (cảnh ≤ 4–5 giây).

## Checklist trước khi giao video (AI tự kiểm)
1. `python engine/storyboard_lint.py <slug>` → không còn cảnh vượt 10s, không lặp preset camera, có banner đầu mỗi Phần.
2. Xem frame đầu + góc dưới phải mọi clip Veo: không sao 4 cánh / chữ Veo.
3. Tên kênh đúng `COLAI 's Finance`; chữ trên ảnh 100% tiếng Việt có dấu chuẩn (không bị dịch sang tiếng Anh).
4. Veo chạy tốc độ tự nhiên (không slow-motion) — engine đã xử lý; clip dài hơn thoại thì cắt, thoại dài hơn clip thì tách cảnh.
