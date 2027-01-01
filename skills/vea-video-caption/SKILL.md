---
name: vea-video-caption
description: Create timed captions from the final audio and verify legibility.
license: MIT
---

# Video Caption

**Inputs.** Final audio, language, offset, cue limits and format.

1. Align words and meaningful sounds to the locked cut. Preserve names, numbers and negations.
2. Split at phrase boundaries. Check reading speed, line limits, increasing starts, positive lengths, overlaps and media bounds.
3. Preview at the smallest target size with the platform overlay.

**Deliver** UTF-8 SRT or WebVTT. Keep originals. Flag uncertain words and failed checks separately. Return raw cues on request.

## Rebuild captions after a cut

Apply each edit's time mapping, then regroup on the final timeline. Divide visible characters by display seconds. For timing edits keep words unchanged. A +250 ms offset moves 00:00:01,800 to 00:00:02,050.

Split a premature punchline at the real speech boundary. Preserve sync and readable duration. Flag a needed recut instead of delaying access for surprise.

**Check the result.** Split cues that cross deleted footage. Review against speech and muted for spoilers. Check the last line in the real font at the smallest crop. No cue may outlive the export.
