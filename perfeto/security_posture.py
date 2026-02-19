# Backward compatibility: re-export from security (single source of truth).
from perfeto.security import (
    SECRET_PATTERNS,
    enrich_finding_with_posture,
    posture_signals_from_headers,
)

__all__ = ["SECRET_PATTERNS", "posture_signals_from_headers", "enrich_finding_with_posture"]
