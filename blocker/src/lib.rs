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
}
