from enum import Enum


class Intent(str, Enum):
    EXPLAIN = "explain"
    COMPARE = "compare"
    EXAMPLE = "example"
    SUMMARIZE = "summarize"
