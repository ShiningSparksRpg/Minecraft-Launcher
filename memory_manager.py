"""Safe memory allocation for Sparky Launcher."""

MIB = 1024 ** 2
GIB = 1024 ** 3


class InsufficientMemoryError(RuntimeError):
    """Structured, non-sensitive diagnostic for a blocked game launch."""
    def __init__(self, available_mib, reserve_mib, minimum_mib=2048):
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

    requested = max(2048, min(requested, 16384))
    available, reserve = memory_limits(available_bytes, total_bytes)

    budget = available - reserve
    if budget < 2048:
        raise InsufficientMemoryError(available, reserve)

    allocated = min(requested, budget)
    allocated = (allocated // 128) * 128
    return requested, allocated


def memory_limits(available_bytes, total_bytes=None):
    """The same memory budget for the launch guard and visible UI."""
    available = max(0, int(available_bytes // MIB))

    # Keep at least 1 GiB free on 8 GiB PCs; increase the reserve gradually above 8 GiB.
    reserve = 1024
    if total_bytes is not None:
        try:
            total_mb = max(0, int(total_bytes // MIB))
            reserve = max(reserve, min(total_mb // 5, 1024 + max(0, total_mb - 8192) // 2))
        except (TypeError, ValueError, OverflowError):
            pass
    return available, reserve


def memory_status(available_bytes, total_bytes=None):
    available, reserve = memory_limits(available_bytes, total_bytes)
    required = 2048 + reserve
    return {"available_mib": available, "required_mib": required,
            "shortfall_mib": max(0, required - available)}
