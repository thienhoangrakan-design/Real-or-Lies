"""AI opponents for Texas Hold'em Poker and Blackjack with Real or Lies psychology."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import random
from typing import Optional

from core.blackjack_engine import BJAction, BJParticipant, BlackjackEngine
from core.chips import MIN_BET
from core.poker_engine import HandEvaluator, PokerAction, PokerEngine, PokerPlayer
from core.profiler import ProfileAssessment, Verdict


class AIPersonality(Enum):
    """Distinct opponent playstyles."""

    TIGHT = "tight"              # Cẩn trọng
    AGGRESSIVE = "aggressive"    # Hổ báo
    BALANCED = "balanced"        # Cân bằng
    CALCULATING = "calculating"  # Đọc vị

    @property
    def label_vi(self) -> str:
        return {
            AIPersonality.TIGHT: "Cẩn trọng",
            AIPersonality.AGGRESSIVE: "Hổ báo",
            AIPersonality.BALANCED: "Cân bằng",
            AIPersonality.CALCULATING: "Đọc vị",
        }[self]


AI_ROSTER: list[tuple[str, AIPersonality]] = [
    ("Minh (Cẩn trọng)", AIPersonality.TIGHT),
    ("Hùng (Hổ báo)", AIPersonality.AGGRESSIVE),
    ("Linh (Cân bằng)", AIPersonality.BALANCED),
    ("Khôi (Đọc vị)", AIPersonality.CALCULATING),
]


@dataclass(frozen=True)
class AIReaction:
    """Visual & psychological feedback displayed on an AI / Dealer circular avatar."""

    verdict: Verdict
    ring_color_key: str  # "neutral" | "suspicious" | "lies" | "real"
    speech: str


def _pick_speech(
    assessment: ProfileAssessment,
    personality: AIPersonality,
    rng: random.Random,
    *,
    is_dealer: bool = False,
    mode: str = "poker",
) -> str:
    tags = set(assessment.reason_tags)
    verdict = assessment.verdict

    if is_dealer:
        if verdict is Verdict.LIES:
            if "low_streak_spike" in tags or "bet_spike" in tags or "all_in_spike" in tags:
                return rng.choice([
                    "Cược vọt lên bất ngờ đấy!",
                    "Đẩy chip mạnh tay quá, tự tin thật không?",
                    "Nhịp cược đổi đột ngột rồi kìa...",
                ])
            return rng.choice([
                "Do dự lâu thế, bài khó xử à?",
                "Chỉnh cược nhiều lần quá đấy...",
                "Tôi thấy tay bạn hơi run rồi nhé.",
            ])
        if verdict is Verdict.REAL:
            return rng.choice([
                "Đặt cược dứt khoát đấy, bài đẹp chăng?",
                "Khí thế tự tin lắm, chờ mở bài xem sao.",
                "Không hề chần chừ — rất đáng gờm.",
            ])
        if verdict is Verdict.SUSPICIOUS:
            return rng.choice([
                "Hmm, cách bạn vào tiền khá lạ...",
                "Đang tính toán điều gì thế?",
                "Nhịp chơi vừa thay đổi một chút.",
            ])
        return ""

    if verdict is Verdict.LIES:
        if "low_streak_spike" in tags or "bet_spike" in tags or "all_in_spike" in tags:
            lines = [
                "Cược vọt lên thế, đang bluff à?",
                "Nãy giờ cược nhỏ sao giờ đẩy mạnh vậy?",
                "Mùi hù dọa nồng lắm đấy!",
            ]
        elif "slider_fidget" in tags or "slow_decision" in tags:
            lines = [
                "Do dự lâu quá đấy, bài yếu đúng không?",
                "Kéo thanh cược mãi, đang lừa ai thế?",
                "Chần chừ vậy sao tôi tin được!",
            ]
        elif "known_bluffer" in tags:
            lines = [
                "Chiêu cũ rồi, lần trước bạn cũng bluff!",
                "Tôi nhớ bài bạn rồi, đừng hòng lừa nữa.",
            ]
        else:
            lines = [
                "Tôi không tin bạn có bài mạnh đâu!",
                "Đánh lừa lộ liễu quá rồi.",
            ]
        if personality is AIPersonality.AGGRESSIVE:
            lines.append("Bluff tôi à? Để tôi bắt bài luôn!")
        return rng.choice(lines)

    if verdict is Verdict.REAL:
        if mode == "blackjack":
            return rng.choice([
                "Đánh gọn ghẽ ghê, chắc tay bài đẹp!",
                "Tự tin thế, chắc gần 21 rồi.",
                "Ra tay dứt khoát, không giống đang liều.",
            ])
        if personality is AIPersonality.TIGHT:
            return rng.choice([
                "Bạn đánh chắc tay quá, tôi nên cẩn thận.",
                "Nhịp cược này giống cầm bài lớn thật...",
            ])
        return rng.choice([
            "Cược dứt khoát quá, chắc cầm bài mạnh!",
            "Lần này tôi tin bài bạn thật đấy.",
            "Không do dự chút nào — hàng thật rồi.",
        ])

    if verdict is Verdict.SUSPICIOUS:
        if "slow_decision" in tags or "slider_fidget" in tags:
            return rng.choice([
                "Suy nghĩ hơi lâu rồi đấy...",
                "Sao phải chỉnh cược nhiều thế?",
            ])
        return rng.choice([
            "Mức cược hơi lạ, để tôi xem xét đã.",
            "Hmm... thật hay giả đây?",
            "Đang thăm dò hay gài bẫy vậy?",
        ])

    return ""


class PokerAI:
    """Personality-driven Poker AI that integrates `Real or Lies` reads."""

    def __init__(self, seed: Optional[int] = None) -> None:
        self._rng = random.Random(seed)

    def react_to_human(
        self,
        personality_name: str,
        assessment: ProfileAssessment,
    ) -> AIReaction:
        personality = self._parse_personality(personality_name)
        speech = _pick_speech(assessment, personality, self._rng, mode="poker")
        return AIReaction(
            verdict=assessment.verdict,
            ring_color_key=assessment.verdict.value,
            speech=speech,
        )

    def decide_action(
        self,
        engine: PokerEngine,
        player: PokerPlayer,
        assessment: ProfileAssessment,
        human_is_aggressor: bool = True,
    ) -> tuple[PokerAction, int, AIReaction]:
        """Choose (PokerAction, target_bet_to, AIReaction) using hand strength + Real/Lies."""
        personality = self._parse_personality(player.personality)
        legal = engine.get_legal_actions(player.player_id)
        allowed: list[PokerAction] = legal["actions"]  # type: ignore[assignment]
        to_call: int = legal["to_call"]  # type: ignore[assignment]
        min_raise_to: int = legal["min_raise_to"]  # type: ignore[assignment]
        max_bet_to: int = legal["max_bet_to"]  # type: ignore[assignment]

        if not allowed:
            raise ValueError(f"No legal actions for {player.player_id}")

        raw_strength = HandEvaluator.estimate_strength(player.hole_cards, engine.community_cards)
        pot = max(1, engine.total_pot)
        pot_odds = to_call / (pot + to_call) if to_call > 0 else 0.0

        # Personality base parameters
        params = {
            AIPersonality.TIGHT: {"call_bias": -0.08, "raise_thresh": 0.72, "bluff_freq": 0.06, "read_weight": 0.85},
            AIPersonality.AGGRESSIVE: {"call_bias": 0.06, "raise_thresh": 0.56, "bluff_freq": 0.24, "read_weight": 1.05},
            AIPersonality.BALANCED: {"call_bias": 0.00, "raise_thresh": 0.64, "bluff_freq": 0.13, "read_weight": 1.00},
            AIPersonality.CALCULATING: {"call_bias": 0.02, "raise_thresh": 0.62, "bluff_freq": 0.16, "read_weight": 1.35},
        }[personality]

        # Real or Lies psychological adjustment when facing human aggression
        psych_adjust = 0.0
        want_rebluff = False
        if human_is_aggressor:
            if assessment.verdict is Verdict.LIES:
                # Suspect human is bluffing -> AI becomes much harder to fold & may counter-raise!
                psych_adjust = +0.18 * params["read_weight"] * assessment.bluff_probability
                if personality in (AIPersonality.AGGRESSIVE, AIPersonality.CALCULATING):
                    want_rebluff = self._rng.random() < (0.38 * assessment.bluff_probability)
            elif assessment.verdict is Verdict.SUSPICIOUS:
                psych_adjust = +0.06 * params["read_weight"]
            elif assessment.verdict is Verdict.REAL:
                # Believe human has real monsters -> tighten up & stop bluffing into them
                psych_adjust = -0.15 * params["read_weight"] * assessment.real_probability

        noise = self._rng.uniform(-0.04, 0.04)
        effective_strength = max(0.02, min(1.0, raw_strength + params["call_bias"] + psych_adjust + noise))

        reaction = self.react_to_human(player.personality, assessment)

        # Case 1: Can check for free (to_call == 0)
        if to_call == 0:
            should_value_bet = effective_strength >= params["raise_thresh"]
            can_bluff = (assessment.verdict is not Verdict.REAL) and (self._rng.random() < params["bluff_freq"])

            if (should_value_bet or can_bluff or want_rebluff) and (
                PokerAction.BET in allowed or PokerAction.ALL_IN in allowed
            ):
                size_factor = 0.55 if not should_value_bet else (0.65 + (effective_strength - 0.6) * 0.9)
                desired = max(min_raise_to, int(round((pot * size_factor) / 5.0) * 5))
                desired = min(max_bet_to, max(MIN_BET, desired))
                if PokerAction.BET in allowed and desired < max_bet_to:
                    return PokerAction.BET, desired, reaction
                if effective_strength >= 0.82 and PokerAction.ALL_IN in allowed:
                    return PokerAction.ALL_IN, max_bet_to, reaction

            return PokerAction.CHECK, 0, reaction

        # Case 2: Facing a bet / raise (to_call > 0)
        # Re-raise with very strong hand OR tactical re-bluff when reading LIES
        raise_allowed = PokerAction.RAISE in allowed
        all_in_allowed = PokerAction.ALL_IN in allowed

        if (effective_strength >= params["raise_thresh"] + 0.12 or (want_rebluff and raw_strength >= 0.34)):
            if raise_allowed:
                raise_size = max(min_raise_to, engine.current_bet + max(engine.min_raise, int(pot * 0.6)))
                raise_size = int(round(raise_size / 5.0) * 5)
                raise_size = max(min_raise_to, min(max_bet_to, raise_size))
                if raise_size < max_bet_to:
                    if want_rebluff and assessment.verdict is Verdict.LIES:
                        reaction = AIReaction(
                            verdict=assessment.verdict,
                            ring_color_key=assessment.verdict.value,
                            speech="Đang bluff hả? Tôi tố ngược luôn!",
                        )
                    return PokerAction.RAISE, raise_size, reaction
            if all_in_allowed and effective_strength >= 0.84:
                return PokerAction.ALL_IN, max_bet_to, reaction

        # Call decision based on pot odds vs effective strength
        call_threshold = max(0.24, pot_odds + 0.10)
        # If reading LIES, allow hero-calling medium pairs even against bigger bets
        if human_is_aggressor and assessment.verdict is Verdict.LIES:
            call_threshold = max(0.20, call_threshold - 0.12)

        if effective_strength >= call_threshold:
            if PokerAction.CALL in allowed:
                if human_is_aggressor and assessment.verdict is Verdict.LIES and not reaction.speech:
                    reaction = AIReaction(
                        verdict=assessment.verdict,
                        ring_color_key=assessment.verdict.value,
                        speech="Để tôi theo xem bạn cầm gì!",
                    )
                return PokerAction.CALL, 0, reaction
            if all_in_allowed and effective_strength >= call_threshold + 0.08:
                return PokerAction.ALL_IN, max_bet_to, reaction

        # Fold when beat
        if human_is_aggressor and assessment.verdict is Verdict.REAL:
            reaction = AIReaction(
                verdict=assessment.verdict,
                ring_color_key=assessment.verdict.value,
                speech="Bài bạn mạnh thật, tôi bỏ!",
            )
        return PokerAction.FOLD, 0, reaction

    @staticmethod
    def _parse_personality(name: str) -> AIPersonality:
        for p in AIPersonality:
            if p.value == name:
                return p
        return AIPersonality.BALANCED


class BlackjackAI:
    """Basic-strategy AI for Blackjack tablemates + psychological reactions for AI & Dealer."""

    def __init__(self, seed: Optional[int] = None) -> None:
        self._rng = random.Random(seed)

    def choose_bet(self, participant: BJParticipant) -> int:
        if participant.chips.is_busted:
            return 0
        personality = PokerAI._parse_personality(participant.personality)
        base_map = {
            AIPersonality.TIGHT: (10, 20),
            AIPersonality.AGGRESSIVE: (25, 60),
            AIPersonality.BALANCED: (15, 35),
            AIPersonality.CALCULATING: (15, 40),
        }
        lo, hi = base_map[personality]
        raw = self._rng.randint(lo, hi)
        bet = max(MIN_BET, int(round(raw / 5.0) * 5))
        return min(participant.chips.balance, bet)

    def decide_action(self, engine: BlackjackEngine, participant: BJParticipant) -> BJAction:
        """Play standard Blackjack basic strategy."""
        legal = engine.get_legal_actions(participant.player_id)
        hand = participant.active_hand
        if not legal or hand is None:
            return BJAction.STAND

        dealer_val = engine.dealer_upcard.blackjack_value if engine.dealer_upcard else 10
        val = hand.value

        # Split Aces or 8s
        if BJAction.SPLIT in legal:
            r = hand.cards[0].blackjack_value
            if r in (11, 8) or (r == 9 and dealer_val not in (7, 10, 11)):
                return BJAction.SPLIT

        # Double Down on 11 or strong 10 vs weak dealer
        if BJAction.DOUBLE in legal:
            if val == 11 or (val == 10 and dealer_val <= 9) or (val == 9 and 3 <= dealer_val <= 6):
                return BJAction.DOUBLE

        # Soft hand strategy
        if hand.is_soft:
            if val <= 17:
                return BJAction.HIT
            if val == 18 and dealer_val >= 9:
                return BJAction.HIT
            return BJAction.STAND

        # Hard hand strategy
        if val <= 11:
            return BJAction.HIT
        if val == 12:
            return BJAction.STAND if 4 <= dealer_val <= 6 else BJAction.HIT
        if 13 <= val <= 16:
            return BJAction.STAND if 2 <= dealer_val <= 6 else BJAction.HIT
        return BJAction.STAND

    def react_to_human(
        self,
        assessment: ProfileAssessment,
        *,
        is_dealer: bool = False,
        personality_name: str = "balanced",
    ) -> AIReaction:
        personality = PokerAI._parse_personality(personality_name)
        speech = _pick_speech(
            assessment,
            personality,
            self._rng,
            is_dealer=is_dealer,
            mode="blackjack",
        )
        return AIReaction(
            verdict=assessment.verdict,
            ring_color_key=assessment.verdict.value,
            speech=speech,
        )
