"""An opt-in test of first-class binding lists. No ambient environment API."""
from cells import Abort, Closure, Fork, Lambda, NIL
from cesk import State
from layers import CALL


def under(s, operand, k):
    """[.$,[.intrinsic,.under],~[bindings,body]] selects the body once."""
    raw, site = s.inspect(operand, NIL, focused=True)
    pair = s[raw]
    if not isinstance(pair, Fork):
        raise Abort("expected an environment and a body")
    entries = {}
    for item, env in s.elements(pair.left, site):
        ref, origin = s.inspect(item, env, focused=True)
        binding = s[ref]
        if not isinstance(binding, Fork):
            raise Abort("expected an identifier and a value")
        key = s.declaration(binding.left, origin)
        if key in entries:
            raise Abort("duplicate environment identity")
        entries[key] = s.close(binding.right, origin)

    # Keep a closed body's own site. The overlay fills holes. An identifier
    # in control still follows the standard v0 rule for returning inert code.
    body, origin = pair.right, site
    while isinstance(s[body], Closure) and not isinstance(s[body], Lambda):
        body, origin = s[body].value, s[body].env
    return State(body, s.layer(origin, CALL, entries.items()), s, k)
