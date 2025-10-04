# Changelog

All notable changes to this project will be documented in this file.

The format is based on Keep a Changelog and this project adheres to Semantic Versioning.

## [0.2.0] - 2025-10-04
### Added
- Tkinter desktop UI `app_tk.py` with image preview, thumbnails, and an indeterminate progress bar.
- Output folder picker with Windows default `E:\Sites\\<YYYY-MM-DD>-profile-picture`.
- Multiple reference photos support and controls for ID Strength and Style Strength.
### Changed
- README overview and Quick start sections; added API key guide.
### Fixed
- Replicate upload compatibility: fall back to passing local file streams; auto-detect input schema across model versions.

## [0.1.0] - 2025-10-04
### Added
- Initial CLI `generate_headshot.py` to call Replicate PhotoMaker with schema auto-detection.
- `requirements.txt` with minimal deps (`python-dotenv`, `replicate`, `requests`).
- `.env.example` for API token.
- `README.md` with setup, usage, and troubleshooting.
- `.gitignore` for Python, venv, outputs, and secrets.
