"""International Texas Hold'em Poker engine & Hand Evaluator (pure Python)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from enum import Enum, IntEnum
from itertools import combinations
from typing import Optional, Sequence

from core.chips import ChipStack, DEFAULT_STARTING_CHIPS, MIN_BET, PotManager
from core.deck import Card, Deck, Rank


class HandCategory(IntEnum):
    """Standard Poker hand rankings from lowest (0) to highest (9)."""

    HIGH_CARD = 0
    ONE_PAIR = 1
    TWO_PAIR = 2
    THREE_OF_A_KIND = 3
    STRAIGHT = 4
    FLUSH = 5
    FULL_HOUSE = 6
    FOUR_OF_A_KIND = 7
    STRAIGHT_FLUSH = 8
    ROYAL_FLUSH = 9

    @property
    def label_vi(self) -> str:
        return {
            HandCategory.HIGH_CARD: "Mậu thầu",
            HandCategory.ONE_PAIR: "Một đôi",
            HandCategory.TWO_PAIR: "Hai đôi",
            HandCategory.THREE_OF_A_KIND: "Sám cô",
            HandCategory.STRAIGHT: "Sảnh",
            HandCategory.FLUSH: "Thùng",
            HandCategory.FULL_HOUSE: "Cù lũ",
            HandCategory.FOUR_OF_A_KIND: "Tứ quý",
            HandCategory.STRAIGHT_FLUSH: "Thùng phá sảnh",
            HandCategory.ROYAL_FLUSH: "Sảnh chúa (Royal Flush)",
        }[self]


@dataclass(frozen=True, order=True)
class HandRank:
    """Comparable evaluated 5-card poker hand."""

    category: HandCategory
    tiebreakers: tuple[int, ...]
    best_five: tuple[Card, ...] = field(compare=False, default=())

    @property
    def label_vi(self) -> str:
        return self.category.label_vi


class HandEvaluator:
    """Exact 5-to-7 card Texas Hold'em hand evaluator and heuristic strength estimator."""

    @staticmethod
    def evaluate_five(cards: Sequence[Card]) -> HandRank:
        if len(cards) != 5:
            raise ValueError(f"evaluate_five requires exactly 5 cards, got {len(cards)}")

        ranks = sorted((int(c.rank) for c in cards), reverse=True)
        suits = [c.suit for c in cards]
        is_flush = len(set(suits)) == 1

        # Straight check (including A-2-3-4-5 wheel straight where high card is 5)
        unique_ranks = sorted(set(ranks), reverse=True)
        is_straight = False
        straight_high = 0
        if len(unique_ranks) == 5:
            if unique_ranks[0] - unique_ranks[4] == 4:
                is_straight = True
                straight_high = unique_ranks[0]
            elif unique_ranks == [14, 5, 4, 3, 2]:
                is_straight = True
                straight_high = 5

        counts = Counter(ranks)
        # Sort groups by (frequency desc, rank desc)
        groups = sorted(counts.items(), key=lambda kv: (kv[1], kv[0]), reverse=True)
        freq_pattern = tuple(freq for _, freq in groups)
        ordered_ranks = tuple(rank for rank, _ in groups)
        best_tuple = tuple(sorted(cards, key=lambda c: (int(c.rank), c.suit.code), reverse=True))

        if is_straight and is_flush:
            if straight_high == 14:
                return HandRank(HandCategory.ROYAL_FLUSH, (14,), best_tuple)
            return HandRank(HandCategory.STRAIGHT_FLUSH, (straight_high,), best_tuple)

        if freq_pattern == (4, 1):
            return HandRank(HandCategory.FOUR_OF_A_KIND, ordered_ranks, best_tuple)

        if freq_pattern == (3, 2):
            return HandRank(HandCategory.FULL_HOUSE, ordered_ranks, best_tuple)

        if is_flush:
            return HandRank(HandCategory.FLUSH, tuple(ranks), best_tuple)

        if is_straight:
            return HandRank(HandCategory.STRAIGHT, (straight_high,), best_tuple)

        if freq_pattern == (3, 1, 1):
            return HandRank(HandCategory.THREE_OF_A_KIND, ordered_ranks, best_tuple)

        if freq_pattern == (2, 2, 1):
            return HandRank(HandCategory.TWO_PAIR, ordered_ranks, best_tuple)

        if freq_pattern == (2, 1, 1, 1):
            return HandRank(HandCategory.ONE_PAIR, ordered_ranks, best_tuple)

        return HandRank(HandCategory.HIGH_CARD, tuple(ranks), best_tuple)

    @classmethod
    def evaluate(cls, cards: Sequence[Card]) -> HandRank:
        """Return the highest possible 5-card HandRank from 5 to 7 cards."""
        if len(cards) < 5:
            raise ValueError(f"Need at least 5 cards to evaluate, got {len(cards)}")
        if len(cards) == 5:
            return cls.evaluate_five(cards)
        return max(cls.evaluate_five(combo) for combo in combinations(cards, 5))

    @classmethod
    def estimate_strength(
        cls,
        hole_cards: Sequence[Card],
        community_cards: Sequence[Card],
    ) -> float:
        """Estimate normalized hand strength in [0.0, 1.0] for AI & Profiler."""
        if len(hole_cards) < 2:
            return 0.25

        # Pre-flop Chen-inspired strength formula
        if not community_cards:
            c1, c2 = sorted(hole_cards[:2], key=lambda c: int(c.rank), reverse=True)
            r1, r2 = int(c1.rank), int(c2.rank)
            suited = c1.suit == c2.suit
            gap = r1 - r2

            # High card base
            high_pts = {14: 10.0, 13: 8.0, 12: 7.0, 11: 6.0}.get(r1, r1 / 2.0)
            score = high_pts
            if r1 == r2:
                score = max(5.0, high_pts * 2.0)
            else:
                if suited:
                    score += 2.0
                if gap == 1:
                    score += 1.0 if r1 < 12 else 0.0
                elif gap == 2:
                    score -= 1.0
                elif gap == 3:
                    score -= 2.0
                elif gap == 4:
                    score -= 4.0
                elif gap >= 5:
                    score -= 5.0
            # Normalize typical Chen range [-1 .. 20] into [0.12 .. 0.96]
            return round(max(0.10, min(0.96, (score + 2.0) / 22.0)), 3)

        all_cards = list(hole_cards) + list(community_cards)
        if len(all_cards) >= 5:
            hand_rank = cls.evaluate(all_cards)
            base_by_cat = {
                HandCategory.HIGH_CARD: 0.16,
                HandCategory.ONE_PAIR: 0.44,
                HandCategory.TWO_PAIR: 0.68,
                HandCategory.THREE_OF_A_KIND: 0.78,
                HandCategory.STRAIGHT: 0.85,
                HandCategory.FLUSH: 0.89,
                HandCategory.FULL_HOUSE: 0.94,
                HandCategory.FOUR_OF_A_KIND: 0.98,
                HandCategory.STRAIGHT_FLUSH: 0.99,
                HandCategory.ROYAL_FLUSH: 1.00,
            }[hand_rank.category]

            # Kicker / pair rank nuance
            top_tb = hand_rank.tiebreakers[0] if hand_rank.tiebreakers else 7
            kicker_bonus = ((top_tb - 2) / 12.0) * 0.14
            if hand_rank.category is HandCategory.ONE_PAIR:
                # Pocket/top pair vs low board pair
                board_max = max(int(c.rank) for c in community_cards)
                if top_tb >= board_max:
                    kicker_bonus += 0.08
            elif hand_rank.category is HandCategory.HIGH_CARD:
                kicker_bonus *= 0.8

            # Draw potential on Flop / Turn
            draw_bonus = 0.0
            if len(community_cards) < 5:
                suit_counts = Counter(c.suit for c in all_cards)
                if max(suit_counts.values()) == 4:
                    draw_bonus += 0.12  # Flush draw
                unique_vals = sorted(set(int(c.rank) for c in all_cards))
                if 14 in unique_vals:
                    unique_vals = [1] + unique_vals
                for i in range(len(unique_vals) - 3):
                    if unique_vals[i + 3] - unique_vals[i] <= 4:
                        draw_bonus += 0.08  # Straight draw
                        break

            return round(min(1.0, base_by_cat + kicker_bonus + draw_bonus), 3)

        return 0.35


class PokerStreet(Enum):
    IDLE = "idle"
    PREFLOP = "preflop"
    FLOP = "flop"
    TURN = "turn"
    RIVER = "river"
    SHOWDOWN = "showdown"

    @property
    def label_vi(self) -> str:
        return {
            PokerStreet.IDLE: "Chờ ván mới",
            PokerStreet.PREFLOP: "Pre-Flop",
            PokerStreet.FLOP: "Flop",
            PokerStreet.TURN: "Turn",
            PokerStreet.RIVER: "River",
            PokerStreet.SHOWDOWN: "Lật bài (Showdown)",
        }[self]


class PokerAction(Enum):
    FOLD = "fold"
    CHECK = "check"
    CALL = "call"
    BET = "bet"
    RAISE = "raise"
    ALL_IN = "all_in"


@dataclass
class PokerPlayer:
    """Represents a seated Poker player (human or AI)."""

    player_id: str
    name: str
    is_human: bool
    chips: ChipStack = field(default_factory=lambda: ChipStack(DEFAULT_STARTING_CHIPS))
    personality: str = "balanced"
    hole_cards: list[Card] = field(default_factory=list)
    current_bet: int = 0
    total_hand_bet: int = 0
    folded: bool = False
    all_in: bool = False
    has_acted: bool = False
    last_action_text: str = ""

    @property
    def in_hand(self) -> bool:
        return not self.folded and (len(self.hole_cards) > 0)

    @property
    def can_act(self) -> bool:
        return self.in_hand and not self.all_in and self.chips.balance > 0


@dataclass
class HandSummary:
    """Result summary emitted when a poker hand finishes."""

    payouts: dict[str, int]
    hand_ranks: dict[str, HandRank]
    won_by_fold: bool
    side_pots: list[tuple[int, tuple[str, ...]]]
    human_went_to_showdown: bool
    human_hand_strength: float
    message_vi: str


class PokerEngine:
    """International Texas Hold'em state machine (Blinds, Streets, All-in Side Pots)."""

    def __init__(
        self,
        players: Sequence[PokerPlayer],
        small_blind: int = MIN_BET,
        big_blind: Optional[int] = None,
        seed: Optional[int] = None,
    ) -> None:
        if len(players) < 2:
            raise ValueError("Texas Hold'em requires at least 2 players")
        if small_blind < MIN_BET:
            raise ValueError(f"Small blind must be at least {MIN_BET}")

        self.players: list[PokerPlayer] = list(players)
        self.small_blind: int = small_blind
        self.big_blind: int = big_blind if big_blind is not None else small_blind * 2
        self.deck: Deck = Deck(num_decks=1, seed=seed)
        self.pot_manager: PotManager = PotManager()

        self.street: PokerStreet = PokerStreet.IDLE
        self.community_cards: list[Card] = []
        self.dealer_index: int = -1
        self.small_blind_index: int = -1
        self.big_blind_index: int = -1
        self.current_player_index: Optional[int] = None
        self.current_bet: int = 0
        self.min_raise: int = self.big_blind
        self.hand_number: int = 0
        self.last_summary: Optional[HandSummary] = None
        self.action_log: list[str] = []

    @property
    def total_pot(self) -> int:
        return self.pot_manager.total_pot

    @property
    def current_player(self) -> Optional[PokerPlayer]:
        if self.current_player_index is None:
            return None
        return self.players[self.current_player_index]

    def get_player(self, player_id: str) -> PokerPlayer:
        for p in self.players:
            if p.player_id == player_id:
                return p
        raise KeyError(f"Unknown player_id: {player_id}")

    def active_chip_indices(self) -> list[int]:
        return [i for i, p in enumerate(self.players) if not p.chips.is_busted]

    def _next_index_matching(self, start_idx: int, predicate) -> Optional[int]:
        n = len(self.players)
        for offset in range(1, n + 1):
            idx = (start_idx + offset) % n
            if predicate(self.players[idx]):
                return idx
        return None

    def start_hand(self) -> bool:
        """Start a new Texas Hold'em hand. Returns False if fewer than 2 players have chips."""
        eligible = self.active_chip_indices()
        if len(eligible) < 2:
            self.street = PokerStreet.IDLE
            self.current_player_index = None
            return False

        self.hand_number += 1
        self.deck.reset(shuffle=True)
        self.pot_manager.reset()
        self.community_cards = []
        self.last_summary = None
        self.action_log = []

        for p in self.players:
            p.hole_cards = []
            p.current_bet = 0
            p.total_hand_bet = 0
            p.folded = p.chips.is_busted
            p.all_in = False
            p.has_acted = False
            p.last_action_text = "" if not p.chips.is_busted else "Hết chip"

        # Advance dealer button to next player with chips
        if self.dealer_index < 0:
            self.dealer_index = eligible[0]
        else:
            nxt = self._next_index_matching(self.dealer_index, lambda pl: not pl.chips.is_busted)
            self.dealer_index = nxt if nxt is not None else eligible[0]

        # International Heads-Up vs Multi-way blind positioning
        if len(eligible) == 2:
            self.small_blind_index = self.dealer_index
            bb_idx = self._next_index_matching(self.small_blind_index, lambda pl: not pl.chips.is_busted)
            assert bb_idx is not None
            self.big_blind_index = bb_idx
        else:
            sb_idx = self._next_index_matching(self.dealer_index, lambda pl: not pl.chips.is_busted)
            assert sb_idx is not None
            self.small_blind_index = sb_idx
            bb_idx = self._next_index_matching(self.small_blind_index, lambda pl: not pl.chips.is_busted)
            assert bb_idx is not None
            self.big_blind_index = bb_idx

        # Deal 2 hole cards to each non-busted player
        for idx in eligible:
            self.players[idx].hole_cards = self.deck.deal(2)

        # Post Small Blind and Big Blind
        self._post_blind(self.small_blind_index, self.small_blind, "SB")
        self._post_blind(self.big_blind_index, self.big_blind, "BB")

        self.current_bet = max(
            self.players[self.small_blind_index].current_bet,
            self.players[self.big_blind_index].current_bet,
        )
        self.min_raise = max(self.big_blind, MIN_BET)
        self.street = PokerStreet.PREFLOP

        # First to act Pre-Flop: left of BB (in heads-up, that is SB/Dealer!)
        first_actor = self._next_index_matching(self.big_blind_index, lambda pl: pl.can_act)
        self.current_player_index = first_actor

        # Edge case: everyone is already all-in on blinds
        if self._should_auto_runout():
            self._runout_to_showdown()

        return True

    def _post_blind(self, idx: int, blind_amount: int, label: str) -> None:
        player = self.players[idx]
        posted = player.chips.bet_up_to(blind_amount)
        player.current_bet += posted
        player.total_hand_bet += posted
        self.pot_manager.add_bet(player.player_id, posted)
        if player.chips.balance == 0:
            player.all_in = True
            player.last_action_text = f"{label} {posted} (All-in)"
        else:
            player.last_action_text = f"{label} {posted}"
        self.action_log.append(f"{player.name} đặt {label} {posted}")

    def get_legal_actions(self, player_id: str) -> dict[str, object]:
        """Return allowed actions and legal bet/raise bounds for `player_id`."""
        player = self.get_player(player_id)
        if (
            self.street in (PokerStreet.IDLE, PokerStreet.SHOWDOWN)
            or self.current_player is None
            or self.current_player.player_id != player_id
            or not player.can_act
        ):
            return {"actions": [], "to_call": 0, "min_raise_to": 0, "max_bet_to": 0}

        to_call = max(0, self.current_bet - player.current_bet)
        max_bet_to = player.current_bet + player.chips.balance
        actions: list[PokerAction] = [PokerAction.FOLD]

        if to_call == 0:
            actions.append(PokerAction.CHECK)
            min_bet_to = min(max_bet_to, max(self.big_blind, MIN_BET))
            if player.chips.balance > 0:
                if player.chips.balance > min_bet_to - player.current_bet:
                    actions.append(PokerAction.BET)
                actions.append(PokerAction.ALL_IN)
            return {
                "actions": actions,
                "to_call": 0,
                "min_raise_to": min_bet_to,
                "max_bet_to": max_bet_to,
            }

        # Facing a bet/raise
        if player.chips.balance <= to_call:
            actions.append(PokerAction.ALL_IN)
            return {
                "actions": actions,
                "to_call": to_call,
                "min_raise_to": max_bet_to,
                "max_bet_to": max_bet_to,
            }

        actions.append(PokerAction.CALL)
        min_raise_to = min(max_bet_to, self.current_bet + max(self.min_raise, MIN_BET))
        if max_bet_to > self.current_bet:
            if max_bet_to > min_raise_to:
                actions.append(PokerAction.RAISE)
            actions.append(PokerAction.ALL_IN)

        return {
            "actions": actions,
            "to_call": to_call,
            "min_raise_to": min_raise_to,
            "max_bet_to": max_bet_to,
        }

    def apply_action(
        self,
        player_id: str,
        action: PokerAction,
        target_bet_to: int = 0,
    ) -> dict[str, object]:
        """Execute a player's poker action and advance turn/street/showdown."""
        if self.current_player is None or self.current_player.player_id != player_id:
            raise ValueError(f"It is not {player_id}'s turn")

        player = self.current_player
        legal = self.get_legal_actions(player_id)
        allowed: list[PokerAction] = legal["actions"]  # type: ignore[assignment]
        to_call: int = legal["to_call"]  # type: ignore[assignment]
        min_raise_to: int = legal["min_raise_to"]  # type: ignore[assignment]
        max_bet_to: int = legal["max_bet_to"]  # type: ignore[assignment]

        # Graceful promotion if caller picked BET/RAISE at exact all-in amount
        if action in (PokerAction.BET, PokerAction.RAISE) and target_bet_to >= max_bet_to:
            action = PokerAction.ALL_IN

        if action not in allowed:
            raise ValueError(f"Illegal action {action} for {player_id}; allowed={allowed}")

        added_chips = 0

        if action is PokerAction.FOLD:
            player.folded = True
            player.has_acted = True
            player.last_action_text = "Bỏ bài"
            self.pot_manager.mark_folded(player.player_id)
            self.action_log.append(f"{player.name} bỏ bài (Fold)")

        elif action is PokerAction.CHECK:
            player.has_acted = True
            player.last_action_text = "Xem bài"
            self.action_log.append(f"{player.name} xem bài (Check)")

        elif action is PokerAction.CALL:
            added_chips = player.chips.bet_up_to(to_call)
            player.current_bet += added_chips
            player.total_hand_bet += added_chips
            self.pot_manager.add_bet(player.player_id, added_chips)
            player.has_acted = True
            if player.chips.balance == 0:
                player.all_in = True
                player.last_action_text = f"All-in {player.current_bet}"
            else:
                player.last_action_text = f"Theo {added_chips}"
            self.action_log.append(f"{player.name} theo {added_chips} (Call)")

        elif action in (PokerAction.BET, PokerAction.RAISE):
            bet_to = max(min_raise_to, min(max_bet_to, int(target_bet_to)))
            need = bet_to - player.current_bet
            added_chips = player.chips.bet(need)
            prev_bet = self.current_bet
            player.current_bet += added_chips
            player.total_hand_bet += added_chips
            self.pot_manager.add_bet(player.player_id, added_chips)

            raise_diff = player.current_bet - prev_bet
            if raise_diff >= self.min_raise:
                self.min_raise = raise_diff
            self.current_bet = player.current_bet

            # Re-open action for all other players who can act
            for other in self.players:
                if other.player_id != player.player_id and other.can_act:
                    other.has_acted = False
            player.has_acted = True

            if player.chips.balance == 0:
                player.all_in = True
                player.last_action_text = f"All-in {player.current_bet}"
            else:
                verb = "Cược" if action is PokerAction.BET else "Tố"
                player.last_action_text = f"{verb} {player.current_bet}"
            self.action_log.append(f"{player.name} {player.last_action_text}")

        elif action is PokerAction.ALL_IN:
            added_chips = player.chips.bet(player.chips.balance)
            prev_bet = self.current_bet
            player.current_bet += added_chips
            player.total_hand_bet += added_chips
            self.pot_manager.add_bet(player.player_id, added_chips)
            player.all_in = True
            player.has_acted = True
            player.last_action_text = f"All-in {player.current_bet}"

            if player.current_bet > prev_bet:
                raise_diff = player.current_bet - prev_bet
                if raise_diff >= self.min_raise:
                    self.min_raise = raise_diff
                self.current_bet = player.current_bet
                for other in self.players:
                    if other.player_id != player.player_id and other.can_act:
                        other.has_acted = False

            self.action_log.append(f"{player.name} All-in ({player.current_bet})")

        # Check if only one non-folded player remains
        remaining = [p for p in self.players if p.in_hand]
        if len(remaining) == 1:
            self._finish_by_fold(remaining[0])
            return {"added_chips": added_chips, "hand_over": True, "summary": self.last_summary}

        # Check if betting round is complete
        if self._is_betting_round_complete():
            if self._should_auto_runout():
                self._runout_to_showdown()
                return {"added_chips": added_chips, "hand_over": True, "summary": self.last_summary}
            self._advance_street()
            hand_over = self.street is PokerStreet.SHOWDOWN
            return {"added_chips": added_chips, "hand_over": hand_over, "summary": self.last_summary}

        # Move to next player who can act
        assert self.current_player_index is not None
        self.current_player_index = self._next_index_matching(
            self.current_player_index,
            lambda pl: pl.can_act,
        )
        return {"added_chips": added_chips, "hand_over": False, "summary": None}

    def _is_betting_round_complete(self) -> bool:
        actors = [p for p in self.players if p.can_act]
        if not actors:
            return True
        return all(p.has_acted and p.current_bet == self.current_bet for p in actors)

    def _should_auto_runout(self) -> bool:
        in_hand = [p for p in self.players if p.in_hand]
        if len(in_hand) <= 1:
            return False
        can_still_bet = [p for p in in_hand if p.can_act]
        if len(can_still_bet) == 0:
            return True
        if len(can_still_bet) == 1:
            # Only auto-runout if that single player already matched the highest bet
            sole = can_still_bet[0]
            return sole.current_bet >= self.current_bet
        return False

    def _reset_street_bets(self) -> None:
        self.current_bet = 0
        self.min_raise = max(self.big_blind, MIN_BET)
        for p in self.players:
            p.current_bet = 0
            p.has_acted = False
            if p.in_hand and not p.all_in:
                p.last_action_text = ""

    def _advance_street(self) -> None:
        if self.street is PokerStreet.PREFLOP:
            self.community_cards.extend(self.deck.deal(3))
            self.street = PokerStreet.FLOP
        elif self.street is PokerStreet.FLOP:
            self.community_cards.extend(self.deck.deal(1))
            self.street = PokerStreet.TURN
        elif self.street is PokerStreet.TURN:
            self.community_cards.extend(self.deck.deal(1))
            self.street = PokerStreet.RIVER
        elif self.street is PokerStreet.RIVER:
            self._resolve_showdown()
            return

        self._reset_street_bets()
        # Post-flop: first active player left of dealer acts first
        self.current_player_index = self._next_index_matching(
            self.dealer_index,
            lambda pl: pl.can_act,
        )
        if self.current_player_index is None or self._should_auto_runout():
            self._runout_to_showdown()

    def _runout_to_showdown(self) -> None:
        while len(self.community_cards) < 5:
            self.community_cards.append(self.deck.draw())
        self._resolve_showdown()

    def _seat_order_from_left_of_dealer(self) -> list[str]:
        n = len(self.players)
        return [
            self.players[(self.dealer_index + 1 + offset) % n].player_id
            for offset in range(n)
        ]

    def _finish_by_fold(self, winner: PokerPlayer) -> None:
        self.street = PokerStreet.SHOWDOWN
        self.current_player_index = None
        pot_total = self.pot_manager.total_pot
        winner.chips.credit(pot_total)
        payouts = {winner.player_id: pot_total}

        human = next((p for p in self.players if p.is_human), None)
        human_strength = (
            HandEvaluator.estimate_strength(human.hole_cards, self.community_cards)
            if human and human.hole_cards
            else 0.0
        )

        self.last_summary = HandSummary(
            payouts=payouts,
            hand_ranks={},
            won_by_fold=True,
            side_pots=[(pot_total, (winner.player_id,))],
            human_went_to_showdown=False,
            human_hand_strength=human_strength,
            message_vi=f"{winner.name} thắng {pot_total} chip (đối thủ bỏ bài).",
        )
        self.action_log.append(self.last_summary.message_vi)

    def _resolve_showdown(self) -> None:
        self.street = PokerStreet.SHOWDOWN
        self.current_player_index = None

        contenders = [p for p in self.players if p.in_hand]
        hand_ranks: dict[str, HandRank] = {}
        for p in contenders:
            hand_ranks[p.player_id] = HandEvaluator.evaluate(p.hole_cards + self.community_cards)

        side_pots = self.pot_manager.calculate_side_pots()
        seat_order = self._seat_order_from_left_of_dealer()
        payouts = self.pot_manager.distribute_pots(hand_ranks, seat_order)

        for pid, won in payouts.items():
            self.get_player(pid).chips.credit(won)

        # Build concise Vietnamese result message
        winner_parts = []
        for pid, won in sorted(payouts.items(), key=lambda kv: kv[1], reverse=True):
            pl = self.get_player(pid)
            rank_str = hand_ranks[pid].label_vi if pid in hand_ranks else ""
            winner_parts.append(f"{pl.name} +{won} ({rank_str})")
        message_vi = " | ".join(winner_parts) if winner_parts else "Hòa ván bài."

        human = next((p for p in self.players if p.is_human), None)
        human_in_showdown = bool(human and human.in_hand)
        human_strength = (
            HandEvaluator.estimate_strength(human.hole_cards, self.community_cards)
            if human and human.hole_cards
            else 0.0
        )

        self.last_summary = HandSummary(
            payouts=payouts,
            hand_ranks=hand_ranks,
            won_by_fold=False,
            side_pots=[(sp.amount, sp.eligible_player_ids) for sp in side_pots],
            human_went_to_showdown=human_in_showdown,
            human_hand_strength=human_strength,
            message_vi=message_vi,
        )
        self.action_log.append(message_vi)
