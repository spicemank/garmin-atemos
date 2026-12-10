"""Model the 7.10 local reply-completion callback for an invented event trace."""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class ReplyState:
    pending: int
    repeat_status: bool = False
    extended_enabled: bool = True
    internal_request: int = 0xff


def complete(state, *, snapshot, success):
    """Apply one completion. snapshot is the state saved during preparation."""
    if not success or snapshot not in (0xff, state.pending):
        return state
    if state.internal_request == 0x12:
        state = replace(state, pending=4, internal_request=0xff)
    next_state = {5: 31, 6: 10, 7: 6, 9: 31, 10: 11, 11: 8}.get(state.pending)
    if state.pending == 8:
        return replace(state, pending=8 if state.repeat_status else 31, repeat_status=False)
    if next_state is None:
        next_state = 8 if state.repeat_status else 31
    if 5 <= next_state <= 11 and not state.extended_enabled:
        return state
    return replace(state, pending=next_state)


if __name__ == "__main__":
    state = ReplyState(7)
    for step in range(6):
        print(f"{2.5 * step:4.1f} s  pending {state.pending}")
        state = complete(state, snapshot=state.pending, success=True)
