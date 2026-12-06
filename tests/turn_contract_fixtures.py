"""Synthetic seal and model configuration used by the turn contract fixtures."""

from nm.shared.model_config import ModelConfig, TierConfig
from nm.shared.model_port import Tier


KEY = "test-key-not-a-secret"


def _model_config() -> ModelConfig:
    """The usual deployment holds both text tiers. Degraded deployments have separate tests."""
    return ModelConfig(tiers={
        Tier.ROUTINE: TierConfig(Tier.ROUTINE, "scripted", "scripted-1", None, None),
        Tier.HARD: TierConfig(Tier.HARD, "scripted", "scripted-hard", None, None),
        Tier.EMBED: TierConfig(Tier.EMBED, "scripted", "text-embedding-3-large", None, None),
    })
