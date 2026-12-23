---
name: vea-video-storyboard
description: Translate timed beats into shots with continuity and frame boundaries.
license: MIT
---

# Video Storyboard

**Inputs.** Timed beats, frame rate, framing and continuity anchors.

1. Fix the frame rate. Adjacent shots share one frame boundary.

2. List framing, subject, text safe area and required rights per shot.

3. Sketch the first, middle and last frames of each move. Preserve screen direction unless a visible reset motivates a change.

4. Check the final frame count against the target. Flag shots needing substitute assets and cuts that hide a required detail.

Match each exit to the next entry. For optional frame checks use the product guide’s video-plan reference. Verify fractional rates in the editor.

**Deliver** the shot list. Keep originals. List checks run and gaps.

## Budget frames cumulatively

Round cumulative shot boundaries once. Derive each shot duration by subtracting neighboring boundaries. Keep transitions inside the frame budget and list any handles outside the delivered range. Attach an editable asset ID to every required layer.

**Check the result.** At 24 fps, three equal shots in a one-second sequence occupy frames 0–7, 8–15 and 16–23. For fractional lengths preserve the final total even if individual spans differ by one frame.
