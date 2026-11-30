"""Nested WHILE jump targets (B1, fixed in step 2).

Each WHILE stores its start/end labels in the compile context for the
`CONTINUE` / `LBREAK` it contains. Before the fix an inner loop overwrote them
and never restored them, so a `CONTINUE` or `LBREAK` in the outer loop placed
after an inner loop jumped to the inner loop's labels.

The VM cannot be run here, so the tests read the resolved assembly that
`compile_to_bin` turns into bytes: every `CONTINUE` must `JMP` to the address
of its own loop's `While_start@<line>` NOP, and every `LBREAK` to its own
loop's `While_end@<line>` NOP, where `<line>` is the 1-based DS line of the
enclosing WHILE.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import pytest
from compiler.compiler_harness import fresh_compiler_state, save_compile_one

import dsvm_make_bytecode


__all__ = ['fresh_compiler_state']

pytestmark = pytest.mark.usefixtures('fresh_compiler_state')


@dataclass(frozen=True)
class Inst:
    addr: int
    name: str
    label: str | None
    payload: object
    comment: str


def _compile_assembly(script: str, monkeypatch: pytest.MonkeyPatch) -> list[Inst]:
    """Compile on the Save path and return the root assembly after address resolution."""
    captured: list[Inst] = []
    real_compile_to_bin = dsvm_make_bytecode.compile_to_bin

    def spy(rdict: dict) -> list[int]:
        out = real_compile_to_bin(rdict)
        captured.extend(
            Inst(i.addr, i.opcode.name, i.label, i.payload, (i.comment or '').strip())
            for i in rdict['root_assembly_list']
        )
        return out

    monkeypatch.setattr(dsvm_make_bytecode, 'compile_to_bin', spy)
    outcome = save_compile_one(script, [])
    assert outcome.get('is_success') is True, outcome
    return captured


def _label_addr(insts: Sequence[Inst], label: str) -> int:
    matches = [i.addr for i in insts if i.label == label]
    assert len(matches) == 1, (label, matches)
    return matches[0]


def _jumps(insts: Sequence[Inst], comment: str) -> list[object]:
    return [i.payload for i in insts if i.name == 'JMP' and i.comment == comment]


def _check(script: str, monkeypatch: pytest.MonkeyPatch, comment: str, labels: Sequence[str]) -> None:
    insts = _compile_assembly(script, monkeypatch)
    assert _jumps(insts, comment) == [_label_addr(insts, label) for label in labels]


OUTER_CONTINUE = """VAR a = 0
WHILE a < 3
    VAR b = 0
    WHILE b < 2
        b = b + 1
    END_WHILE
    a = a + 1
    CONTINUE
END_WHILE
"""

OUTER_LBREAK = """VAR a = 0
VAR b = 0
WHILE a < 3
    WHILE b < 2
        b = b + 1
    END_WHILE
    LBREAK
END_WHILE
STRING done
"""

# Three levels; each level has its own CONTINUE/LBREAK, the outer two after an inner loop.
THREE_LEVELS = """VAR a = 0
VAR b = 0
VAR c = 0
WHILE a < 3
    a = a + 1
    WHILE b < 3
        b = b + 1
        WHILE c < 3
            c = c + 1
            IF c == 2 THEN
                CONTINUE
            END_IF
            LBREAK
        END_WHILE
        IF b == 2 THEN
            CONTINUE
        END_IF
        LBREAK
    END_WHILE
    IF a == 2 THEN
        CONTINUE
    END_IF
    LBREAK
END_WHILE
STRING done
"""

# Two sibling inner loops: the outer CONTINUE between them and the LBREAK after them.
SIBLINGS = """VAR a = 0
VAR b = 0
WHILE a < 3
    a = a + 1
    WHILE b < 2
        b = b + 1
    END_WHILE
    IF a == 1 THEN
        CONTINUE
    END_IF
    WHILE b < 4
        b = b + 1
        LBREAK
    END_WHILE
    LBREAK
END_WHILE
"""


def test_outer_continue_after_inner_loop_targets_outer_start(monkeypatch: pytest.MonkeyPatch) -> None:
    _check(OUTER_CONTINUE, monkeypatch, 'CONTINUE', ['While_start@2'])


def test_outer_lbreak_after_inner_loop_targets_outer_end(monkeypatch: pytest.MonkeyPatch) -> None:
    _check(OUTER_LBREAK, monkeypatch, 'LBREAK', ['While_end@3'])


def test_three_levels_continue_targets_own_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    _check(THREE_LEVELS, monkeypatch, 'CONTINUE', ['While_start@8', 'While_start@6', 'While_start@4'])


def test_three_levels_lbreak_targets_own_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    _check(THREE_LEVELS, monkeypatch, 'LBREAK', ['While_end@8', 'While_end@6', 'While_end@4'])


def test_sibling_inner_loops_continue_targets_outer(monkeypatch: pytest.MonkeyPatch) -> None:
    _check(SIBLINGS, monkeypatch, 'CONTINUE', ['While_start@3'])


def test_sibling_inner_loops_lbreak_targets_own_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    _check(SIBLINGS, monkeypatch, 'LBREAK', ['While_end@11', 'While_end@3'])
