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
