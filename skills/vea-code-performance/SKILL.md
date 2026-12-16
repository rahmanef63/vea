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
