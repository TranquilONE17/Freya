"""Fixtures for Freya's synthetic inventory counter. No external EDA tools."""
import unittest

from freya.engineering.fixture_board import count_fixture


HEADER = b'(kicad_pcb (version 20260101) '
NET = b'(net 1 "GND")'
FOOTPRINT = b'(footprint "R" (pad "1" (net 1)))'
BOARD = HEADER + NET + FOOTPRINT + b')'


class FixtureBoardTests(unittest.TestCase):
    def reject(self, *items):
        for i, data in enumerate(items):
            with self.subTest(case=i), self.assertRaises(ValueError):
                count_fixture(data)

    def test_example(self):
        data = (HEADER + NET + b' (net 2 "VCC")\n'
                b'(footprint "R" (pad "1" (net 1)) (pad "2" (net 2)))'
                b'(segment (net 2)))')
        self.assertEqual(count_fixture(data), (1, 2, 2, 1))

    def test_forward_refs_and_pad_scope(self):
        data = (HEADER + b'(segment (net 1))' + FOOTPRINT + FOOTPRINT + NET
                + b'(segment (net 1)))')
        self.assertEqual(count_fixture(data), (2, 2, 1, 2))

    def test_quoted_parentheses_cannot_change_counts(self):
        data = BOARD.replace(b'"R"', b'"R ) (segment (net 3)) ("')
        self.assertEqual(count_fixture(data), (1, 1, 1, 0))

    def test_mechanical_footprint(self):
        self.assertEqual(count_fixture(HEADER + NET + b'(footprint "Mount"))'),
                         (1, 0, 1, 0))

    def test_size_bound(self):
        exact = BOARD.ljust(65536)
        self.assertEqual(count_fixture(exact), (1, 1, 1, 0))
        self.reject(exact + b" ", b"", bytearray(BOARD), None, memoryview(BOARD))

    def test_missing_or_extra_top_level(self):
        self.reject(HEADER + NET + b')', HEADER + FOOTPRINT + b')',
                    BOARD + BOARD, BOARD + b'wrong', BOARD + b')',
                    BOARD.replace(b'kicad_pcb', b'pcb'))

    def test_version_exactly_once_and_first(self):
        self.reject(BOARD.replace(b'20260101', b'20260102'),
                    BOARD.replace(b'(version 20260101)', b''),
                    HEADER + b'(version 20260101)' + NET + FOOTPRINT + b')',
                    b'(kicad_pcb ' + NET + b'(version 20260101)' + FOOTPRINT + b')')

    def test_invalid_nets(self):
        for number in (b'0', b'-1', b'01', b'65536', b'1a', b'9'*4096):
            self.reject(BOARD.replace(b'net 1', b'net ' + number))
        self.assertEqual(count_fixture(BOARD.replace(b'net 1', b'net 65535')),
                         (1, 1, 1, 0))

    def test_dangling_refs_and_duplicate_ids(self):
        self.reject(HEADER + NET + b'(net 1 "Other")' + FOOTPRINT + b')',
                    BOARD.replace(b'(net 1)', b'(net 2)'),
                    BOARD[:-1] + b'(segment (net 9)))',
                    BOARD[:-2] + b'(pad "1" (net 1))))')

    def test_unsupported_shapes(self):
        for extra in (b'(plugin "never")', b'(net 2)', b'(segment)',
                      b'(segment (net 1) (net 1))', b'(pad "3" (net 1))',
                      b'(footprint "R" (footprint "invalid"))',
                      b'(footprint "R" (pad "2"))', b'(footprint "R" (zone))'):
            self.reject(BOARD[:-1] + extra + b')')

    def test_unsupported_strings_and_token_boundaries(self):
        for value in (b'""', b'"  "', b'R', b'"bad', b'"a\\b"', b'"a\nb"',
                      b'"\x00"', b'"\xff"', b'"' + b'A'*129 + b'"'):
            self.reject(BOARD.replace(b'"R"', value))
        self.reject(BOARD.replace(b'net 1 "', b'net 1"'),
                    BOARD.replace(b'pad "', b'pad"'),
                    BOARD.replace(b'net 1', b'net1'))

    def test_truncation_and_excess_nesting(self):
        for pos in range(len(BOARD)):
            self.reject(BOARD[:pos])
        self.reject(HEADER + b'('*16000 + b')'*16000)
