"""Optional trusted-host local embedding configuration."""
from .memory_embeddings import LocalEmbeddings


def configured_encoder(directory):
    if not directory:
        return None, "disabled"
    try:
        encoder = LocalEmbeddings(directory)
        encoder.encode("local readiness probe")
        return encoder, "ready"
    except Exception:
        return None, "unavailable"
