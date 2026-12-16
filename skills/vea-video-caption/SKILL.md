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

## Rebuild captions after a cut

Anchor words to source times. Apply each edit's time mapping, then regroup on the final timeline. Keep names, numbers and negatives attached to what they modify. For each cue compute visible character count divided by display seconds against the brief.

**Check the result.** If a cue straddles deleted footage, split and review it against the actual audio. Test the final line with the real font, largest platform overlay and smallest crop. Do not leave orphan cues outside the export.
