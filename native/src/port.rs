//! VEA discovery on pinned public metadata. No dynamic loading or file access.
#![forbid(unsafe_code)]
use regex::Regex;
use serde::{Deserialize, Serialize};
use std::collections::{BTreeMap as Map, BTreeSet as Set, HashMap};

use unicode_normalization::UnicodeNormalization;

#[derive(Deserialize)]
struct Guide {
    key: String,
    packs: Vec<String>,
    fields: [String; 4],
    cues: Vec<String>,
    names: Vec<String>,
    veto: Vec<String>,
    cost: i64,
    requires: Vec<String>,
    precedes: Vec<String>,
    validates: Vec<String>,
    enhances: Vec<String>,
    conflicts: Vec<String>,
}
type Recipe = (String, String, Vec<String>, Map<String, i64>);
#[derive(Deserialize)]
struct Data {
    names: Map<String, String>,
    modes: Set<String>,
    veto_names: Vec<(String, String)>,
    rows: Vec<Guide>,
    recipes: Vec<Recipe>,
    patterns: Vec<(String, String)>,
    stop: Set<String>,
    generic_only: Set<String>,
    hints: Vec<Vec<String>>,
    media: Vec<Vec<String>>,
    negative: String,
    post_negative: String,
    existing: String,
    following_veto: String,
    sentence: String,
    search_context: String,
    data_defect: String,
    list_item: String,
    list_actions: Set<String>,
    list_sep: Set<String>,
    list_verbs: Set<String>,
    overhaul: String,
    surface: String,
    prototype_only: String,
    prototype_nouns: Set<String>,
    clause: String,
    silent: String,
    noun: String,
    action: String,
    token: String,
    boundary: String,
    parts: String,
    coord: Set<String>,
    version: String,
    fold: HashMap<char, String>,
    alnum: Vec<[u32; 2]>,
    decimal: Vec<[u32; 2]>,
    parallel: usize,
}

fn space(c: char) -> bool {
    c.is_whitespace() || matches!(c, '\u{1c}'..='\u{1f}')
}
pub(crate) fn in_ranges(c: char, ranges: &[[u32; 2]]) -> bool {
    let n = c as u32;
    ranges
        .get(ranges.partition_point(|r| r[1] < n))
        .is_some_and(|r| r[0] <= n)
}
impl Data {
    fn fold_text(&self, s: &str, clean: bool) -> String {
        let mut out = String::with_capacity(s.len());
        for c in s.nfkc() {
            if clean && matches!(c, '‘' | '’') {
                out.push('\'');
            } else if let Some(f) = self.fold.get(&c) {
                out.push_str(f);
            } else {
                out.push(c);
            }
        }
        out
    }
    fn clean(&self, s: &str) -> String {
        self.fold_text(s, true)
            .split(space)
            .filter(|v| !v.is_empty())
            .collect::<Vec<_>>()
            .join(" ")
    }
    fn word(&self, c: char) -> bool {
        if c.is_ascii() {
            c.is_ascii_alphanumeric()
        } else {
            in_ranges(c, &self.alnum)
        }
    }
    fn normalize(&self, s: &str) -> String {
        self.fold_text(s, false)
            .split(|c| !self.word(c))
            .filter(|x| !x.is_empty())
            .collect::<Vec<_>>()
            .join(" ")
    }
    fn tokens(&self, text: &str) -> Set<String> {
        self.normalize(text)
            .split_whitespace()
            .filter(|s| !self.stop.contains(*s))
            .map(str::to_owned)
            .collect()
    }
    // These patterns contain ASCII literals. Preserve byte offsets and CPython's
    // word boundaries, including combining marks and Unicode decimal digits.
    fn projection(&self, s: &str) -> String {
        self.ascii_mask(s, true)
    }
    fn ascii_mask(&self, s: &str, unicode_digits: bool) -> String {
        let mut out = String::with_capacity(s.len());
        for c in s.chars() {
            if c.is_ascii() {
                out.push(c);
                continue;
            }
            let code = if unicode_digits && in_ranges(c, &self.decimal) {
                '0'
            } else if self.word(c) {
                '_'
            } else {
                '~'
            };
            out.extend(std::iter::repeat_n(code, c.len_utf8()));
        }
        out
    }
}
fn rx(s: &str) -> Result<Regex, String> {
    Regex::new(s).map_err(|e| e.to_string())
}
fn group(s: &str) -> Result<Regex, String> {
    rx(&format!(r"\b(?:{s})\b"))
}
type Posting = Map<String, u64>;
pub(crate) struct Index {
    d: Data,
    postings: Map<String, Posting>,
    rules: Vec<(String, Regex)>,
    recipes: Vec<Regex>,
    neg: Regex,
    post_neg: Regex,
    existing: Regex,
    following_veto: Regex,
    sentence: Regex,
    search_context: Regex,
    data_defect: Regex,
    list_item: Regex,
    prototype_only: Regex,
    clause: Regex,
    silent: Regex,
    noun: Regex,
    action: Regex,
    token: Regex,
    boundary: Regex,
    parts: Regex,
}
#[derive(Serialize, Debug, PartialEq)]
pub(crate) struct Hit {
    pub(crate) cue: u64,
    pub(crate) matched: Set<String>,
    pub(crate) score: u64,
    pub(crate) skill: String,
}
#[derive(Serialize, Debug)]
pub(crate) struct Decision {
    pub(crate) memory: &'static str,
    pub(crate) method: &'static str,
    pub(crate) selected_ids: Vec<String>,
    pub(crate) version: String,
}

impl Index {
    pub(crate) fn new(source: &str) -> Result<Self, String> {
        let d: Data = serde_json::from_str(source).map_err(|e| e.to_string())?;
        let keys: Set<_> = d.rows.iter().map(|r| r.key.as_str()).collect();
        if d.names.values().any(|name| !keys.contains(name.as_str())) {
            return Err("Unresolved catalogue alias".into());
        }
        let mut postings = Map::new();
        for guide in &d.rows {
            if guide.key == "memory" {
                continue;
            }
            let mut posting = Map::new();
            for (text, weight) in guide.fields.iter().zip([1, 3, 5, 6]) {
                for w in d.tokens(text) {
                    posting.insert(w, weight);
                }
            }
            postings.insert(guide.key.clone(), posting);
        }
        let mut rules = Vec::new();
        for (name, pattern) in &d.patterns {
            rules.push((name.clone(), group(pattern)?));
        }
        let recipes = d
            .recipes
            .iter()
            .map(|v| group(&v.1))
            .collect::<Result<Vec<_>, _>>()?;
        Ok(Self {
            neg: rx(&d.negative)?,
            post_neg: rx(&d.post_negative)?,
            existing: rx(&d.existing)?,
            following_veto: rx(&d.following_veto)?,
            sentence: rx(&d.sentence)?,
            search_context: rx(&d.search_context)?,
            data_defect: rx(&d.data_defect)?,
            list_item: rx(&d.list_item)?,
            prototype_only: rx(&d.prototype_only)?,
            clause: rx(&d.clause)?,
            silent: rx(&d.silent)?,
            noun: rx(&d.noun)?,
            action: rx(&d.action)?,
            token: rx(&format!("^(?:{})$", d.token))?,
            boundary: rx(&d.boundary)?,
            parts: rx(&d.parts)?,
            rules,
            recipes,
            d,
            postings,
        })
    }
    pub(crate) fn alias(&self, word: &str) -> Option<&str> {
        self.d.names.get(word).map(String::as_str)
    }
    pub(crate) fn descriptions(&self) -> impl Iterator<Item = (&str, &str)> {
        self.d
            .rows
            .iter()
            .map(|r| (r.key.as_str(), r.fields[0].as_str()))
    }
    pub(crate) fn exact(&self, q: &str, pack: &str) -> Option<&str> {
        let key = self.alias(&q.trim_matches(space).to_lowercase())?;
        self.descriptions().find(|(k, _)| *k == key)?;
        (pack.is_empty()
            || self
                .d
                .rows
                .iter()
                .any(|r| r.key == key && r.packs.iter().any(|p| p == pack)))
        .then_some(key)
    }
    fn clauses(&self, text: &str) -> Vec<(usize, usize, usize)> {
        let mask = self.d.projection(text);
        let mut start = 0;
        let mut result: Vec<(usize, usize, usize)> = Vec::new();
        let mut list_start = 0;
        let mut carry = false;
        for (end, next) in self
            .clause
            .find_iter(&mask)
            .map(|m| (m.start(), m.end()))
            .chain([(mask.len(), mask.len())])
        {
            let part = &mask[start..end];
            let name = part.trim().is_empty()
                || self
                    .list_item
                    .is_match(&text[start..end].replace(['"', '\'', '`', '“', '”', '«', '»'], ""));
            let verb = part.split_whitespace().next().unwrap_or_default();
            let contextual = !self.d.list_verbs.contains(verb)
                && self.existing.is_match(part)
                && self.following_veto.is_match(&mask[end..]);
            let deferred = self.post_neg.is_match(part) || contextual;
            if deferred {
                for (i, stop, _) in &mut result[list_start..] {
                    *stop = *i;
                }
            }
            let continued = carry && name;
            let stop = if continued || deferred {
                start
            } else {
                self.neg.find(part).map_or(end, |m| start + m.start())
            };
            let continues = self.d.list_sep.contains(&mask[end..next]);
            carry = (continued || stop < end) && continues;
            result.push((start, stop, end));
            let subject = matches!(&mask[end..next], "and" | "dan")
                && self.d.list_actions.contains(part.trim());
            if (!name && !subject) || !continues {
                list_start = result.len();
            }
            start = next;
        }
        result
    }
    fn positive(&self, text: &str) -> String {
        let clean = self.d.clean(text);
        self.clauses(&clean)
            .into_iter()
            .map(|(i, j, _)| clean[i..j].trim_matches(space))
            .filter(|s| !s.is_empty())
            .collect::<Vec<_>>()
            .join(" ")
    }
    fn compound(&self, text: &str) -> bool {
        let clean = self.d.clean(text);
        let body = clean.trim_matches(['.', ',', ';', '!', '?', ' ']);
        self.clause.is_match(&self.d.projection(body))
    }
    fn media_match(&self, text: &str) -> Option<(&str, Vec<&str>)> {
        if self.compound(text) {
            return None;
        }
        let padded = format!(" {} ", self.d.normalize(text));
        self.d.media.iter().find_map(|row| {
            let (name, groups) = row.split_first()?;
            let terms = groups
                .iter()
                .map(|group| {
                    group
                        .split('|')
                        .find(|term| padded.contains(&format!(" {term} ")))
                })
                .collect::<Option<Vec<_>>>()?;
            Some((name.as_str(), terms))
        })
    }
    fn new_direction(&self, padded: &str) -> bool {
        let has = |term: &str| !term.is_empty() && padded.contains(&format!(" {term} "));
        self.d
            .rows
            .iter()
            .any(|g| g.key == "reincarnation" && g.cues.iter().any(|cue| has(cue)))
            || (self.d.overhaul.split('|').any(has) && self.d.surface.split('|').any(has))
    }
    fn has_prototype(&self, text: &str) -> bool {
        self.prototype_only.is_match(&self.d.projection(text))
    }
    fn prototype_limited(&self, requested: &str) -> bool {
        if !self.has_prototype(requested) {
            return false;
        }
        let q = self.d.normalize(requested);
        let padded = format!(" {q} ");
        !padded.contains(" frontend ")
            && (q
                .split_whitespace()
                .any(|w| self.d.prototype_nouns.contains(w))
                || self.new_direction(&padded))
    }
    fn hints(&self, q: &str) -> Map<&str, (u64, Set<String>)> {
        let padded = format!(" {} ", self.d.normalize(q));
        let mut ret = Map::new();
        for row in &self.d.hints {
            let Some((name, groups)) = row.split_first() else {
                continue;
            };
            let evidence = groups
                .iter()
                .map(|group| {
                    group
                        .split('|')
                        .find(|term| padded.contains(&format!(" {term} ")))
                })
                .collect::<Option<Vec<_>>>();
            let strength = groups.len() as u64;
            if let Some(terms) = evidence
                && ret
                    .get(name.as_str())
                    .is_none_or(|(old, _)| strength > *old)
            {
                ret.insert(name.as_str(), (strength, self.d.tokens(&terms.join(" "))));
            }
        }
        ret
    }
    fn blocked_guides(&self, negatives: &[String]) -> Set<&str> {
        let mut rejected = Set::new();
        for text in negatives.iter().collect::<Set<_>>() {
            let mut clause = text.clone();
            for (name, key) in &self.d.veto_names {
                let word = format!(" {name} ");
                if clause.contains(&word) {
                    rejected.insert(key.as_str());
                    clause = clause.replace(&word, " ");
                }
            }
            for row in &self.d.rows {
                if row.key != "memory"
                    && row
                        .veto
                        .iter()
                        .any(|term| clause.contains(&format!(" {term} ")))
                {
                    rejected.insert(row.key.as_str());
                }
            }
            for (key, (strength, _)) in self.hints(&clause) {
                if strength >= 2 && key != "vea-data-quality" {
                    rejected.insert(key);
                }
            }
        }
        rejected
    }
    pub(crate) fn rank(&self, q: &str, pack: &str, discover: bool) -> Vec<Hit> {
        // Only discovery filters explicit negative spans. Route already supplies
        // a positive clause and uses the original cue-based intent rules.
        let mut negatives = Vec::new();
        let cleaned;
        let remapped;
        let mut q = q;
        if discover {
            cleaned = self.d.clean(q);
            if let Some(prefix) = self.search_context.find(&cleaned) {
                let rest = &cleaned[prefix.end()..];
                let defect =
                    prefix.as_str().ends_with("avoid ") || prefix.as_str().ends_with("ada ");
                if !defect {
                    q = rest;
                } else if let Some(m) = self.data_defect.find(&self.d.projection(rest)) {
                    remapped = format!("data quality{}", &rest[m.end()..]);
                    q = &remapped;
                }
            }
        }
        let requested = if discover {
            let clean = self.d.clean(q);
            let mut parts = Vec::new();
            for (i, j, end) in self.clauses(&clean) {
                if j < end {
                    negatives.push(format!(" {} ", self.d.normalize(&clean[j..end])));
                }
                let part = clean[i..j].trim_matches(space);
                if !part.is_empty() {
                    parts.push(part);
                }
            }
            parts.join(" ")
        } else {
            String::new()
        };
        let normalized = self
            .d
            .normalize(if negatives.is_empty() { q } else { &requested });
        let words = self.d.tokens(&normalized);
        if words.is_empty() {
            return Vec::new();
        }
        let padded = format!(" {normalized} ");
        let mut hints = if discover {
            self.hints(&requested)
        } else {
            Map::new()
        };
        let focus = if discover && !self.compound(q) {
            self.media_match(&requested).map(|(name, terms)| {
                if !name.is_empty() {
                    hints.insert(name, (terms.len() as u64, self.d.tokens(&terms.join(" "))));
                }
                name
            })
        } else {
            None
        };
        if focus == Some("") {
            return Vec::new();
        }
        let rows = self
            .d
            .rows
            .iter()
            .filter(|r| r.key != "memory" && (pack.is_empty() || r.packs.iter().any(|p| p == pack)))
            .filter(|r| {
                r.key != "reincarnation"
                    || hints.contains_key(r.key.as_str())
                    || self.new_direction(&padded)
            })
            .collect::<Vec<_>>();
        let n = rows.len() as u64;
        let rarity: Map<_, _> = words
            .iter()
            .map(|w| {
                let freq = rows
                    .iter()
                    .filter(|g| self.postings[&g.key].contains_key(w))
                    .count() as u64;
                (w, 100 * (n + 1) / (freq + 1))
            })
            .collect();
        let mut result = Vec::new();
        let mut supported = Set::new();
        let requested_words = format!(" {} ", self.d.normalize(&requested));
        for r in rows {
            let mut hits = Set::new();
            let mut total = 0;
            for (word, weight) in &rarity {
                if let Some(mult) = self.postings[&r.key].get(*word) {
                    total += weight * mult;
                    hits.insert((*word).clone());
                }
            }
            let count = hits.len() as u64;
            let strength = if let Some((value, evidence)) = hints.get(r.key.as_str()) {
                hits.extend(evidence.iter().cloned());
                *value
            } else {
                0
            };
            if count == 0 && strength == 0 {
                continue;
            }
            let cue = r
                .cues
                .iter()
                .filter(|s| !s.is_empty() && padded.contains(&format!(" {s} ")))
                .map(|s| s.split_whitespace().count() as u64)
                .max()
                .unwrap_or(0);
            if discover
                && (cue > 0
                    || strength > 0
                    || r.names
                        .iter()
                        .any(|term| requested_words.contains(&format!(" {term} "))))
            {
                supported.insert(r.key.as_str());
            }
            let score = total * count / words.len() as u64 + 200 * (n + 1) * cue.max(strength);
            result.push(Hit {
                skill: r.key.clone(),
                cue,
                score,
                matched: hits,
            });
        }
        if discover {
            let denied = self.blocked_guides(&negatives);
            if self.prototype_limited(&requested) {
                result.retain(|r| r.skill != "vea-code-frontend");
            }
            if !supported.is_empty() || !negatives.is_empty() {
                result.retain(|r| {
                    supported.contains(r.skill.as_str()) && !denied.contains(r.skill.as_str())
                });
            } else {
                let minimum = if self.d.tokens(&requested).len() > 2 {
                    2
                } else {
                    1
                };
                result.retain(|r| r.matched.difference(&self.d.generic_only).count() >= minimum);
            }
            if let Some(name) = focus {
                result.retain(|r| {
                    name == r.skill
                        || (!r.skill.starts_with("vea-video-")
                            && r.skill != "vea-localize-interface")
                });
            }
        }
        result.sort_by(|a, b| b.score.cmp(&a.score).then(a.skill.cmp(&b.skill)));
        result
    }
    fn intents(&self, text: &str) -> Vec<String> {
        if text.chars().count() > 4096 {
            return vec![];
        }
        let mut normal = self.d.clean(text);
        let bounded = self.has_prototype(&normal) && {
            let requested = self.positive(&normal);
            self.has_prototype(&requested)
                && self.new_direction(&format!(" {} ", self.d.normalize(&requested)))
        };
        if bounded
            || (self.has_prototype(&normal) && self.prototype_limited(&self.positive(&normal)))
        {
            // The projected string preserves byte offsets. Replace in reverse
            // order so non-ASCII text outside each format qualifier survives.
            let mask = self.d.projection(&normal);
            let ranges = self
                .prototype_only
                .find_iter(&mask)
                .map(|m| m.range())
                .collect::<Vec<_>>();
            for range in ranges.into_iter().rev() {
                normal.replace_range(range, " ");
            }
        }
        let spans = self.clauses(&normal);
        if spans.len() > 16 {
            return vec![];
        }
        let mut chosen = Vec::new();
        for (i, j, _) in spans {
            if let Some((name, _)) = self.media_match(&normal[i..j]) {
                if !name.is_empty() && !chosen.iter().any(|k| k == name) {
                    chosen.push(name.to_string());
                }
                continue;
            }
            let rows = self.rank(&normal[i..j], "", false);
            let fallback = bounded && !rows.iter().any(|r| r.cue > 0);
            let mut candidates = rows
                .into_iter()
                .filter(|v| v.cue > 0 || (fallback && v.skill == "reincarnation"));
            let Some(first) = candidates.next() else {
                continue;
            };
            if candidates
                .next()
                .is_some_and(|s| first.cue <= s.cue || 4 * first.score < 5 * s.score)
            {
                return vec![];
            }
            if !chosen.contains(&first.skill) {
                chosen.push(first.skill)
            }
        }
        chosen
    }
    fn denied(&self, text: &str) -> bool {
        let clean = self.d.clean(text);
        // The Memory tokenizer uses [a-z0-9], not Unicode decimal digits.
        // These code points still count as word characters for its other branches.
        let mask = self.d.ascii_mask(&clean, false);
        if self
            .clauses(&clean)
            .iter()
            .any(|&(_, j, end)| j < end && self.noun.is_match(&mask[j..end]))
        {
            return true;
        }
        if self.sentence.split(&mask).any(|s| {
            self.neg.find(s).is_some_and(|m| {
                self.noun.is_match(s)
                    && (self.noun.is_match(&s[m.start()..]) || self.post_neg.is_match(s))
            })
        }) {
            return true;
        }
        if self
            .boundary
            .split(&mask)
            .any(|c| (self.noun.is_match(c) || self.action.is_match(c)) && self.neg.is_match(c))
        {
            return true;
        }
        let mut active = false;
        for item in self.parts.find_iter(&mask).map(|m| m.as_str()) {
            if matches!(
                item,
                "." | "!" | "?" | ";" | "\n" | "but" | "tapi" | "namun"
            ) {
                active = false
            } else if self.neg.find(item).is_some_and(|m| m.as_str() == item) {
                active = true
            } else if self.token.is_match(item) {
                if active {
                    return true;
                }
            } else if active && item != "," && !self.d.coord.contains(item) {
                active = false
            }
        }
        false
    }

    // Route only uses the core profile's default budget and no optional additions.
    fn recipe(&self, text: &str) -> Vec<String> {
        let task = self.positive(text);
        if task.chars().count() > 4096 || matches!(self.media_match(&task), Some(("", _))) {
            return vec![];
        }
        let mask = self.d.projection(&self.d.clean(&task));
        let working = self.silent.replace_all(&mask, " ");
        let silent = matches!(&working, std::borrow::Cow::Owned(_));
        let cleaned = working.split_whitespace().collect::<Vec<_>>().join(" ");
        let mut hits = self
            .recipes
            .iter()
            .zip(&self.d.recipes)
            .filter(|(p, _)| p.is_match(&cleaned));
        let Some((_, (recipe, _, required, weights))) = hits.next() else {
            return vec![];
        };
        if hits.next().is_some() || self.neg.is_match(&cleaned) || (silent && recipe != "video") {
            return vec![];
        }
        let mut plans = Vec::new();
        let options: &[&str] = if recipe == "video" {
            &["vea-code-animation", "vea-video-generate"]
        } else {
            &[""]
        };
        for alt in options {
            let mut nodes = required.iter().cloned().collect::<Set<_>>();
            if !alt.is_empty() {
                nodes.insert((*alt).to_string());
            }
            loop {
                let before = nodes.len();
                for r in &self.d.rows {
                    if nodes.contains(&r.key) {
                        nodes.extend(r.requires.iter().cloned());
                    }
                }
                if before == nodes.len() {
                    break;
                }
            }
            let rows = self
                .d
                .rows
                .iter()
                .filter(|r| nodes.contains(&r.key))
                .collect::<Vec<_>>();
            if nodes.contains("memory")
                || rows
                    .iter()
                    .any(|r| r.conflicts.iter().any(|v| nodes.contains(v)))
            {
                continue;
            }
            let cost = rows.iter().map(|r| r.cost).sum::<i64>();
            if cost > 25600 {
                continue;
            }
            let mut pending = nodes.clone();
            let mut order = Vec::new();
            let mut layers = 0;
            while !pending.is_empty() {
                let ready = pending
                    .iter()
                    .filter(|k| {
                        rows.iter().all(|r| {
                            if r.key.as_str() == k.as_str() {
                                !r.requires
                                    .iter()
                                    .chain(&r.validates)
                                    .any(|v| pending.contains(v))
                            } else {
                                !pending.contains(&r.key) || !r.precedes.contains(k)
                            }
                        })
                    })
                    .take(self.d.parallel)
                    .cloned()
                    .collect::<Vec<_>>();
                if ready.is_empty() {
                    break;
                }
                for k in ready {
                    pending.remove(&k);
                    order.push(k);
                }
                layers += 1;
            }
            if !pending.is_empty() {
                continue;
            }
            let mut loss = layers + 6 * i64::from(nodes.contains("vea-video-generate"));
            for r in rows {
                loss += (r.cost + 199) / 200 - weights.get(&r.key).copied().unwrap_or(0);
                loss -= r.enhances.iter().filter(|k| nodes.contains(*k)).count() as i64;
            }
            plans.push(((loss, cost, nodes.len(), nodes), order));
        }
        plans
            .into_iter()
            .min_by(|a, b| a.0.cmp(&b.0))
            .map(|v| v.1)
            .unwrap_or_default()
    }
    pub(crate) fn route(
        &self,
        task: &str,
        ids: &[String],
        allow: bool,
        deny: bool,
    ) -> Result<Decision, String> {
        if task.chars().count() > 32000 {
            return Err(
                "ValueError: Use a short task description (up to 32000 characters).".into(),
            );
        }
        let text = self.d.clean(task);
        let mut selected = Vec::new();
        for k in ids {
            if !selected.contains(k) {
                selected.push(k.clone());
            }
        }
        if selected.is_empty() {
            if let Some(k) = self.alias(&text) {
                selected.push(k.to_string());
            } else {
                let mask = self.d.projection(&text);
                let clauses = self.clauses(&text);
                for (name, pattern) in &self.rules {
                    if pattern.find_iter(&mask).any(|m| {
                        let idx = clauses.partition_point(|(i, _, _)| *i <= m.start());
                        idx > 0 && m.start() < clauses[idx - 1].1
                    }) {
                        selected.push(name.clone());
                    }
                }
                let intents = self.intents(&text);
                if intents == ["vea-video-edit"]
                    && matches!(self.media_match(&text), Some(("vea-video-edit", _)))
                {
                    selected.retain(|name| name != "clear-writing");
                }
                for name in intents {
                    let mockup =
                        name == "reincarnation" && self.has_prototype(&self.positive(&text));
                    if !selected.contains(&name)
                        && (selected.is_empty() || name.starts_with("vea-") || mockup)
                    {
                        selected.push(name)
                    }
                }
                let negatives: Vec<_> = clauses
                    .iter()
                    .filter(|(_, j, end)| j < end)
                    .map(|&(_, j, end)| format!(" {} ", self.d.normalize(&text[j..end])))
                    .collect();
                if !negatives.is_empty() {
                    let name = self.positive(&text);
                    if let Some(id) = self.alias(&name).filter(|id| *id != "memory") {
                        selected = if self.d.modes.contains(&name) {
                            vec![]
                        } else {
                            vec![id.to_string()]
                        };
                    }
                }
                let inferred_recipe = selected.is_empty();
                if inferred_recipe && !self.prototype_limited(&self.positive(&text)) {
                    selected = self.recipe(&text);
                }
                if !negatives.is_empty() {
                    let initial = selected.len();
                    let denied = self.blocked_guides(&negatives);
                    selected.retain(|key| !denied.contains(key.as_str()));
                    if inferred_recipe
                        && (selected.len() != initial
                            || negatives.len() > 16
                            || negatives.iter().any(|clause| {
                                self.blocked_guides(std::slice::from_ref(clause)).is_empty()
                            }))
                    {
                        selected.clear();
                    }
                }
            }
        }
        let private = selected.iter().any(|s| s == "memory");
        let memory = if deny || self.denied(&text) {
            "denied"
        } else if !private {
            "unused"
        } else if allow {
            "allowed"
        } else {
            "ask"
        };
        if memory != "allowed" {
            selected.retain(|s| s != "memory");
        }
        Ok(Decision {
            memory,
            selected_ids: selected,
            method: if ids.is_empty() {
                "en-id-phrase-match"
            } else {
                "explicit"
            },
            version: self.d.version.clone(),
        })
    }
}
// This same module is linked directly into the opt-in CLI. The comparison adapter
// includes all scores even when the command would return only an exact match.
pub fn evaluate(query: String, pack: String, catalogue: String) -> Result<String, String> {
    let ix = Index::new(&catalogue).map_err(|_| "ValueError: Invalid catalogue")?;
    let rows = ix.rank(&query, &pack, true);
    let exact = ix.exact(&query, &pack);
    let route = ix.route(&query, &[], false, false)?;
    serde_json::to_string(&(rows, exact, route)).map_err(|e| e.to_string())
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn rejects_invalid_metadata() {
        for bad in ["", "[]", "{", "{}"] {
            assert_eq!(
                evaluate(String::new(), String::new(), bad.into()),
                Err("ValueError: Invalid catalogue".into())
            );
        }
    }
    #[test]
    fn python_character_boundaries() {
        assert!(space('\u{1f}'));
        assert!(!space('\u{200b}'));
        assert!(in_ranges('b', &[[97, 99]]));
        assert!(!in_ranges('d', &[[97, 99]]));
    }
}
