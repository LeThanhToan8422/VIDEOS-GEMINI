# SOP — Quy Trình Sản Xuất Video COLAI 's Finance (Dành Cho AI Agent)

> ⚠️ **BẮT BUỘC đọc trước:** [`brand/production_rules.md`](brand/production_rules.md) — các quy tắc rút ra từ góp ý của chủ kênh (không dấu ấn Gemini/Veo, ảnh khớp từng đoạn thoại & không lặp, video phải hấp dẫn: chuyển cảnh/banner/callout/SFX). Sau khi chia storyboard chạy `python engine/storyboard_lint.py <slug>` và sửa đến khi đạt.


Khi người dùng gửi một kịch bản video mới vào workspace `d:\Projects\VIDEOS_GEMINI`, thực hiện chính xác **6 bước chuẩn** dưới đây:

---

## Bước 1: Khởi tạo dự án độc lập
1. Tạo thư mục mới trong `projects/` bằng lệnh:
   ```powershell
   python engine/init_project.py --slug "epXX_tu-khoa-ngan" --title "Tiêu đề đầy đủ"
   ```
2. Lưu nguyên văn kịch bản người dùng gửi vào `projects/<slug>/script.md`.

## Bước 2: Chia phân cảnh (`storyboard.json`) theo nhịp nhanh & tiết kiệm tín dụng
* **Nhịp dựng bắt buộc (5–8 giây/cảnh, 100–130+ cảnh cho video 12 phút):** Mỗi 1–2 câu thoại phải có **1 ảnh/cảnh riêng khớp sát nội dung đang đọc** (ví dụ: nhắc tới đi chợ/lạm phát/lãi suất/chung cư/sửa máy lạnh/pháp lý… đều có ảnh minh họa riêng, **không lặp lại hoặc giữ 1 ảnh suốt 30–40 giây**).
* Áp dụng chiến lược **Hybrid** cho phong cách **MC người thật studio tối + đồ họa kính mờ** (tối ưu hạn mức 1.000 tín dụng/tháng của Google AI Pro):
  * Phân loại `shot_type` cho từng cảnh:
    * `"host_studio"`: MC người thật mặc vest xanh navy trong studio tối đèn ấm (kèm thẻ kính mờ nổi bên cạnh).
    * `"broll_realistic"`: Cảnh quay điện ảnh đời thực tại Việt Nam (chung cư TP.HCM, ngân hàng, gia đình, văn phòng…).
    * `"glass_infographic"`: Bảng số liệu / biểu đồ so sánh dạng kính mờ (glassmorphic) trên nền studio tối bokeh.
  * **`"mode": "veo"` (CHỈ 12–16 cảnh đinh/tập = 120–160 tín dụng):** Dùng cho mở đầu từng phần có MC + vài cảnh B-roll điểm nhấn.
  * **`"mode": "ken_burns"` (~85% số cảnh, 0 tín dụng):** Dùng ảnh 2K Nano Banana 3 miễn phí + chuyển cảnh đa dạng (`transition`: `"crossfade"`, `"slide_left"`, `"dip_black"`), thẻ tiêu đề trượt ngang (`"banner"`), thẻ số nổi bật (`"callout"`) và âm thanh chuyển cảnh (`whoosh`/`chime`) tích hợp sẵn trong `render_engine.py`.
  * **Loại bỏ tuyệt đối dấu ấn Gemini/Veo:** `render_engine.py` mặc định crop overscan `1.07x` để cắt sạch dấu chữ `Veo` / sao 4 cánh ở góc khung hình trước khi gắn huy hiệu `COLAI 's FINANCE`.
    * `zoom_in`, `zoom_out`, `pan_lr`, `pan_rl`
    * `passbook_sweep` (lia từ đồ vật chính sang tiêu đề)
    * `skyline_glide` (lia từ toàn cảnh thành phố xuống tiền cảnh)
    * `infographic_2col` (lia 4 nhịp kiểu *Cậu Bảy*: toàn cảnh → cột trái → cột phải → toàn cảnh)
    * `title_outro` (đẩy máy chậm + tắt dần mượt cuối video)
* Khai báo `"chapters"` để `render_engine.py` tự động xuất `05_output/youtube_chapters.txt`.

## Bước 3: Tạo giọng đọc tiếng Việt cố định (`01_audio/`)
* Chạy:
  ```powershell
  python engine/tts_engine.py <slug>
  ```
* Giọng đọc cố định: **`vi-VN-NamMinhNeural`** (miễn phí, từ `brand/channel_config.json`), tự động chuyển `"COLAI Finance"` → `"Cô Lai Finance"` khi đọc và lưu cache từng cảnh.

## Bước 4: Xuất bộ Prompt chuẩn (`04_prompts/`)
* Chạy:
  ```powershell
  python engine/prompt_exporter.py <slug>
  ```
* Tạo ra `04_prompts/image_prompts.md`, `04_prompts/veo_prompts.md` và `04_prompts/batch_manifest.json` đã gắn sẵn khóa phong cách 2D Ligne Claire từ `brand/style_prompts.json`.

## Bước 5: Tạo ảnh & clip Veo trên Google Flow (Chrome Remote Debugging)
1. Đảm bảo Chrome đang mở và đã bật `chrome://inspect/#remote-debugging`.
2. Vào `https://flow.google.com`, tạo **Dự án mới** trùng tên `<slug>`, kéo thả ảnh gốc nhân vật `brand/characters/host_realistic.jpg` vào thư viện dự án *(nếu chưa có ảnh này, tạo 1 lần duy nhất bằng Nano Banana 3 miễn phí từ prompt trong `brand/characters/host_realistic_prompt.txt`)*.
3. **Tạo toàn bộ ảnh tĩnh 2K (`02_images/`):** Chọn **Hình ảnh → Nano Banana 3 → 16:9 → x1 (0 tín dụng — MIỄN PHÍ)**, gắn `host_realistic.jpg` cho các cảnh `uses_host: true`, chạy lần lượt các prompt trong `04_prompts/image_prompts.md` và tải về.
4. **Tạo clip chuyển động toàn thân (`03_clips/`):** Chọn **Video → Khung hình → 16:9 → Veo 3.1 - Lite → x1 (10 tín dụng/clip)**, bật **Trả về video không có âm thanh**, chọn trực tiếp các ảnh vừa tạo trong thư viện Flow làm khung hình bắt đầu, chạy các cảnh có `"mode": "veo"`, rồi tải từng MP4 theo thứ tự tăng dần.
5. Nhập tự động tệp đã tải về vào dự án:
   ```powershell
   python engine/import_flow.py <slug> --type images --scenes scene_01 scene_02 ...
   python engine/import_flow.py <slug> --type clips --scenes scene_01 scene_02 ...
   ```

## Bước 6: Kiểm tra, Render 1080p & QA thành phẩm (`05_output/`)
1. Kiểm tra đủ tệp và tổng thời lượng:
   ```powershell
   python engine/render_engine.py <slug> --check
   ```
2. Kết xuất bản hoàn chỉnh 1080p 30fps (tự xuất luôn `subtitles.srt` và `youtube_chapters.txt`):
   ```powershell
   python engine/render_engine.py <slug>
   ```
3. Cắt 2–3 đoạn ngắn kiểm tra trực tiếp hình ảnh, đồng bộ tiếng và cử động nhân vật trước khi bàn giao người dùng.
