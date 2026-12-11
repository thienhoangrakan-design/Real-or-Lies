"""Unit tests for Texas Hold'em Poker HandEvaluator and PokerEngine."""

from __future__ import annotations

from core.chips import ChipStack
from core.deck import parse_card
from core.poker_engine import (
    HandCategory,
    HandEvaluator,
    PokerAction,
    PokerEngine,
    PokerPlayer,
    PokerStreet,
)


def _cards(*codes: str):
    return [parse_card(c) for c in codes]


def test_all_ten_hand_categories_and_ordering() -> None:
    hands = [
        (HandCategory.HIGH_CARD, _cards("AS", "JD", "9C", "5H", "2S")),
        (HandCategory.ONE_PAIR, _cards("AS", "AD", "9C", "5H", "2S")),
        (HandCategory.TWO_PAIR, _cards("KS", "KD", "9C", "9H", "2S")),
        (HandCategory.THREE_OF_A_KIND, _cards("QS", "QD", "QC", "5H", "2S")),
        (HandCategory.STRAIGHT, _cards("5S", "4D", "3C", "2H", "AS")),  # Wheel straight
        (HandCategory.FLUSH, _cards("AS", "JS", "8S", "4S", "2S")),
        (HandCategory.FULL_HOUSE, _cards("TS", "TD", "TC", "AH", "AD")),
        (HandCategory.FOUR_OF_A_KIND, _cards("7S", "7D", "7C", "7H", "AS")),
        (HandCategory.STRAIGHT_FLUSH, _cards("9H", "8H", "7H", "6H", "5H")),
        (HandCategory.ROYAL_FLUSH, _cards("AS", "KS", "QS", "JS", "TS")),
    ]

    evaluated = []
    for expected_cat, cards in hands:
        hr = HandEvaluator.evaluate(cards)
        assert hr.category is expected_cat
        evaluated.append(hr)

    for i in range(len(evaluated) - 1):
        assert evaluated[i] < evaluated[i + 1]


def test_wheel_straight_loses_to_six_high_straight_and_kicker_ties() -> None:
    wheel = HandEvaluator.evaluate(_cards("AS", "2D", "3C", "4H", "5S"))
    six_high = HandEvaluator.evaluate(_cards("6S", "2D", "3C", "4H", "5S"))
    assert wheel.category is HandCategory.STRAIGHT
    assert wheel.tiebreakers == (5,)
    assert six_high > wheel

    # Same pair of Aces, King kicker beats Queen kicker
    pair_k = HandEvaluator.evaluate(_cards("AS", "AD", "KC", "7H", "2S", "3D", "4C"))
    pair_q = HandEvaluator.evaluate(_cards("AH", "AC", "QD", "7S", "2D", "3C", "4H"))
    assert pair_k > pair_q

    # Exact tie on 7-card board play (both play board straight)
    board = _cards("TS", "JD", "QC", "KH", "AS")
    p1 = HandEvaluator.evaluate(_cards("2C", "3D") + board)
    p2 = HandEvaluator.evaluate(_cards("4S", "7H") + board)
    assert p1 == p2


def test_heads_up_full_hand_progression_and_chip_conservation() -> None:
    players = [
        PokerPlayer("human", "Bạn", True, ChipStack(1000)),
        PokerPlayer("ai_1", "Bot 1", False, ChipStack(1000)),
    ]
    engine = PokerEngine(players, small_blind=5, big_blind=10, seed=123)
    assert engine.start_hand() is True
    assert engine.street is PokerStreet.PREFLOP
    # Heads-up: Dealer posts SB (5) and acts first pre-flop
    assert engine.small_blind_index == engine.dealer_index
    assert engine.current_player_index == engine.small_blind_index
    assert engine.total_pot == 15

    # Pre-flop: SB calls 5, BB checks -> Flop
    sb_id = engine.current_player.player_id
    engine.apply_action(sb_id, PokerAction.CALL)
    bb_id = engine.current_player.player_id
    engine.apply_action(bb_id, PokerAction.CHECK)
    assert engine.street is PokerStreet.FLOP
    assert len(engine.community_cards) == 3

    # Check down Flop -> Turn -> River -> Showdown
    for expected_street, expected_board in [
        (PokerStreet.TURN, 4),
        (PokerStreet.RIVER, 5),
        (PokerStreet.SHOWDOWN, 5),
    ]:
        for _ in range(2):
            actor = engine.current_player
            assert actor is not None
            engine.apply_action(actor.player_id, PokerAction.CHECK)
        assert engine.street is expected_street
        assert len(engine.community_cards) == expected_board

    assert engine.last_summary is not None
    assert sum(p.chips.balance for p in players) == 2000


def test_all_in_multiway_side_pot_runout_conserves_total_chips() -> None:
    players = [
        PokerPlayer("human", "Bạn", True, ChipStack(100)),
        PokerPlayer("ai_1", "Bot 1", False, ChipStack(300)),
        PokerPlayer("ai_2", "Bot 2", False, ChipStack(500)),
    ]
    total_start = sum(p.chips.balance for p in players)
    engine = PokerEngine(players, small_blind=5, big_blind=10, seed=99)
    engine.start_hand()

    # Every acting player goes All-in or calls All-in until showdown
    guard = 0
    while engine.street is not PokerStreet.SHOWDOWN and guard < 15:
        actor = engine.current_player
        assert actor is not None
        legal = engine.get_legal_actions(actor.player_id)
        allowed = legal["actions"]
        if PokerAction.ALL_IN in allowed:
            engine.apply_action(actor.player_id, PokerAction.ALL_IN)
        elif PokerAction.CALL in allowed:
            engine.apply_action(actor.player_id, PokerAction.CALL)
        else:
            engine.apply_action(actor.player_id, PokerAction.CHECK)
        guard += 1

    assert engine.street is PokerStreet.SHOWDOWN
    assert len(engine.community_cards) == 5
    assert engine.last_summary is not None
    assert sum(p.chips.balance for p in players) == total_start
