from decimal import Decimal as D

import pytest

from splitmate.errors import ValidationError
from splitmate.splits import split_equal, split_percent, split_unequal


class TestEqual:
    def test_hundred_by_three(self):
        assert split_equal(10000, [1, 2, 3]) == {1: 3334, 2: 3333, 3: 3333}

    def test_one_paisa_by_three(self):
        assert split_equal(1, [1, 2, 3]) == {1: 1, 2: 0, 3: 0}

    def test_one_rupee_by_seven(self):
        shares = split_equal(100, range(1, 8))
        assert sorted(shares.values()) == [14] * 5 + [15] * 2
        assert shares[1] == shares[2] == 15

    def test_single_participant(self):
        assert split_equal(999, [4]) == {4: 999}

    def test_deterministic_regardless_of_input_order(self):
        assert split_equal(10000, [3, 1, 2]) == split_equal(10000, [1, 2, 3])
        assert list(split_equal(10000, [3, 1, 2])) == [1, 2, 3]

    @pytest.mark.parametrize("total,n", [(1, 5), (99999, 7), (100, 3), (12345678, 11)])
    def test_sum_invariant(self, total, n):
        assert sum(split_equal(total, range(n)).values()) == total

    def test_rejects_empty_duplicate_and_bad_total(self):
        for args in [(100, []), (100, [1, 1]), (0, [1]), (-5, [1])]:
            with pytest.raises(ValidationError):
                split_equal(*args)


class TestUnequal:
    def test_exact(self):
        assert split_unequal(1000, {2: 700, 1: 300}) == {1: 300, 2: 700}

    def test_zero_share_allowed(self):
        assert split_unequal(500, {1: 500, 2: 0}) == {1: 500, 2: 0}

    def test_rejections(self):
        for shares in [{1: 400, 2: 500}, {1: 1100, 2: -100}, {}, [(1, 500), (1, 500)], {1: 500.0, 2: 500}]:
            with pytest.raises(ValidationError):
                split_unequal(1000, shares)


class TestPercent:
    def test_basic(self):
        got = split_percent(10000, {1: D("33.33"), 2: D("33.33"), 3: D("33.34")})
        assert got == {1: 3333, 2: 3333, 3: 3334}

    def test_equal_thirds_must_sum_to_100(self):
        with pytest.raises(ValidationError):
            split_percent(10000, {1: D("33.33"), 2: D("33.33"), 3: D("33.33")})
        with pytest.raises(ValidationError):
            split_percent(10000, {1: D("33.333333"), 2: D("33.333333"), 3: D("33.333333")})

    def test_hamilton_largest_remainder(self):
        # quotas 33.3, 33.3, 33.4 -> floors 33/33/33, one leftover to the largest remainder (.4)
        assert split_percent(100, {1: D("33.3"), 2: D("33.3"), 3: D("33.4")}) == {1: 33, 2: 33, 3: 34}

    def test_hamilton_tie_break_by_member_id(self):
        assert split_percent(1, {3: D("50"), 1: D("50")}) == {1: 1, 3: 0}
        # quotas 1.5 each over 3 paise -> floors 1,1; one leftover goes to the lower id
        assert split_percent(3, {2: D("50"), 5: D("50")}) == {2: 2, 5: 1}

    def test_total_preserved(self):
        pcts = {1: D("12.5"), 2: D("37.5"), 3: D("20.25"), 4: D("29.75")}
        for total in (1, 7, 999, 123457):
            assert sum(split_percent(total, pcts).values()) == total

    def test_rejections(self):
        for pcts in [{1: D("-10"), 2: D("110")}, {1: D("50"), 2: D("49")}, {}, [(1, D("50")), (1, D("50"))],
                     {1: 50.0, 2: D("50")}]:
            with pytest.raises(ValidationError):
                split_percent(1000, pcts)
