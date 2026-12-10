import os, re, uuid, shutil, subprocess
from pathlib import Path
from flask import Flask, render_template, request, jsonify, send_from_directory
from werkzeug.utils import secure_filename

BASE = Path(__file__).parent
UPLOADS = BASE / "uploads"
OUTPUTS = BASE / "outputs"
UPLOADS.mkdir(exist_ok=True)
OUTPUTS.mkdir(exist_ok=True)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024 * 1024
ALLOWED = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}

def run(cmd):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if p.returncode:
        raise RuntimeError(p.stderr[-1800:] or "Processing command failed.")
    return p.stdout

def check_tools():
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise RuntimeError("FFmpeg is not installed. Install FFmpeg and add it to PATH.")

def get_duration(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
               "-of", "default=noprint_wrappers=1:nokey=1", str(path)])
    return float(out.strip())

def download_youtube(url, dest):
    # Use only for videos you own or have permission to process, and where downloading is allowed.
    from yt_dlp import YoutubeDL
    opts = {
        "format": "bv*[height<=1080]+ba/b[height<=1080]/b",
        "merge_output_format": "mp4",
        "outtmpl": str(dest / "source.%(ext)s"),
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
    }
    with YoutubeDL(opts) as ydl:
        ydl.download([url])
    candidates = list(dest.glob("source.*"))
    if not candidates:
        raise RuntimeError("Could not download this video. Check the link and your rights to use it.")
    return candidates[0]

def transcribe(path, language):
    try:
        import whisper
    except ImportError:
        raise RuntimeError("Whisper is not installed. Install the requirements first.")
    model_name = os.environ.get("WHISPER_MODEL", "base")
    model = whisper.load_model(model_name)
    lang = None if language == "auto" else language
    result = model.transcribe(str(path), language=lang, word_timestamps=True, verbose=False)
    return result

def make_ass(segments, start, end, ass_path):
    # Burn-in karaoke-style captions, grouped into short readable lines.
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,66,&H00FFFFFF,&H0000D7FF,&H00101010,&H99000000,1,0,0,0,100,100,0,0,1,5,2,2,70,70,280,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    def ts(t):
        t = max(0, t)
        h = int(t // 3600); m = int((t % 3600) // 60); s = t % 60
        return f"{h}:{m:02d}:{s:05.2f}"
    rows = []
    for seg in segments:
        words = seg.get("words") or []
        if not words:
            text = re.sub(r"\s+", " ", seg.get("text", "")).strip()
            if text:
                rows.append(f"Dialogue: 0,{ts(max(seg['start'],start)-start)},{ts(min(seg['end'],end)-start)},Default,,0,0,0,,{text}")
            continue
        # Each word is highlighted in sequence using ASS karaoke timing.
        selected = [w for w in words if w.get("end", 0) >= start and w.get("start", 0) <= end]
        if not selected:
            continue
        line = []
        line_start = max(selected[0].get("start", start), start)
        line_end = min(selected[-1].get("end", end), end)
        for w in selected:
            word = re.sub(r"[{}\\]", "", w.get("word", "").strip())
            if not word:
                continue
            duration = max(1, int((w.get("end", 0) - w.get("start", 0)) * 100))
            line.append(r"{\k" + str(duration) + "}" + word)
        if line:
            rows.append(f"Dialogue: 0,{ts(line_start-start)},{ts(line_end-start)},Default,,0,0,0,,{' '.join(line)}")
    ass_path.write_text(header + "\n".join(rows), encoding="utf-8")

def create_clips(video, result, job_dir, count, clip_len):
    duration = get_duration(video)
    segments = result.get("segments", [])
    # Candidate windows are built from speech segments and ranked by speech activity.
    candidates = []
    step = max(clip_len * 0.65, 12)
    t = 0.0
    while t < duration:
        end = min(duration, t + clip_len)
        if end - t >= 8:
            speech = sum(max(0, min(s["end"], end) - max(s["start"], t)) for s in segments)
            if speech > 2:
                candidates.append((speech / (end - t), t, end))
        t += step
    candidates.sort(reverse=True)
    chosen = []
    for score, start, end in candidates:
        if all(abs(start - old[0]) > clip_len * 0.65 for old in chosen):
            chosen.append((start, end, score))
        if len(chosen) >= count:
            break
    if not chosen:
        chosen = [(0, min(duration, clip_len), 0)]
    made = []
    for idx, (start, end, score) in enumerate(sorted(chosen, key=lambda x: x[0]), 1):
        ass = job_dir / f"captions_{idx}.ass"
        make_ass(segments, start, end, ass)
        out = OUTPUTS / f"{job_dir.name}_clip_{idx:02d}.mp4"
        # Portrait crop: fill 9:16, center crop. Caption file path escaped for FFmpeg.
        ass_arg = str(ass.resolve()).replace("\\", "/").replace(":", r"\:")
        vf = f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,ass='{ass_arg}'"
        run(["ffmpeg", "-y", "-ss", str(start), "-i", str(video), "-t", str(end-start),
             "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
             "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out)])
        made.append({"name": out.name, "url": f"/download/{out.name}", "duration": round(end-start)})
    return made

@app.route("/")
def home():
    return render_template("index.html")

@app.route("/api/process", methods=["POST"])
def process():
    try:
        check_tools()
        url = (request.form.get("youtube_url") or "").strip()
        language = request.form.get("language", "auto")
        count = max(1, min(10, int(request.form.get("count", "10"))))
        clip_len = max(15, min(60, int(request.form.get("clip_len", "30"))))
        job_id = uuid.uuid4().hex[:10]
        job_dir = UPLOADS / job_id
        job_dir.mkdir(parents=True)
        uploaded = request.files.get("video")
        if uploaded and uploaded.filename:
            ext = Path(secure_filename(uploaded.filename)).suffix.lower()
            if ext not in ALLOWED:
                raise RuntimeError("Please upload an MP4, MOV, MKV or WEBM video.")
            video = job_dir / ("source" + ext)
            uploaded.save(video)
        elif url:
            if not re.match(r"^https?://", url):
                raise RuntimeError("Please enter a valid YouTube URL.")
            video = download_youtube(url, job_dir)
        else:
            raise RuntimeError("Paste a YouTube link or upload a video.")
        result = transcribe(video, language)
        clips = create_clips(video, result, job_dir, count, clip_len)
        return jsonify({"ok": True, "clips": clips,
                        "message": f"Created {len(clips)} clips with subtitles."})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 400

@app.route("/download/<path:filename>")
def download(filename):
    return send_from_directory(OUTPUTS, filename, as_attachment=True)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
