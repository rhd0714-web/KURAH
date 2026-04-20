"""Debug monitor for /tip_vectors and /hand_commands ROS2 topics.

Subscribes to both topics and prints live status to terminal.
Refresh rate: 0.5s. Hz measured from last 10 message intervals.

Usage:
  python debug_monitor.py

Controls:
  Ctrl+C — quit
"""

import sys
import time
import threading
from collections import deque

import rclpy
from rclpy.node import Node
from std_msgs.msg import Float64MultiArray

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

REFRESH_HZ = 2.0          # terminal refresh rate
HZ_WINDOW  = 10           # number of recent intervals to average

FINGER_LABELS = ["검지", "중지", "약지", "엄지"]

MOTOR_LAYOUT = [
    [("f1_m1", 0), ("f1_m2", 1)],
    [("f2_m1", 2), ("f2_m2", 3)],
    [("f3_m1", 4), ("f3_m2", 5)],
    [("f4_m1", 6), ("f4_m2", 7), ("f4_m3", 8)],
]


# ---------------------------------------------------------------------------
# Hz tracker
# ---------------------------------------------------------------------------

class HzTracker:
    def __init__(self, window=HZ_WINDOW):
        self._times = deque(maxlen=window)
        self._lock  = threading.Lock()

    def tick(self):
        with self._lock:
            self._times.append(time.monotonic())

    def hz(self):
        with self._lock:
            ts = list(self._times)
        if len(ts) < 2:
            return 0.0
        intervals = [ts[i+1] - ts[i] for i in range(len(ts) - 1)]
        avg = sum(intervals) / len(intervals)
        return 1.0 / avg if avg > 0 else 0.0

    def last_seen(self):
        """Seconds since last message, or None if never received."""
        with self._lock:
            if not self._times:
                return None
        return time.monotonic() - self._times[-1]


# ---------------------------------------------------------------------------
# ROS2 node
# ---------------------------------------------------------------------------

class DebugMonitorNode(Node):
    def __init__(self):
        super().__init__("debug_monitor_node")

        self._tip_lock = threading.Lock()
        self._ik_lock  = threading.Lock()

        self._tip_data = None   # list[12] float
        self._ik_data  = None   # list[9]  float

        self._tip_hz = HzTracker()
        self._ik_hz  = HzTracker()

        self.create_subscription(
            Float64MultiArray, "/tip_vectors", self._tip_cb, 10
        )
        self.create_subscription(
            Float64MultiArray, "/hand_commands", self._ik_cb, 10
        )

    # ---- callbacks ----

    def _tip_cb(self, msg):
        self._tip_hz.tick()
        data = list(msg.data)
        if len(data) == 12:
            with self._tip_lock:
                self._tip_data = data

    def _ik_cb(self, msg):
        self._ik_hz.tick()
        data = list(msg.data)
        if len(data) == 9:
            with self._ik_lock:
                self._ik_data = data

    # ---- snapshot ----

    def snapshot(self):
        with self._tip_lock:
            tip = self._tip_data[:] if self._tip_data else None
        with self._ik_lock:
            ik = self._ik_data[:] if self._ik_data else None
        return tip, ik, self._tip_hz, self._ik_hz


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

def _status(last_seen):
    if last_seen is None:
        return "데이터 없음"
    if last_seen < 1.0:
        return "OK"
    return f"타임아웃 ({last_seen:.1f}s)"


def render(tip, ik, tip_hz_tracker, ik_hz_tracker):
    lines = []
    lines.append("========== DEBUG MONITOR ==========")

    # --- /tip_vectors ---
    tip_hz = tip_hz_tracker.hz()
    lines.append(f"[MediaPipe] {tip_hz:5.1f} Hz")
    if tip is not None:
        for i, label in enumerate(FINGER_LABELS):
            x, y, z = tip[i*3], tip[i*3+1], tip[i*3+2]
            lines.append(f"  {label}: [{x:+.4f}, {y:+.4f}, {z:+.4f}]")
    else:
        for label in FINGER_LABELS:
            lines.append(f"  {label}: ---")

    lines.append("")

    # --- /hand_commands ---
    ik_hz = ik_hz_tracker.hz()
    lines.append(f"[IK] {ik_hz:5.1f} Hz")
    if ik is not None:
        for row in MOTOR_LAYOUT:
            parts = []
            for label, idx in row:
                parts.append(f"{label}: {ik[idx]:+.3f}")
            lines.append("  " + "  ".join(parts))
    else:
        for row in MOTOR_LAYOUT:
            parts = [f"{label}: ---" for label, _ in row]
            lines.append("  " + "  ".join(parts))

    lines.append("")

    # --- status ---
    lines.append("[상태]")
    lines.append(f"  MediaPipe: {_status(tip_hz_tracker.last_seen())}")
    lines.append(f"  IK:        {_status(ik_hz_tracker.last_seen())}")
    lines.append("====================================")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    rclpy.init()
    node = DebugMonitorNode()

    # Spin in background thread so main thread can handle display + Ctrl+C
    spin_thread = threading.Thread(target=rclpy.spin, args=(node,), daemon=True)
    spin_thread.start()

    interval = 1.0 / REFRESH_HZ
    try:
        while rclpy.ok():
            tip, ik, tip_hz, ik_hz = node.snapshot()
            output = render(tip, ik, tip_hz, ik_hz)
            sys.stdout.write("\033[H\033[J")   # move to top-left and clear screen
            sys.stdout.write(output + "\n")
            sys.stdout.flush()
            time.sleep(interval)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()
        spin_thread.join(timeout=1.0)


if __name__ == "__main__":
    main()
