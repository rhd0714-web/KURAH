"""Test script: Drop test without IK to check if default pose is tangled.
Usage:
  cd ~/AmazingHand-modified/Demo && source venv/bin/activate
  python /home/hs/newAH_export/test_default_pose.py
"""

import mujoco
import mujoco.viewer
import time

def main():
    model = mujoco.MjModel.from_xml_path("/home/hs/newAH_export/scene.xml")
    data = mujoco.MjData(model)

    print("Running simulation without IK (just gravity and equality constraints).")
    print("If the thumb is tangled from the very first frame, the default pose in XML is crossed.")
    print("If it starts straight and then tangles, the constraints/collision are unstable.")

    # DO NOT load the zero keyframe, just use the absolute default from the model.
    # We deliberately skip: mujoco.mj_resetDataKeyframe(model, data, 0)
    
    # We will step the simulation very slowly so you can see if it violently snaps.
    with mujoco.viewer.launch_passive(model, data) as viewer:
        try:
            while viewer.is_running():
                mujoco.mj_step(model, data)
                viewer.sync()
                # Run slower than real-time for better observation
                time.sleep(model.opt.timestep * 2)
        except KeyboardInterrupt:
            print("\nExiting...")

if __name__ == "__main__":
    main()
