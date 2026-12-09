from typing import List

from .models import ACTION_BUY, Candle, Signal

FALLING_DAYS_FOR_BUY = 5


def count_falling_days(candles: List[Candle], index: int) -> int:
    streak = 0
    position = index
    while position > 0 and candles[position].close < candles[position - 1].close:
        streak += 1
        position -= 1
    return streak


def generate_signals(
    candles: List[Candle], falling_days: int = FALLING_DAYS_FOR_BUY
) -> List[Signal]:
    if falling_days < 1:
        raise ValueError("falling_days must be at least 1")

    signals: List[Signal] = []
    for index in range(len(candles)):
        streak = count_falling_days(candles, index)
        if streak != falling_days:
            continue
        candle = candles[index]
        signals.append(
            Signal(
                symbol=candle.symbol,
                action=ACTION_BUY,
                reason=f"close fell {streak} days in a row",
                timestamp=candle.timestamp,
            )
        )
    return signals
