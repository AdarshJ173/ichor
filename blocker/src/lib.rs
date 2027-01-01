// The upstream file is kept unchanged. Only the byte-span ABI and panic
// boundary depend on Ladybird's surrounding code.
extern crate self as ak;

pub use std::slice::from_raw_parts as slice_from_raw_parts;

#[repr(C)]
pub struct Span<'a, T> {
    data: *const T,
    len: usize,
    lifetime: std::marker::PhantomData<&'a [T]>,
}

impl<'a, T> Span<'a, T> {
    pub fn new(slice: &'a [T]) -> Self {
        Self {
            data: slice.as_ptr(),
            len: slice.len(),
            lifetime: std::marker::PhantomData,
        }
    }

    fn as_slice(self) -> &'a [T] {
        if self.len == 0 {
            return &[];
        }
        // SAFETY: Native entry points borrow a non-null, immutable span for
        // the duration of the call. No upstream method retains this span.
        unsafe { std::slice::from_raw_parts(self.data, self.len) }
    }
}

mod rust_panic {
    pub fn abort_on_panic<T>(f: impl FnOnce() -> T) -> T {
        // All entry points are extern "C" (non-unwinding). Release builds
        // also use panic=abort, for the web process only.
        f()
    }
}

include!("content_blocker.rs");

/// Our own functions for the lists' script rules. In scripts.js each follows a line with its names.
fn scripts() -> impl Iterator<Item = Resource> {
    use base64::Engine as _;
    const HELP: &str = "ichor-help.js";
    include_str!("scripts.js").split("\n//! ").skip(1).map(|part| {
        let (names, code) = part.split_once('\n').unwrap_or((part, ""));
        let mut names = names.split(' ').map(|name| format!("{name}.js"));
        let name = names.next().unwrap_or_default();
        // A rule can only name what is ApplicationJavascript.
        let (kind, dependencies) = if name == HELP { (MimeType::FnJavascript, vec![]) } else { (MimeType::ApplicationJavascript, vec![HELP.to_owned()]) };
        Resource {
            name,
            aliases: names.collect(),
            kind: ResourceType::Mime(kind),
            dependencies,
            content: base64::prelude::BASE64_STANDARD.encode(code),
            permission: Default::default(),
        }
    })
}

/// What a page gets in place of something blocked that it waits for. In standins.js each follows a line with its names.
fn standins() -> impl Iterator<Item = Resource> {
    use base64::Engine as _;
    let make = |names: &str, kind: MimeType, content: &[u8]| {
        let mut names = names.split(' ').map(str::to_owned);
        Resource {
            name: names.next().unwrap_or_default(),
            aliases: names.collect(),
            kind: ResourceType::Mime(kind),
            dependencies: vec![],
            content: base64::prelude::BASE64_STANDARD.encode(content),
            permission: Default::default(),
        }
    };
    let scripts = include_str!("standins.js").split("\n//! ").skip(1).map(move |part| {
        let (names, code) = part.split_once('\n').unwrap_or((part, ""));
        make(names, MimeType::ApplicationJavascript, code.as_bytes())
    });
    let files: [(&str, MimeType, &[u8]); 9] = [
        ("2x2.png 2x2-transparent.png", MimeType::ImagePng, include_bytes!("standins/2x2.png")),
        ("3x2.png 3x2-transparent.png", MimeType::ImagePng, include_bytes!("standins/3x2.png")),
        ("32x32.png 32x32-transparent.png", MimeType::ImagePng, include_bytes!("standins/32x32.png")),
        ("noop-0.1s.mp3 noopmp3-0.1s abp-resource:blank-mp3", MimeType::AudioMp3, include_bytes!("standins/silence.mp3")),
        ("noop-1s.mp4 noopmp4-1s abp-resource:blank-mp4", MimeType::VideoMp4, include_bytes!("standins/black.mp4")),
        ("noop.json noopjson", MimeType::ApplicationJson, b"{}"),
        ("noop-vast2.xml noop-vmap1.0.xml noopvast-2.0", MimeType::TextXml, br#"<VAST version="2.0"></VAST>"#),
        ("noop-vast3.xml noopvast-3.0", MimeType::TextXml, br#"<VAST version="3.0"></VAST>"#),
        ("noop-vast4.xml noopvast-4.0", MimeType::TextXml, br#"<VAST version="4.0"></VAST>"#),
    ];
    scripts.chain(files.map(|(names, kind, content)| make(names, kind, content)))
}

/// Adds them to upstream's empty stand-ins.
///
/// # Safety
/// - `engine` must be null or a valid pointer returned by `rust_content_blocker_create`, and nothing else may use it now
#[unsafe(no_mangle)]
pub unsafe extern "C" fn ichor_load_scripts(engine: *mut ContentBlockerEngine) {
    if let Some(engine) = unsafe { engine.as_mut() } {
        engine.engine.use_resources(redirect_resources().into_iter().chain(scripts()).chain(standins()));
    }
}

/// What the script rules for this page ask to run before its own scripts, or nothing.
#[unsafe(no_mangle)]
pub extern "C" fn ichor_scripts(engine: Option<&ContentBlockerEngine>, url: ak::Span<'_, u8>) -> ContentBlockerString {
    let (Some(engine), Some(url)) = (engine, as_str(url)) else {
        return ContentBlockerString::default();
    };
    let script = engine.engine.url_cosmetic_resources(url).injected_script;
    string_to_ffi(if script.is_empty() { script } else { format!("(() => {{\n{script}\n}})()") })
}

/// Serialize into owned storage for the offline list builder.
pub fn compile(rules: &str) -> Vec<u8> {
    let bytes = rust_content_blocker_compile(Span::new(rules.as_bytes()));
    if bytes.length == 0 {
        return Vec::new();
    }
    // SAFETY: upstream returns a Box<[u8]> and transfers ownership to us.
    let slice = std::ptr::slice_from_raw_parts_mut(bytes.data, bytes.length);
    unsafe { Box::from_raw(slice) }.into_vec()
}

#[cfg(test)]
mod integration {
    use super::*;

    unsafe extern "C" fn keep(_: *mut c_void) {}

    #[test]
    fn round_trip_through_ladybird_abi() {
        let rules = "||ads.example.com^\n@@||ads.example.com/keep.js$script\n/hit.png$image\n##.ad-banner\nexample.org##.sponsor";
        let compiled = compile(rules);
        let mut aligned = vec![0u64; compiled.len().div_ceil(8)];
        // SAFETY: the u64 allocation is at least compiled.len() bytes and outlives the engine.
        unsafe {
            let ptr = aligned.as_mut_ptr().cast::<u8>();
            ptr.copy_from_nonoverlapping(compiled.as_ptr(), compiled.len());
            let raw = rust_content_blocker_create(ptr, compiled.len(), std::ptr::null_mut(), keep);
            let engine = raw.as_ref().unwrap();
            let top = "https://example.org/";
            let check = |url: &str, kind: &str| {
                let r = rust_content_blocker_check(
                    Some(engine),
                    Span::new(url.as_bytes()),
                    Span::new(top.as_bytes()),
                    Span::new(kind.as_bytes()),
                    Span::new(b"GET"),
                );
                rust_content_blocker_free_string(r.rewritten_url.data, r.rewritten_url.length);
                rust_content_blocker_free_string(r.redirect.data, r.redirect.length);
                r.blocked
            };
            assert!(check("https://ads.example.com/x.js", "script"));
            assert!(!check("https://ads.example.com/keep.js", "script"));
            assert!(!check("https://ads.example.com.invalid/", "script"));
            assert!(check("https://example.org/hit.png", "image"));
            assert!(!check("https://example.org/hit.png", "script"));
            let css = cosmetic_css_for_url(engine, top, &["ad-banner"], &[]);
            assert!(css.contains(".ad-banner") && css.contains(".sponsor"));
            rust_content_blocker_free(raw);
            assert!(rust_content_blocker_create(ptr, 7, std::ptr::null_mut(), keep).is_null());
        }
    }

    #[test]
    fn every_script_rule_reaches_its_function() {
        let names: Vec<&str> = include_str!("scripts.js").lines().filter_map(|line| line.strip_prefix("//! ")).skip(1).flat_map(|line| line.split(' ')).collect();
        assert!(names.len() > 40);
        for name in names {
            let compiled = compile(&format!("example.org##+js({name}, a.b, \"x)\")\nother.org##+js({name})\nexample.org##+js(no-such-thing)"));
            let mut aligned = vec![0u64; compiled.len().div_ceil(8)];
            // SAFETY: as above.
            unsafe {
                let ptr = aligned.as_mut_ptr().cast::<u8>();
                ptr.copy_from_nonoverlapping(compiled.as_ptr(), compiled.len());
                let raw = rust_content_blocker_create(ptr, compiled.len(), std::ptr::null_mut(), keep);
                ichor_load_scripts(raw);
                let read = |url: &str| {
                    let s = ichor_scripts(raw.as_ref(), Span::new(url.as_bytes()));
                    // The ABI returns (NULL, 0) for a page with no matching rules.
                    // Even an empty Rust slice must have a non-null pointer.
                    let text = if s.length == 0 {
                        String::new()
                    } else {
                        std::str::from_utf8(ak::slice_from_raw_parts(s.data, s.length)).unwrap().to_owned()
                    };
                    rust_content_blocker_free_string(s.data, s.length);
                    text
                };
                let script = read("https://www.example.org/page");
                assert!(script.contains("(\"a.b\", ") && script.contains("function icFits("), "{name}: {script}");
                assert_eq!(script.lines().filter(|line| *line == "try {").count(), 1, "{name}");
                assert!(read("https://example.com/").is_empty());
                rust_content_blocker_free(raw);
            }
        }
    }
}
