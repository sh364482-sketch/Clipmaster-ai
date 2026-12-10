# ClipMaster AI

A starter web app for turning a video into up to 10 vertical Shorts with word-highlighted English or Hindi captions. It has a black + red mobile-first interface.

## Important
- Use only videos you own or have permission to process. Downloading videos from YouTube may be restricted by YouTube's Terms of Service and copyright law. This project does not bypass private, age-restricted, or paid access.
- Subtitle language options are **Auto**, **English**, and **Hindi**. Whisper transcribes speech in the selected language; it does not translate English speech into Hindi or Hindi speech into English.
- This is a starter app, not a one-click public SaaS. It needs a backend server with FFmpeg and enough RAM/CPU for Whisper. Free hosting plans often sleep, limit processing duration, or cannot run large AI models reliably.
- The automatic highlight selection is a basic speech-activity heuristic. It is not yet a semantic AI “viral moment” ranking model.

## Run locally
1. Install Python 3.10+ and FFmpeg (including `ffprobe`).
2. In this folder, create and activate a virtual environment.
3. Install packages: `pip install -r requirements.txt`
4. Run: `python app.py`
5. Open `http://127.0.0.1:5000`

Whisper downloads its model the first time it runs. Set `WHISPER_MODEL=tiny` for lower memory use or `base` for a better balance.

## Deploy
Deploy the project to a Python-capable host that supports FFmpeg binaries and long-running requests. Set the start command to `python app.py`. Ensure persistent writable storage for `uploads/` and `outputs/`. A basic free web host may not be sufficient for video processing; test with a short video first.

## Current MVP behavior
- YouTube URL or local video upload
- Up to 10 clips, with configurable target length
- 9:16 center crop to 1080x1920
- English/Hindi/auto transcription
- Word-by-word karaoke-style captions
- MP4 downloads

## Next upgrades
- Better AI moment ranking and silence-aware boundaries
- Face tracking / speaker-aware crop instead of center crop
- User accounts, queue, progress updates, cleanup, storage limits
- Translation between English and Hindi
- Production hosting, abuse controls, and copyright reporting
