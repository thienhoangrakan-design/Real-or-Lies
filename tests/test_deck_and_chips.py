"""Unit tests for core.deck and core.chips (including all-in side pots)."""

from __future__ import annotations

import pytest

from core.chips import ChipStack, DEFAULT_STARTING_CHIPS, MIN_BET, PotManager, validate_bet
from core.deck import Card, Deck, Rank, Suit, parse_card


def test_deck_has_52_unique_cards_and_deals_properly() -> None:
    deck = Deck(num_decks=1, seed=42)
    assert deck.remaining == 52
    dealt = deck.deal(52)
    assert len(dealt) == 52
    assert len(set(dealt)) == 52
    assert deck.remaining == 0

    with pytest.raises(IndexError):
        deck.draw()


def test_six_deck_shoe_and_parse_card() -> None:
    shoe = Deck(num_decks=6, seed=7)
    assert shoe.remaining == 312
    assert parse_card("AS") == Card(Rank.ACE, Suit.SPADES)
    assert parse_card("10H") == Card(Rank.TEN, Suit.HEARTS)
    assert parse_card("TD") == Card(Rank.TEN, Suit.DIAMONDS)


def test_chip_stack_defaults_and_validation() -> None:
    stack = ChipStack()
    assert stack.balance == DEFAULT_STARTING_CHIPS == 1000
    assert MIN_BET == 5

    ok, _ = validate_bet(5, stack.balance, min_bet=MIN_BET)
    assert ok is True

    ok_low, _ = validate_bet(3, stack.balance, min_bet=MIN_BET)
    assert ok_low is False

    # Short-stacked all-in below min_bet is legal when allow_all_in=True
    ok_allin, _ = validate_bet(3, 3, min_bet=MIN_BET, allow_all_in=True)
    assert ok_allin is True

    stack.bet(250)
    assert stack.balance == 750
    stack.credit(500)
    assert stack.balance == 1250
    stack.reset()
    assert stack.balance == 1000


def test_side_pots_multiway_all_in_with_folded_player() -> None:
    """
    A bets 100 (all-in), B bets 300 (all-in), C calls 300, D bets 50 and folds.
    Total pot = 750.
    Main pot = 50*4 + 50*3 = 350 eligible {A, B, C}.
    Side pot = 200*2 = 400 eligible {B, C}.
    """
    pm = PotManager()
    pm.add_bet("A", 100)
    pm.add_bet("B", 300)
    pm.add_bet("C", 300)
    pm.add_bet("D", 50)
    pm.mark_folded("D")

    assert pm.total_pot == 750
    pots = pm.calculate_side_pots()
    assert len(pots) == 2
    assert pots[0].amount == 350
    assert set(pots[0].eligible_player_ids) == {"A", "B", "C"}
    assert pots[1].amount == 400
    assert set(pots[1].eligible_player_ids) == {"B", "C"}

    # A has best hand, C beats B -> A wins main pot (350), C wins side pot (400)
    ranks = {"A": 300, "B": 100, "C": 200}
    payouts = pm.distribute_pots(ranks, seat_order=["A", "B", "C", "D"])
    assert payouts == {"A": 350, "C": 400}
    assert sum(payouts.values()) == pm.total_pot


def test_split_pot_with_odd_chip_awarded_by_seat_order() -> None:
    pm = PotManager()
    pm.add_bet("P1", 50)
    pm.add_bet("P2", 50)
    pm.add_bet("P3", 1)
    pm.mark_folded("P3")
    # Total pot = 101 split between tied P1 and P2 -> earliest in seat_order gets odd chip
    ranks = {"P1": 500, "P2": 500}
    payouts = pm.distribute_pots(ranks, seat_order=["P2", "P1", "P3"])
    assert payouts == {"P2": 51, "P1": 50}
