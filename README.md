# COLAI Finance — Video Production Studio

Bộ mã nguồn quy trình sản xuất video phân tích tài chính phong cách **MC Người Thật Studio Tối + Đồ Họa Kính Mờ (Photorealistic Dark-Studio + Glassmorphic UI)** kết hợp **Nano Banana 3 (0 tín dụng)** + **Veo 3.1 Lite (10 tín dụng/clip trên Google Flow)** + **Giọng đọc tiếng Việt miễn phí (`vi-VN-NamMinhNeural`)**.

## Cấu trúc thư mục (Sạch sẽ, dễ quản lý kể cả khi có hàng chục dự án)

```text
VIDEOS_GEMINI/
├── README.md                      # Tài liệu tổng quan (tệp này)
├── WORKFLOW.md                    # Quy trình vận hành chuẩn (SOP) để AI tự chạy khi bạn gửi kịch bản
├── requirements.txt               # Thư viện Python cần thiết
├── brand/                         # Nhận diện dùng chung cho MỌI tập (không lặp lại)
│   ├── channel_config.json        # Cấu hình giọng đọc, 1080p 30fps, nhạc nền, model Flow
│   ├── style_bible.md             # Quy chuẩn nét vẽ, bảng màu, nhân vật
│   ├── production_rules.md        # ⭐ Quy tắc sản xuất rút ra từ góp ý (không dấu Gemini, ảnh khớp thoại, video hấp dẫn)
│   ├── style_prompts.json         # Tiền tố/hậu tố khóa phong cách ảnh & chuyển động Veo
│   └── characters/
│       ├── host_realistic_prompt.txt  # Prompt tạo ảnh gốc MC người thật (Nano Banana 3 – 0 tín dụng)
│       ├── host_realistic.jpg         # Ảnh gốc khóa ngoại hình MC người thật (tạo trước khi làm tập đầu)
│       └── minh_host.jpg              # (Dự phòng) Nhân vật 2D Ligne Claire cũ
├── engine/                        # Bộ công cụ lõi (không cần sửa khi làm tập mới)
│   ├── init_project.py            # 1. Khởi tạo thư mục tập mới
│   ├── tts_engine.py              # 2. Tạo giọng đọc NamMinh miễn phí (có cache + tự retry)
│   ├── prompt_exporter.py         # 3. Xuất prompt chuẩn cho Nano Banana 3 & Veo 3.1 Lite
│   ├── import_flow.py             # 4. Gom & đổi tên clip/ảnh tải từ Google Flow
│   └── render_engine.py           # 5. Dựng video 1080p 30fps + xuất phụ đề SRT + YouTube chapters
├── templates/
│   └── storyboard.template.json   # Mẫu phân cảnh chuẩn
└── projects/                      # Mỗi video nằm hoàn toàn độc lập trong 1 thư mục riêng!
    └── ep01_4ty-tiet-kiem-hay-chung-cu/
        ├── script.md              # Kịch bản gốc
        ├── storyboard.json        # Bảng phân cảnh điều khiển toàn bộ quá trình dựng
        ├── 01_audio/              # Giọng đọc từng cảnh (scene_01.mp3...)
        ├── 02_images/             # Tranh 2D từng cảnh (scene_01.jpg...)
        ├── 03_clips/              # Clip Veo cử động toàn thân (scene_01.mp4...)
        ├── 04_prompts/            # Prompt đã biên dịch sẵn cho Google Flow
        └── 05_output/             # Video thành phẩm (.mp4), phụ đề (.srt), mục lục YouTube
```

## Quy ước đặt tên dự án
Để dễ sắp xếp khi kênh có nhiều video, đặt tên thư mục trong `projects/` theo dạng:
`ep<số>_<tu-khoa-ngan>` — ví dụ:
* `ep01_3ty-tiet-kiem-hay-chung-cu`
* `ep02_mua-vang-hay-gui-tiet-kiem`
* `ep03_luong-15-trieu-quan-ly-chi-tieu`

## Các lệnh nhanh (CLI)

```powershell
# 1. Tạo dự án mới
python engine/init_project.py --slug "ep02_chu-de-moi" --title "Tiêu đề video mới"

# 2. Tạo giọng đọc cho toàn bộ cảnh trong storyboard.json
python engine/tts_engine.py ep02_chu-de-moi

# 3. Xuất bộ prompt ảnh (Nano Banana 3) & chuyển động (Veo 3.1 Lite)
python engine/prompt_exporter.py ep02_chu-de-moi

# 3b. Kiểm tra storyboard theo brand/production_rules.md (cảnh ≤10s, không lặp ảnh/camera, có banner mỗi Phần...)
python engine/storyboard_lint.py ep02_chu-de-moi

# 4. (Sau khi tải clip Veo từ Google Flow về Downloads) Gom vào 03_clips/
python engine/import_flow.py ep02_chu-de-moi --type clips --scenes scene_01 scene_02 scene_07

# 5. Kiểm tra đủ tệp & tổng thời lượng trước khi render
python engine/render_engine.py ep02_chu-de-moi --check

# 6. Render video 1080p 30fps + tự xuất subtitles.srt & youtube_chapters.txt
python engine/render_engine.py ep02_chu-de-moi
```

## Cách làm video mới sau này
Bạn **chỉ cần gửi kịch bản nội dung mới** và nói: *"Làm video theo quy trình trong `WORKFLOW.md`"* — AI sẽ tự động khởi tạo dự án mới trong `projects/`, chia phân cảnh, tạo giọng đọc, xuất prompt, chạy **Google Flow** (tận dụng Nano Banana 3 miễn phí + Veo 3.1 Lite 10 tín dụng/clip) và dựng thành video 1080p hoàn chỉnh!
