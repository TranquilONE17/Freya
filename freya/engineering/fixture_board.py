"""Count an intentionally tiny synthetic board language, for offline tests only.

This grammar has no general KiCad compatibility. The version marker identifies
our fixtures. Names are quoted, nonblank printable ASCII (up to 128 bytes)
without escapes. Net numbers are canonical decimal integers from 1 to 65535.
Only the four aggregate counts leave this parser.
"""
import re


_TOKEN = re.compile(rb'\(|\)|[a-z_]+|[0-9]+|"[ !#-\[\]-~]{1,128}"')
_WS = re.compile(rb'[ \t\r\n]+')
_NUMBER = re.compile(rb'[1-9][0-9]{0,4}')
_ERROR = "Unsupported synthetic board fixture."


def _require(ok):
    if not ok:
        raise ValueError(_ERROR)


def _tokens(data):
    offset = 0
    previous_atom = False
    while offset < len(data):
        whitespace = _WS.match(data, offset)
        if whitespace:
            previous_atom = False
            offset = whitespace.end()
            continue
        match = _TOKEN.match(data, offset)
        _require(match is not None)
        token = match.group()
        atom = token not in (b"(", b")")
        _require(not (atom and previous_atom))
        previous_atom = atom
        yield token
        offset = match.end()


def count_fixture(data: bytes) -> tuple[int, int, int, int]:
    """Return footprints, pads, nets and segments. Reject incomplete input.

    A fixed-depth parser consumes each token once. Forward references are
    allowed, and all declared or referenced IDs are checked before return.
    The byte bound limits token count and storage even for malformed input.
    """
    _require(type(data) is bytes and 0 < len(data) <= 65536)
    tokens = _tokens(data)

    def take():
        token = next(tokens, None)
        _require(token is not None)
        return token

    def expect(token):
        _require(take() == token)

    def name():
        token = take()
        _require(token.startswith(b'"') and token[1:-1].strip())
        return token[1:-1]

    def number():
        token = take()
        _require(_NUMBER.fullmatch(token) and int(token) <= 65535)
        return int(token)

    def reference():
        expect(b"(")
        expect(b"net")
        used.add(number())
        expect(b")")

    declared, used = set(), set()
    footprints = pads = segments = 0
    expect(b"(")
    expect(b"kicad_pcb")
    expect(b"(")
    expect(b"version")
    expect(b"20260101")
    expect(b")")
    while (opening := take()) != b")":
        _require(opening == b"(")
        kind = take()
        if kind == b"net":
            net = number()
            _require(net not in declared)
            declared.add(net)
            name()
            expect(b")")
        elif kind == b"segment":
            reference()
            expect(b")")
            segments += 1
        elif kind == b"footprint":
            name()
            footprints += 1
            local_ids = set()
            while (pad_opening := take()) != b")":
                _require(pad_opening == b"(")
                expect(b"pad")
                pad = name()
                _require(pad not in local_ids)
                local_ids.add(pad)
                reference()
                expect(b")")
                pads += 1
        else:
            raise ValueError(_ERROR)
    _require(next(tokens, None) is None and footprints and declared and used <= declared)
    return footprints, pads, len(declared), segments
