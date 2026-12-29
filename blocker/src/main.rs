// Offline list compiler. The browser never downloads or parses subscriptions.
use std::{env, fs, io, process};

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
        rules.push_str(&input);
        rules.push('\n');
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
