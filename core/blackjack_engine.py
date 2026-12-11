"""International Casino Blackjack engine (pure Python, UI-agnostic).

Rules implemented:
- Dealer receives 1 face-up card + 1 face-down hole card.
- Dealer MUST hit on <= 16 and MUST stand on >= 17 (S17 international rule).
- Natural Blackjack (initial 2-card 21, non-split) pays 3:2.
- Supports Hit, Stand, Double Down, and Split.
- Minimum bet is 5 chips; default starting chips is 1000.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Sequence

from core.chips import ChipStack, DEFAULT_STARTING_CHIPS, MIN_BET
from core.deck import Card, Deck, Rank


class BJAction(Enum):
    HIT = "hit"
    STAND = "stand"
    DOUBLE = "double"
    SPLIT = "split"


class BJPhase(Enum):
    BETTING = "betting"
    PLAYER_TURN = "player_turn"
    AI_TURNS = "ai_turns"
    DEALER_TURN = "dealer_turn"
    SETTLEMENT = "settlement"

    @property
    def label_vi(self) -> str:
        return {
            BJPhase.BETTING: "Đặt cược",
            BJPhase.PLAYER_TURN: "Lượt của bạn",
            BJPhase.AI_TURNS: "Lượt AI cùng bàn",
            BJPhase.DEALER_TURN: "Lượt Nhà cái",
            BJPhase.SETTLEMENT: "Kết quả ván",
        }[self]


def evaluate_blackjack_hand(cards: Sequence[Card]) -> tuple[int, bool]:
    """Return (best_value, is_soft) for a Blackjack hand."""
    total = sum(card.blackjack_value for card in cards)
    aces_as_eleven = sum(1 for card in cards if card.rank is Rank.ACE)

    while total > 21 and aces_as_eleven > 0:
        total -= 10
        aces_as_eleven -= 1

    return total, aces_as_eleven > 0


@dataclass
class BJHand:
    """Represents a single active Blackjack hand (a player may have 2 after Split)."""

    bet: int
    cards: list[Card] = field(default_factory=list)
    is_stood: bool = False
    is_doubled: bool = False
    is_split_hand: bool = False
    result: str = ""   # "blackjack", "win", "lose", "push", "bust"
    payout: int = 0    # Total chips returned to player (including stake)

    @property
    def value(self) -> int:
        val, _ = evaluate_blackjack_hand(self.cards)
        return val

    @property
    def is_soft(self) -> bool:
        _, soft = evaluate_blackjack_hand(self.cards)
        return soft

    @property
    def is_bust(self) -> bool:
        return self.value > 21

    @property
    def is_blackjack(self) -> bool:
        return (not self.is_split_hand) and len(self.cards) == 2 and self.value == 21

    @property
    def is_finished(self) -> bool:
        return self.is_stood or self.is_bust or self.value == 21

    @property
    def can_split_cards(self) -> bool:
        if len(self.cards) != 2:
            return False
        c1, c2 = self.cards
        return c1.rank == c2.rank or c1.blackjack_value == c2.blackjack_value

    @property
    def result_vi(self) -> str:
        return {
            "blackjack": "Blackjack! (3:2)",
            "win": "Thắng",
            "lose": "Thua",
            "push": "Hòa (Push)",
            "bust": "Quắc (Bust)",
            "": "",
        }.get(self.result, self.result)


@dataclass
class BJParticipant:
    """Human or AI player seated at the Blackjack table."""

    player_id: str
    name: str
    is_human: bool
    chips: ChipStack = field(default_factory=lambda: ChipStack(DEFAULT_STARTING_CHIPS))
    personality: str = "balanced"
    hands: list[BJHand] = field(default_factory=list)
    active_hand_index: int = 0
    last_action_text: str = ""

    @property
    def active_hand(self) -> Optional[BJHand]:
        if 0 <= self.active_hand_index < len(self.hands):
            return self.hands[self.active_hand_index]
        return None

    @property
    def total_bet(self) -> int:
        return sum(h.bet for h in self.hands)

    @property
    def total_payout(self) -> int:
        return sum(h.payout for h in self.hands)


class BlackjackEngine:
    """International Casino Blackjack engine supporting 1 human + 1..4 AI seats + Dealer."""

    def __init__(
        self,
        participants: Sequence[BJParticipant],
        num_decks: int = 6,
        min_bet: int = MIN_BET,
        seed: Optional[int] = None,
        deck: Optional[Deck] = None,
    ) -> None:
        if not participants:
            raise ValueError("Blackjack requires at least 1 participant")
        if min_bet < MIN_BET:
            raise ValueError(f"Minimum bet must be at least {MIN_BET}")

        self.participants: list[BJParticipant] = list(participants)
        self.min_bet: int = min_bet
        self.auto_reshuffle: bool = deck is None
        self.deck: Deck = deck if deck is not None else Deck(num_decks=num_decks, seed=seed)
        self.dealer_cards: list[Card] = []
        self.dealer_hole_revealed: bool = False
        self.phase: BJPhase = BJPhase.BETTING
        self.current_human_index: int = 0
        self.current_ai_index: int = 0
        self.round_number: int = 0
        self.last_message_vi: str = "Đặt cược tối thiểu 5 chip để bắt đầu ván mới."

    @property
    def human_participants(self) -> list[BJParticipant]:
        return [p for p in self.participants if p.is_human]

    @property
    def human(self) -> BJParticipant:
        humans = self.human_participants
        return humans[0] if humans else self.participants[0]

    def current_human_actor(self) -> Optional[BJParticipant]:
        if self.phase is not BJPhase.PLAYER_TURN:
            return None
        humans = self.human_participants
        if 0 <= self.current_human_index < len(humans):
            return humans[self.current_human_index]
        return None

    @property
    def ai_participants(self) -> list[BJParticipant]:
        return [p for p in self.participants if not p.is_human]

    @property
    def dealer_upcard(self) -> Optional[Card]:
        return self.dealer_cards[0] if self.dealer_cards else None

    @property
    def dealer_value(self) -> int:
        if not self.dealer_cards:
            return 0
        if not self.dealer_hole_revealed:
            return self.dealer_cards[0].blackjack_value
        val, _ = evaluate_blackjack_hand(self.dealer_cards)
        return val

    @property
    def dealer_full_value(self) -> int:
        val, _ = evaluate_blackjack_hand(self.dealer_cards)
        return val

    @property
    def dealer_is_blackjack(self) -> bool:
        return len(self.dealer_cards) == 2 and self.dealer_full_value == 21

    @property
    def dealer_is_bust(self) -> bool:
        return self.dealer_full_value > 21

    def get_participant(self, player_id: str) -> BJParticipant:
        for p in self.participants:
            if p.player_id == player_id:
                return p
        raise KeyError(f"Unknown participant: {player_id}")

    def prepare_new_round(self) -> None:
        """Reset table state to BETTING phase for the next round."""
        self.dealer_cards = []
        self.dealer_hole_revealed = False
        self.phase = BJPhase.BETTING
        self.current_human_index = 0
        self.current_ai_index = 0
        for p in self.participants:
            p.hands = []
            p.active_hand_index = 0
            p.last_action_text = "" if not p.chips.is_busted else "Hết chip"
        self.last_message_vi = "Chọn mức cược và nhấn Chia bài."

    def start_round(self, bets: dict[str, int]) -> None:
        """Accept bets for all active participants and deal initial cards."""
        if self.auto_reshuffle and self.deck.needs_reshuffle(
            min_cards=max(24, len(self.participants) * 8 + 10)
        ):
            self.deck.reset(shuffle=True)

        self.round_number += 1
        self.dealer_cards = []
        self.dealer_hole_revealed = False
        self.current_human_index = 0
        self.current_ai_index = 0

        for p in self.participants:
            p.hands = []
            p.active_hand_index = 0
            p.last_action_text = ""
            if p.chips.is_busted:
                p.last_action_text = "Hết chip"
                continue
            wager = bets.get(p.player_id, 0)
            if wager <= 0:
                continue
            if wager < self.min_bet and wager != p.chips.balance:
                raise ValueError(f"Mức cược tối thiểu là {self.min_bet} chip.")
            if wager > p.chips.balance:
                raise ValueError("Không đủ chip để đặt cược.")
            p.chips.bet(wager)
            p.hands = [BJHand(bet=wager)]
            p.last_action_text = f"Cược {wager}"

        if not any(p.hands for p in self.participants):
            raise ValueError("Không có người chơi nào đặt cược hợp lệ.")

        # Standard alternating casino deal: 1 card to each player, dealer upcard,
        # 2nd card to each player, dealer hole card.
        active_players = [p for p in self.participants if p.hands]
        for p in active_players:
            p.hands[0].cards.append(self.deck.draw())
        self.dealer_cards.append(self.deck.draw())
        for p in active_players:
            p.hands[0].cards.append(self.deck.draw())
        self.dealer_cards.append(self.deck.draw())

        # International dealer peek for natural Blackjack
        if self.dealer_is_blackjack:
            self.dealer_hole_revealed = True
            self._settle_round()
            self.last_message_vi = "Nhà cái có Blackjack tự nhiên!"
            return

        # Auto-stand any player who got natural Blackjack
        for p in active_players:
            if p.hands[0].is_blackjack:
                p.hands[0].is_stood = True
                p.last_action_text = "Blackjack!"

        self._advance_human_turn(from_start=True)

    def get_legal_actions(self, player_id: str) -> list[BJAction]:
        """Return legal Blackjack actions for the participant's active hand."""
        p = self.get_participant(player_id)
        hand = p.active_hand
        if hand is None or hand.is_finished:
            return []

        actions = [BJAction.HIT, BJAction.STAND]
        if len(hand.cards) == 2 and p.chips.can_afford(hand.bet):
            actions.append(BJAction.DOUBLE)
            # Limit to 1 split (2 hands max) for clean table play
            if len(p.hands) == 1 and hand.can_split_cards:
                actions.append(BJAction.SPLIT)
        return actions

    def apply_action(self, player_id: str, action: BJAction) -> dict[str, object]:
        """Apply Hit, Stand, Double Down, or Split to a participant's active hand."""
        p = self.get_participant(player_id)
        if p.is_human:
            if self.phase is not BJPhase.PLAYER_TURN:
                raise ValueError("Không phải lượt của người chơi.")
            actor = self.current_human_actor()
            if actor is not None and actor.player_id != player_id:
                raise ValueError(f"Chưa đến lượt {p.name}.")
        if (not p.is_human) and self.phase is not BJPhase.AI_TURNS:
            raise ValueError("Không phải lượt của AI.")

        legal = self.get_legal_actions(player_id)
        if action not in legal:
            raise ValueError(f"Hành động {action} không hợp lệ; hợp lệ={legal}")

        hand = p.active_hand
        assert hand is not None
        extra_bet = 0

        if action is BJAction.HIT:
            hand.cards.append(self.deck.draw())
            if hand.is_bust:
                hand.result = "bust"
                p.last_action_text = f"Quắc ({hand.value})"
            elif hand.value == 21:
                hand.is_stood = True
                p.last_action_text = "21 điểm!"
            else:
                p.last_action_text = f"Rút ({hand.value})"

        elif action is BJAction.STAND:
            hand.is_stood = True
            p.last_action_text = f"Dừng ({hand.value})"

        elif action is BJAction.DOUBLE:
            extra_bet = p.chips.bet(hand.bet)
            hand.bet += extra_bet
            hand.is_doubled = True
            hand.cards.append(self.deck.draw())
            hand.is_stood = True
            if hand.is_bust:
                hand.result = "bust"
                p.last_action_text = f"Gấp đôi -> Quắc ({hand.value})"
            else:
                p.last_action_text = f"Gấp đôi ({hand.value})"

        elif action is BJAction.SPLIT:
            extra_bet = p.chips.bet(hand.bet)
            c1, c2 = hand.cards[0], hand.cards[1]
            hand1 = BJHand(bet=hand.bet, cards=[c1, self.deck.draw()], is_split_hand=True)
            hand2 = BJHand(bet=extra_bet, cards=[c2, self.deck.draw()], is_split_hand=True)
            if hand1.value == 21:
                hand1.is_stood = True
            if hand2.value == 21:
                hand2.is_stood = True
            p.hands = [hand1, hand2]
            p.active_hand_index = 0
            p.last_action_text = "Tách bài (Split)"

        # Advance active hand index if current hand is done
        while p.active_hand is not None and p.active_hand.is_finished:
            p.active_hand_index += 1

        # If participant finished all their hands, transition phase
        if p.active_hand is None:
            if p.is_human:
                self._advance_human_turn(from_start=False)
            else:
                self._advance_ai_turn()

        return {"extra_bet": extra_bet, "phase": self.phase}

    def _advance_human_turn(self, from_start: bool = False) -> None:
        humans = self.human_participants
        if from_start:
            self.current_human_index = 0
        else:
            self.current_human_index += 1

        while self.current_human_index < len(humans):
            h = humans[self.current_human_index]
            if h.active_hand is not None and not h.active_hand.is_finished:
                self.phase = BJPhase.PLAYER_TURN
                self.last_message_vi = f"Đến lượt {h.name}: chọn Rút, Dừng, Gấp đôi hoặc Tách bài."
                return
            self.current_human_index += 1
        self._advance_after_human()

    def _advance_after_human(self) -> None:
        ais = self.ai_participants
        self.current_ai_index = 0
        while self.current_ai_index < len(ais):
            ai = ais[self.current_ai_index]
            if ai.active_hand is not None and not ai.active_hand.is_finished:
                self.phase = BJPhase.AI_TURNS
                self.last_message_vi = f"Đến lượt {ai.name}..."
                return
            self.current_ai_index += 1
        self._enter_dealer_turn()

    def current_ai_actor(self) -> Optional[BJParticipant]:
        if self.phase is not BJPhase.AI_TURNS:
            return None
        ais = self.ai_participants
        if 0 <= self.current_ai_index < len(ais):
            return ais[self.current_ai_index]
        return None

    def _advance_ai_turn(self) -> None:
        ais = self.ai_participants
        while self.current_ai_index < len(ais):
            ai = ais[self.current_ai_index]
            if ai.active_hand is not None and not ai.active_hand.is_finished:
                self.last_message_vi = f"Đến lượt {ai.name}..."
                return
            self.current_ai_index += 1
        self._enter_dealer_turn()

    def _enter_dealer_turn(self) -> None:
        self.phase = BJPhase.DEALER_TURN
        self.dealer_hole_revealed = True
        # If every single player hand busted or already has natural blackjack,
        # dealer doesn't need to draw further cards.
        any_live_non_bj = any(
            (not h.is_bust) and (not h.is_blackjack)
            for p in self.participants
            for h in p.hands
        )
        if not any_live_non_bj:
            self._settle_round()
        else:
            self.last_message_vi = f"Nhà cái mở bài ({self.dealer_full_value} điểm)..."

    def step_dealer_draw(self) -> bool:
        """Perform one dealer step. Returns True when dealer is finished and settled."""
        if self.phase is not BJPhase.DEALER_TURN:
            return self.phase is BJPhase.SETTLEMENT

        self.dealer_hole_revealed = True
        # Strict international rule: Dealer MUST hit below 17 and MUST stand on 17+
        if self.dealer_full_value < 17:
            self.dealer_cards.append(self.deck.draw())
            self.last_message_vi = f"Nhà cái rút bài ({self.dealer_full_value} điểm)..."
            if self.dealer_full_value >= 17:
                self._settle_round()
                return True
            return False

        self._settle_round()
        return True

    def play_dealer_turn(self) -> None:
        """Synchronously complete dealer draws and settle all bets."""
        if self.phase is not BJPhase.DEALER_TURN:
            if self.phase is BJPhase.SETTLEMENT:
                return
            self._enter_dealer_turn()
        while self.phase is BJPhase.DEALER_TURN:
            self.step_dealer_draw()

    def _settle_round(self) -> None:
        self.dealer_hole_revealed = True
        dealer_val = self.dealer_full_value
        dealer_bj = self.dealer_is_blackjack
        dealer_bust = dealer_val > 21

        for p in self.participants:
            for hand in p.hands:
                if hand.is_bust:
                    hand.result = "bust"
                    hand.payout = 0
                elif hand.is_blackjack and not dealer_bj:
                    # International 3:2 Blackjack payout
                    hand.result = "blackjack"
                    hand.payout = hand.bet + (hand.bet * 3) // 2
                    p.chips.credit(hand.payout)
                elif dealer_bj and not hand.is_blackjack:
                    hand.result = "lose"
                    hand.payout = 0
                elif hand.is_blackjack and dealer_bj:
                    hand.result = "push"
                    hand.payout = hand.bet
                    p.chips.credit(hand.payout)
                elif dealer_bust or hand.value > dealer_val:
                    hand.result = "win"
                    hand.payout = hand.bet * 2
                    p.chips.credit(hand.payout)
                elif hand.value == dealer_val:
                    hand.result = "push"
                    hand.payout = hand.bet
                    p.chips.credit(hand.payout)
                else:
                    hand.result = "lose"
                    hand.payout = 0

            if p.hands:
                summary_parts = [h.result_vi for h in p.hands]
                p.last_action_text = " / ".join(summary_parts)

        self.phase = BJPhase.SETTLEMENT
        human_net = self.human.total_payout - self.human.total_bet
        if human_net > 0:
            self.last_message_vi = f"Nhà cái {dealer_val} điểm — Bạn thắng +{human_net} chip!"
        elif human_net == 0:
            self.last_message_vi = f"Nhà cái {dealer_val} điểm — Hòa tiền (Push)."
        else:
            self.last_message_vi = f"Nhà cái {dealer_val} điểm — Bạn thua {abs(human_net)} chip."

    def hand_strength_estimate_for(self, player_id: str) -> float:
        """Normalized [0..1] strength of a participant's revealed hand for Showdown Memory."""
        p = self.get_participant(player_id)
        if not p.hands:
            return 0.5
        best = max(p.hands, key=lambda h: 0 if h.is_bust else h.value)
        if best.is_blackjack:
            return 1.0
        if best.is_bust:
            return 0.08
        if best.value >= 20:
            return 0.90
        if best.value >= 18:
            return 0.72
        if best.value >= 16:
            return 0.45
        return 0.25

    def human_hand_strength_estimate(self) -> float:
        """Normalized [0..1] strength of primary human's revealed hand."""
        return self.hand_strength_estimate_for(self.human.player_id)
