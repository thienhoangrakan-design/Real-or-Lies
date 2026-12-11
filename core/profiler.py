"""Real or Lies psychological profiling engine (pure Python, UI-agnostic).

Silently tracks human betting patterns, hesitation (decision time + slider
adjustments), and showdown history so AI opponents and the Dealer can estimate
whether the player is holding a real strong hand (REAL) or bluffing/nervous (LIES).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from statistics import median
from typing import Optional


class Verdict(Enum):
    """Psychological verdict used by AI decision logic and avatar halo colors."""

    NEUTRAL = "neutral"        # Gray: normal / insufficient signal
    SUSPICIOUS = "suspicious"  # Yellow: observing unusual pattern
    LIES = "lies"              # Red: likely bluffing / nervous
    REAL = "real"              # Blue: likely holding a genuinely strong hand

    @property
    def label_vi(self) -> str:
        return {
            Verdict.NEUTRAL: "Bình thường",
            Verdict.SUSPICIOUS: "Đang nghi ngờ",
            Verdict.LIES: "Nghi Bluff (Lies)",
            Verdict.REAL: "Tin bài mạnh (Real)",
        }[self]


@dataclass(frozen=True)
class ActionSample:
    """Single observed human action."""

    game_mode: str
    street: str
    action_type: str
    bet_amount: int
    pot_size: int
    stack_size: int
    decision_time_sec: float
    slider_changes: int
    bet_spike_score: float
    hesitation_score: float


@dataclass(frozen=True)
class ShowdownRecord:
    """Outcome recorded when the human player's cards are revealed."""

    game_mode: str
    had_spike: bool
    was_hesitant: bool
    was_aggressive: bool
    hand_strength: float  # 0.0 (weak) to 1.0 (monster)
    was_bluff: bool


@dataclass(frozen=True)
class ProfileAssessment:
    """Real-time psychological assessment returned to AI agents and Debug HUD."""

    verdict: Verdict
    bluff_probability: float
    real_probability: float
    suspicion_score: float  # 0.0 to 100.0
    bet_spike_score: float  # 0.0 to 1.0
    hesitation_score: float  # 0.0 to 1.0
    showdown_bluff_rate: float  # 0.0 to 1.0
    reason_tags: tuple[str, ...]
    summary_vi: str


def _clamp(val: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, val))


@dataclass
class PlayerProfiler:
    """Tracks human behavior across turns and hands to predict Real vs Lies."""

    max_history: int = 40
    bet_history: list[int] = field(default_factory=list)
    decision_times: list[float] = field(default_factory=list)
    slider_changes_history: list[int] = field(default_factory=list)
    action_samples: list[ActionSample] = field(default_factory=list)
    showdown_records: list[ShowdownRecord] = field(default_factory=list)

    # Current-hand rolling trackers (reset at start of each hand)
    _low_bet_streak: int = 0
    _hand_max_spike: float = 0.0
    _hand_max_hesitation: float = 0.0
    _hand_aggressive: bool = False
    _hand_max_bet: int = 0
    _last_assessment: ProfileAssessment = field(
        default_factory=lambda: ProfileAssessment(
            verdict=Verdict.NEUTRAL,
            bluff_probability=0.30,
            real_probability=0.30,
            suspicion_score=10.0,
            bet_spike_score=0.0,
            hesitation_score=0.0,
            showdown_bluff_rate=0.50,
            reason_tags=(),
            summary_vi="Chưa có đủ dữ liệu hành vi.",
        )
    )

    def reset_all(self) -> None:
        """Completely clear learned player profile."""
        self.bet_history.clear()
        self.decision_times.clear()
        self.slider_changes_history.clear()
        self.action_samples.clear()
        self.showdown_records.clear()
        self._low_bet_streak = 0
        self.start_new_hand()
        self._last_assessment = ProfileAssessment(
            verdict=Verdict.NEUTRAL,
            bluff_probability=0.30,
            real_probability=0.30,
            suspicion_score=10.0,
            bet_spike_score=0.0,
            hesitation_score=0.0,
            showdown_bluff_rate=0.50,
            reason_tags=(),
            summary_vi="Hồ sơ đã được đặt lại.",
        )

    def start_new_hand(self) -> None:
        """Reset per-hand accumulators before a new hand begins."""
        self._hand_max_spike = 0.0
        self._hand_max_hesitation = 0.0
        self._hand_aggressive = False
        self._hand_max_bet = 0

    @property
    def last_assessment(self) -> ProfileAssessment:
        return self._last_assessment

    @property
    def avg_decision_time(self) -> float:
        if not self.decision_times:
            return 2.5
        return sum(self.decision_times) / len(self.decision_times)

    @property
    def baseline_bet(self) -> float:
        if not self.bet_history:
            return 15.0
        return float(median(self.bet_history))

    def _spike_bluff_prior(self) -> float:
        """Bayesian smoothed P(Bluff | Bet Spike) learned from showdowns."""
        spike_recs = [r for r in self.showdown_records if r.had_spike]
        bluffs = sum(1 for r in spike_recs if r.was_bluff)
        # Mild prior leaning slightly suspicious (1.3 / 2.4 ~= 0.54) before data arrives.
        return (bluffs + 1.3) / (len(spike_recs) + 2.4)

    def _hesitation_bluff_prior(self) -> float:
        """Bayesian smoothed P(Bluff | Hesitation) learned from showdowns."""
        hes_recs = [r for r in self.showdown_records if r.was_hesitant]
        bluffs = sum(1 for r in hes_recs if r.was_bluff)
        return (bluffs + 1.2) / (len(hes_recs) + 2.2)

    def _overall_bluff_rate(self) -> float:
        if not self.showdown_records:
            return 0.45
        bluffs = sum(1 for r in self.showdown_records if r.was_bluff)
        return bluffs / len(self.showdown_records)

    def _compute_bet_spike(
        self,
        bet_amount: int,
        pot_size: int,
        stack_size: int,
        action_type: str,
    ) -> tuple[float, list[str]]:
        tags: list[str] = []
        if bet_amount <= 0:
            return 0.0, tags

        baseline = max(10.0, self.baseline_bet)
        ratio_vs_baseline = bet_amount / baseline
        pot_ratio = bet_amount / max(20.0, float(pot_size)) if pot_size > 0 else 0.0
        stack_ratio = bet_amount / max(1.0, float(stack_size + bet_amount))

        spike = 0.0

        # Case 1: Low-bet streak suddenly broken by a big bet
        if self._low_bet_streak >= 2 and (ratio_vs_baseline >= 2.2 or bet_amount >= baseline + 35):
            spike = _clamp(0.55 + (ratio_vs_baseline - 2.0) * 0.14 + self._low_bet_streak * 0.05)
            tags.append("low_streak_spike")
        elif ratio_vs_baseline >= 2.5 and bet_amount >= 35:
            spike = _clamp(0.42 + (ratio_vs_baseline - 2.2) * 0.14)
            tags.append("bet_spike")

        # Case 2: Overbet relative to pot or big all-in jump
        if pot_size >= 20 and pot_ratio >= 1.15:
            spike = max(spike, _clamp(0.48 + (pot_ratio - 1.0) * 0.28))
            if "bet_spike" not in tags and "low_streak_spike" not in tags:
                tags.append("overbet")

        if action_type.lower() == "all_in" or stack_ratio >= 0.45:
            if len(self.bet_history) >= 2 and baseline <= 40:
                spike = max(spike, 0.80)
                tags.append("all_in_spike")
            else:
                spike = max(spike, 0.55)
                tags.append("big_commit")

        return round(_clamp(spike), 3), tags

    def _compute_hesitation(
        self,
        decision_time_sec: float,
        slider_changes: int,
    ) -> tuple[float, list[str]]:
        tags: list[str] = []
        dt = max(0.1, min(30.0, float(decision_time_sec)))
        baseline_time = max(1.0, self.avg_decision_time)
        time_ratio = dt / baseline_time

        time_score = 0.0
        if dt >= 2.2 and time_ratio >= 1.35:
            time_score = _clamp((time_ratio - 1.25) / 1.35)
            tags.append("slow_decision")
        elif dt >= 6.0:
            time_score = _clamp((dt - 4.0) / 6.0)
            tags.append("slow_decision")

        slider_score = 0.0
        if slider_changes >= 2:
            slider_score = _clamp((slider_changes - 1) / 3.5)
            tags.append("slider_fidget")

        combined = _clamp(max(time_score, slider_score) * 0.72 + min(time_score, slider_score) * 0.45)

        if dt <= baseline_time * 0.75 and dt <= 2.2 and slider_changes <= 1:
            tags.append("fast_confident")

        return round(combined, 3), tags

    def observe_action(
        self,
        *,
        game_mode: str,
        street: str,
        action_type: str,
        bet_amount: int = 0,
        pot_size: int = 0,
        stack_size: int = 1000,
        decision_time_sec: float = 2.0,
        slider_changes: int = 0,
    ) -> ProfileAssessment:
        """Analyze a new human action, update internal history, and return assessment."""
        act = action_type.lower()
        aggressive_actions = {"bet", "raise", "all_in", "double", "wager"}
        is_aggressive = act in aggressive_actions and bet_amount > 0

        # Evaluate against historical baseline BEFORE appending current action
        spike_score, spike_tags = self._compute_bet_spike(
            bet_amount=bet_amount,
            pot_size=pot_size,
            stack_size=stack_size,
            action_type=act,
        )
        hesitation_score, hes_tags = self._compute_hesitation(
            decision_time_sec=decision_time_sec,
            slider_changes=slider_changes,
        )

        tags = list(dict.fromkeys(spike_tags + hes_tags))

        # Update history & low-bet streak
        baseline_before = self.baseline_bet
        clamped_time = max(0.2, min(30.0, float(decision_time_sec)))
        self.decision_times.append(clamped_time)
        if len(self.decision_times) > self.max_history:
            self.decision_times.pop(0)

        self.slider_changes_history.append(max(0, int(slider_changes)))
        if len(self.slider_changes_history) > self.max_history:
            self.slider_changes_history.pop(0)

        if bet_amount > 0 and act in {"bet", "raise", "all_in", "call", "wager", "double"}:
            low_threshold = max(20.0, baseline_before * 0.90)
            if bet_amount <= low_threshold and spike_score < 0.35:
                self._low_bet_streak += 1
            elif spike_score >= 0.40:
                self._low_bet_streak = 0
            else:
                self._low_bet_streak = max(0, self._low_bet_streak - 1)

            self.bet_history.append(int(bet_amount))
            if len(self.bet_history) > self.max_history:
                self.bet_history.pop(0)

        # Update current hand aggregates for Showdown Memory
        self._hand_max_spike = max(self._hand_max_spike, spike_score)
        self._hand_max_hesitation = max(self._hand_max_hesitation, hesitation_score)
        if is_aggressive:
            self._hand_aggressive = True
        self._hand_max_bet = max(self._hand_max_bet, bet_amount)

        self.action_samples.append(
            ActionSample(
                game_mode=game_mode,
                street=street,
                action_type=act,
                bet_amount=bet_amount,
                pot_size=pot_size,
                stack_size=stack_size,
                decision_time_sec=clamped_time,
                slider_changes=slider_changes,
                bet_spike_score=spike_score,
                hesitation_score=hesitation_score,
            )
        )
        if len(self.action_samples) > self.max_history:
            self.action_samples.pop(0)

        # Compute Bluff vs Real probabilities combining live signals + Showdown Memory
        p_bluff_spike = self._spike_bluff_prior()
        p_bluff_hes = self._hesitation_bluff_prior()
        spike_recs_count = sum(1 for r in self.showdown_records if r.had_spike)

        bluff_prob = 0.28
        real_prob = 0.28

        if act == "fold":
            bluff_prob = 0.15
            real_prob = 0.10
            suspicion = round(hesitation_score * 25.0, 1)
            verdict = Verdict.NEUTRAL
            summary = "Người chơi bỏ bài an toàn."
        else:
            # Contribution from bet spike (modulated by Showdown Memory!)
            if spike_score > 0.15:
                # If memory strongly shows player spikes with real hands, boost real_prob
                if spike_recs_count >= 2 and p_bluff_spike < 0.38:
                    real_prob += spike_score * (1.0 - p_bluff_spike) * 0.62
                    bluff_prob += spike_score * p_bluff_spike * 0.28
                    tags.append("proven_value_bettor")
                else:
                    bluff_prob += spike_score * (0.35 + 0.45 * p_bluff_spike)
                    real_prob += spike_score * (1.0 - p_bluff_spike) * 0.35
                    if spike_recs_count >= 2 and p_bluff_spike >= 0.65:
                        tags.append("known_bluffer")

            # Contribution from hesitation (slow decision / slider fidgeting)
            if hesitation_score > 0.15:
                bluff_prob += hesitation_score * (0.28 + 0.38 * p_bluff_hes)
                real_prob -= hesitation_score * 0.12

            # Fast, confident aggressive bet (no hesitation) leans toward REAL
            if is_aggressive and "fast_confident" in tags and hesitation_score < 0.20:
                if spike_score < 0.45 or (spike_recs_count >= 2 and p_bluff_spike < 0.42):
                    real_prob += 0.34
                    bluff_prob -= 0.08
                else:
                    # Fast big spike with no history is still somewhat balanced
                    real_prob += 0.18

            # Steady moderate value bet without spike or hesitation
            if is_aggressive and spike_score < 0.25 and hesitation_score < 0.20 and bet_amount >= 20:
                real_prob += 0.20

            # Passive call/check/stand with heavy hesitation raises suspicion
            if not is_aggressive and hesitation_score >= 0.45:
                bluff_prob = max(bluff_prob, 0.46 + hesitation_score * 0.22)

            bluff_prob = round(_clamp(bluff_prob, 0.05, 0.96), 3)
            real_prob = round(_clamp(real_prob, 0.05, 0.96), 3)

            suspicion = round(
                _clamp(
                    (spike_score * 0.48 + hesitation_score * 0.42 + max(0.0, bluff_prob - 0.35) * 0.55),
                    0.0,
                    1.0,
                )
                * 100.0,
                1,
            )

            # Determine Verdict
            if bluff_prob >= 0.60 and bluff_prob >= real_prob + 0.08:
                verdict = Verdict.LIES
            elif real_prob >= 0.58 and real_prob >= bluff_prob + 0.10:
                verdict = Verdict.REAL
            elif suspicion >= 35.0 or bluff_prob >= 0.45:
                verdict = Verdict.SUSPICIOUS
            else:
                verdict = Verdict.NEUTRAL

            summary = self._build_summary_vi(verdict, tags, spike_score, hesitation_score)

        assessment = ProfileAssessment(
            verdict=verdict,
            bluff_probability=bluff_prob,
            real_probability=real_prob,
            suspicion_score=suspicion,
            bet_spike_score=spike_score,
            hesitation_score=hesitation_score,
            showdown_bluff_rate=round(self._overall_bluff_rate(), 3),
            reason_tags=tuple(tags),
            summary_vi=summary,
        )
        self._last_assessment = assessment
        return assessment

    def record_showdown(
        self,
        *,
        game_mode: str,
        hand_strength: float,
        was_aggressive: Optional[bool] = None,
    ) -> ShowdownRecord:
        """Record revealed human hand strength to improve future Real/Lies reads."""
        strength = _clamp(hand_strength, 0.0, 1.0)
        had_spike = self._hand_max_spike >= 0.40
        was_hesitant = self._hand_max_hesitation >= 0.35
        aggressive = self._hand_aggressive if was_aggressive is None else was_aggressive

        # A bluff is an aggressive/spiking/hesitant push with a weak hand (< 0.42)
        was_bluff = (aggressive or had_spike) and strength < 0.42

        record = ShowdownRecord(
            game_mode=game_mode,
            had_spike=had_spike,
            was_hesitant=was_hesitant,
            was_aggressive=aggressive,
            hand_strength=round(strength, 3),
            was_bluff=was_bluff,
        )
        self.showdown_records.append(record)
        if len(self.showdown_records) > self.max_history:
            self.showdown_records.pop(0)
        return record

    def _build_summary_vi(
        self,
        verdict: Verdict,
        tags: list[str],
        spike_score: float,
        hesitation_score: float,
    ) -> str:
        if verdict is Verdict.LIES:
            if "low_streak_spike" in tags:
                return "Cược nhỏ liên tục rồi tăng vọt bất thường — dấu hiệu bluff rõ."
            if "slider_fidget" in tags or "slow_decision" in tags:
                return "Do dự và chỉnh cược nhiều lần — khả năng cao đang lừa."
            return "Hành vi đặt cược có dấu hiệu phóng đại sức mạnh bài."
        if verdict is Verdict.REAL:
            if "proven_value_bettor" in tags:
                return "Lịch sử lật bài cho thấy mỗi lần tăng cược bạn thường cầm bài thật."
            return "Ra quyết định dứt khoát và hợp lý — AI đánh giá bài mạnh."
        if verdict is Verdict.SUSPICIOUS:
            if spike_score >= hesitation_score:
                return "Mức cược tăng đáng chú ý, AI đang cảnh giác."
            return "Nhịp ra quyết định chậm hơn thói quen, AI đang quan sát."
        return "Nhịp chơi ổn định, chưa phát hiện dấu hiệu bất thường."

    def get_debug_metrics(self) -> dict[str, object]:
        """Return structured metrics for the toggleable (Tab) Debug HUD."""
        a = self._last_assessment
        spike_recs = [r for r in self.showdown_records if r.had_spike]
        spike_bluffs = sum(1 for r in spike_recs if r.was_bluff)
        last_sample = self.action_samples[-1] if self.action_samples else None

        return {
            "verdict": a.verdict.value,
            "verdict_vi": a.verdict.label_vi,
            "suspicion_score": a.suspicion_score,
            "bluff_probability": round(a.bluff_probability * 100, 1),
            "real_probability": round(a.real_probability * 100, 1),
            "bet_spike_score": round(a.bet_spike_score * 100, 1),
            "hesitation_score": round(a.hesitation_score * 100, 1),
            "avg_decision_time": round(self.avg_decision_time, 2),
            "last_decision_time": round(last_sample.decision_time_sec, 2) if last_sample else 0.0,
            "last_slider_changes": last_sample.slider_changes if last_sample else 0,
            "baseline_bet": round(self.baseline_bet, 1),
            "last_bet": last_sample.bet_amount if last_sample else 0,
            "low_bet_streak": self._low_bet_streak,
            "showdowns_seen": len(self.showdown_records),
            "spike_bluff_history": f"{spike_bluffs}/{len(spike_recs)}",
            "spike_bluff_prior": round(self._spike_bluff_prior() * 100, 1),
            "reason_tags": list(a.reason_tags),
            "summary_vi": a.summary_vi,
        }
