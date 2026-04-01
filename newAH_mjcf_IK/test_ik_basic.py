"""Basic Mink IK test for newAH model.
Usage:
  cd ~/AmazingHand-modified/Demo && source venv/bin/activate
  python /home/hs/newAH_export/test_ik_basic.py
"""

import time
import mujoco
import mujoco.viewer
import mink
import numpy as np


class RateLimiter:
    """Simple rate limiter (no external dependency)."""
    def __init__(self, frequency=200.0):
        self.dt = 1.0 / frequency
        self._last = time.time()

    def sleep(self):
        elapsed = time.time() - self._last
        remaining = self.dt - elapsed
        if remaining > 0:
            time.sleep(remaining)
        self._last = time.time()


MODEL_PATH = "/home/hs/newAH_export/scene.xml"


def main():
    model = mujoco.MjModel.from_xml_path(MODEL_PATH)
    print(f"Model loaded: nq={model.nq}, nv={model.nv}, nu={model.nu}, njnt={model.njnt}, nmocap={model.nmocap}")

    configuration = mink.Configuration(model)

    # Posture task (regularization)
    posture_task = mink.PostureTask(model, cost=1e-2)

    # Frame tasks for each fingertip (position only)
    task1 = mink.FrameTask(frame_name='tip1', frame_type="site", position_cost=1.0, orientation_cost=0.0, lm_damping=1.0)
    task2 = mink.FrameTask(frame_name='tip2', frame_type="site", position_cost=1.0, orientation_cost=0.0, lm_damping=1.0)
    task3 = mink.FrameTask(frame_name='tip3', frame_type="site", position_cost=1.0, orientation_cost=0.0, lm_damping=1.0)
    task4 = mink.FrameTask(frame_name='tip4', frame_type="site", position_cost=1.0, orientation_cost=0.0, lm_damping=1.0)

    # Equality constraint task
    eq_task = mink.EqualityConstraintTask(model, cost=1000.0)

    tasks = [eq_task, posture_task, task1, task2, task3, task4]

    model = configuration.model
    data = configuration.data
    solver = "daqp"

    with mujoco.viewer.launch_passive(model, data) as viewer:
        rate = RateLimiter(frequency=200.0)

        # Initialize from default pose (which is uncrossed based on Onshape export)
        posture_task.set_target_from_configuration(configuration)

        # Move mocap targets to current tip positions
        mink.move_mocap_to_frame(model, data, "finger1_target", "tip1", "site")
        mink.move_mocap_to_frame(model, data, "finger2_target", "tip2", "site")
        mink.move_mocap_to_frame(model, data, "finger3_target", "tip3", "site")
        mink.move_mocap_to_frame(model, data, "finger4_target", "tip4", "site")

        # Debug: print initial tip and mocap positions
        for i, name in enumerate(["tip1", "tip2", "tip3", "tip4"]):
            sid = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SITE, name)
            print(f"  {name} site pos: {data.site_xpos[sid]}")
            print(f"  finger{i+1}_target mocap pos: {data.mocap_pos[i]}")

        print("\nIK loop running. Ctrl + Right-click drag mocap spheres to move.")
        print("Press Ctrl+C to exit.\n")

        t_start = time.time()
        last_print = 0

        try:
            while viewer.is_running():
                t = time.time() - t_start

                # Set IK targets from mocap body positions
                task1.set_target(mink.SE3.from_mocap_name(model, data, "finger1_target"))
                task2.set_target(mink.SE3.from_mocap_name(model, data, "finger2_target"))
                task3.set_target(mink.SE3.from_mocap_name(model, data, "finger3_target"))
                task4.set_target(mink.SE3.from_mocap_name(model, data, "finger4_target"))

                # Solve IK
                vel = mink.solve_ik(configuration, tasks, rate.dt, solver, 1e-5)
                configuration.integrate_inplace(vel, rate.dt)

                # Print motor positions every 2 seconds
                if t - last_print > 2.0:
                    last_print = t
                    motor_names = [
                        "finger1_motor1", "finger1_motor2",
                        "finger2_motor1", "finger2_motor2",
                        "finger3_motor1", "finger3_motor2",
                        "thumb_opposition",
                        "finger4_motor1", "finger4_motor2",
                    ]
                    vals = []
                    for name in motor_names:
                        jid = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_JOINT, name)
                        vals.append(f"{name}={data.joint(jid).qpos[0]:+.3f}")
                    print("  ".join(vals))

                viewer.sync()
                rate.sleep()

        except KeyboardInterrupt:
            print("\nExiting...")


if __name__ == "__main__":
    main()
