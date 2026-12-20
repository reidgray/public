"""Public interfaces for independent burst detection and CEP event aggregation."""
from .filters import Prediction, IFilter, ExponentialFilter
from .core import Observation, compare, detect_frames
from .detector import BurstDetector
from .events import EventAggregator, aggregate_events
from .calibration import calibrate, metrics
from .diagnostics import create_logger

__version__ = "0.2.0"
__all__ = ["Prediction","IFilter","ExponentialFilter","Observation","compare",
           "detect_frames","BurstDetector","EventAggregator","aggregate_events",
           "calibrate","metrics","create_logger"]
