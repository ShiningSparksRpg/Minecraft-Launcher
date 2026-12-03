"""Safe memory allocation for Sparky Launcher."""

MIB = 1024 ** 2

def calculate_ram(requested_gb, available_bytes):
    try:
        requested = int(float(requested_gb) * 1024)
    except (ValueError, TypeError, OverflowError):
        requested = 4096

    requested = max(2048, min(requested, 16384))
    available = int(available_bytes // MIB)

    reserve = 1024
    budget = available - reserve

    if budget < 2048:
        raise RuntimeError(
            "Недостаточно свободной памяти. "
            "Закройте ненужные программы."
        )

    allocated = min(requested, budget)
    allocated = (allocated // 128) * 128

    return requested, allocated
