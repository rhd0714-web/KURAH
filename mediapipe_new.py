"""MediaPipe hand tracking + RealSense D455 + Mink IK for NewAH robotic hand.

v4 — Fixes for tilt instability, latency, and calibration dependency.

CHANGES FROM v2:
  1. ROTATION MATRIX: Built from world_landmarks (camera-independent metric 3D)
     instead of depth-deprojected points. world_landmarks are stable regardless
     of hand tilt because MediaPipe computes them internally from a learned model,
     not from noisy depth data.

  2. TIP VECTORS: Also from world_landmarks. This eliminates depth noise on
     fingertips entirely. The only thing D455 depth could add is absolute wrist
     position (for SO-ARM control later), but for hand-only IK we don't need it.

  3. SMOOTHING: Adaptive alpha — moves faster when the hand moves fast, slower
     when the hand is stationary. Eliminates the tradeoff between responsiveness
     and stability.

  4. CALIBRATION: Multi-frame averaging for robust initial offset computation.
     Collects 15 frames before computing offsets to avoid basing everything on
     one potentially noisy frame.

Usage:
  cd ~/다운로드/newAH_v1
  python mediapipe_ik_v4.py

Controls:
  Q — quit    C — recalibrate    D — debug toggle
"""

import threading
import time

import cv2
import mediapipe as mp
import mink
import mujoco
import numpy as np

try:
    import pyrealsense2 as rs
    HAS_REALSENSE = True
except ImportError:
    HAS_REALSENSE = False
    print("pyrealsense2 not found — using webcam fallback (no depth)")

try:
    import rclpy
    from rclpy.node import Node
    from std_msgs.msg import Float64MultiArray
    HAS_ROS2 = True
except ImportError:
    HAS_ROS2 = False
    print("rclpy not found — ROS2 publishing disabled")

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MODEL_PATH = "/home/rhd0714/KURAH/newAH_mjcf_IK/scene.xml"

# Global scale: world_landmarks are in meters already, but the robot model
# may use a different scale. Tune this if the fingers move too much or too little.
SCALE = 1.0

# Per-finger additive offsets (computed during calibration)
OFFSETS = [np.zeros(3) for _ in range(4)]

# MediaPipe landmark indices
WRIST     = 0
INDEX_MCP = 5
MID_MCP   = 9
RING_MCP  = 13
PINKY_MCP = 17
TIP_INDICES = [8, 12, 16, 4]   # index, middle, ring, thumb tip
MCP_INDICES = [5, 9, 13, 2]   # index, middle, ring, thumb MCP

# --- Adaptive smoothing ---
# Alpha varies between ALPHA_MIN (stationary) and ALPHA_MAX (fast movement)
ALPHA_MIN = 0.15   # when hand is still: strong smoothing
ALPHA_MAX = 0.65   # when hand moves fast: follow closely
# Movement speed (m/frame) at which alpha reaches ALPHA_MAX
SPEED_SATURATION = 0.015

# --- Outlier rejection ---
JUMP_THRESHOLD = 0.05          # 5cm max jump per frame
MAX_CONSECUTIVE_REJECTS = 4

# --- Calibration ---
CALIBRATION_FRAMES = 15  # average this many frames for stable offsets

# Camera settings
RS_WIDTH  = 640
RS_HEIGHT = 480
RS_FPS    = 30
WEBCAM_INDEX = 0

# IK loop rate — 200Hz is plenty, 1000Hz wastes CPU
IK_RATE = 200.0

# Actuated joint names in MJCF (order = motor_pos index sent over ROS2)
JOINT_NAMES = [
    "finger1_motor1", "finger1_motor2",
    "finger2_motor1", "finger2_motor2",
    "finger3_motor1", "finger3_motor2",
    "finger4_motor3", "finger4_motor1", "finger4_motor2",
]


# ---------------------------------------------------------------------------
# Rate limiter
# ---------------------------------------------------------------------------

class RateLimiter:
    def __init__(self, frequency: float):
        self.dt = 1.0 / frequency
        self._last = time.time()

    def sleep(self):
        elapsed = time.time() - self._last
        remaining = self.dt - elapsed
        if remaining > 0:
            time.sleep(remaining)
        self._last = time.time()


# ---------------------------------------------------------------------------
# Adaptive smoother with outlier rejection
# ---------------------------------------------------------------------------

class AdaptiveSmoother:
    """Per-finger adaptive EMA + outlier rejection.
    
    - Alpha increases with movement speed → fast movements are tracked closely
    - Outlier rejection prevents depth/detection spikes from corrupting state
    - After MAX_CONSECUTIVE_REJECTS, accepts new value (legitimate fast move)
    """
    
    def __init__(self, n=4):
        self.n = n
        self.prev = [None] * n
        self.smoothed = [None] * n
        self.reject_count = [0] * n
    
    def update(self, targets):
        result = [None] * self.n
        
        for i in range(self.n):
            raw = targets[i]
            
            if self.prev[i] is None:
                self.prev[i] = raw.copy()
                self.smoothed[i] = raw.copy()
                self.reject_count[i] = 0
                result[i] = raw.copy()
                continue
            
            jump = np.linalg.norm(raw - self.prev[i])
            
            # Outlier rejection
            if jump > JUMP_THRESHOLD and self.reject_count[i] < MAX_CONSECUTIVE_REJECTS:
                self.reject_count[i] += 1
                result[i] = self.smoothed[i].copy()
                continue
            
            # Accept this frame
            self.reject_count[i] = 0
            self.prev[i] = raw.copy()
            
            # Adaptive alpha: higher when moving fast
            speed_ratio = min(jump / SPEED_SATURATION, 1.0)
            alpha = ALPHA_MIN + (ALPHA_MAX - ALPHA_MIN) * speed_ratio
            
            self.smoothed[i] = alpha * raw + (1.0 - alpha) * self.smoothed[i]
            result[i] = self.smoothed[i].copy()
        
        return result
    
    def reset(self):
        self.prev = [None] * self.n
        self.smoothed = [None] * self.n
        self.reject_count = [0] * self.n


# ---------------------------------------------------------------------------
# Coordinate helpers — ALL from world_landmarks (no depth dependency)
# ---------------------------------------------------------------------------

def _lm_to_np(lm, idx):
    return np.array([lm.landmark[idx].x, lm.landmark[idx].y, lm.landmark[idx].z])


def build_rotation(lm_world):
    """Build palm rotation matrix from world_landmarks.
    
    world_landmarks are MediaPipe's internal metric 3D estimates.
    They are MUCH more stable than depth-deprojected points because:
    - They come from a learned model, not raw depth
    - They maintain consistent scale regardless of distance
    - Joint angles between landmarks stay accurate even when tilted
    
    Frame definition (right hand):
      Z — wrist → mid_mcp (proximal direction)
      X — palm normal (cross product)
      Y — cross product for right-hand frame
    """
    wrist     = _lm_to_np(lm_world, WRIST)
    mid_mcp   = _lm_to_np(lm_world, MID_MCP)
    pinky_mcp = _lm_to_np(lm_world, PINKY_MCP)

    unit_z = mid_mcp - wrist
    nz = np.linalg.norm(unit_z)
    if nz < 1e-6:
        return None
    unit_z /= nz

    vec_y = pinky_mcp - wrist
    unit_x = np.cross(vec_y, unit_z)
    nx = np.linalg.norm(unit_x)
    if nx < 1e-6:
        return None
    unit_x /= nx

    unit_y = np.cross(unit_z, unit_x)

    return np.array([unit_x, -unit_y, unit_z])  # (3, 3)


def compute_targets(lm_world):
    """Compute fingertip target positions from world_landmarks.
    
    Everything is from world_landmarks — no depth camera involved.
    This is the key fix: world_landmarks give stable relative geometry
    even when the hand tilts, rotates, or moves closer/further.
    """
    R = build_rotation(lm_world)
    if R is None:
        return None

    targets = []
    for i, (tip_idx, mcp_idx) in enumerate(zip(TIP_INDICES, MCP_INDICES)):
        v = _lm_to_np(lm_world, tip_idx) - _lm_to_np(lm_world, mcp_idx)
        t = R @ v                                    # rotate to palm frame
        targets.append(t * SCALE + OFFSETS[i])
    return targets


# ---------------------------------------------------------------------------
# Hand tracker
# ---------------------------------------------------------------------------

class HandTracker:
    """Camera + MediaPipe in a background thread.
    
    v4: Uses world_landmarks for target computation (stable 3D).
    Supports both RealSense and webcam — the tracking quality is the same
    because we don't use depth for finger tracking.
    """

    def __init__(self):
        if HAS_REALSENSE:
            try:
                self._pipeline = rs.pipeline()
                config = rs.config()
                config.enable_stream(rs.stream.color, RS_WIDTH, RS_HEIGHT, rs.format.bgr8, RS_FPS)
                # Enable depth in case we need it later (SO-ARM wrist tracking)
                config.enable_stream(rs.stream.depth, RS_WIDTH, RS_HEIGHT, rs.format.z16, RS_FPS)
                self._pipeline.start(config)
                self._use_rs = True
            except RuntimeError:
                print("RealSense device not found — falling back to webcam")
                self._use_rs = False
                self._cap = cv2.VideoCapture(WEBCAM_INDEX)
                if not self._cap.isOpened():
                    raise RuntimeError(f"Cannot open camera {WEBCAM_INDEX}")
        else:
            self._cap = cv2.VideoCapture(WEBCAM_INDEX)
            if not self._cap.isOpened():
                raise RuntimeError(f"Cannot open camera {WEBCAM_INDEX}")
            self._use_rs = False

        self._hands = mp.solutions.hands.Hands(
            model_complexity=1,
            max_num_hands=1,
            min_detection_confidence=0.7,
            min_tracking_confidence=0.5,
        )

        self._targets = None
        self._frame   = None
        self._lock    = threading.Lock()
        self._stop    = False
        self._thread  = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _get_frames(self):
        """Return (color_image, depth_frame_or_None)."""
        if self._use_rs:
            try:
                frames = self._pipeline.wait_for_frames(timeout_ms=1000)
            except RuntimeError:
                return None, None
            # Align depth to color for accurate pixel correspondence
            if not hasattr(self, '_align'):
                self._align = rs.align(rs.stream.color)
            aligned = self._align.process(frames)
            cf = aligned.get_color_frame()
            df = aligned.get_depth_frame()
            if not cf:
                return None, None
            return np.asanyarray(cf.get_data()), df
        else:
            ret, frame = self._cap.read()
            return (frame, None) if ret else (None, None)

    def _get_wrist_distance(self, depth_frame, lm_norm):
        """Get real distance (meters) from camera to wrist using D455 depth."""
        if depth_frame is None:
            return None
        wrist = lm_norm.landmark[WRIST]
        # lm_norm is in flipped image, un-flip x for depth lookup
        px = int((1.0 - wrist.x) * depth_frame.get_width())
        py = int(wrist.y * depth_frame.get_height())
        px = max(0, min(px, depth_frame.get_width() - 1))
        py = max(0, min(py, depth_frame.get_height() - 1))
        # Median of 7x7 patch for robustness
        half = 3
        depths = []
        for dy in range(max(0, py - half), min(depth_frame.get_height(), py + half + 1)):
            for dx in range(max(0, px - half), min(depth_frame.get_width(), px + half + 1)):
                d = depth_frame.get_distance(dx, dy)
                if 0.05 < d < 2.0:
                    depths.append(d)
        return float(np.median(depths)) if depths else None

    def _loop(self):
        while not self._stop:
            color_image, depth_frame = self._get_frames()
            if color_image is None:
                continue

            frame = cv2.flip(color_image, 1)
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            rgb.flags.writeable = False
            results = self._hands.process(rgb)
            rgb.flags.writeable = True
            out = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)

            targets = None
            wrist_dist = None
            if results.multi_hand_world_landmarks:
                for idx, handedness in enumerate(results.multi_handedness):
                    cl = handedness.classification[0]
                    if cl.label == "Right" and cl.score > 0.8:
                        lm_norm  = results.multi_hand_landmarks[idx]
                        lm_world = results.multi_hand_world_landmarks[idx]

                        mp.solutions.drawing_utils.draw_landmarks(
                            out, lm_norm,
                            mp.solutions.hands.HAND_CONNECTIONS,
                            mp.solutions.drawing_styles.get_default_hand_landmarks_style(),
                            mp.solutions.drawing_styles.get_default_hand_connections_style(),
                        )

                        targets = compute_targets(lm_world)

                        # Measure wrist distance via D455 depth
                        wrist_dist = self._get_wrist_distance(depth_frame, lm_norm)
                        break

            # --- Draw distance indicator ---
            if targets is None:
                cv2.putText(out, "No right hand", (10, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
            else:
                cv2.putText(out, "Tracking (world_lm)", (10, 30),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)

            if wrist_dist is not None:
                # Color code: green = ideal (30-60cm), yellow = ok, red = bad
                d_cm = wrist_dist * 100
                if 30 <= d_cm <= 60:
                    color = (0, 255, 0)    # green — ideal
                    label = "IDEAL"
                elif 20 <= d_cm < 30 or 60 < d_cm <= 80:
                    color = (0, 200, 255)  # yellow — ok
                    label = "OK"
                else:
                    color = (0, 0, 255)    # red — too close/far
                    label = "TOO FAR" if d_cm > 80 else "TOO CLOSE"

                dist_text = f"Distance: {d_cm:.0f}cm [{label}]"
                cv2.putText(out, dist_text, (10, 60),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)

                # Draw distance bar at bottom
                bar_y = out.shape[0] - 30
                bar_x0 = 20
                bar_w = out.shape[1] - 40
                # Map 10cm~100cm to bar width
                fill = np.clip((d_cm - 10) / 90, 0, 1)
                # Ideal zone markers
                ideal_left  = int(bar_x0 + (30 - 10) / 90 * bar_w)
                ideal_right = int(bar_x0 + (60 - 10) / 90 * bar_w)
                cv2.rectangle(out, (bar_x0, bar_y), (bar_x0 + bar_w, bar_y + 16),
                              (60, 60, 60), -1)
                cv2.rectangle(out, (ideal_left, bar_y), (ideal_right, bar_y + 16),
                              (0, 80, 0), -1)
                # Current position marker
                marker_x = int(bar_x0 + fill * bar_w)
                cv2.circle(out, (marker_x, bar_y + 8), 8, color, -1)
                cv2.circle(out, (marker_x, bar_y + 8), 8, (255, 255, 255), 1)
                # Labels
                cv2.putText(out, "30", (ideal_left - 8, bar_y - 4),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.35, (200, 200, 200), 1)
                cv2.putText(out, "60", (ideal_right - 8, bar_y - 4),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.35, (200, 200, 200), 1)
            elif targets is not None and not self._use_rs:
                cv2.putText(out, "Distance: N/A (no depth camera)", (10, 60),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (150, 150, 150), 1)

            with self._lock:
                self._targets = targets
                self._frame   = out

    def get(self):
        with self._lock:
            return self._targets, self._frame

    def release(self):
        self._stop = True
        if self._use_rs:
            self._pipeline.stop()
        else:
            self._cap.release()
        self._hands.close()


# ---------------------------------------------------------------------------
# Multi-frame calibrator
# ---------------------------------------------------------------------------

class Calibrator:
    """Collects multiple frames and averages for robust offset computation."""
    
    def __init__(self, n_frames=CALIBRATION_FRAMES):
        self.n_frames = n_frames
        self.collected = []
    
    def add(self, targets):
        """Add a frame of targets. Returns True when enough frames collected."""
        self.collected.append([t.copy() for t in targets])
        return len(self.collected) >= self.n_frames
    
    def compute_offsets(self, initial_mocap_pos):
        """Compute averaged offsets."""
        n = len(self.collected)
        offsets = [np.zeros(3) for _ in range(4)]
        
        for i in range(4):
            avg_target = np.mean([frame[i] for frame in self.collected], axis=0)
            # raw = avg_target (OFFSETS are zero during collection)
            offsets[i] = initial_mocap_pos[i] - avg_target
        
        return offsets
    
    def reset(self):
        self.collected = []


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    global OFFSETS, SCALE

    # --- ROS2 init ---
    hand_pub = None
    tip_pub  = None
    ros_node = None
    if HAS_ROS2:
        rclpy.init()
        ros_node = Node("mediapipe_ik_node")
        hand_pub = ros_node.create_publisher(Float64MultiArray, "/hand_commands", 10)
        tip_pub  = ros_node.create_publisher(Float64MultiArray, "/tip_vectors", 10)

    model = mujoco.MjModel.from_xml_path(MODEL_PATH)
    configuration = mink.Configuration(model)
    model = configuration.model
    data  = configuration.data

    joint_ids = [mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, n)
                 for n in JOINT_NAMES]

    posture_task = mink.PostureTask(model, cost=1e-2)
    tip_tasks = [
        mink.FrameTask("tip1", "site", position_cost=1.0, orientation_cost=0.0, lm_damping=1.0),
        mink.FrameTask("tip2", "site", position_cost=1.0, orientation_cost=0.0, lm_damping=1.0),
        mink.FrameTask("tip3", "site", position_cost=1.0, orientation_cost=0.0, lm_damping=1.0),
        mink.FrameTask("tip4", "site", position_cost=1.0, orientation_cost=0.0, lm_damping=1.0),
    ]
    eq_task = mink.EqualityConstraintTask(model, cost=1000.0)
    tasks   = [eq_task, posture_task] + tip_tasks

    mocap_names = ["finger1_target", "finger2_target", "finger3_target", "finger4_target"]
    tip_names   = ["tip1", "tip2", "tip3", "tip4"]

    tracker  = HandTracker()
    smoother = AdaptiveSmoother()
    rate     = RateLimiter(IK_RATE)
    debug    = False

    posture_task.set_target_from_configuration(configuration)
    for mocap, tip in zip(mocap_names, tip_names):
        mink.move_mocap_to_frame(model, data, mocap, tip, "site")

    initial_mocap_pos = [data.mocap_pos[i].copy() for i in range(4)]

    print("=" * 60)
    print("v4: world_landmarks + Mink IK + adaptive smoothing")
    print("=" * 60)
    print("  손을 평평하게 펴서 카메라에 보여주세요")
    print(f"  ({CALIBRATION_FRAMES}프레임 평균으로 캘리브레이션)")
    print("  C — 재캘리브레이션    D — 디버그")
    print("  +/- — 스케일 조정    Q — 종료\n")

    # --- Multi-frame calibration ---
    calibrator = Calibrator()
    calibrated = False
    print("평평한 손을 카메라에 보여주세요...")

    while not calibrated:
        targets, frame = tracker.get()
        if frame is not None:
            remaining = CALIBRATION_FRAMES - len(calibrator.collected)
            cv2.putText(frame, f"Calibrating... {remaining} frames left",
                       (10, 90), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 0), 2)
            cv2.imshow("Hand Tracking v4", frame)
        k = cv2.waitKey(1) & 0xFF
        if k == ord("q"):
            tracker.release()
            cv2.destroyAllWindows()
            return

        if targets is not None:
            done = calibrator.add(targets)
            if done:
                OFFSETS = calibrator.compute_offsets(initial_mocap_pos)
                print("캘리브레이션 완료! (평균 OFFSETS):")
                for i, lbl in enumerate(["index", "middle", "ring", "thumb"]):
                    print(f"  {lbl}: [{OFFSETS[i][0]:+.4f}, {OFFSETS[i][1]:+.4f}, {OFFSETS[i][2]:+.4f}]")
                calibrated = True

    smoother.reset()

    # --- IK thread shared state ---
    _ik_lock = threading.Lock()
    _latest_qpos = None
    _latest_filtered = None  # written by main loop, read by IK thread
    _ik_running = True

    def _ik_worker():
        nonlocal _latest_qpos, _ik_running
        ik_rate = RateLimiter(IK_RATE)
        while _ik_running:
            with _ik_lock:
                filtered = _latest_filtered
            if filtered is None:
                time.sleep(0.001)
                continue

            # Update mocap targets from latest filtered fingertip positions
            for i, pos in enumerate(filtered):
                data.mocap_pos[i] = pos

            # IK solve
            for task, mocap in zip(tip_tasks, mocap_names):
                task.set_target(mink.SE3.from_mocap_name(model, data, mocap))

            vel = mink.solve_ik(configuration, tasks, ik_rate.dt, "quadprog", 1e-3)
            configuration.integrate_inplace(vel, ik_rate.dt)
            mujoco.mj_forward(model, data)

            qpos = np.array([data.qpos[model.jnt_qposadr[jid]] for jid in joint_ids])
            with _ik_lock:
                _latest_qpos = qpos

            ik_rate.sleep()

    ik_thread = threading.Thread(target=_ik_worker, daemon=True)
    ik_thread.start()

    # --- Main loop ---
    _running = True
    publish_counter = 0
    last_motor_pos = None
    _recal_active = False
    _DISPLAY_HZ = 30.0
    _display_interval = 1.0 / _DISPLAY_HZ
    _last_display_t = 0.0
    _loop_count = 0
    _loop_start = time.time()
    _t_spin = _t_waitkey = _t_sleep = 0.0
    try:
        while _running:
            targets, frame = tracker.get()

            if _recal_active and targets is not None:
                if calibrator.add(targets):
                    OFFSETS = calibrator.compute_offsets(initial_mocap_pos)
                    _recal_active = False
                    smoother.reset()
                    with _ik_lock:
                        _latest_filtered = None
                    print("재캘리브레이션 완료!")

            if targets is not None:
                filtered = smoother.update(targets)
                with _ik_lock:
                    _latest_filtered = filtered

                if debug:
                    labels = ["idx", "mid", "rng", "thm"]
                    parts = []
                    for i in range(4):
                        rej = "R" if smoother.reject_count[i] > 0 else " "
                        jump = np.linalg.norm(targets[i] - smoother.prev[i]) if smoother.prev[i] is not None else 0
                        speed_ratio = min(jump / SPEED_SATURATION, 1.0)
                        alpha = ALPHA_MIN + (ALPHA_MAX - ALPHA_MIN) * speed_ratio
                        parts.append(f"{rej}{labels[i]} a={alpha:.2f}")
                    print("  " + "  ".join(parts))

            # Pull latest IK result for publish
            with _ik_lock:
                if _latest_qpos is not None:
                    last_motor_pos = _latest_qpos.copy()

            # --- ROS2 publish (hand lost → hold last pose) ---
            publish_counter += 1
            if publish_counter % 1 == 0 and hand_pub is not None and last_motor_pos is not None:
                if debug:
                    labels = ["f1m1","f1m2","f2m1","f2m2","f3m1","f3m2","f4m3","f4m1","f4m2"]
                    vals = " ".join(f"{l}={v:+.2f}" for l, v in zip(labels, last_motor_pos))
                    print(f"[MOTOR] {vals}")
                if tip_pub is not None:
                    with _ik_lock:
                        _filt = _latest_filtered
                    if _filt is not None:
                        tip_msg = Float64MultiArray()
                        tip_msg.data = [v for tip in _filt for v in tip.tolist()]
                        tip_pub.publish(tip_msg)
                msg = Float64MultiArray()
                msg.data = last_motor_pos.tolist()
                hand_pub.publish(msg)
                _t0 = time.perf_counter()
                rclpy.spin_once(ros_node, timeout_sec=0)
                _t_spin += time.perf_counter() - _t0

            # --- Display gate: cv2 at 30Hz ---
            _now = time.perf_counter()
            _do_display = (_now - _last_display_t) >= _display_interval
            if _do_display:
                if frame is not None:
                    if _recal_active:
                        remaining = CALIBRATION_FRAMES - len(calibrator.collected)
                        cv2.putText(frame, f"Recalibrating... {remaining} frames left",
                                    (10, 90), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 0), 2)
                    cv2.imshow("Hand Tracking v4", frame)
                _t0 = time.perf_counter()
                key = cv2.waitKey(1) & 0xFF
                _t_waitkey += time.perf_counter() - _t0
                _last_display_t = _now
            else:
                key = 0xFF

            if key == ord("q"):
                _running = False
                break
            if key == ord("d"):
                debug = not debug
                print(f"Debug {'ON' if debug else 'OFF'}")
            if key == ord("c"):
                print("재캘리브레이션 시작... 손을 평평하게 펴주세요")
                OFFSETS = [np.zeros(3) for _ in range(4)]
                calibrator.reset()
                smoother.reset()
                _recal_active = True
            if key == ord("+") or key == ord("="):
                SCALE *= 1.1
                print(f"SCALE = {SCALE:.2f}")
            if key == ord("-"):
                SCALE /= 1.1
                print(f"SCALE = {SCALE:.2f}")

            _t0 = time.perf_counter()
            rate.sleep()
            _t_sleep += time.perf_counter() - _t0

            _loop_count += 1
            if _loop_count % 20 == 0:
                _elapsed = time.time() - _loop_start
                print(f"[LOOP] 실제 Hz: {100/_elapsed:.1f}, 경과: {_elapsed:.2f}s")
                print(f"[TIMING/100loop] spin={_t_spin*1000:.1f}ms  "
                      f"waitKey={_t_waitkey*1000:.1f}ms  sleep={_t_sleep*1000:.1f}ms")
                _loop_start = time.time()
                _loop_count = 0
                _t_spin = _t_waitkey = _t_sleep = 0.0

    except KeyboardInterrupt:
        print("\nExiting...")
    finally:
        _ik_running = False
        ik_thread.join(timeout=1.0)
        tracker.release()
        cv2.destroyAllWindows()
        if HAS_ROS2 and rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
