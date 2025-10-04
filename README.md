# Profile Picture Generator (AI Headshots via Replicate)

Generate studio‑quality corporate headshots from your own photos—no model training required. This project ships with a lightweight desktop UI and a CLI. It uses Replicate's PhotoMaker under the hood with identity controls and robust API fallbacks for reliability.

## Highlights
- **Identity preservation** with one or more reference photos.
- **Fine‑grained controls**: ID strength, style strength, steps, guidance.
- **Desktop UI (Tkinter)**: live previews, progress loader, and an output folder picker that defaults to `E:\Sites\\<YYYY-MM-DD>-profile-picture` on Windows.
- **Resilient API wrapper**: auto‑detects model input schema; supports local file streams when uploads aren’t available.
- **Cost‑efficient**: pay‑as‑you‑go inference on Replicate; works anywhere with internet access.
- **CLI included** for scripting and automation.

## Tech stack
- Python 3.10+, Tkinter, Pillow
- Replicate SDK/HTTP (PhotoMaker)
- python‑dotenv, requests

## Quick start (Desktop UI)
```powershell
python -m venv .venv
\.\.venv\Scripts\activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env; notepad .env  # paste your Replicate API token
\.\.venv\Scripts\python.exe app_tk.py
```
In the UI:
- **Select Photo…** then optionally **Add Ref Photos…** (2–5 sharp, neutral images). More refs improve likeness.
- Adjust **ID Strength** (identity fidelity) and **Style Strength** (stylization). Start with ID=0.95–1.0, Style=20–30.
- Set **Steps** ~40 and **Guidance** 5.0–6.0 for balanced results.
- The **Output Dir** defaults to `E:\Sites\\YYYY-MM-DD-profile-picture` on Windows. Use **Choose…** to change it.
- Click **Generate**. A status text and indeterminate progress bar show while the request runs. Results appear as thumbnails and are saved to the output folder.

## Files
- `generate_headshot.py` – CLI script.
- `requirements.txt` – dependencies.
- `.env.example` – copy to `.env` and add your API key.

## Setup (Windows)
1. Install Python 3.10+.
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\activate.ps1
   pip install -r requirements.txt
   Copy-Item .env.example .env
  notepad .env  # paste your Replicate key
  ```
  
## Get a Replicate API key

- **Sign up:** https://replicate.com (use GitHub/Google or email).
- **Add billing:** https://replicate.com/account/billing (pay‑as‑you‑go; you can set a low spend limit).
- **Create a token:** https://replicate.com/account/api-tokens → "Create token" → copy the token.
- **Store it:** open `.env` and paste:
  ```dotenv
  REPLICATE_API_TOKEN=YOUR_TOKEN_HERE
  ```
- **Verify (optional):**
  ```powershell
  .\.venv\Scripts\python.exe -c "from dotenv import load_dotenv; load_dotenv(); import os; print('Token loaded' if os.getenv('REPLICATE_API_TOKEN') else 'Missing token')"
  ```

## Usage
  Basic run (uses default prompt to match your sample):
  ```powershell
  python generate_headshot.py -i IMG_20140414_113517.jpg -o outputs
- `--negative-prompt "..."` negative prompt.
- `--version <version_id>` pin a specific model version.

The script uploads your input image, calls Replicate, and downloads results to the output folder.

## Prompt preset
Positive:
```
professional corporate headshot, black suit, white shirt, studio lighting, white seamless background, upper body, hands on hips, natural skin, photorealistic, sharp details
```
Negative:
```
blurry, extra fingers, deformed hands, low-res, artifacts, over-saturated, cartoon, painting
```

## Notes
- PhotoMaker is identity-preserving without training; one clear face photo works.
- For the same pose (hands on hips), your input photo helps; you can also try other poses.
- Cost: typically a few fractions of a cent to a few cents per image depending on Replicate pricing at run time.

## Troubleshooting
- `401 Unauthorized`: ensure `REPLICATE_API_TOKEN` is set in `.env`.
- If a version changes input names, the script auto-detects schema and adapts.
- If outputs look over-smooth, lower `--steps` or change prompt to emphasize "natural skin".
