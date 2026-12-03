import re


def normalize_rollno(value) -> str:
    """Canonical form: trimmed, uppercase, O508 -> 0508, no spaces."""
    return str(value).strip().upper().replace("O508", "0508").replace(" ", "")


def rollno_sort_key(rollno: str) -> int:
    """Sort by the trailing number so 1002 comes before 1033."""
    match = re.search(r"(\d+)$", rollno)
    return int(match.group(1)) if match else 999999