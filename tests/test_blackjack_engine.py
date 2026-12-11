"""Unit tests for International Casino Blackjack rules."""

from __future__ import annotations

from core.blackjack_engine import (
    BJAction,
    BJParticipant,
    BJPhase,
    BlackjackEngine,
    evaluate_blackjack_hand,
)
from core.chips import ChipStack
from core.deck import Deck, parse_card


def _rigged_deck(*draw_order_codes: str) -> Deck:
    """Create a deck whose `.draw()` pops cards in exact left-to-right order."""
    deck = Deck(num_decks=1, seed=1)
    # Deck.draw() pops from the end of list, so reverse the sequence.
    deck.set_cards([parse_card(c) for c in reversed(draw_order_codes)])
    return deck


def test_blackjack_hand_value_soft_hard_and_multiple_aces() -> None:
    assert evaluate_blackjack_hand([parse_card("AS"), parse_card("KH")]) == (21, True)
    assert evaluate_blackjack_hand([parse_card("AS"), parse_card("6D")]) == (17, True)
    assert evaluate_blackjack_hand([parse_card("AS"), parse_card("6D"), parse_card("9C")]) == (16, False)
    assert evaluate_blackjack_hand([parse_card("AS"), parse_card("AD"), parse_card("9C")]) == (21, True)
    assert evaluate_blackjack_hand([parse_card("AS"), parse_card("AD"), parse_card("AC")]) == (13, True)
    assert evaluate_blackjack_hand([parse_card("KH"), parse_card("QD"), parse_card("5S")]) == (25, False)


def test_natural_blackjack_pays_3_to_2() -> None:
    human = BJParticipant("human", "Bạn", True, ChipStack(1000))
    # Deal order: P1, D1, P2, D2
    deck = _rigged_deck("AS", "9H", "KD", "8C")
    engine = BlackjackEngine([human], deck=deck)
    engine.start_round({"human": 20})

    assert engine.phase is BJPhase.SETTLEMENT
    assert human.hands[0].is_blackjack is True
    assert human.hands[0].result == "blackjack"
    # Bet 20 -> returns 20 + 30 = 50 -> final balance = 1030
    assert human.hands[0].payout == 50
    assert human.chips.balance == 1030


def test_dealer_must_hit_under_17_and_stand_at_17() -> None:
    # Case 1: Dealer starts with 16 (9 + 7), MUST draw 4 -> 20 and stand -> beats player 18
    human = BJParticipant("human", "Bạn", True, ChipStack(1000))
    deck = _rigged_deck("TS", "9H", "8D", "7C", "4S")
    engine = BlackjackEngine([human], deck=deck)
    engine.start_round({"human": 50})
    assert engine.phase is BJPhase.PLAYER_TURN
    engine.apply_action("human", BJAction.STAND)
    engine.play_dealer_turn()

    assert engine.phase is BJPhase.SETTLEMENT
    assert len(engine.dealer_cards) == 3
    assert engine.dealer_full_value == 20
    assert human.hands[0].result == "lose"
    assert human.chips.balance == 950

    # Case 2: Dealer starts with 17 (10 + 7), MUST stand even though player has 19
    human2 = BJParticipant("human", "Bạn", True, ChipStack(1000))
    deck2 = _rigged_deck("TS", "KH", "9D", "7C", "4S")
    engine2 = BlackjackEngine([human2], deck=deck2)
    engine2.start_round({"human": 50})
    engine2.apply_action("human", BJAction.STAND)
    engine2.play_dealer_turn()

    assert len(engine2.dealer_cards) == 2
    assert engine2.dealer_full_value == 17
    assert human2.hands[0].result == "win"
    assert human2.chips.balance == 1050


def test_double_down_doubles_bet_draws_one_card_and_stands() -> None:
    human = BJParticipant("human", "Bạn", True, ChipStack(1000))
    # P: 6 + 5 = 11, D: 10 + 8 = 18, Double draws 10 -> 21!
    deck = _rigged_deck("6S", "TH", "5D", "8C", "KC")
    engine = BlackjackEngine([human], deck=deck)
    engine.start_round({"human": 50})

    assert BJAction.DOUBLE in engine.get_legal_actions("human")
    engine.apply_action("human", BJAction.DOUBLE)
    assert human.hands[0].bet == 100
    assert human.hands[0].is_doubled is True
    assert len(human.hands[0].cards) == 3
    assert human.hands[0].value == 21
    assert engine.phase is BJPhase.DEALER_TURN

    engine.play_dealer_turn()
    assert human.hands[0].result == "win"
    assert human.chips.balance == 1100


def test_split_creates_two_hands_and_settles_independently() -> None:
    human = BJParticipant("human", "Bạn", True, ChipStack(1000))
    # Deal: P: 8S, 8D; D: 9H, 8C (17). Split draws: Hand1 gets KS (18), Hand2 gets 7H (15).
    # Hand1 stands (18 beats 17 -> win +50), Hand2 hits 10C -> 25 bust (-50) -> net 0!
    deck = _rigged_deck("8S", "9H", "8D", "8C", "KS", "7H", "TC")
    engine = BlackjackEngine([human], deck=deck)
    engine.start_round({"human": 50})

    assert BJAction.SPLIT in engine.get_legal_actions("human")
    engine.apply_action("human", BJAction.SPLIT)
    assert len(human.hands) == 2
    assert human.chips.balance == 900  # 50 + 50 wagered

    # Hand 1 (8S + KS = 18): Stand
    engine.apply_action("human", BJAction.STAND)
    # Hand 2 (8D + 7H = 15): Hit -> gets TC -> 25 bust
    engine.apply_action("human", BJAction.HIT)
    engine.play_dealer_turn()

    assert engine.phase is BJPhase.SETTLEMENT
    assert human.hands[0].result == "win"
    assert human.hands[1].result == "bust"
    assert human.chips.balance == 1000
