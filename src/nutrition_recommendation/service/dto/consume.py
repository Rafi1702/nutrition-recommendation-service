from dataclasses import dataclass


@dataclass
class ConsumeRequestDto:
    user_id: int
    food_id: int
    eat_time: str  # ISO 8601 format (e.g., "2023-03-15T12:30:00Z")


@dataclass
class ConsumeFilterRequestDto:
    eat_time: str
