#!/bin/bash
# HDMI 诊断脚本 - 检查部署准备

set -e

echo ""
echo "╔════════════════════════════════════════════╗"
echo "║      HDMI 部署诊断工具                      ║"
echo "╚════════════════════════════════════════════╝"
echo ""

# 颜色定义
GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# 测试函数
test_command() {
    local cmd="$1"
    local name="$2"
    if eval "$cmd" > /dev/null 2>&1; then
        echo -e "${GREEN}✓${NC} $name"
        return 0
    else
        echo -e "${RED}✗${NC} $name"
        return 1
    fi
}

# 1. 系统检查
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "1. 系统环境检查"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

test_command "python3 --version" "Python 3 安装"
test_command "which git" "Git 安装"
test_command "which uv" "uv 包管理器"
test_command "lsusb | grep -i Intel" "RealSense 相机硬件"

# 2. Python 依赖检查
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "2. Python 依赖检查"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

cd "$(dirname "$0")"
source .venv/bin/activate 2>/dev/null || echo "⚠ 虚拟环境未激活"

test_command "python -c 'import pyrealsense2'" "pyrealsense2 库"
test_command "python -c 'import zmq'" "pyzmq 库"
test_command "python -c 'import yaml'" "PyYAML 库"
test_command "python -c 'import torch'" "PyTorch 库"
test_command "python -c 'import mujoco'" "MuJoCo 库"
test_command "python -c 'import onnxruntime'" "ONNX Runtime 库"
test_command "python -c 'import loguru'" "loguru 库"

# 3. 文件检查
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "3. 关键文件检查"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

test_command "[ -f scripts/realsense_depth_publisher.py ]" "RealSense 发布器脚本"
test_command "[ -f scripts/real_bridge.py ]" "Unitree 桥接脚本"
test_command "[ -f rl_policy/base_policy.py ]" "策略基类"
test_command "[ -f config/realsense_config.yaml ]" "RealSense 配置文件"
test_command "[ -f pyproject.toml ]" "项目配置文件"

# 4. 网络端口检查
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "4. ZMQ 端口检查"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

check_port() {
    local port=$1
    local name=$2
    if ! netstat -tuln 2>/dev/null | grep -q ":$port "; then
        echo -e "${GREEN}✓${NC} 端口 $port ($name) 空闲"
        return 0
    else
        echo -e "${YELLOW}⚠${NC} 端口 $port ($name) 被占用"
        return 1
    fi
}

check_port 5573 "深度数据"
check_port 5590 "低层状态"
check_port 5591 "低层命令"

# 5. 配置参数检查
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "5. 配置参数预览"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

if [ -f config/realsense_config.yaml ]; then
    echo "RealSense 配置预设:"
    grep "^DEPTH_" config/realsense_config.yaml | head -5
    echo "  ... (更多配置参数)"
fi

# 6. 摄像头自检
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "6. RealSense 摄像头自检"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"

echo "尝试连接 RealSense 摄像头..."
python3 << 'EOF'
try:
    import pyrealsense2 as rs
    context = rs.context()
    devices = context.query_devices()
    
    if len(devices) > 0:
        print(f"✓ 检测到 {len(devices)} 个 RealSense 设备:")
        for i, dev in enumerate(devices):
            print(f"  [{i}] {dev.get_info(rs.camera_info.name)}")
            print(f"      序列号: {dev.get_info(rs.camera_info.serial_number)}")
    else:
        print("✗ 未检测到 RealSense 设备")
except Exception as e:
    print(f"✗ 检查失败: {e}")
EOF

# 总结
echo ""
echo "╔════════════════════════════════════════════╗"
echo "║           诊断完成                          ║"
echo "╚════════════════════════════════════════════╝"
echo ""
echo "建议:"
echo "1. 确保所有${GREEN}✓${NC}项都已满足"
echo "2. 对于${RED}✗${NC}项，参考 DEPLOYMENT_GUIDE.md 进行修复"
echo "3. 对于${YELLOW}⚠${NC}项，检查是否有相冲突的进程"
echo ""
