"""Unit tests for Real or Lies profiler, AI decision logic, and core/UI separation."""

from __future__ import annotations

import ast
import os
from pathlib import Path

from core.ai_agents import BlackjackAI, PokerAI
from core.blackjack_engine import BJAction, BJParticipant, BlackjackEngine
from core.chips import ChipStack
from core.deck import Deck, parse_card
from core.poker_engine import PokerAction, PokerEngine, PokerPlayer
from core.profiler import PlayerProfiler, ProfileAssessment, Verdict


def test_core_package_never_imports_pygame() -> None:
    """Enforce strict architectural rule: ZERO pygame imports inside core/."""
    core_dir = Path(__file__).resolve().parent.parent / "core"
    py_files = list(core_dir.glob("*.py"))
    assert len(py_files) >= 6

    for py_file in py_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith("pygame"), f"Found pygame import in {py_file.name}"
            elif isinstance(node, ast.ImportFrom):
                mod = node.module or ""
                assert not mod.startswith("pygame"), f"Found pygame import in {py_file.name}"


def test_profiler_detects_bet_spike_after_low_bet_streak() -> None:
    profiler = PlayerProfiler()
    # 3 small, steady bets build a low-bet streak
    for _ in range(3):
        a = profiler.observe_action(
            game_mode="poker",
            street="preflop",
            action_type="bet",
            bet_amount=10,
            pot_size=30,
            stack_size=990,
            decision_time_sec=1.8,
            slider_changes=0,
        )
        assert a.bet_spike_score < 0.25

    # Sudden jump to 150 chips after low streak -> strong bet spike alert!
    spike = profiler.observe_action(
        game_mode="poker",
        street="river",
        action_type="raise",
        bet_amount=150,
        pot_size=80,
        stack_size=840,
        decision_time_sec=5.5,
        slider_changes=4,
    )
    assert spike.bet_spike_score >= 0.65
    assert spike.hesitation_score >= 0.60
    assert "low_streak_spike" in spike.reason_tags
    assert spike.suspicion_score >= 60.0
    assert spike.verdict is Verdict.LIES


def test_profiler_tracks_hesitation_relative_to_personal_baseline() -> None:
    profiler = PlayerProfiler()
    # Player normally acts quickly (~1.5s, 0 slider changes)
    for _ in range(4):
        profiler.observe_action(
            game_mode="blackjack",
            street="betting",
            action_type="wager",
            bet_amount=20,
            pot_size=40,
            stack_size=980,
            decision_time_sec=1.5,
            slider_changes=0,
        )

    # Now suddenly takes 5.5s and adjusts slider 4 times -> strong hesitation
    hes = profiler.observe_action(
        game_mode="blackjack",
        street="betting",
        action_type="wager",
        bet_amount=20,
        pot_size=40,
        stack_size=960,
        decision_time_sec=5.5,
        slider_changes=4,
    )
    assert hes.hesitation_score >= 0.70
    assert "slow_decision" in hes.reason_tags
    assert "slider_fidget" in hes.reason_tags


def test_profiler_showdown_memory_adapts_bluffer_vs_value_player() -> None:
    # Profile A: Repeatedly spikes bets with weak hands (bluffs)
    bluffer = PlayerProfiler()
    for _ in range(4):
        bluffer.start_new_hand()
        bluffer.observe_action(game_mode="poker", street="preflop", action_type="bet", bet_amount=10, pot_size=20, decision_time_sec=1.5)
        bluffer.observe_action(game_mode="poker", street="flop", action_type="bet", bet_amount=10, pot_size=40, decision_time_sec=1.5)
        bluffer.observe_action(game_mode="poker", street="river", action_type="raise", bet_amount=120, pot_size=60, decision_time_sec=3.0, slider_changes=2)
        bluffer.record_showdown(game_mode="poker", hand_strength=0.18)

    bluffer.start_new_hand()
    bluffer.observe_action(game_mode="poker", street="preflop", action_type="bet", bet_amount=10, pot_size=20, decision_time_sec=1.5)
    bluffer.observe_action(game_mode="poker", street="flop", action_type="bet", bet_amount=10, pot_size=40, decision_time_sec=1.5)
    bluff_eval = bluffer.observe_action(game_mode="poker", street="river", action_type="raise", bet_amount=120, pot_size=60, decision_time_sec=2.5, slider_changes=1)

    # Profile B: Repeatedly spikes bets ONLY with monster hands (value bettor)
    value_player = PlayerProfiler()
    for _ in range(4):
        value_player.start_new_hand()
        value_player.observe_action(game_mode="poker", street="preflop", action_type="bet", bet_amount=10, pot_size=20, decision_time_sec=1.5)
        value_player.observe_action(game_mode="poker", street="flop", action_type="bet", bet_amount=10, pot_size=40, decision_time_sec=1.5)
        value_player.observe_action(game_mode="poker", street="river", action_type="raise", bet_amount=120, pot_size=60, decision_time_sec=1.4, slider_changes=0)
        value_player.record_showdown(game_mode="poker", hand_strength=0.92)

    value_player.start_new_hand()
    value_player.observe_action(game_mode="poker", street="preflop", action_type="bet", bet_amount=10, pot_size=20, decision_time_sec=1.5)
    value_player.observe_action(game_mode="poker", street="flop", action_type="bet", bet_amount=10, pot_size=40, decision_time_sec=1.5)
    real_eval = value_player.observe_action(game_mode="poker", street="river", action_type="raise", bet_amount=120, pot_size=60, decision_time_sec=1.3, slider_changes=0)

    assert bluff_eval.bluff_probability > real_eval.bluff_probability + 0.25
    assert bluff_eval.verdict is Verdict.LIES
    assert real_eval.verdict is Verdict.REAL


def test_poker_ai_calls_more_against_lies_than_real() -> None:
    """AI facing a big river bet with a medium pair should fold vs REAL and call/raise vs LIES."""
    lies_assessment = ProfileAssessment(
        verdict=Verdict.LIES,
        bluff_probability=0.88,
        real_probability=0.12,
        suspicion_score=86.0,
        bet_spike_score=0.85,
        hesitation_score=0.75,
        showdown_bluff_rate=0.80,
        reason_tags=("low_streak_spike", "known_bluffer"),
        summary_vi="Bluff",
    )
    real_assessment = ProfileAssessment(
        verdict=Verdict.REAL,
        bluff_probability=0.12,
        real_probability=0.88,
        suspicion_score=15.0,
        bet_spike_score=0.20,
        hesitation_score=0.05,
        showdown_bluff_rate=0.10,
        reason_tags=("fast_confident", "proven_value_bettor"),
        summary_vi="Real",
    )

    def _make_river_scenario(personality: str):
        human = PokerPlayer("human", "Bạn", True, ChipStack(1000))
        bot = PokerPlayer("ai_1", "Bot", False, ChipStack(1000), personality=personality)
        eng = PokerEngine([human, bot], small_blind=5, big_blind=10, seed=1)
        eng.start_hand()
        # Force river state: medium pair (9s) for bot facing an 80-chip bet into 100 pot
        eng.community_cards = [parse_card(c) for c in ("KH", "9D", "5C", "2S", "JD")]
        bot.hole_cards = [parse_card("9S"), parse_card("8S")]
        human.hole_cards = [parse_card("7C"), parse_card("6C")]
        eng.pot_manager.add_bet("human", 80)
        eng.current_bet = 90
        bot.current_bet = 10
        eng.current_player_index = 1
        return eng, bot

    ai = PokerAI(seed=42)
    eng_lies, bot_lies = _make_river_scenario("calculating")
    act_lies, _, react_lies = ai.decide_action(eng_lies, bot_lies, lies_assessment, human_is_aggressor=True)

    eng_real, bot_real = _make_river_scenario("tight")
    act_real, _, react_real = ai.decide_action(eng_real, bot_real, real_assessment, human_is_aggressor=True)

    assert act_lies in (PokerAction.CALL, PokerAction.RAISE, PokerAction.ALL_IN)
    assert react_lies.ring_color_key == "lies"
    assert react_lies.speech != ""
    assert act_real is PokerAction.FOLD
    assert react_real.ring_color_key == "real"


def test_blackjack_ai_basic_strategy_and_reactions() -> None:
    human = BJParticipant("human", "Bạn", True, ChipStack(1000))
    bot = BJParticipant("ai_1", "Bot", False, ChipStack(1000), personality="balanced")
    deck = Deck(num_decks=1, seed=1)
    # Deal: human 10+9, bot 5+6 (11 -> Double!), dealer 6+10
    deck.set_cards([parse_card(c) for c in reversed(["TS", "5C", "6H", "9D", "6S", "KD", "TC"])])
    engine = BlackjackEngine([human, bot], deck=deck)
    engine.start_round({"human": 20, "ai_1": 20})
    engine.apply_action("human", BJAction.STAND)

    bj_ai = BlackjackAI(seed=10)
    assert bj_ai.decide_action(engine, bot) is BJAction.DOUBLE

    lies = ProfileAssessment(
        verdict=Verdict.LIES,
        bluff_probability=0.80,
        real_probability=0.15,
        suspicion_score=78.0,
        bet_spike_score=0.75,
        hesitation_score=0.60,
        showdown_bluff_rate=0.70,
        reason_tags=("bet_spike",),
        summary_vi="Spike",
    )
    dealer_react = bj_ai.react_to_human(lies, is_dealer=True)
    assert dealer_react.ring_color_key == "lies"
    assert len(dealer_react.speech) > 0


def test_ui_screens_headless_render_smoke() -> None:
    """Verify MenuScreen, PokerScreen, and BlackjackScreen render cleanly with no crashes."""
    os.environ["SDL_VIDEODRIVER"] = "dummy"
    import pygame
    from ui.blackjack_screen import BlackjackScreen
    from ui.menu_screen import MenuScreen
    from ui.poker_screen import PokerScreen
    from ui.theme import FontManager

    pygame.init()
    try:
        surf = pygame.Surface((1280, 760))
        fonts = FontManager()
        profiler = PlayerProfiler()

        menu = MenuScreen(1280, 760, profiler)
        menu.draw(surf, fonts, (640, 380))

        poker = PokerScreen(1280, 760, num_bots=4, profiler=profiler)
        poker.draw(surf, fonts, (640, 380), show_debug=True)

        bj = BlackjackScreen(1280, 760, num_bots=4, profiler=profiler)
        bj.draw(surf, fonts, (640, 380), show_debug=True)
    finally:
        pygame.quit()
