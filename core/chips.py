"""Chip stack, betting validation, pot, and side-pot management (pure Python)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence

DEFAULT_STARTING_CHIPS = 1000
MIN_BET = 5


@dataclass
class ChipStack:
    """Tracks a single player's chip balance."""

    balance: int = DEFAULT_STARTING_CHIPS

    def __post_init__(self) -> None:
        if self.balance < 0:
            raise ValueError("Chip balance cannot be negative")

    @property
    def is_busted(self) -> bool:
        return self.balance <= 0

    def can_afford(self, amount: int) -> bool:
        return amount >= 0 and self.balance >= amount

    def bet(self, amount: int) -> int:
        """Deduct an exact bet amount from the stack."""
        if amount < 0:
            raise ValueError("Bet amount cannot be negative")
        if amount > self.balance:
            raise ValueError(f"Insufficient chips: tried to bet {amount}, have {self.balance}")
        self.balance -= amount
        return amount

    def bet_up_to(self, amount: int) -> int:
        """Deduct up to `amount` (for blinds/calls when short-stacked all-in)."""
        if amount < 0:
            raise ValueError("Bet amount cannot be negative")
        actual = min(self.balance, amount)
        self.balance -= actual
        return actual

    def credit(self, amount: int) -> int:
        """Add chips won or returned to the stack."""
        if amount < 0:
            raise ValueError("Credit amount cannot be negative")
        self.balance += amount
        return self.balance

    def reset(self, amount: int = DEFAULT_STARTING_CHIPS) -> None:
        """Reset stack to a starting balance."""
        if amount < 0:
            raise ValueError("Reset amount cannot be negative")
        self.balance = amount


def validate_bet(
    amount: int,
    stack_balance: int,
    min_bet: int = MIN_BET,
    to_call: int = 0,
    allow_all_in: bool = True,
) -> tuple[bool, str]:
    """Validate whether a chip wager is legal."""
    if amount <= 0:
        return False, "Mức cược phải lớn hơn 0."
    if amount > stack_balance:
        return False, "Không đủ chip để đặt cược mức này."

    is_all_in = amount == stack_balance
    required_min = max(min_bet, to_call)

    if amount < required_min:
        if allow_all_in and is_all_in:
            return True, "All-in"
        return False, f"Mức cược tối thiểu là {required_min} chip."

    return True, "Hợp lệ"


@dataclass(frozen=True)
class SidePot:
    """Represents a main pot or side pot slice with eligible contenders."""

    amount: int
    eligible_player_ids: tuple[str, ...]


@dataclass
class PotManager:
    """Manages total pot, multi-way all-in side pots, and showdown distribution."""

    contributions: dict[str, int] = field(default_factory=dict)
    folded: set[str] = field(default_factory=set)

    def reset(self) -> None:
        self.contributions.clear()
        self.folded.clear()

    def add_bet(self, player_id: str, amount: int) -> None:
        if amount < 0:
            raise ValueError("Contribution cannot be negative")
        if amount == 0:
            return
        self.contributions[player_id] = self.contributions.get(player_id, 0) + amount

    def mark_folded(self, player_id: str) -> None:
        self.folded.add(player_id)

    @property
    def total_pot(self) -> int:
        return sum(self.contributions.values())

    def contribution_of(self, player_id: str) -> int:
        return self.contributions.get(player_id, 0)

    def calculate_side_pots(self) -> list[SidePot]:
        """Split total contributions into main pot and side pots cleanly.

        Folded players' chips stay in the pot, but folded players are never
        included in `eligible_player_ids`. Adjacent slices with identical
        eligible players are merged into a single pot.
        """
        positive = {pid: amt for pid, amt in self.contributions.items() if amt > 0}
        if not positive:
            return []

        levels = sorted(set(positive.values()))
        raw_pots: list[tuple[int, tuple[str, ...]]] = []
        prev_level = 0

        for level in levels:
            delta = level - prev_level
            contributors = [pid for pid, amt in positive.items() if amt >= level]
            slice_amount = delta * len(contributors)
            eligible = tuple(
                sorted(pid for pid in contributors if pid not in self.folded)
            )
            prev_level = level

            if slice_amount <= 0:
                continue

            if not eligible:
                # Defensive: if an unreachable slice has only folded contributors,
                # fold its chips into the previous pot if present.
                if raw_pots:
                    last_amt, last_elig = raw_pots[-1]
                    raw_pots[-1] = (last_amt + slice_amount, last_elig)
                continue

            if raw_pots and raw_pots[-1][1] == eligible:
                last_amt, last_elig = raw_pots[-1]
                raw_pots[-1] = (last_amt + slice_amount, last_elig)
            else:
                raw_pots.append((slice_amount, eligible))

        return [SidePot(amount=amt, eligible_player_ids=elig) for amt, elig in raw_pots]

    def distribute_pots(
        self,
        hand_ranks: dict[str, Any],
        seat_order: Sequence[str],
    ) -> dict[str, int]:
        """Distribute every main/side pot to the highest-ranked eligible winner(s).

        Ties split evenly; odd chips go to winners earliest in `seat_order`
        (standard casino rule: closest left of dealer button).
        """
        payouts: dict[str, int] = {}
        order_index = {pid: idx for idx, pid in enumerate(seat_order)}

        for pot in self.calculate_side_pots():
            contenders = [pid for pid in pot.eligible_player_ids if pid in hand_ranks]
            if not contenders:
                # If only one eligible player exists (e.g. everyone else folded),
                # award the pot directly even if hand_ranks wasn't evaluated.
                if len(pot.eligible_player_ids) == 1:
                    sole = pot.eligible_player_ids[0]
                    payouts[sole] = payouts.get(sole, 0) + pot.amount
                continue

            best_rank = max(hand_ranks[pid] for pid in contenders)
            winners = [pid for pid in contenders if hand_ranks[pid] == best_rank]
            winners.sort(key=lambda pid: order_index.get(pid, 10**6))

            share, remainder = divmod(pot.amount, len(winners))
            for idx, winner_id in enumerate(winners):
                won = share + (1 if idx < remainder else 0)
                payouts[winner_id] = payouts.get(winner_id, 0) + won

        return payouts
