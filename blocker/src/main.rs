// Offline list compiler. The browser never downloads or parses subscriptions.
use std::{env, fs, io, process};

/// Lists mark what is only for some browsers: !#if env_mobile ... !#else ... !#endif. Of those they know, Safari is next to us.
fn for_us(list: &str) -> String {
    let holds = |word: &str| matches!(word, "env_safari" | "cap_user_stylesheet" | "true");
    let fits = |what: &str| {
        what.split("||").any(|all| all.split("&&").map(str::trim).all(|one| one.strip_prefix('!').map_or_else(|| holds(one), |other| !holds(other.trim()))))
    };
    let (mut open, mut kept) = (Vec::new(), String::with_capacity(list.len()));
    for line in list.lines() {
        if let Some(what) = line.strip_prefix("!#if ") {
            open.push(fits(what));
        } else if line.starts_with("!#else") {
            if let Some(last) = open.last_mut() { *last = !*last; }
        } else if line.starts_with("!#endif") {
            open.pop();
        } else if open.iter().all(|yes| *yes) {
            kept.push_str(line);
            kept.push('\n');
        }
    }
    kept
}

#[test]
fn only_what_is_for_us() {
    let list = "a\n!#if env_mobile\nb\n!#else\nc\n!#if env_safari && !env_firefox\nd\n!#endif\n!#endif\n!#if env_chromium || !ext_abp\ne\n!#endif\nf";
    assert_eq!(for_us(list), "a\nc\nd\ne\nf\n");
}

fn main() -> io::Result<()> {
    let mut args = env::args_os().skip(1);
    let Some(output) = args.next() else {
        eprintln!("usage: ichor-filter OUTPUT LIST...");
        process::exit(64);
    };
    let mut rules = String::new();
    for path in args {
        let input = fs::read_to_string(&path)?;
        if input.is_empty()
            || input.contains('\0')
            || input.trim_start().starts_with('<')
            || rules.len() + input.len() > 48 * 1024 * 1024
        {
            return Err(io::Error::new(
                io::ErrorKind::InvalidData,
                "empty, oversized or invalid filter list",
            ));
        }
        rules.push_str(&for_us(&input));
    }
    if rules.is_empty() {
        process::exit(64);
    }
    let compiled = ichor_filter::compile(&rules);
    if compiled.is_empty() {
        return Err(io::Error::new(
            io::ErrorKind::InvalidData,
            "compiling rules failed",
        ));
    }
    eprintln!(
        "Compiled {} input lines into {} bytes",
        rules.lines().count(),
        compiled.len()
    );
    fs::write(output, compiled)
}
