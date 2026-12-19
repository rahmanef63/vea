---
name: vea-video-ffmpeg
description: Plan and verify a non-destructive FFmpeg export.
license: MIT
---

# Video FFmpeg

**Inputs.** Inspected streams, intended tracks, encoding constraints and new destination.

1. Inspect local inputs with ffprobe and record stream indices, dimensions, frame rate, rotation, duration and audio layout. Confirm the required container and size cap.

2. Map streams explicitly. Budget bits/s = 8 × allowed bytes / seconds. Reserve audio and mux overhead before video.

3. Use a new output path and no-overwrite mode. Test a short segment first. Keep captions selectable when supported unless burn-in is requested.

4. Probe the result and decode a sample from the start, middle and end. Verify sync, subtitle presence, size and duration before reporting success.

Treat filenames as data. Stop if required audio is absent. Verify output tracks.

**Deliver** the encoded asset. Keep originals. List checks run and gaps.

## Verify stream selection

List each desired output stream beside the input index, codec, language, duration and handling. For a silent delivery make the absence of an audio stream an explicit check. Decide whether a container change permits stream copy before encoding.

**Check the result.** Resolve source and destination aliases before export. If the output is too large, measure actual bytes and audio bitrate before adjusting the video allocation. Inspect the new file and decode near its end before declaring delivery.
