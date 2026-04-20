"""
mujoco_replay_node.py
역할: /tip_vectors (Float64MultiArray[12]) 구독 → mocap_pos 설정 → Mink IK →
      MuJoCo passive viewer 반영 + 화살표 오버레이 (MCP body → tip site)

mediapipe_test_sim.py의 MuJoCo / Mink IK 방식을 그대로 사용.
(ctrl + mj_step 방식 대신 configuration.integrate_inplace → equality constraint 항상 해소)

스레드 구성:
  ROS2 spin 스레드  : /tip_vectors 구독 → _latest_filtered 갱신
  IK 스레드 @200Hz  : mocap_pos set → mink.solve_ik → integrate_inplace → mj_forward
  main 스레드       : viewer.sync() @30Hz + MCP→tip 화살표 그리기
"""

import threading
import time

import mink
import mujoco
import mujoco.viewer
import numpy as np
import rclpy
from rclpy.node import Node
from std_msgs.msg import Float64MultiArray

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

MODEL_PATH = "/home/rhd0714/KURAH/newAH_mjcf_IK/scene.xml"

MOCAP_NAMES = [
    "finger1_target", "finger2_target",
    "finger3_target", "finger4_target",
]
TIP_NAMES = ["tip1", "tip2", "tip3", "tip4"]

# newAH.xml에서 확인한 MCP 근접 body 이름 (custom_servo_horn = 각 손가락 모터 혼)
MCP_BODIES = [
    "custom_servo_horn",
    "custom_servo_horn_2",
    "custom_servo_horn_3",
    "custom_servo_horn_4",
]

VIEWER_HZ = 30.0
IK_HZ     = 200.0

_ARROW_COLORS = [
    np.array([1.0, 0.2, 0.2, 1.0], dtype=np.float32),  # 검지 빨강
    np.array([0.2, 1.0, 0.2, 1.0], dtype=np.float32),  # 중지 초록
    np.array([0.2, 0.2, 1.0, 1.0], dtype=np.float32),  # 약지 파랑
    np.array([1.0, 1.0, 0.2, 1.0], dtype=np.float32),  # 엄지 노랑
]


# ---------------------------------------------------------------------------
# ROS2 node (subscriber only)
# ---------------------------------------------------------------------------

class MuJoCoReplayNode(Node):
    def __init__(self):
        super().__init__("mujoco_replay_node")

        self._tip_lock = threading.Lock()
        self._latest_filtered = None  # list[4] of np.ndarray(3) | None

        self.create_subscription(
            Float64MultiArray,
            "/tip_vectors",
            self._tip_vectors_cb,
            10,
        )

        self.get_logger().info("MuJoCoReplayNode ready. Waiting for /tip_vectors ...")

    def _tip_vectors_cb(self, msg: Float64MultiArray):
        if len(msg.data) != 12:
            return
        filtered = [np.array(msg.data[i * 3: i * 3 + 3]) for i in range(4)]
        with self._tip_lock:
            self._latest_filtered = filtered

    def get_filtered(self):
        with self._tip_lock:
            return self._latest_filtered


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    rclpy.init()
    node = MuJoCoReplayNode()

    # ----- Mink / MuJoCo 초기화 (mediapipe_test_sim.py와 동일) -----
    model_raw = mujoco.MjModel.from_xml_path(MODEL_PATH)
    configuration = mink.Configuration(model_raw)
    model = configuration.model
    data  = configuration.data

    posture_task = mink.PostureTask(model, cost=1e-2)
    tip_tasks = [
        mink.FrameTask(name, "site",
                       position_cost=1.0, orientation_cost=0.0, lm_damping=1.0)
        for name in TIP_NAMES
    ]
    eq_task = mink.EqualityConstraintTask(model, cost=1000.0)
    tasks   = [eq_task, posture_task] + tip_tasks

    # mocap 초기 위치: 각 tip site 위치로 이동
    for mocap, tip in zip(MOCAP_NAMES, TIP_NAMES):
        mink.move_mocap_to_frame(model, data, mocap, tip, "site")

    posture_task.set_target_from_configuration(configuration)

    # _data_lock: IK 스레드(쓰기) ↔ main 스레드 viewer.sync(읽기) 데이터 레이스 방지
    _data_lock = threading.Lock()

    # ----- IK 스레드 -----
    _ik_running = True
    _ik_dt = 1.0 / IK_HZ

    def _ik_worker():
        while _ik_running:
            t0 = time.monotonic()

            filtered = node.get_filtered()
            if filtered is None:
                time.sleep(0.001)
                continue

            with _data_lock:
                for i, pos in enumerate(filtered):
                    data.mocap_pos[i] = pos

                for task, mocap in zip(tip_tasks, MOCAP_NAMES):
                    task.set_target(mink.SE3.from_mocap_name(model, data, mocap))

                vel = mink.solve_ik(configuration, tasks, _ik_dt, "quadprog", 1e-3)
                configuration.integrate_inplace(vel, _ik_dt)
                mujoco.mj_forward(model, data)

            elapsed = time.monotonic() - t0
            remain = _ik_dt - elapsed
            if remain > 0:
                time.sleep(remain)

    ik_thread = threading.Thread(target=_ik_worker, daemon=True)

    # ----- ROS2 spin 스레드 -----
    spin_thread = threading.Thread(target=rclpy.spin, args=(node,), daemon=True)

    # ----- MuJoCo passive viewer (main 스레드에서만 viewer.sync 호출) -----
    with mujoco.viewer.launch_passive(model, data) as viewer:
        viewer.opt.sitegroup[3] = 0  # closing_ball, tip 사이트 마커 숨김

        ik_thread.start()
        spin_thread.start()

        _display_dt = 1.0 / VIEWER_HZ
        _last_t = time.monotonic()

        try:
            while viewer.is_running():
                now = time.monotonic()
                if now - _last_t < _display_dt:
                    time.sleep(0.001)
                    continue
                _last_t = now

                with _data_lock:
                    # 화살표: MCP body → tip site
                    scn = viewer.user_scn
                    scn.ngeom = 0
                    for i in range(4):
                        from_pos = data.body(MCP_BODIES[i]).xpos.copy()
                        to_pos   = data.site(TIP_NAMES[i]).xpos.copy()

                        geom = scn.geoms[scn.ngeom]
                        mujoco.mjv_initGeom(
                            geom,
                            mujoco.mjtGeom.mjGEOM_ARROW,
                            np.zeros(3),
                            np.zeros(3),
                            np.eye(3).flatten(),
                            _ARROW_COLORS[i],
                        )
                        mujoco.mjv_connector(
                            geom,
                            mujoco.mjtGeom.mjGEOM_ARROW,
                            0.003,
                            from_pos,
                            to_pos,
                        )
                        scn.ngeom += 1

                    viewer.sync()

        except KeyboardInterrupt:
            pass
        finally:
            _ik_running = False
            ik_thread.join(timeout=1.0)
            node.destroy_node()
            rclpy.shutdown()


if __name__ == "__main__":
    main()
