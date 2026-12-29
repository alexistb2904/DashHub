import sys
from pathlib import Path

SERVER = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(SERVER))

from dashhub.core.logic import test_all

STATE = {"a": 1, "b": 0, "c": 1}
A, B, C = ({"path": k, "op": "true"} for k in "abc")


def test_groups_use_their_own_join():
    assert test_all(STATE, [A, {"join": "or", "conds": [B, C]}])
    assert not test_all(STATE, [A, {"join": "and", "conds": [B, C]}])
    assert test_all(STATE, [B, {"conds": [A, C]}], "or")


def test_each_link_has_its_own_join_and_before_or():
    assert test_all(STATE, [B, {**A, "link": "and"}, {**C, "link": "or"}])
    assert not test_all(STATE, [A, {**B, "link": "and"}, {**B, "link": "or"}])
    assert test_all(STATE, [B, {**A, "link": "or"}, {**C, "link": "and"}])
    assert not test_all(STATE, [B, {**A, "link": "or"}, {**B, "link": "and"}])


def test_empty_groups_are_left_out():
    assert test_all(STATE, [A, {"join": "or", "conds": []}])
    assert not test_all(STATE, [{"conds": []}])


test_groups_use_their_own_join()
test_each_link_has_its_own_join_and_before_or()
test_empty_groups_are_left_out()
print("logic: ok")
