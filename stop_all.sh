#!/bin/bash
# stop_all.sh — 개발용 전체 노드 일괄 종료
#
# 실행:
#   bash stop_all.sh

echo "노드 종료 중..."

pkill -f "mediapipe_new.py"      && echo "  MediaPipe IK 종료"   || echo "  MediaPipe IK: 프로세스 없음"
pkill -f "servo_driver_node.py"  && echo "  Servo Driver 종료"   || echo "  Servo Driver: 프로세스 없음"
pkill -f "mujoco_replay_node.py" && echo "  MuJoCo Viewer 종료" || echo "  MuJoCo Viewer: 프로세스 없음"
pkill -f "plotjuggler"           && echo "  PlotJuggler 종료"    || echo "  PlotJuggler: 프로세스 없음"

echo "완료."
