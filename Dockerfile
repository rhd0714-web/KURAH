FROM ros:humble

# ── 시스템 의존성 ─────────────────────────────────────────────────────────
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3-pip \
    python3-dev \
    libgl1 \
    libglib2.0-0 \
    libsm6 \
    libxrender1 \
    libxext6 \
    ros-humble-std-msgs \
    && rm -rf /var/lib/apt/lists/*

# ── Python 패키지 ─────────────────────────────────────────────────────────
# pip를 먼저 업그레이드한 뒤 패키지 설치
RUN pip3 install --no-cache-dir --upgrade pip && \
    pip3 install --no-cache-dir \
        "mujoco>=3.3.2" \
        "mink>=0.0.11" \
        "qpsolvers[quadprog]" \
        "mediapipe>=0.10.14" \
        "opencv-python-headless>=4.8.0" \
        "numpy>=1.26" \
        "scipy>=1.12"

# ── 작업 디렉터리 ──────────────────────────────────────────────────────────
# 호스트의 KURAH 폴더를 /workspace 에 마운트하므로 미리 생성
WORKDIR /workspace

# ── ROS2 환경 자동 소싱 ────────────────────────────────────────────────────
RUN echo "source /opt/ros/humble/setup.bash" >> /root/.bashrc

# ── 기본 커맨드: bash (docker-compose 에서 오버라이드 가능) ────────────────
CMD ["bash"]
