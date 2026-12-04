"""Safe memory allocation for Sparky Launcher."""

MIB = 1024 ** 2
GIB = 1024 ** 3


def calculate_ram(requested_gb, available_bytes, total_bytes=None):
    """Allocate requested RAM while preserving headroom for Windows and the launcher."""
    try:
        requested = int(float(requested_gb) * 1024)
    except (ValueError, TypeError, OverflowError):
        requested = 4096

    requested = max(2048, min(requested, 16384))
    available = max(0, int(available_bytes // MIB))

    # Keep at least 1 GiB free; on larger machines reserve 20% of physical RAM.
    reserve = 1024
    if total_bytes is not None:
        try:
            total_mb = max(0, int(total_bytes // MIB))
            reserve = max(reserve, int(total_mb * 0.20))
        except (TypeError, ValueError, OverflowError):
            pass

    budget = available - reserve
    if budget < 2048:
        raise RuntimeError(
            "Недостаточно свободной памяти. "
            "Закройте ненужные программы и повторите запуск."
        )

    allocated = min(requested, budget)
    allocated = (allocated // 128) * 128
    return requested, allocated
