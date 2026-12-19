"""Offline selection for one raw deliverable. No generation or remote reads."""
import re

if __package__:
    from . import vea_engine as engine
else:
    import vea_engine as engine


RULES = {
    "html": "Use one HTML document, a nonempty title and explicit end tags except for void elements. Check labels, submission fields and constraints against the brief.",
    "json": "Use a single JSON value with unique keys and finite numbers. Check requested keys, types, denominators and boundary cases.",
    "srt": "Number from 1, use HH:MM:SS,mmm --> HH:MM:SS,mmm and blank lines between cues. Check offsets, overlap and exact text.",
}
PROFILES = {
    "ollama-cloud/deepseek-v4.1-flash:1017": "Check each requested item once in order. Do not include the checklist.",
    "ollama-cloud/deepseek-v4.1-flash:1214": "Inspect the first and last characters. Remove presentation wrappers before validation.",
    "gemini-4-neon-high": "Check the exact requested boundaries silently. Omit the rationale.",
}
SPECIALISTS = {
    "html": (r"form|formulir|signup|register|pendaftaran|frontend|website|landing page", "code-frontend"),
    "json": (r"funnel|corong|conversion|konversi|cohort|kohor", "data-funnel"),
    "srt": (r"shift|geser|timing|offset|retime|subtitle|caption|takarir|potong", "video-caption"),
}


def instruction(fmt, model, standalone=False):
    command = "vea validate FILE --format " + fmt
    check = ("If VEA is available, run " + command + " locally. Check meaning separately."
             if standalone else "Before delivery run " + command + " locally and check meaning separately.")
    return " ".join(filter(None, (
        PROFILES.get(model), RULES[fmt],
        check,
        "Final response takes priority over reporting instructions. Return only raw " +
        fmt.upper() + " without Markdown fences, a preface, tests or an epilogue."
    )))


def prepare(g, a, provider_note=""):
    if len(a.task) > 4096:
        raise ValueError("Provide a short task or explicit skill")
    text = engine.ranker.clean(a.task)
    if len(text) > 4096 or not (text or a.skill):
        raise ValueError("Provide a short task or explicit skill")
    if a.context < 1 or a.budget is not None and a.budget < 0:
        raise ValueError("Invalid budget")
    cap = min(a.context // 5, a.budget if a.budget is not None else a.context)
    guard = instruction(a.format, a.model)
    reserve = (len(guard.encode()) + 2) // 3
    if cap < reserve:
        raise ValueError(f"Need at least {reserve} estimated tokens for the output check")
    requested = {engine.resolve(g, x) for x in a.skill}
    excluded = {engine.resolve(g, x) for x in a.exclude}
    if "memory" in requested:
        raise ValueError("Use an explicitly authorized local memory plan separately")
    pattern, specialist = SPECIALISTS[a.format]
    key = engine.resolve(g, specialist)
    selection = re.sub(r"\b(?:no|without|tanpa) (?:markdown|fences|scripts?|commentary|komentar|penjelasan|explanations?)\b", "", text)
    if re.search(engine.ranker.NEG, selection):
        raise ValueError("Unsupported negation. Use --exclude and specify required skills")
    if requested:
        reason = "Explicit skills and their prerequisites"
    elif re.search(r"\b(?:" + pattern + r")\b", text):
        reason = "Domain work requires the relevant specialist and prerequisites"
        requested.add(key)
    else:
        reason = "No strong domain cue. Use only the format check"
    if requested & excluded:
        raise ValueError("A required skill is excluded")
    result = dict(format=a.format, reason=reason, selected=sorted(requested),
                  estimated_tokens=reserve, cap=cap)
    if provider_note:
        result["provider_guidance"] = provider_note
    if not requested:
        if a.state:
            raise ValueError("No skill steps to track. Use adapt without --state and validate FILE")
        result["estimated_tokens"] += (len(provider_note.encode()) + 2) // 3
        if result["estimated_tokens"] > cap:
            raise ValueError("Insufficient budget for the provider guidance and output check")
        result["final_instruction"] = guard
        return result
    p = engine.plan(g, skills=sorted(requested), exclude=sorted(excluded), context=a.context,
                    budget=cap-reserve, model=a.model, inputs=[text,a.format,guard], profile="core",
                    provider_note=provider_note)
    final = p["stages"][-1]
    if len(final)!=1:
        raise ValueError("Ambiguous final stage. Plan one raw deliverable at a time")
    p["delivery"] = dict(format=a.format, step=final[0], guide_tokens=reserve)
    p["plan_id"] = engine.digest({k:v for k,v in p.items() if k!="plan_id"})
    result.update(plan=p, estimated_tokens=reserve+p["estimated_tokens"])
    result["final_instruction"] = guard
    return result
