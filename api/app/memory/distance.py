def edit_distance(before: str, after: str) -> int:
    """Levenshtein character distance using O(min(n, m)) memory."""
    if before == after:
        return 0
    if len(before) > len(after):
        before, after = after, before
    previous = list(range(len(before) + 1))
    for row, right in enumerate(after, start=1):
        current = [row]
        for column, left in enumerate(before, start=1):
            current.append(
                min(
                    current[-1] + 1,
                    previous[column] + 1,
                    previous[column - 1] + (left != right),
                )
            )
        previous = current
    return previous[-1]
