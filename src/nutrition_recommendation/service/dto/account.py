
from dataclasses import dataclass

@dataclass
class AccountRequestDto:
    username: str
    password: str