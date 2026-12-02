# wallet.py
# Кошелёк узла: ключи ECDSA (SECP256k1), адреса в стиле Bitcoin, подпись транзакций.
import hashlib
import json
import os
import secrets

from ecdsa import SigningKey, VerifyingKey, SECP256k1

B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


# ---------------------------------------------------------------- RIPEMD-160
# В части сборок OpenSSL 3 алгоритм ripemd160 отключён, поэтому есть
# запасная реализация на чистом Python.
def _ripemd160_py(data: bytes) -> bytes:
    r1 = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15,
          7, 4, 13, 1, 10, 6, 15, 3, 12, 0, 9, 5, 2, 14, 11, 8,
          3, 10, 14, 4, 9, 15, 8, 1, 2, 7, 0, 6, 13, 11, 5, 12,
          1, 9, 11, 10, 0, 8, 12, 4, 13, 3, 7, 15, 14, 5, 6, 2,
          4, 0, 5, 9, 7, 12, 2, 10, 14, 1, 3, 8, 11, 6, 15, 13]
    r2 = [5, 14, 7, 0, 9, 2, 11, 4, 13, 6, 15, 8, 1, 10, 3, 12,
          6, 11, 3, 7, 0, 13, 5, 10, 14, 15, 8, 12, 4, 9, 1, 2,
          15, 5, 1, 3, 7, 14, 6, 9, 11, 8, 12, 2, 10, 0, 4, 13,
          8, 6, 4, 1, 3, 11, 15, 0, 5, 12, 2, 13, 9, 7, 10, 14,
          12, 15, 10, 4, 1, 5, 8, 7, 6, 2, 13, 14, 0, 3, 9, 11]
    s1 = [11, 14, 15, 12, 5, 8, 7, 9, 11, 13, 14, 15, 6, 7, 9, 8,
          7, 6, 8, 13, 11, 9, 7, 15, 7, 12, 15, 9, 11, 7, 13, 12,
          11, 13, 6, 7, 14, 9, 13, 15, 14, 8, 13, 6, 5, 12, 7, 5,
          11, 12, 14, 15, 14, 15, 9, 8, 9, 14, 5, 6, 8, 6, 5, 12,
          9, 15, 5, 11, 6, 8, 13, 12, 5, 12, 13, 14, 11, 8, 5, 6]
    s2 = [8, 9, 9, 11, 13, 15, 15, 5, 7, 7, 8, 11, 14, 14, 12, 6,
          9, 13, 15, 7, 12, 8, 9, 11, 7, 7, 12, 7, 6, 15, 13, 11,
          9, 7, 15, 11, 8, 6, 6, 14, 12, 13, 5, 14, 13, 13, 7, 5,
          15, 5, 8, 11, 14, 14, 6, 14, 6, 9, 12, 9, 12, 5, 15, 8,
          8, 5, 12, 9, 12, 5, 14, 6, 8, 13, 6, 5, 15, 13, 11, 11]
    k1 = [0x00000000, 0x5A827999, 0x6ED9EBA1, 0x8F1BBCDC, 0xA953FD4E]
    k2 = [0x50A28BE6, 0x5C4DD124, 0x6D703EF3, 0x7A6D76E9, 0x00000000]
    mask = 0xFFFFFFFF

    def rol(x, n):
        return ((x << n) | (x >> (32 - n))) & mask

    def f(j, x, y, z):
        if j == 0:
            return x ^ y ^ z
        if j == 1:
            return (x & y) | (~x & z)
        if j == 2:
            return (x | ~y) ^ z
        if j == 3:
            return (x & z) | (y & ~z)
        return x ^ (y | ~z)

    msg = bytearray(data)
    bit_len = (len(data) * 8) & 0xFFFFFFFFFFFFFFFF
    msg.append(0x80)
    while len(msg) % 64 != 56:
        msg.append(0)
    msg += bit_len.to_bytes(8, "little")

    h = [0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476, 0xC3D2E1F0]
    for off in range(0, len(msg), 64):
        x = [int.from_bytes(msg[off + 4 * i: off + 4 * i + 4], "little") for i in range(16)]
        al, bl, cl, dl, el = h
        ar, br, cr, dr, er = h
        for j in range(80):
            rnd = j // 16
            t = (rol((al + (f(rnd, bl, cl, dl) & mask) + x[r1[j]] + k1[rnd]) & mask, s1[j]) + el) & mask
            al, el, dl, cl, bl = el, dl, rol(cl, 10), bl, t
            t = (rol((ar + (f(4 - rnd, br, cr, dr) & mask) + x[r2[j]] + k2[rnd]) & mask, s2[j]) + er) & mask
            ar, er, dr, cr, br = er, dr, rol(cr, 10), br, t
        t = (h[1] + cl + dr) & mask
        h[1] = (h[2] + dl + er) & mask
        h[2] = (h[3] + el + ar) & mask
        h[3] = (h[4] + al + br) & mask
        h[4] = (h[0] + bl + cr) & mask
        h[0] = t
    return b"".join(v.to_bytes(4, "little") for v in h)


def ripemd160(data: bytes) -> bytes:
    try:
        return hashlib.new("ripemd160", data).digest()
    except (ValueError, TypeError):
        return _ripemd160_py(data)


# ---------------------------------------------------------------- Base58Check
def b58encode(raw: bytes) -> str:
    num = int.from_bytes(raw, "big")
    out = ""
    while num > 0:
        num, rem = divmod(num, 58)
        out = B58_ALPHABET[rem] + out
    pad = len(raw) - len(raw.lstrip(b"\x00"))
    return "1" * pad + out


def b58decode(text: str) -> bytes:
    num = 0
    for ch in text:
        num = num * 58 + B58_ALPHABET.index(ch)
    raw = num.to_bytes((num.bit_length() + 7) // 8, "big") if num else b""
    pad = len(text) - len(text.lstrip("1"))
    return b"\x00" * pad + raw


def b58check_encode(version: bytes, payload: bytes) -> str:
    data = version + payload
    checksum = hashlib.sha256(hashlib.sha256(data).digest()).digest()[:4]
    return b58encode(data + checksum)


def b58check_is_valid(text: str) -> bool:
    try:
        raw = b58decode(text)
    except ValueError:
        return False
    if len(raw) < 5:
        return False
    data, checksum = raw[:-4], raw[-4:]
    return hashlib.sha256(hashlib.sha256(data).digest()).digest()[:4] == checksum


# ---------------------------------------------------------------- ключи и адреса
def compressed_pubkey(pubkey_raw: bytes) -> bytes:
    """64 байта (X||Y) -> 33 байта: 02/03 + X (сжатый ключ Bitcoin)."""
    x, y = pubkey_raw[:32], pubkey_raw[32:]
    prefix = b"\x02" if y[-1] % 2 == 0 else b"\x03"
    return prefix + x


def hash160(data: bytes) -> bytes:
    return ripemd160(hashlib.sha256(data).digest())


def btc_address_from_pubkey(pubkey_hex: str, compressed: bool = True) -> str:
    """P2PKH-адрес Bitcoin: Base58Check(0x00 + RIPEMD160(SHA256(pubkey)))."""
    raw = bytes.fromhex(pubkey_hex)
    key = compressed_pubkey(raw) if compressed else b"\x04" + raw
    return b58check_encode(b"\x00", hash160(key))


def private_key_to_wif(private_key_hex: str, compressed: bool = True) -> str:
    """Закрытый ключ в формате WIF (Wallet Import Format)."""
    payload = bytes.fromhex(private_key_hex) + (b"\x01" if compressed else b"")
    return b58check_encode(b"\x80", payload)


def candidate_addresses(pubkey_hex: str) -> set:
    """Все варианты «адрес из ключа», которые узел умеет сопоставлять с отправителем."""
    raw = bytes.fromhex(pubkey_hex)
    return {
        btc_address_from_pubkey(pubkey_hex, True),
        btc_address_from_pubkey(pubkey_hex, False),
        hashlib.sha256(raw).hexdigest(),
        hashlib.sha256(raw).hexdigest()[:40],
        hashlib.sha256(pubkey_hex.encode()).hexdigest(),
        hashlib.sha256(pubkey_hex.encode()).hexdigest()[:40],
        hash160(raw).hex(),
    }


# ---------------------------------------------------------------- кошелёк
class Wallet:
    """Кошелёк узла. Закрытый ключ никогда не покидает локальный узел."""

    def __init__(self, private_key_hex: str, address: str = None, login: str = None):
        self.signing_key = SigningKey.from_string(bytes.fromhex(private_key_hex), curve=SECP256k1)
        self.verifying_key = self.signing_key.get_verifying_key()
        self.private_key = private_key_hex
        self.public_key = self.verifying_key.to_string().hex()
        self.btc_address = btc_address_from_pubkey(self.public_key)
        # если ключи выдал владелец сети, используем его адрес; иначе — адрес Bitcoin
        self.address = address or self.btc_address
        self.login = login

    @classmethod
    def generate(cls, login: str = None) -> "Wallet":
        sk = SigningKey.from_string(secrets.token_bytes(32), curve=SECP256k1)
        return cls(sk.to_string().hex(), login=login)

    @classmethod
    def from_keys(cls, data: dict) -> "Wallet":
        """Формат [логин]_keys.json: address, public_key, private_key."""
        priv = (data.get("private_key") or "").strip()
        if not priv:
            raise ValueError("В файле ключей нет поля private_key")
        wallet = cls(priv, address=(data.get("address") or None), login=data.get("login"))
        pub = (data.get("public_key") or "").strip().lower()
        if pub and pub not in (wallet.public_key, "04" + wallet.public_key):
            raise ValueError("public_key не соответствует private_key")
        return wallet

    def sign(self, payload: bytes) -> str:
        """ECDSA-подпись (как в light_node: sk.sign(payload).hex())."""
        return self.signing_key.sign(payload).hex()

    def to_dict(self, include_private: bool = False) -> dict:
        data = {
            "login": self.login,
            "address": self.address,
            "public_key": self.public_key,
            "btc_address": self.btc_address,
            "compressed_public_key": compressed_pubkey(bytes.fromhex(self.public_key)).hex(),
        }
        if include_private:
            data["private_key"] = self.private_key
            data["wif"] = private_key_to_wif(self.private_key)
        return data

    def save(self, path: str):
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(include_private=True), fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)

    @classmethod
    def load(cls, path: str):
        if not os.path.exists(path):
            return None
        with open(path, encoding="utf-8") as fh:
            return cls.from_keys(json.load(fh))
