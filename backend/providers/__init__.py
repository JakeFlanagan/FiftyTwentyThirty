from backend.providers.base import Provider, ProviderError
from backend.providers.enablebanking import EnableBanking
from backend.providers.monzo import Monzo
from backend.providers.simplefin import SimpleFIN
from backend.providers.starling import Starling

PROVIDERS = {cls.id: cls for cls in (SimpleFIN, Starling, EnableBanking, Monzo)}


def get_provider(provider_id, http=None):
    cls = PROVIDERS.get(provider_id)
    if not cls:
        raise ProviderError(f"Unknown provider {provider_id}")
    return cls(http=http)


__all__ = ["PROVIDERS", "Provider", "ProviderError", "get_provider"]
