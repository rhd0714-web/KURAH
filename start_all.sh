#!/bin/bash
# start_all.sh — 개발용 전체 노드 일괄 실행
#
# 실행 권한 부여 (최초 1회):
#   chmod +x start_all.sh
#
# 실행:
#   ./start_all.sh

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROS2_SETUP="/opt/ros/jazzy/setup.bash"
PYTHON="$HOME/AmazingHand-main/venv/bin/python"

# 공통 ROS2 소싱 prefix (각 터미널에서 실행되는 명령 앞에 붙음)
ROS_PREFIX="source ${ROS2_SETUP} &&"

gnome-terminal --title="MediaPipe IK" \
  -- bash -c "${ROS_PREFIX} cd '${SCRIPT_DIR}' && ${PYTHON} mediapipe_new.py; exec bash"

gnome-terminal --title="Servo Driver" \
  -- bash -c "${ROS_PREFIX} cd '${SCRIPT_DIR}' && ${PYTHON} servo_driver_node.py; exec bash"

gnome-terminal --title="MuJoCo Viewer" \
  -- bash -c "${ROS_PREFIX} cd '${SCRIPT_DIR}' && ${PYTHON} mujoco_replay_node.py; exec bash"

gnome-terminal --title="PlotJuggler" \
  -- bash -c "${ROS_PREFIX} ros2 run plotjuggler plotjuggler; exec bash"
