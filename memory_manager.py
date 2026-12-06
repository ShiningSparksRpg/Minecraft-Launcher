"""Safe memory allocation for Sparky Launcher."""

MIB = 1024 ** 2
GIB = 1024 ** 3
MINIMUM_HEAP_MIB = 1536
NORMAL_HEAP_MIB = 2048
MINIMUM_RESERVE_MIB = 1024


class InsufficientMemoryError(RuntimeError):
    """Structured, non-sensitive diagnostic for a blocked game launch."""
    def __init__(self, available_mib, reserve_mib, minimum_mib=MINIMUM_HEAP_MIB):
        self.available_mib = available_mib
        self.reserve_mib = reserve_mib
        self.minimum_mib = minimum_mib
        self.shortfall_mib = max(0, minimum_mib + reserve_mib - available_mib)
        super().__init__(
            f"Недостаточно свободной памяти: доступно {available_mib} МБ, "
            f"нужно {minimum_mib + reserve_mib} МБ "
            f"(игра {minimum_mib} МБ + резерв {reserve_mib} МБ). "
            f"Освободите ещё {self.shortfall_mib} МБ и повторите запуск."
        )


def calculate_ram(requested_gb, available_bytes, total_bytes=None):
    """Allocate requested RAM while preserving headroom for Windows and the launcher."""
    try:
        requested = int(float(requested_gb) * 1024)
    except (ValueError, TypeError, OverflowError):
        requested = 4096

    requested = max(NORMAL_HEAP_MIB, min(requested, 16384))
    available, reserve = memory_limits(available_bytes, total_bytes)

    budget = available - reserve
    if budget < MINIMUM_HEAP_MIB:
        raise InsufficientMemoryError(available, reserve)

    allocated = min(requested, budget)
    allocated = (allocated // 128) * 128
    return requested, allocated


def _memory_mib(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 2**60:
        return None
    return int(value // MIB)


def memory_limits(available_bytes, total_bytes=None):
    """The same memory budget for the launch guard and visible UI."""
    available = _memory_mib(available_bytes) or 0
    total_mb = _memory_mib(total_bytes)
    if total_mb is not None:
        available = min(available, total_mb)

    # Keep at least 1 GiB free on 8 GiB PCs; increase the reserve gradually above 8 GiB.
    reserve = MINIMUM_RESERVE_MIB
    if total_mb is not None:
        reserve = max(reserve, min(total_mb // 5, 1024 + max(0, total_mb - 8192) // 2))
    # Under pressure allow a smaller Java heap, not a smaller minimum OS reserve.
    reserve = min(reserve, max(MINIMUM_RESERVE_MIB, available - MINIMUM_HEAP_MIB))
    return available, reserve


def memory_status(available_bytes, total_bytes=None):
    available, reserve = memory_limits(available_bytes, total_bytes)
    required = MINIMUM_HEAP_MIB + reserve
    return {"available_mib": available, "required_mib": required,
            "shortfall_mib": max(0, required - available),
            "low_memory_mode": required <= available < reserve + NORMAL_HEAP_MIB}
