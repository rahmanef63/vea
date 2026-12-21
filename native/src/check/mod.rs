//! Opt-in, read-only slice for the pinned VEA 3.3.0 catalog. No host or network calls.
#![forbid(unsafe_code)]
mod criterion;
use criterion::{MARKER, first_check};

struct Guide {
    key: &'static str,
    names: &'static [&'static str],
    output: &'static str,
    body: Option<&'static str>,
}
include!(concat!(env!("OUT_DIR"), "/assets.rs"));

fn resolve(word: &str) -> Option<&'static Guide> {
    let find = |s: &str| {
        GUIDES
            .iter()
            .find(|g| g.key == s || g.key.strip_prefix("vea-") == Some(s) || g.names.contains(&s))
    };
    find(word).or_else(|| find(&format!("vea-{word}")))
}

fn quote(value: &str) -> String {
    let mut output = String::from("\"");
    for c in value.chars() {
        match c {
            '"' => output.push_str("\\\""),
            '\\' => output.push_str("\\\\"),
            '\n' => output.push_str("\\n"),
            '\r' => output.push_str("\\r"),
            '\t' => output.push_str("\\t"),
            '\x08' => output.push_str("\\b"),
            '\x0c' => output.push_str("\\f"),
            '\0'..='\x1f' => output.push_str(&format!("\\u{:04x}", c as u32)),
            _ => output.push(c),
        }
    }
    output.push('"');
    output
}

fn check(name: &str) -> Result<String, String> {
    let guide = resolve(name).ok_or_else(|| format!("VEA: Unknown skill: {name}"))?;
    let body = guide
        .body
        .ok_or("VEA: Use an explicitly authorized local Memory load")?;
    let (_, suffix) = body.split_once(MARKER).ok_or("VEA: Missing result check")?;
    let line = first_check(suffix)?;
    Ok(format!(
        "{{\"check\": {}, \"output\": {}}}",
        quote(line),
        quote(guide.output)
    ))
}

// Compatibility with the pinned bin/vea entry point. These strings identify the
// original parser even when the opt-in binary is invoked under a different name.
const USAGE: &str = "usage: vea.py check [-h] name";
const HELP: &str =
    "\npositional arguments:\n  name\n\noptions:\n  -h, --help  show this help message and exit";

fn negative_number(s: &str) -> bool {
    let Some(t) = s.strip_prefix('-') else {
        return false;
    };
    let (left, right) = t.split_once('.').unwrap_or(("", t));
    !right.is_empty()
        && left
            .bytes()
            .chain(right.bytes())
            .all(|c| c.is_ascii_digit())
}

pub(super) fn run(args: &[String]) -> Result<String, String> {
    if args.len() == 1 && matches!(args[0].as_str(), "-h" | "--help") {
        return Ok("usage: vea-rs check [-h] name".into());
    }
    if args.first().map(String::as_str) != Some("check") {
        return Err("vea-rs: only check is available. Use bin/vea for other commands.".into());
    }
    let mut positional = false;
    let mut name = None;
    let mut excess = Vec::new();
    for arg in &args[1..] {
        let value = arg.as_str();
        if !positional && value == "--" {
            positional = true;
            continue;
        }
        if !positional && value.starts_with('-') && value != "-" && !negative_number(value) {
            let (option, attached) = match value.split_once('=') {
                Some((k, v)) => (k, Some(v)),
                None => (value, None),
            };
            if (option.starts_with("--h") && "--help".starts_with(option))
                || option.starts_with("-h")
            {
                if let Some(extra) = attached
                    && (option == "-h" || option.starts_with("--"))
                {
                    return Err(format!(
                        "{USAGE}\nvea.py check: error: argument -h/--help: ignored explicit argument '{extra}'"
                    ));
                }
                return Ok(format!("{USAGE}\n{HELP}"));
            }
            if !value.contains(' ') {
                excess.push(value);
                continue;
            }
        }
        if name.is_none() {
            name = Some(value);
        } else {
            excess.push(value);
        }
    }
    let name = name.ok_or_else(|| {
        format!("{USAGE}\nvea.py check: error: the following arguments are required: name")
    })?;
    if !excess.is_empty() {
        return Err(format!(
            "{ROOT}\nvea.py: error: unrecognized arguments: {}",
            excess.join(" ")
        ));
    }
    check(name)
}
