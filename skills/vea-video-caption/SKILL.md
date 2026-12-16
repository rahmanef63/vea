---
name: vea-video-caption
description: Create timed captions from the final audio and verify legibility.
license: MIT
---

# Video Caption

1. Work from the locked cut. Align each cue to actual speech and meaningful sounds. Preserve names, numbers and negations.

2. Split at phrase boundaries. Keep cues within the requested reading speed and line limits. If a faithful cue cannot fit, flag the cut.

3. Check that starts increase, end exceeds start, cues stay within the media and unintended overlaps are absent.

4. Preview at the smallest target size with the platform overlay. Deliver UTF-8 SRT or WebVTT with uncertain words marked for review.

**Hand off** the caption track, any unresolved constraints and the checks actually completed. Keep source files intact.
