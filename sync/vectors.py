"""The sealing of `research/sync.md` in its plainest form. Prints fixed examples that every other version has to match.
usage: python3 sync/vectors.py >sync/vectors.json, and --check to compare"""
import base64
import ctypes
import ctypes.util
import hashlib
import hmac
import json
import pathlib
import sys

# Ichor itself seals with libgcrypt, and the phone with Android's own. This is OpenSSL, so the examples compare different hands.
ssl = ctypes.CDLL(ctypes.util.find_library("crypto"))
for f in ("EVP_CIPHER_CTX_new", "EVP_aes_256_gcm"):
    getattr(ssl, f).restype = ctypes.c_void_p


def gcm(key, nonce, text, about, tag=None):
    """Seals, or with a tag opens. AES-256-GCM."""
    c, n, out = ctypes.c_void_p(ssl.EVP_CIPHER_CTX_new()), ctypes.c_int(), ctypes.create_string_buffer(len(text) + 16)
    way = 1 if tag is None else 0
    assert ssl.EVP_CipherInit_ex(c, ctypes.c_void_p(ssl.EVP_aes_256_gcm()), None, key, nonce, way) == 1
    assert ssl.EVP_CipherUpdate(c, None, ctypes.byref(n), about, len(about)) == 1
    assert ssl.EVP_CipherUpdate(c, out, ctypes.byref(n), text, len(text)) == 1
    if tag is not None:
        assert ssl.EVP_CIPHER_CTX_ctrl(c, 0x11, 16, tag) == 1
    fine, end = ssl.EVP_CipherFinal_ex(c, ctypes.create_string_buffer(16), ctypes.byref(n)), ctypes.create_string_buffer(16)
    assert fine == 1, "sealed by somebody else, or changed on the way"
    if tag is None:
        assert ssl.EVP_CIPHER_CTX_ctrl(c, 0x10, 16, end) == 1
    ssl.EVP_CIPHER_CTX_free(c)
    return out.raw[:len(text)] + (end.raw if tag is None else b"")

LETTERS = "0123456789abcdefghjkmnpqrstvwxyz"  # Crockford's: no i, l, o or u.


def code(secret):
    """19 bytes as 32 letters: 152 bits, and 8 that tell when a letter is wrong."""
    whole = int.from_bytes(secret + hashlib.sha256(b"ichor code 1" + secret).digest()[:1], "big")
    text = "".join(LETTERS[whole >> 5 * (31 - n) & 31] for n in range(32))
    return "-".join(text[n:n + 4] for n in range(0, 32, 4))


def secret_of(text):
    text = text.lower().replace("o", "0").replace("i", "1").replace("l", "1")
    text = "".join(c for c in text if c in LETTERS)
    if len(text) != 32:
        return None
    whole = 0
    for c in text:
        whole = whole << 5 | LETTERS.index(c)
    all = whole.to_bytes(20, "big")
    return all[:19] if hashlib.sha256(b"ichor code 1" + all[:19]).digest()[:1] == all[19:] else None


def derive(key, what, size=32):
    """HKDF with SHA-256 (RFC 5869), no salt."""
    first = hmac.new(bytes(32), key, hashlib.sha256).digest()
    out, last, n = b"", b"", 1
    while len(out) < size:
        last = hmac.new(first, last + what + bytes([n]), hashlib.sha256).digest()
        out, n = out + last, n + 1
    return out[:size]


def b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def account(secret):
    return b64(derive(secret, b"ichor sync 1 account", 18))


def token(secret):
    return b64(derive(secret, b"ichor sync 1 token"))


def name(secret, kind, key):
    """Without the secret nobody can tell what an item is, or whether two accounts have the same one."""
    return b64(hmac.new(derive(secret, b"ichor sync 1 names"), f"{kind}\n{key}".encode(), hashlib.sha256).digest()[:18])


def seal(secret, id, text, nonce):
    raw = text.encode()
    padded = len(raw).to_bytes(4, "big") + raw
    padded += bytes(-len(padded) % 256)
    key = derive(secret, b"ichor sync 1 item " + id.encode())
    return b64(b"\x01" + nonce + gcm(key, nonce, padded, id.encode()))


def unseal(secret, id, data):
    raw = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))
    assert raw[0] == 1
    padded = gcm(derive(secret, b"ichor sync 1 item " + id.encode()), raw[1:13], raw[13:-16], id.encode(), raw[-16:])
    return padded[4:4 + int.from_bytes(padded[:4], "big")].decode()


def examples():
    out = []
    for secret, kind, key, text in [(bytes(range(19)), "task", "k3x9", '{"kind":"task","key":"k3x9","at":1,"text":"buy rye"}'),
                                    (b"\xff" * 19, "bookmark", "https://example.org/", "Åsa 🍞 " * 60), (bytes(19), "tabs", "laptop", "")]:
        id, nonce = name(secret, kind, key), hashlib.sha256(key.encode()).digest()[:12]
        data = seal(secret, id, text, nonce)
        assert unseal(secret, id, data) == text and secret_of(code(secret)) == secret
        out.append({"secret": secret.hex(), "code": code(secret), "account": account(secret), "token": token(secret), "kind": kind, "key": key,
                    "id": id, "nonce": nonce.hex(), "text": text, "data": data})
    return out


if __name__ == "__main__":
    right = code(bytes(range(19)))
    assert secret_of(right.upper().replace("-", " ")) == bytes(range(19)) and secret_of(right.replace("0", "O")) == bytes(range(19))
    # NIST's own example for the cipher, test case 16, so that both hands can't be wrong in the same way.
    sealed = gcm(bytes.fromhex("feffe9928665731c6d6a8f9467308308" * 2), bytes.fromhex("cafebabefacedbaddecaf888"), bytes.fromhex(
        "d9313225f88406e5a55909c5aff5269a86a7a9531534f7da2e4c303d8a318a721c3c0c95956809532fcf0e2449a6b525b16aedf5aa0de657ba637b39"),
        bytes.fromhex("feedfacedeadbeeffeedfacedeadbeefabaddad2"))
    assert sealed[-16:].hex() == "76fc6ece0f4e1768cddf8853bb2d551b", sealed[-16:].hex()
    # And RFC 5869's first example without a salt.
    assert derive(b"\x0b" * 22, b"", 42).hex() == "8da4e775a563c18f715f802a063c5a31b8a11f5c5ee1879ec3454e5f3c738d2d9d201395faa4b61a96c8"
    assert sum(secret_of(right[:-1] + c) is None for c in LETTERS) >= 30 and secret_of(right[:-2]) is None
    if "--check" in sys.argv:
        assert json.loads((pathlib.Path(__file__).parent / "vectors.json").read_text()) == examples()
        print("The examples are as written")
    else:
        print(json.dumps(examples(), indent=1, ensure_ascii=False))
