"""Detectors: court keypoints, COCO persons, ball/paddle objects, (M6) pose.

Importing this package is cheap; torch/ultralytics load only when a detector is constructed.
"""

from .device import resolve_device, use_half

__all__ = ["resolve_device", "use_half"]
