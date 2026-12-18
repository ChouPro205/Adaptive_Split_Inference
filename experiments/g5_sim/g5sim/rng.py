"""Luồng ngẫu nhiên tất định: splitmix64 + Fisher–Yates như `device/scripts/week9_common.py` (protocol §9).

Mỗi đại lượng ngẫu nhiên (nhịp, tải, kênh, gói trạng thái, đổi PHY) dùng một luồng riêng, tách bằng tên, để thêm
một luồng không làm đổi các luồng khác.
"""
from __future__ import annotations

import hashlib
import math

MASK64 = (1 << 64) - 1
GOLDEN = 0x9E3779B97F4A7C15


def splitmix64(state: int) -> tuple[int, int]:
    """(trạng thái mới, đầu ra) của splitmix64, đúng từng bit với week9_common._splitmix64."""
    state = (state + GOLDEN) & MASK64
    z = state
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK64
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK64
    return state, z ^ (z >> 31)


def stream_seed(seed: int, name: str) -> int:
    """Hạt giống của luồng `name` trong seed: 8 byte đầu SHA-256("seed:name")."""
    return int.from_bytes(hashlib.sha256(f"{seed}:{name}".encode()).digest()[:8], "little")


def hash_uniform(seed: int, name: str, index: int) -> float:
    """Số đều trong [0, 1) không phụ thuộc thứ tự gọi: dùng cho sự kiện đánh số (gói trạng thái thứ j)."""
    _, x = splitmix64((stream_seed(seed, name) ^ ((index * GOLDEN) & MASK64)) & MASK64)
    return (x >> 11) * (1.0 / (1 << 53))


class Stream:
    def __init__(self, seed: int, name: str):
        self.state = stream_seed(seed, name)

    def next_u64(self) -> int:
        self.state, x = splitmix64(self.state)
        return x

    def uniform(self) -> float:
        """[0, 1) với 53 bit."""
        return (self.next_u64() >> 11) * (1.0 / (1 << 53))

    def below(self, m: int) -> int:
        """Số nguyên đều trong 0..m-1, lấy mẫu loại bỏ như week9_common.plan_splits."""
        limit = (1 << 64) - ((1 << 64) % m)
        while True:
            x = self.next_u64()
            if x < limit:
                return x % m

    def exponential(self, mean: float) -> float:
        return -mean * math.log(1.0 - self.uniform())

    def shuffle(self, items: list) -> list:
        """Fisher–Yates, j từ n-1 xuống 1."""
        out = list(items)
        for j in range(len(out) - 1, 0, -1):
            r = self.below(j + 1)
            out[j], out[r] = out[r], out[j]
        return out
