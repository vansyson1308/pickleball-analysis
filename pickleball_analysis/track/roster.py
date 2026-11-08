"""Compatibility alias only (no logic). The roster was replaced by L2-L4 (`persons`, `roles`, `ids`; see
docs/design/M2_identity.md). QC's `qc/probes/m2/probe_scaling.py` imports this module and times `link_identities`."""

from .players import link_identities

__all__ = ["link_identities"]
