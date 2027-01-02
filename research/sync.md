# The same day on every computer of yours

As of 3 January 2027. How Ichor keeps devices in step, why it is done this way, and the protocol. Tasks are in step since 3 January 2027, see `pkg/core/sync.blood` (who is right), `pkg/shell/sync.blood` (when to talk) and `pkg/gtkweb/shim/sync.h` (sealing). Bookmarks, tabs and settings are not built yet.

## What is proven, and what went wrong

| Who | What they do | What went wrong |
|---|---|---|
| Mozilla, first Sync (2011) | Sealed on the device, devices introduced to each other, no password needed | [For a while most accounts had only one device](https://blog.mozilla.org/warner/2014/04/02/pairing-problems/). People took it for a backup, and lost everything with the device. They also had to choose a password that did nothing |
| Brave | No account, [a sync code of words, or a QR code](https://community.brave.app/t/brave-sync-code-changes-only-the-25th-word-while-the-first-24-words-remain-unchanged/656423) | The last word changes all the time, and people take it for a fault. A code written down stops working |
| Mullvad | [A random number is the whole account](https://mullvad.net/en/blog/mullvads-account-numbers-get-longer-and-safer), no email address | A lost number is hard to get back, and they say so |
| Firefox today | Account with a password, sealed by default | December 2026: one command for "delete the whole collection" was ignored by the server, and [old bookmarks came back over restored ones](https://bugzilla.mozilla.org/show_bug.cgi?id=2101791) |

## 90% the same, 10% ours

The same: sealed on the device, and a code that brings in the next one.

Ours:

1. **One code, for good.** 32 letters, eight groups of four, no letters that look alike. It never changes. It is the account, the password and the key. A letter typed wrong is noticed nearly always (255 of 256).
2. **It is a backup, because people use it as one.** Switching sync on ends with the code on the screen and the advice to write it down. A reminder for those who didn't is not built yet.
3. **Nothing can wipe everything.** The server only knows single items. The one exception is deleting the account, which needs a header of its own.
4. **Thirty days back.** Replaced versions stay for 30 days. A mistake on one device can be taken back on all.
5. **No doubles.** An item's name comes from what it is: the same bookmark has the same name on every device, so two lists become one.
6. **Two devices never do the same task.** Whoever takes a task writes that down first, and the server lets only one of them through.
7. **Anyone can run the server.** One program of 3.6 MB, one file, no other services.

## What the server knows

The account's name (random), the hash of its token, how many items there are, when they change and roughly how large they are (in steps of 256 bytes). And the network address a device comes from: it is not written down, but whoever runs the server or the line could see it. It doesn't know what an item is, whose it is, or whether two accounts have the same one.

It could hold something back or show an old version. Every item therefore says inside when it was changed, and an older one never replaces a newer one on a device.

## The code and the keys

- `secret`: 19 random bytes. The code is the secret and the first byte of `SHA-256("ichor code 1" + secret)`, 160 bits, in Crockford's letters `0123456789abcdefghjkmnpqrstvwxyz`. When reading: capitals count as small ones, `o` is `0`, `i` and `l` are `1`, everything else is skipped.
- `HKDF-SHA256(secret, no salt, info)` gives, with `info`: `ichor sync 1 account` the account (18 bytes), `ichor sync 1 token` the token (32), `ichor sync 1 names` the key for names (32), and `ichor sync 1 item ` followed by an item's name the key of that item (32).
- An item's name: the first 18 bytes of `HMAC-SHA256(names, kind + "\n" + key)`.
- An item's data: byte `1`, 12 random bytes, and AES-256-GCM of the padded text, with the name as additional data. Padded: four bytes of length (big end first), the text, zeros up to a multiple of 256.
- All of it is written in base64url without `=`.

`sync/vectors.json` has fixed examples. Every version of this code has to give exactly those.

## Talking to the server

`Authorization: Bearer ACCOUNT.TOKEN` on every request. Behind TLS.

| Request | Answer |
|---|---|
| `PUT /v1/account` | 204. Opens it, and may be repeated |
| `GET /v1/items?since=SEQ&wait=SECONDS` | `{"seq", "more", "items": [{"id", "seq", "data"}]}`. What is newer than `since`, oldest first. With `wait`, up to 50 s, the answer comes as soon as there is something. With `more`, ask again from the new `seq` at once |
| `GET /v1/items?at=TIME&since=SEQ` | The same, as everything was at that Unix time, up to 30 days back. `since` goes through the parts |
| `POST /v1/items` with `{"items": [{"id", "base", "data"}]}` | `{"seq", "done": [{"id", "seq"}], "clash": [{"id", "seq", "data"}]}`. `base` is the version a change is based on, 0 for something new. What somebody else changed since comes back in `clash`, and nothing was overwritten |
| `DELETE /v1/account` with `x-delete-everything: yes` | 204. Gone from the disk too |

401: no such account or wrong token, without saying which. 507: full. Limits: 256 KiB for each item, 50,000 items and 64 MiB for each account, 500 items and 4 MiB for each request.

## Items

Each text is JSON with `kind`, `key`, `at` (milliseconds, when it was changed), `rank` (its place among the others, the smaller the higher up) and `body`. When it was deleted it has `"gone": true` instead of `rank` and `body`.

A version that doesn't know a `kind` leaves it alone, and fetches it once it does. A new field in a `body` is lost when an older version changes that item, so new fields need a value that does no harm when they are missing.

| `kind` | `key` | Holds |
|---|---|---|
| `task` | Random, made once | `core.todo.Sent`. `by` and `till`: the device that is about to do it, and until when nobody else may |
| `bookmark`, not built | The address | Title, folder, place |
| `tabs`, not built | The device | Its name and its open tabs. Private ones never |
| `setting`, not built | The setting's name | Its value. Not those that belong to a device, like the window or this computer's graphics |
| `visit`, not built | The day and the device | Addresses and times of that day. Only when switched on |

**Two changes to the same item:** the later `at` wins as a whole. Equally late: the one the server had first. A change is always later than the version it changes, even when the clock runs behind. Simple, and the same on every device. The other version stays on the server for 30 days.

**Who does a task of Ichor's:** a device writes `by` with `base` set, and begins only when that is in `done`. `by` runs out after two minutes: until then it has begun, and the alarm has moved on for everybody. When the server can't be reached, a device begins without asking: twice is better than never, and it buys nothing without a yes.

**A list that got lost:** when the file with the tasks is damaged or empty at the start, it is fetched again. Nobody takes that for "all deleted".

## Not decided

Where it runs, what it costs, and who pays for it: the owner. Until then it runs on the person's own computer, or in tests.
