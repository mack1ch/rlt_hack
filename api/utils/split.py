import random


def split_string_randomly(s: str, min_parts: int = 2, max_parts: int = 500) -> list[str]:
    if not s:
        return []

    length = len(s)
    num_parts = random.randint(min_parts, min(max_parts, length))

    cut_points = sorted(random.sample(range(1, length), num_parts - 1))

    cut_points = [0] + cut_points + [length]

    substrings = [s[cut_points[i]:cut_points[i + 1]] for i in range(len(cut_points) - 1)]
    return substrings
