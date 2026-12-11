"""Standard 52-card playing deck module (pure Python, UI-agnostic)."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, IntEnum
import random
from typing import Optional


class Suit(Enum):
    """Card suits with Unicode glyphs and color flags."""

    SPADES = ("♠", "black", "S")
    HEARTS = ("♥", "red", "H")
    DIAMONDS = ("♦", "red", "D")
    CLUBS = ("♣", "black", "C")

    @property
    def symbol(self) -> str:
        return self.value[0]

    @property
    def color(self) -> str:
        return self.value[1]

    @property
    def code(self) -> str:
        return self.value[2]

    @property
    def is_red(self) -> bool:
        return self.color == "red"


class Rank(IntEnum):
    """Standard poker card ranks (Ace high = 14)."""

    TWO = 2
    THREE = 3
    FOUR = 4
    FIVE = 5
    SIX = 6
    SEVEN = 7
    EIGHT = 8
    NINE = 9
    TEN = 10
    JACK = 11
    QUEEN = 12
    KING = 13
    ACE = 14

    @property
    def label(self) -> str:
        labels = {
            Rank.JACK: "J",
            Rank.QUEEN: "Q",
            Rank.KING: "K",
            Rank.ACE: "A",
        }
        return labels.get(self, str(int(self)))

    @property
    def blackjack_value(self) -> int:
        if self is Rank.ACE:
            return 11
        if self >= Rank.TEN:
            return 10
        return int(self)


@dataclass(frozen=True, order=True)
class Card:
    """Immutable playing card."""

    rank: Rank
    suit: Suit

    @property
    def short_name(self) -> str:
        return f"{self.rank.label}{self.suit.symbol}"

    @property
    def code(self) -> str:
        rank_code = "T" if self.rank is Rank.TEN else self.rank.label
        return f"{rank_code}{self.suit.code}"

    @property
    def is_red(self) -> bool:
        return self.suit.is_red

    @property
    def blackjack_value(self) -> int:
        return self.rank.blackjack_value

    def __str__(self) -> str:
        return self.short_name


def parse_card(code: str) -> Card:
    """Parse a compact card code such as 'AS', 'TH', '7D', '10C' into a Card."""
    cleaned = code.strip().upper()
    if len(cleaned) < 2:
        raise ValueError(f"Invalid card code: {code!r}")

    suit_char = cleaned[-1]
    rank_str = cleaned[:-1]

    suit_map = {
        "S": Suit.SPADES,
        "♠": Suit.SPADES,
        "H": Suit.HEARTS,
        "♥": Suit.HEARTS,
        "D": Suit.DIAMONDS,
        "♦": Suit.DIAMONDS,
        "C": Suit.CLUBS,
        "♣": Suit.CLUBS,
    }
    rank_map = {
        "2": Rank.TWO,
        "3": Rank.THREE,
        "4": Rank.FOUR,
        "5": Rank.FIVE,
        "6": Rank.SIX,
        "7": Rank.SEVEN,
        "8": Rank.EIGHT,
        "9": Rank.NINE,
        "10": Rank.TEN,
        "T": Rank.TEN,
        "J": Rank.JACK,
        "Q": Rank.QUEEN,
        "K": Rank.KING,
        "A": Rank.ACE,
    }

    if rank_str not in rank_map or suit_char not in suit_map:
        raise ValueError(f"Invalid card code: {code!r}")
    return Card(rank=rank_map[rank_str], suit=suit_map[suit_char])


class Deck:
    """Shufflable standard 52-card deck (supports multi-deck shoes)."""

    def __init__(self, num_decks: int = 1, seed: Optional[int] = None) -> None:
        if num_decks < 1:
            raise ValueError("num_decks must be >= 1")
        self.num_decks = num_decks
        self._rng = random.Random(seed)
        self._cards: list[Card] = []
        self.reset(shuffle=True)

    @property
    def remaining(self) -> int:
        return len(self._cards)

    def reset(self, shuffle: bool = True) -> None:
        """Rebuild the deck/shoe and optionally shuffle it."""
        self._cards = [
            Card(rank=rank, suit=suit)
            for _ in range(self.num_decks)
            for suit in Suit
            for rank in Rank
        ]
        if shuffle:
            self.shuffle()

    def shuffle(self) -> None:
        """Shuffle remaining cards in place."""
        self._rng.shuffle(self._cards)

    def draw(self) -> Card:
        """Draw and return the top card."""
        if not self._cards:
            raise IndexError("Cannot draw from an empty deck")
        return self._cards.pop()

    def deal(self, count: int) -> list[Card]:
        """Deal `count` cards from the deck."""
        if count < 0:
            raise ValueError("count must be >= 0")
        if count > len(self._cards):
            raise IndexError(f"Requested {count} cards, only {len(self._cards)} left")
        return [self.draw() for _ in range(count)]

    def needs_reshuffle(self, min_cards: int = 20) -> bool:
        """Return True if remaining cards fell below threshold."""
        return len(self._cards) < min_cards

    def set_cards(self, cards: list[Card]) -> None:
        """Override remaining cards (top of deck is the last element; useful for tests)."""
        self._cards = list(cards)
