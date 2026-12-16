---
name: vea-video-storyboard
description: Translate timed beats into shots with continuity and frame boundaries.
license: MIT
---

# Video Storyboard

1. Choose the frame rate and convert cumulative beat boundaries to rounded frame indices. Adjacent shots must share one boundary.

2. For each shot list framing, subject, movement, entry and exit states, text safe region and required asset rights.

3. Sketch the first, middle and last frames of each move. Preserve screen direction unless a visible reset motivates a change.

4. Check the final frame count against the target. Flag shots needing substitute assets and cuts that hide a required detail.

**Hand off** the shot list, any unresolved constraints and the checks actually completed. Keep source files intact.

## Budget frames cumulatively

Round cumulative shot boundaries once. Derive each shot duration by subtracting neighboring boundaries. Keep transitions inside the frame budget and list any handles outside the delivered range. Attach an editable asset ID to every required layer.

**Check the result.** At 24 fps, three equal shots in a one-second sequence occupy frames 0–7, 8–15 and 16–23. For fractional lengths preserve the final total even if individual spans differ by one frame.
