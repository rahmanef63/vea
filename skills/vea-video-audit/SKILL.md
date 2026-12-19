---
name: vea-video-audit
description: Review an exported video against the delivery brief.
license: MIT
---

# Video Audit

**Inputs.** Final export, delivery spec, reference cut and playback targets.

1. Compare duration, resolution, frame rate, aspect ratio, streams and byte size to the requested targets. Flag an absent file as unverified.

2. Watch once in real time and once muted. Check continuity, unsupported claims, silent gaps, subtitle coverage and legibility under overlays.

3. Inspect boundary frames, seek near the end and compare lip sync or sound cues. Verify rights for every supplied asset.

4. Report timecode, requirement, observation and earliest cause. Recheck the repaired span.

If playback was desktop only, mark mobile untested. List uninspected streams.

**Deliver** the delivery report. Keep originals. List checks run and gaps.

## Separate export checks from playback

Write two verdicts. For the file inspect streams, timebase and target size. For the experience play the first and last sections and every high-risk transition. Seek to the same frame from different points to catch stateful rendering errors.

**Check the result.** When a file reports the intended length but repeats a frozen frame, record the last moving frame and whether a hold was intentional. Recheck both the repaired interval and its neighbors after re-export.
