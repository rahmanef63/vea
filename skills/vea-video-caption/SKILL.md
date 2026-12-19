---
name: vea-video-caption
description: Create timed captions from the final audio and verify legibility.
license: MIT
---

# Video Caption

**Inputs.** Final audio, language, offset, cue limits and target format.

1. Work from the locked cut. Align each cue to actual speech and meaningful sounds. Preserve names, numbers and negations.

2. Split at phrase boundaries. Keep cues within the requested reading speed and line limits. If a faithful cue cannot fit, flag the cut.

3. Check increasing starts, positive lengths, media bounds and overlaps.

4. Preview at the smallest target size with the platform overlay. Deliver UTF-8 SRT or WebVTT with uncertain words marked for review.

SRT at +250 ms changes 00:00:01,800 to 00:00:02,050. For timing edits preserve words. Return raw cues on request.

**Deliver** the caption track. Keep originals. List checks run and gaps.

## Rebuild captions after a cut

Anchor words to source times. Apply each edit's time mapping, then regroup on the final timeline. Keep names, numbers and negatives attached to what they modify. For each cue compute visible character count divided by display seconds against the brief.

**Check the result.** If a cue straddles deleted footage, split and review it against the actual audio. Test the final line with the real font, largest platform overlay and smallest crop. Do not leave orphan cues outside the export.
