from __future__ import annotations

try:
    import pandas as pd
except ImportError:  # pragma: no cover - exercised only when optional dependency is absent
    pd = None  # type: ignore[assignment]

from typing import TYPE_CHECKING, Optional

from .core import ReliabilityMetadata, ReliabilityPolicy

if TYPE_CHECKING:
    from .scanner import ReliabilityProfile


def filter_reliable_df(
    df: pd.DataFrame, policy: ReliabilityPolicy, meta_col: str = "reliability",
    profile: Optional["ReliabilityProfile"] = None,
) -> pd.DataFrame:
    """Filter a DataFrame based on a ReliabilityPolicy; with ``profile``, stored scores are re-derived first."""
    if pd is None:
        raise ImportError('Install pandas support with: pip install "data-reliability-index[pandas]"')
    if meta_col not in df.columns:
        raise KeyError(f"DataFrame does not contain reliability metadata column: {meta_col}")

    def check_row(val: object) -> bool:
        if isinstance(val, dict):
            try:
                val = ReliabilityMetadata(**val)
            except ValueError:
                return False
        if not isinstance(val, ReliabilityMetadata):
            return False
        return policy.allows(val, profile)

    mask = df[meta_col].apply(check_row)
    return df[mask].copy()
