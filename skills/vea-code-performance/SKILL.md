---
name: vea-code-performance
description: Find measurable page loading or interaction bottlenecks.
license: MIT
---

# Code Performance

1. Choose one slow interaction, device and network condition. Separate cold and warm measurements and pin the build.

2. Inspect resource timing, layout movement and long tasks. Connect the delay to a specific asset or handler before changing it.

3. Change one variable and rerun the same scenario several times. Report median, range and sample size alongside visual regressions.

4. When instrumentation is unavailable, return hypotheses and a measurement plan. Avoid claiming gains from file size alone.

**Hand off** the performance report, any unresolved constraints and the checks actually completed. Keep source files intact.

## Isolate one measurable change

Use one repeatable navigation or interaction. Record the build, device, cache state, data size and measurement boundary. Arrange independent requests concurrently only after confirming no ordering requirement. Measure the critical path, not the sum of overlapping durations.

**Check the result.** Compare paired cold runs and paired warm runs. A lower median with a wider slow tail is a tradeoff. State the range, sample size and any visual or accessibility regression before recommending rollout.
