// Implements the string part of vea_engine.check (VEA 3.3.0).
// Python str.splitlines and str.strip include more than LF, CR and Unicode White_Space.
pub const MARKER: &str = "**Check the result.** ";

pub fn first_check(suffix: &str) -> Result<&str, &'static str> {
    if suffix.is_empty() {
        return Err("IndexError: list index out of range");
    }
    let is_break =
        |c| matches!(c, '\n'..='\r' | '\u{1c}'..='\u{1e}' | '\u{85}' | '\u{2028}' | '\u{2029}');
    let line = suffix.split(is_break).next().unwrap_or_default();
    Ok(line.trim_matches(|c: char| c.is_whitespace() || matches!(c, '\u{1c}'..='\u{1f}')))
}
