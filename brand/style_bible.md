# COLAI Finance — Photorealistic Dark-Studio Style Bible

Reference aesthetic: Cinematic Vietnamese Personal Finance YouTube Studio (live-action photorealistic host + sleek dark glassmorphic UI cards + documentary B-roll).

## 1. Visual Direction
- **Studio Host Shots (`shot_type: "host_studio"`):**
  - **Environment:** Modern moody dark studio with dark acoustic slatted wood paneling, dark charcoal wall backdrop with subtle blurred brand lighting, warm amber practical lamps (table lamp + multi-globe floor lamp), overhead studio spotlights, soft desk/monitor glow in background.
  - **Lighting & Optics:** Soft flattering key light on face, subtle rim light separating hair and shoulders from dark backdrop, shallow depth of field (`35mm–50mm, f/1.8`), warm amber highlights vs deep charcoal shadows.
- **Documentary B-Roll (`shot_type: "broll_realistic"`):**
  - **Environment:** Authentic modern Vietnam — Ho Chi Minh City high-rise apartments, Saigon river skyline, modern Vietnamese bank counters, savings passbooks, young Vietnamese families and office professionals.
  - **Color Grading:** Cohesive cinematic grade matching the dark-studio warm highlights so cuts between studio host and B-roll feel like one high-budget documentary.
- **Glassmorphic Data / Comparison Cards (`shot_type: "glass_infographic"`):**
  - Dark translucent frosted-glass cards floating over a softly blurred dark studio / city bokeh backdrop, thin glowing silver/gold borders, bold modern Vietnamese sans-serif typography, key numbers (`4 TỶ`, `6%/NĂM`, `3,3%`, `5,353 TỶ`) highlighted in warm gold (`#E6B85C`).
- **Aspect Ratio & Output:** `16:9` (`1920x1080`, `30 fps`).

## 2. Recurring Host Character (`brand/characters/host_realistic.jpg`)
- **Appearance:** Early-30s Vietnamese male presenter, neat short dark side-parted hair with clean fade, clean-shaven, calm, trustworthy, and authoritative expression.
- **Signature Wardrobe:** Tailored dark navy blazer over a charcoal/dark-grey crew-neck t-shirt, subtle wristwatch on left wrist.
- **Setup Step (0 credits):** Generate `brand/characters/host_realistic.jpg` once in Google Flow using **Nano Banana 3 (2K, 16:9, x1, 0 credits)** with the prompt in `brand/characters/host_realistic_prompt.txt`.

## 3. Motion & Credit Optimization Strategy (Google AI Pro — 1,000 credits/month)
- **Studio Host Scenes (~25–30% of runtime):** Always use **Veo 3.1 - Lite** (`mode: "veo"`, 10 credits/clip, silent mode ON). Use medium waist-up framing + smooth slow dolly push-in + natural open-hand gestures toward floating glassmorphic UI cards so the locked external voiceover (`vi-VN-NamMinhNeural`) pairs cleanly.
- **Hero B-Roll Scenes (~10–15% of runtime):** Use **Veo 3.1 - Lite** for key atmospheric moments (scrolling 4 tỷ bank balance, HCMC sunset apartment drone glide, signing keys, rain/empty apartment).
- **Data Tables, Glassmorphic Infographics & Standard B-Roll (~55–65% of runtime):** Use **Nano Banana 3 (2K, 0 credits)** + smooth `render_engine.py` camera presets (`zoom_in`, `skyline_glide`, `infographic_2col`, `title_outro`).
- **Estimated Cost per 10–12 min Episode:** ~30–45 Veo clips = **300–450 credits** (2–3 full videos per month within Gemini Pro).

## 4. Audio Standard
- **Voiceover:** Locked free Vietnamese Neural TTS (`vi-VN-NamMinhNeural`), `"COLAI Finance"` pronounced `"Cô Lai Finance"`.
- **Ambient Bed:** Subtle dark documentary pensive pad (`ambient_preset: "subtle_pensive"`, gain `0.036` / ~-28 dB).
