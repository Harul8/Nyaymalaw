"""The models NM may call, and what each costs (docs/03_design/part-11-gateway.md, section 4, Metering).

Working out the price in exact decimals, and rounding it up, is taken from the archive's `shared/model_config.py` (DR-019). Its list of older
models is left behind.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal

#: The day the prices were read, on developers.openai.com/api/docs/pricing and on each model's own page there.
PRICES_READ = "16 December 2026"
#: A call that is sent more than this costs more, for the whole of it.
LONG_CALL = 272_000
LONG_IN, LONG_OUT = 2, Decimal("1.5")


@dataclass(frozen=True)
class Model:
    processor: str
    #: What the provider calls it.
    name: str
    #: In US dollars for a million tokens, which is millionths of a dollar for one.
    sent: Decimal
    #: What the provider still had ready from a call shortly before.
    ready: Decimal
    #: What it was asked to keep ready for the next call.
    kept: Decimal
    written: Decimal
    #: DR-046: a model priced by the minute of sound it hears, in US dollars, and not by its tokens.
    per_minute: Decimal | None = None

    def cost(self, *, tokens_in: int, tokens_out: int, ready: int, kept: int) -> int:
        """In millionths of a US dollar, rounded up. `ready` and `kept` are parts of `tokens_in`."""
        long_call = tokens_in > LONG_CALL
        sent = (tokens_in - ready - kept) * self.sent + ready * self.ready + kept * self.kept
        cost = sent * (LONG_IN if long_call else 1) + tokens_out * self.written * (LONG_OUT if long_call else 1)
        return int(cost.to_integral_value(rounding=ROUND_CEILING))

    def heard(self, seconds: float) -> int:
        """What hearing `seconds` of sound costs, in millionths of a US dollar, each second begun counted whole."""
        cost = Decimal(math.ceil(seconds)) * self.per_minute * 1_000_000 / 60
        return int(cost.to_integral_value(rounding=ROUND_CEILING))


MODELS = {
    "luna": Model("openai", "gpt-6-luna", Decimal("0.10"), Decimal("0.01"), Decimal("0.125"), Decimal("0.50")),
    "terra": Model("openai", "gpt-6.1-terra", Decimal("1.00"), Decimal("0.05"), Decimal("1.25"), Decimal("5.00")),
    # DR-046: writes out what a recording says. Its price was read on its own page on 22 December 2026.
    "transcribe": Model("openai", "gpt-transcribe", Decimal(0), Decimal(0), Decimal(0), Decimal(0), per_minute=Decimal("0.0045")),
}
