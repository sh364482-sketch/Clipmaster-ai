const $ = id => document.getElementById(id);
$("video").addEventListener("change", e => {
  $("file-label").textContent = e.target.files[0]?.name || "Choose video from your device";
});
$("create").addEventListener("click", async () => {
  const file = $("video").files[0], url = $("youtube").value.trim();
  if (!file && !url) { alert("Paste a YouTube link or choose a video file."); return; }
  const data = new FormData();
  if (file) data.append("video", file);
  data.append("youtube_url", url);
  data.append("language", $("language").value);
  data.append("count", $("count").value);
  data.append("clip_len", $("length").value);
  $("create").disabled = true;
  $("status").classList.remove("hidden"); $("results").classList.add("hidden");
  $("status-title").textContent = "Creating your clips…";
  $("status-text").textContent = "Downloading (if needed), transcribing and rendering. Keep this page open.";
  try {
    const response = await fetch("/api/process", {method:"POST", body:data});
    const result = await response.json();
    if (!response.ok || !result.ok) throw new Error(result.error || "Something went wrong.");
    $("result-message").textContent = result.message;
    $("clip-list").innerHTML = "";
    result.clips.forEach((clip, i) => {
      const row = document.createElement("div"); row.className = "clip";
      const info = document.createElement("div");
      const title = document.createElement("b"); title.textContent = `Short ${i+1}`;
      const sub = document.createElement("small"); sub.textContent = `${clip.duration} seconds · 9:16 · subtitles`;
      info.append(title, sub);
      const link = document.createElement("a"); link.href = clip.url; link.textContent = "Download MP4";
      row.append(info, link); $("clip-list").append(row);
    });
    $("results").classList.remove("hidden"); $("status").classList.add("hidden");
    $("results").scrollIntoView({behavior:"smooth"});
  } catch (err) {
    $("status-title").textContent = "Could not create clips";
    $("status-text").textContent = err.message;
  } finally { $("create").disabled = false; }
});
