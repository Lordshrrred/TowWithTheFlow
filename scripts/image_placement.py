"""Put an image block between paragraphs, never inside one."""
import re

BLOCK = re.compile(r"\n!\[[^\]\n]*\]\(/images/[^)\n]+\)\n\*Photo[^\n]*\*\n")


def insert_at_break(content: str, position: int, block: str) -> str:
    """Insert at the first paragraph break at or after `position`, or at the end."""
    end = content.find("\n\n", max(0, position - 1))
    if end == -1:
        return content.rstrip("\n") + "\n" + block
    return content[: end + 1] + block + content[end + 1 :]


def repair(content: str) -> str:
    """Move any image block that interrupts a paragraph. The text around it is rejoined exactly."""
    start = 0
    while True:
        found = BLOCK.search(content, start)
        if not found:
            return content
        head = content[: found.start()]
        if not head or head.endswith("\n"):
            start = found.start() + 1
            continue
        joined = head + content[found.end() :]
        content = insert_at_break(joined, found.start(), found.group(0))
        start = found.start()
