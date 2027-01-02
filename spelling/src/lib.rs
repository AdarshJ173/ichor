//! Checks spelling with dictionaries in Hunspell's format. `pkg/gtkweb/shim/spelling.h` opens this library when somebody
//! writes the first word, so a browser that is only read in never loads it.
//!
//! A dictionary is a file from somewhere else. Whatever goes wrong with one, the word counts as right and Ichor goes on.
use std::collections::HashSet;
use std::ffi::{CStr, CString, OsStr, c_char};
use std::os::unix::ffi::OsStrExt;
use std::panic::{AssertUnwindSafe, catch_unwind};

const RIGHT: i32 = 1;
const WRONG: i32 = 0;
/// Written with letters this dictionary doesn't have, so it can't say.
const FOREIGN: i32 = 2;
/// No dictionary is anywhere near this size. The largest known one, Hungarian, has about 5 MB.
const LIMIT: u64 = 64 << 20;

pub struct Speller {
    dictionary: spellbook::Dictionary,
    letters: HashSet<char>,
}

/// Old dictionaries are not written in UTF-8, and say so in the first lines of their rules.
fn encoding(rules: &[u8]) -> &'static encoding_rs::Encoding {
    for line in rules.split(|b| *b == b'\n').take(200) {
        let line = String::from_utf8_lossy(line);
        if let Some(name) = line.trim_start_matches('\u{feff}').strip_prefix("SET ") {
            let name = name.trim();
            let name = if name.to_ascii_uppercase().starts_with("ISO8859") { format!("iso-{}", &name[3..]) } else { name.to_string() };
            let name = name.to_ascii_lowercase().replace("microsoft-cp", "windows-");
            return encoding_rs::Encoding::for_label(name.as_bytes()).unwrap_or(encoding_rs::UTF_8);
        }
    }
    encoding_rs::UTF_8
}

fn read(path: &CStr) -> Option<Vec<u8>> {
    let path = OsStr::from_bytes(path.to_bytes());
    (std::fs::metadata(path).ok()?.len() <= LIMIT).then(|| std::fs::read(path).ok())?
}

fn open(rules: &CStr, words: &CStr) -> Option<Speller> {
    let (rules, words) = (read(rules)?, read(words)?);
    let how = encoding(&rules);
    let (rules, _, _) = how.decode(&rules);
    let (words, _, _) = how.decode(&words);
    let mut letters = HashSet::new();
    for line in words.lines().skip(1) {
        letters.extend(line.split(['/', '\t']).next().unwrap_or("").chars().filter(|c| c.is_alphabetic()).flat_map(char::to_lowercase));
    }
    Some(Speller { dictionary: spellbook::Dictionary::new(&rules, &words).ok()?, letters })
}

/// Names, abbreviations, addresses and numbers are nobody's mistake.
fn no_word(word: &str) -> bool {
    let mut letters = word.chars().filter(|c| c.is_alphabetic());
    let Some(_) = letters.next() else { return true };
    word.chars().any(|c| c.is_ascii_digit() || "._@/\\:#&=+~".contains(c))
        || letters.any(char::is_uppercase)
}

fn check(s: &Speller, word: &str) -> i32 {
    // What the page calls one word may still have its quotes.
    let word = word.trim_matches(|c: char| !c.is_alphanumeric());
    if no_word(word) { return RIGHT }
    if s.dictionary.check(word) { return RIGHT }
    if word.chars().filter(|c| c.is_alphabetic()).flat_map(char::to_lowercase).any(|c| !s.letters.contains(&c)) { return FOREIGN }
    // "state-of-the-art" is in no dictionary, its parts are.
    if word.contains(['-', '–']) && word.split(['-', '–']).all(|part| part.is_empty() || no_word(part) || s.dictionary.check(part)) { return RIGHT }
    WRONG
}

fn suggest(s: &Speller, word: &str) -> Vec<String> {
    let mut out = Vec::new();
    s.dictionary.suggest(word.trim_matches(|c: char| !c.is_alphanumeric()), &mut out);
    out.truncate(6);
    out
}

/// # Safety
/// Both are paths that end with a zero.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn ichor_spell_open(rules: *const c_char, words: *const c_char) -> *mut Speller {
    let (rules, words) = unsafe { (CStr::from_ptr(rules), CStr::from_ptr(words)) };
    catch_unwind(|| open(rules, words)).ok().flatten().map_or(std::ptr::null_mut(), |s| Box::into_raw(Box::new(s)))
}

/// # Safety
/// `s` came from `ichor_spell_open` and is closed only once.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn ichor_spell_close(s: *mut Speller) {
    if !s.is_null() { drop(unsafe { Box::from_raw(s) }) }
}

/// # Safety
/// `s` is open, and `word` has `n` bytes.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn ichor_spell_check(s: *const Speller, word: *const u8, n: usize) -> i32 {
    let (s, word) = unsafe { (&*s, std::slice::from_raw_parts(word, n)) };
    let Ok(word) = std::str::from_utf8(word) else { return RIGHT };
    catch_unwind(AssertUnwindSafe(|| check(s, word))).unwrap_or(RIGHT)
}

/// Better words, one on a line. Give them back with `ichor_spell_free`.
/// # Safety
/// As above.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn ichor_spell_suggest(s: *const Speller, word: *const u8, n: usize) -> *mut c_char {
    let (s, word) = unsafe { (&*s, std::slice::from_raw_parts(word, n)) };
    let all = std::str::from_utf8(word).ok().and_then(|word| catch_unwind(AssertUnwindSafe(|| suggest(s, word))).ok()).unwrap_or_default();
    CString::new(all.join("\n")).unwrap_or_default().into_raw()
}

/// # Safety
/// `text` came from `ichor_spell_suggest`.
#[unsafe(no_mangle)]
pub unsafe extern "C" fn ichor_spell_free(text: *mut c_char) {
    if !text.is_null() { drop(unsafe { CString::from_raw(text) }) }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn english(name: &str) -> Speller {
        let path = |end: &str| CString::new(format!("{}/words/{name}.{end}", env!("CARGO_MANIFEST_DIR"))).unwrap();
        open(&path("aff"), &path("dic")).unwrap()
    }

    #[test]
    fn tells_right_from_wrong() {
        let s = english("en_US");
        for right in ["color", "Color", "don't", "don’t", "'quoted'", "state-of-the-art", "iPhone", "NASA", "mp3", "github.com", "21st", "…"] {
            assert_eq!(check(&s, right), RIGHT, "{right}");
        }
        for wrong in ["colr", "recieve", "definately", "teh", "Wierd", "well-knwon"] { assert_eq!(check(&s, wrong), WRONG, "{wrong}"); }
        for foreign in ["नमस्ते", "привет", "Straße", "naïve", "Zoë"] { assert_eq!(check(&s, foreign), FOREIGN, "{foreign}"); }
        assert_eq!(check(&s, "colour"), WRONG);
        assert_eq!(check(&english("en_GB"), "colour"), RIGHT);
    }

    #[test]
    fn knows_better() {
        let s = english("en_US");
        for (wrong, right) in [("recieve", "receive"), ("definately", "definitely"), ("teh", "the"), ("wierd", "weird"), ("seperate", "separate"), ("occured", "occurred")] {
            let all = suggest(&s, wrong);
            assert!(all.iter().take(3).any(|w| w == right), "{wrong}: {all:?}");
        }
    }

    #[test]
    fn reads_old_files_and_survives_broken_ones() {
        let dir = std::env::temp_dir().join(format!("ichor-spell-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let put = |name: &str, data: &[u8]| { let p = dir.join(name); std::fs::write(&p, data).unwrap(); CString::new(p.to_str().unwrap()).unwrap() };
        let s = open(&put("a.aff", b"SET ISO8859-1\n"), &put("a.dic", b"1\nStra\xdfe\n")).unwrap();
        assert_eq!(check(&s, "Straße"), RIGHT);
        for (rules, words) in [(&b"\xff\xfe\0"[..], &b"\0\0"[..]), (b"PFX A Y 99999\n", b"x\n"), (b"SFX B Y 1\nSFX B 0 \xe2", b"999999999999\na/B\n"), (b"", b"")] {
            let (rules, words) = (put("b.aff", rules), put("b.dic", words));
            let p = unsafe { ichor_spell_open(rules.as_ptr(), words.as_ptr()) };
            if !p.is_null() { unsafe { ichor_spell_check(p, b"word".as_ptr(), 4); ichor_spell_close(p) } }
        }
        std::fs::remove_dir_all(&dir).unwrap();
    }
}
