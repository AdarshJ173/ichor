// Ladybird's repr(C) interface. List memory is read-only for the lifetime
// of the extension. Returned strings are byte slices without a terminator.
#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>

typedef struct Engine Engine;
typedef struct { const uint8_t *ptr; size_t len; } Span;
typedef struct { uint8_t *ptr; size_t len; } Owned;
typedef struct { bool blocked; Owned rewrite; Owned redirect; } Decision;

static inline Span span(const char *s) { return (Span){ (const uint8_t *)s, s ? strlen(s) : 0 }; }
extern Engine *rust_content_blocker_create(const uint8_t *, size_t, void *, void (*)(void *));
extern void rust_content_blocker_free(Engine *);
extern Decision rust_content_blocker_check(const Engine *, Span, Span, Span, Span);
extern Owned rust_content_blocker_cosmetic_css(const Engine *, Span, Span, Span);
extern void ichor_load_scripts(Engine *);
extern Owned ichor_scripts(const Engine *, Span);
extern void rust_content_blocker_free_string(uint8_t *, size_t);
static inline void release(Owned s) { rust_content_blocker_free_string(s.ptr, s.len); }
