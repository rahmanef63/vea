//! Public discovery and checks. No launcher delegation.
#![forbid(unsafe_code)]
mod check;
pub mod port;
use serde::{Deserialize, Serialize};
use std::collections::BTreeMap;
use std::sync::OnceLock;

#[derive(Deserialize)]
struct Help {
    root: String,
    choices: String,
    decimal: Vec<[u32; 2]>,
    nonprintable: Vec<[u32; 2]>,
    route: String,
    route_usage: String,
    search: String,
    search_usage: String,
}
fn help() -> Result<&'static Help, String> {
    static HELP: OnceLock<Result<Help, String>> = OnceLock::new();
    HELP.get_or_init(|| {
        serde_json::from_str(include_str!(concat!(env!("OUT_DIR"), "/parser.json")))
            .map_err(|e| e.to_string())
    })
    .as_ref()
    .map_err(Clone::clone)
}
fn root_error(msg: &str) -> String {
    help()
        .map(|p| format!("{}vea.py: error: {msg}", p.root))
        .unwrap_or_else(|e| e)
}
fn usage(cmd: &str, msg: &str) -> String {
    help()
        .map(|p| {
            format!(
                "{}vea.py {cmd}: error: {msg}",
                if cmd == "search" {
                    &p.search_usage
                } else {
                    &p.route_usage
                }
            )
        })
        .unwrap_or_else(|e| e)
}
fn py_space(c: char) -> bool {
    c.is_whitespace() || matches!(c, '\u{1c}'..='\u{1f}')
}
// Match CPython's Unicode tables for argparse's negative numbers and repr().
fn flag(cmd: &str, s: &str) -> bool {
    let Some(t) = s.strip_prefix('-') else {
        return false;
    };
    if t.starts_with('h') {
        return true;
    }
    if s.contains(' ') {
        // An attached value may contain spaces. Unknown options with spaces
        // are positional arguments in argparse.
        return s.split_once('=').is_some_and(|(key, _)| {
            key == "--help"
                || (cmd == "route"
                    && matches!(
                        key,
                        "--task"
                            | "--skill"
                            | "--debug"
                            | "--json"
                            | "--allow-memory"
                            | "--no-memory"
                    ))
                || (key.len() >= 2
                    && ((cmd == "search"
                        && ("--explain".starts_with(key) || "--omit".starts_with(key)))
                        || (cmd != "route" && "--help".starts_with(key))))
        });
    }
    let number = t.strip_suffix('\n').unwrap_or(t);
    let (left, right) = number.split_once('.').unwrap_or(("", number));
    !t.is_empty()
        && (right.is_empty()
            || !left.chars().chain(right.chars()).all(|c| {
                c.is_ascii_digit()
                    || (!c.is_ascii() && help().is_ok_and(|h| port::in_ranges(c, &h.decimal)))
            }))
}
fn quoted(value: &str) -> String {
    let q = if value.contains('\'') && !value.contains('"') {
        '"'
    } else {
        '\''
    };
    let mut out = String::new();
    out.push(q);
    for c in value.chars() {
        match c {
            '\n' => out.push_str("\\n"),
            '\t' => out.push_str("\\t"),
            '\r' => out.push_str("\\r"),
            c if c == q || c == '\\' => {
                out.push('\\');
                out.push(c);
            }
            c if help().is_ok_and(|h| port::in_ranges(c, &h.nonprintable)) => {
                let n = c as u32;
                out.push_str(&match n {
                    0..=0xff => format!("\\x{n:02x}"),
                    0x100..=0xffff => format!("\\u{n:04x}"),
                    _ => format!("\\U{n:08x}"),
                });
            }
            c => out.push(c),
        }
    }
    out.push(q);
    out
}

// Match json.dumps(ensure_ascii=False,sort_keys=True) for search. The compact
// route command has a different contract, including the order of its keys.
fn pretty<T: Serialize>(item: &T) -> Result<String, String> {
    let compact = serde_json::to_string(item).map_err(|e| e.to_string())?;
    let mut out = String::with_capacity(compact.len());
    let (mut in_string, mut escaped) = (false, false);
    for c in compact.chars() {
        out.push(c);
        if escaped {
            escaped = false;
            continue;
        }
        match c {
            '"' => in_string = !in_string,
            '\\' if in_string => escaped = true,
            ':' | ',' if !in_string => out.push(' '),
            _ => {}
        }
    }
    Ok(out)
}
fn search(query: &str, explain: bool, omit: &[String]) -> Result<String, String> {
    let ix = index()?;
    let denied = omit
        .iter()
        .map(|word| {
            ix.alias(word)
                .ok_or_else(|| "VEA: Unknown --omit ID. Use vea list --ids.".to_string())
        })
        .collect::<Result<std::collections::BTreeSet<_>, _>>()?;
    let exact = ix.exact(query, "");
    if explain {
        return match exact {
            Some(key) if key == "memory" || denied.contains(key) => Ok("[]".to_string()),
            Some(key) => pretty(&[serde_json::json!({"exact":true,"skill":key})]),
            None => {
                let mut rows = ix.rank(query, "", true);
                rows.retain(|r| !denied.contains(r.skill.as_str()));
                pretty(&rows)
            }
        };
    }
    let mut matches = BTreeMap::new();
    let rows = if exact.is_none() && !query.trim_matches(py_space).is_empty() {
        Some(ix.rank(query, "", true))
    } else {
        None
    };
    for (key, desc) in ix.descriptions() {
        let keep = match (exact, &rows) {
            (Some(k), _) => k == key,
            (_, Some(r)) => r.iter().any(|v| v.skill == key),
            _ => true,
        };
        if keep && !denied.contains(key) {
            matches.insert(key, desc);
        }
    }
    pretty(&matches)
}
#[derive(Serialize)]
struct Route<'a> {
    selected_ids: &'a [String],
    memory: &'static str,
    #[serde(skip_serializing_if = "Option::is_none")]
    method: Option<&'static str>,
    #[serde(skip_serializing_if = "Option::is_none")]
    version: Option<&'a str>,
}
pub fn run(
    args: &[String],
    stdin: impl FnOnce() -> Result<String, String>,
) -> Result<String, String> {
    let cmd = args.first().map(|s| s.as_str()).unwrap_or_default();
    match cmd {
        "check" => return check::run(args),
        "search" | "route" => {},
        "-h" | "--help" => return Ok("usage: vea-rs {check,search,route} ...".into()),
        _ => return Err("vea-rs: supported commands are check, search and route. Use bin/vea for other commands.".into()),
    }
    let mut positional = false;
    let mut query = None;
    let mut extra_after_query = false;
    let mut task = None;
    let mut ids = Vec::new();
    let mut unknown = Vec::new();
    let (mut explain, mut allow, mut deny, mut debug) = (false, false, false, false);
    let mut iter = args[1..].iter().peekable();
    while let Some(argument) = iter.next() {
        let raw = argument.as_str();
        if !positional && raw == "--" {
            // argparse can consume the separator with a positional argument
            // only until the next option or excess positional argument.
            if extra_after_query {
                unknown.push(raw);
            }
            positional = true;
            continue;
        }
        if !positional && flag(cmd, raw) {
            extra_after_query = query.is_some();
            let (key, attached) = raw
                .split_once('=')
                .map_or((raw, None), |(k, v)| (k, Some(v)));
            let key = if cmd == "search" && key.starts_with("--e") && "--explain".starts_with(key) {
                "--explain"
            } else if cmd == "search" && key.starts_with("--o") && "--omit".starts_with(key) {
                "--omit"
            } else {
                key
            };
            if key.starts_with("-h")
                || key == "--help"
                || (cmd == "search" && key.starts_with("--h") && "--help".starts_with(key))
            {
                if let Some(extra) = attached
                    && (key == "-h" || key.starts_with("--"))
                {
                    return Err(usage(
                        cmd,
                        &format!(
                            "argument -h/--help: ignored explicit argument {}",
                            quoted(extra)
                        ),
                    ));
                }
                let h = help()?;
                return Ok(if cmd == "search" {
                    h.search.trim_end().into()
                } else {
                    h.route.trim_end().into()
                });
            }
            match (cmd, key) {
                ("route", "--task" | "--skill") | ("search", "--omit") => {
                    let value = match attached {
                        Some(x) => x,
                        None => iter
                            .next_if(|s| !flag(cmd, s))
                            .ok_or_else(|| {
                                usage(cmd, &format!("argument {key}: expected one argument"))
                            })?
                            .as_str(),
                    };
                    if key == "--task" {
                        task = Some(value)
                    } else if key == "--omit" {
                        ids.push(value.to_string());
                    } else {
                        let h = help()?;
                        let name = index()?.alias(value).ok_or_else(|| {
                            usage(
                                cmd,
                                &format!(
                                    "argument --skill: invalid choice: {} (choose from {})",
                                    quoted(value),
                                    h.choices
                                ),
                            )
                        })?;
                        ids.push(name.to_string());
                    }
                    continue;
                }
                ("search", "--") => {
                    return Err(usage(
                        cmd,
                        &format!("ambiguous option: {raw} could match --help, --explain, --omit"),
                    ));
                }
                ("search", "--explain") => explain = true,
                ("route", "--allow-memory") => allow = true,
                ("route", "--no-memory") => deny = true,
                ("route", "--debug") => debug = true,
                ("route", "--json") => {}
                _ => {
                    unknown.push(raw);
                    continue;
                }
            }
            if let Some(extra) = attached {
                return Err(usage(
                    cmd,
                    &format!(
                        "argument {key}: ignored explicit argument {}",
                        quoted(extra)
                    ),
                ));
            }
        } else if query.is_none() {
            query = Some(raw)
        } else {
            extra_after_query = true;
            unknown.push(raw)
        }
    }
    if cmd == "search" && query.is_none() {
        return Err(usage(cmd, "the following arguments are required: query"));
    }
    if !unknown.is_empty() {
        return Err(root_error(&format!(
            "unrecognized arguments: {}",
            unknown.join(" ")
        )));
    }
    let q = query.unwrap_or_default();
    if cmd == "search" {
        return search(q, explain, &ids);
    }
    if task.is_some() && !q.is_empty() {
        return Err(root_error("Supply only one task."));
    }
    let text = task.filter(|s| !s.is_empty()).unwrap_or(q);
    let buffer;
    let input = if text == "-" {
        buffer = stdin()?;
        buffer.as_str()
    } else {
        text
    };
    if ids.is_empty() && input.trim_matches(py_space).is_empty() {
        return Err(root_error("Supply a task, '-' for stdin or --skill ID."));
    }
    let result = index()?
        .route(input, &ids, allow, deny)
        .map_err(|e| format!("VEA: {}", e.strip_prefix("ValueError: ").unwrap_or(&e)))?;
    let out = Route {
        selected_ids: &result.selected_ids,
        memory: result.memory,
        method: debug.then_some(result.method),
        version: debug.then_some(&result.version),
    };
    serde_json::to_string(&out).map_err(|e| e.to_string())
}

fn index() -> Result<&'static port::Index, String> {
    static INDEX: OnceLock<Result<port::Index, String>> = OnceLock::new();
    INDEX
        .get_or_init(|| port::Index::new(include_str!(concat!(env!("OUT_DIR"), "/catalogue.json"))))
        .as_ref()
        .map_err(Clone::clone)
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn score_order_and_pack() -> Result<(), String> {
        let ix = index()?;
        let rows = ix.rank("audit", "", true);
        assert_eq!(rows[0].score, rows[1].score);
        assert!(rows[0].skill < rows[1].skill);
        assert!(ix.rank("SEO", "missing-pack", true).is_empty());
        assert_eq!(
            ix.rank("ＦＦＭＰＥＧ", "", true),
            ix.rank("ffmpeg", "", true)
        );
        Ok(())
    }
    #[test]
    fn consent_and_ambiguity() -> Result<(), String> {
        let ix = index()?;
        assert_eq!(ix.route("memory", &[], false, false)?.memory, "ask");
        let blocked = ix.route(
            "jangan baca dan simpan ke memori",
            &["memory".into()],
            true,
            false,
        )?;
        assert_eq!(blocked.memory, "denied");
        for query in [
            "do not ۳ with memory",
            "no ١, memory",
            "jangan ٢ dengan memori",
            "Do not use ui-audit, memory and code-review",
        ] {
            let result = ix.route(query, &[], true, false)?;
            assert_eq!(result.memory, "denied");
            assert!(result.selected_ids.is_empty());
        }
        assert_eq!(
            ix.route("do not use CSS, recall my last session", &[], true, false)?
                .memory,
            "allowed"
        );
        assert!(blocked.selected_ids.is_empty());
        assert!(
            ix.route("chart seo", &[], false, false)?
                .selected_ids
                .is_empty()
        );
        assert!(ix.route(&"x".repeat(32001), &[], false, false).is_err());
        Ok(())
    }
}
