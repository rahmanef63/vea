---
name: vea-video-audit
description: Review an exported video against the delivery brief.
license: MIT
---

# Video Audit

**Inputs.** Final export, delivery spec, reference cut and playback targets.

1. Compare duration, dimensions, frame rate, aspect, streams and bytes with the brief. Verify asset rights. Mark absent files, streams and untested targets explicitly.
2. Watch at normal speed, then muted. Check continuity, claims and legibility. In each requested aspect, inspect cuts and peak zoom for clipped text, collisions or overlays hiding controls.
3. Listen for missing words, sync drift, clipping and masked speech. Compare first and last audible phrases with captions after mix offsets. Reject silent placeholders for required speech.
4. Report timecode, requirement, observation and earliest supported cause.

**Deliver** the delivery report. Keep originals. List checks run and gaps.

## Separate export checks from playback

Report plan, file and viewing verdicts separately. A video-plan pass covers only declared cues and boxes. Seek to the same frame from different points. In fast product demos, flag static spans over three seconds, even across cuts. Keep justified reading or accessibility holds. Sampled frames can miss a freeze.

**Check the result.** When a file reports the intended length but repeats a frozen frame, record the last moving frame and whether a hold was intentional. Recheck both the repaired interval and its neighbors after re-export.
