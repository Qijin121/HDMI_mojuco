#!/bin/bash
# 快速部署脚本 - HDMI RealSense 部署

set -e

echo "========================================"
echo "HDMI 机器人部署检查"
echo "========================================"

cd "$(dirname "$0")"

# 1. 检查 Python 版本
echo ""
echo "[1/6] 检查 Python 版本..."
python_version=$(python3 --version 2>&1 | cut -d' ' -f2)
echo "✓ Python 版本: $python_version"

# 2. 检查虚拟环境
echo ""
echo "[2/6] 检查虚拟环境..."
if [ ! -d ".venv" ]; then
    echo "✗ 虚拟环境不存在，创建中..."
    uv sync
else
    echo "✓ 虚拟环境已存在"
fi

# 3. 激活虚拟环境
echo ""
echo "[3/6] 激活虚拟环境..."
source .venv/bin/activate
echo "✓ 虚拟环境已激活"

# 4. 检查依赖
echo ""
echo "[4/6] 检查关键依赖..."
python3 -c "import pyrealsense2; print('✓ pyrealsense2 已安装')" || echo "✗ 需要安装 pyrealsense2"
python3 -c "import zmq; print('✓ pyzmq 已安装')" || echo "✗ 需要安装 pyzmq"
python3 -c "import torch; print('✓ torch 已安装')" || echo "✗ 需要安装 torch"
python3 -c "import mujoco; print('✓ mujoco 已安装')" || echo "✗ 需要安装 mujoco"

# 5. 检查 RealSense 硬件
echo ""
echo "[5/6] 检查 RealSense 摄像头..."
if lsusb | grep -q "Intel Corp"; then
    echo "✓ 检测到 RealSense 相机"
    echo ""
    echo "检测到的设备:"
    lsusb | grep Intel || true
else
    echo "✗ 未检测到 RealSense 相机"
    echo "  请检查 USB 连接"
fi

# 6. 检查配置文件
echo ""
echo "[6/6] 检查配置文件..."
if [ -f "config/realsense_config.yaml" ]; then
    echo "✓ RealSense 配置文件存在"
else
    echo "✗ RealSense 配置文件不存在"
fi

echo ""
echo "========================================"
echo "检查完成！"
echo "========================================"
echo ""
echo "后续步骤:"
echo "1. 在终端1运行: python scripts/realsense_depth_publisher.py --rate 30"
echo "2. 在终端2运行: python scripts/real_bridge.py --robot g1_29dof"
echo "3. 在终端3运行: python rl_policy/run.py --config config/your_config.yaml"
echo ""
