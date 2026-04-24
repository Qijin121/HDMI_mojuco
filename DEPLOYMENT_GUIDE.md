# HDMI 真实机器人部署指南 (RealSense D435 深度相机)

## 项目检查报告

### ✅ 已有的完整功能
1. **RealSense 深度相机集成** - `scripts/realsense_depth_publisher.py`
2. **ZMQ 通信架构** - 用于进程间通信深度数据
3. **深度处理管道** - 包括裁剪、清理、重映射等处理
4. **State 处理器** - `rl_policy/utils/state_processor.py`
5. **Command 发送器** - `rl_policy/utils/command_sender.py`
6. **Unitree 机器人兼容** - 支持 G1、H1 等

### ⚠️ 需要修复的问题

#### 1. **缺少 pyrealsense2 依赖**
```
pyproject.toml 中缺少: pyrealsense2
```
需要添加到依赖列表中。

#### 2. **缺少 zmq 依赖正确名称**
```
当前: "zmq"
应该: "pyzmq"
```

#### 3. **缺少 pyvicon-datastream 依赖** (如果未安装)
```
此依赖用于 Vicon 动捕系统，在真实机器人部署中可能不需要
```

---

## 部署步骤

### 步骤 1: 准备环境

#### 1.1 RealSense SDK 安装 (仅在首次需要)
```bash
# Ubuntu 20.04/22.04
sudo apt-key adv --keyserver keyserver.ubuntu.com --recv-key F6E65AC044F831AC80A06380C8B3A55A6F3EFCDE || true
sudo add-apt-repository "deb https://librealsense.intel.com/Debian/apt-repo $(lsb_release -cs) main" -u
sudo apt-get install librealsense2-dev librealsense2-dkms
```

#### 1.2 修复依赖 (执行以下命令)
```bash
cd /home/dm/HDMI_new
# 更新 pyproject.toml
# 然后：
uv sync --upgrade
```

#### 1.3 激活虚拟环境
```bash
source /home/dm/HDMI_new/.venv/bin/activate
```

### 步骤 2: 验证 RealSense 相机连接

```bash
# 测试 RealSense 连接
python scripts/vis/test_realsense.py
```

预期输出：应该看到实时深度图像

### 步骤 3: 启动深度发布服务

在第一个终端:
```bash
# 运行 RealSense 深度发布器
python scripts/realsense_depth_publisher.py \
  --config config/realsense_config.yaml \
  --rate 30

# 或使用默认配置
python scripts/realsense_depth_publisher.py --rate 30
```

#### 可用的配置参数 (config/realsense_config.yaml):
```yaml
# 相机设置
DEPTH_WIDTH: 640           # 深度图像宽度
DEPTH_HEIGHT: 480          # 深度图像高度
DEPTH_FPS: 30              # 帧率

# 深度处理参数
DEPTH_SANITIZE: true       # 处理 NaN/inf 值
DEPTH_FLOOR: 0.0           # 最小深度值
DEPTH_INVALID_FILL: 0.0    # 无效值填充
DEPTH_ENABLE_CLIP: true    # 启用深度裁剪
DEPTH_CLIP_MIN: 0.1        # 最小裁剪值 (米)
DEPTH_CLIP_MAX: 4.0        # 最大裁剪值 (米)

# 重映射参数 (百分位数)
DEPTH_REMAP_TO_TARGET: true
DEPTH_TARGET_MIN: 0.1
DEPTH_TARGET_MAX: 4.0
DEPTH_REMAP_PERCENTILE_LOW: 1.0    # 下百分位数
DEPTH_REMAP_PERCENTILE_HIGH: 99.0  # 上百分位数

# 调试参数
DEPTH_PRINT_STATS: true      # 打印深度统计
DEPTH_DEBUG_VALUES: true     # 打印调试值
DEPTH_DEBUG_STRIDE: 30       # 调试步长
DEPTH_DEBUG_NUM_VALUES: 12   # 打印的样本数

# 保存参数
SAVE_DEPTH_NPY: false
DEPTH_SAVE_DIR: "depth_debug_real"
DEPTH_SAVE_STRIDE: 1

# 通信
DEPTH_PORT: 5573           # ZMQ 发布端口
```

### 步骤 4: 启动 Unitree 机器人桥接

在第二个终端:
```bash
# 运行 Unitree SDK 桥接器
python scripts/real_bridge.py --robot <robot_type>
```

支持的机器人类型: `go2`, `h1`, `g1_29dof`, `h1-2_21dof`, `h1-2_27dof`

例如 G1 机器人:
```bash
python scripts/real_bridge.py --robot g1_29dof
```

### 步骤 5: 启动策略推理

在第三个终端:
```bash
# 进入项目目录
cd /home/dm/HDMI_new

# 运行策略器
python rl_policy/run.py \
  --config config/your_task_config.yaml \
  --checkpoint checkpoints/your_model.pt \
  --robot <robot_type>
```

---

## 通信架构

```
┌─────────────────────────────┐
│   RealSense D435 相机       │
│    (realsense_depth_pub...  │
└──────────────┬──────────────┘
               │ ZMQ Port 5573
               │ (深度图像数据)
               ▼
        ┌──────────────┐
        │  RL Policy   │
        │   (run.py)   │
        └──────┬───────┘
               │ ZMQ Port 5590/5591
               │ (低层状态/命令)
               ▼
┌─────────────────────────────┐
│   Real Bridge               │
│   (real_bridge.py)          │
│   Unitree SDK2              │
└──────────────┬──────────────┘
               │ DDS/ROS2
               │
               ▼
┌─────────────────────────────┐
│   Unitree 机器人            │
│   (G1/H1/GO2/...)          │
└─────────────────────────────┘
```

---

## 常见问题与排查

### Q1: 找不到 pyrealsense2
```
解决方案: pip install pyrealsense2
```

### Q2: RealSense 相机无法找到
```
解决方案:
1. 检查 USB 连接: lsusb | grep Intel
2. 检查权限: sudo gpasswd -a $USER dialout
3. 重新插拔 USB
```

### Q3: ZMQ 连接错误
```
解决方案:
1. 确保端口未被占用: netstat -an | grep 5573
2. 检查防火墙设置
3. 重启深度发布服务
```

### Q4: 深度图像数据异常
```
解决方案:
1. 检查 DEPTH_REMAP_TO_TARGET 和百分位数设置
2. 调整 DEPTH_CLIP_MIN/MAX 范围
3. 启用 DEPTH_DEBUG_VALUES 查看原始数据
```

---

## 参数调优指南

### 深度图像质量优化

#### 场景 1: 近距离操控 (如抓取)
```yaml
DEPTH_CLIP_MIN: 0.05
DEPTH_CLIP_MAX: 1.5
DEPTH_REMAP_TO_TARGET: true
DEPTH_TARGET_MIN: 0.0
DEPTH_TARGET_MAX: 1.0
```

#### 场景 2: 中距离操控 (如搬运)
```yaml
DEPTH_CLIP_MIN: 0.1
DEPTH_CLIP_MAX: 3.0
DEPTH_REMAP_TO_TARGET: true
DEPTH_TARGET_MIN: 0.0
DEPTH_TARGET_MAX: 1.0
```

#### 场景 3: 远距离导航
```yaml
DEPTH_CLIP_MIN: 0.2
DEPTH_CLIP_MAX: 5.0
DEPTH_REMAP_TO_TARGET: false
```

### 实时性优化

#### 降低延迟
```yaml
DEPTH_FPS: 30          # 减少帧率
DEPTH_WIDTH: 640       # 降低分辨率为 320x240
DEPTH_HEIGHT: 480
DEPTH_SANITIZE: false  # 禁用清理以节省时间
```

#### 提高稳定性
```yaml
DEPTH_FPS: 15          # 降低帧率
DEPTH_DROP_INVALID_FRAMES: true
DEPTH_INVALID_ABS_MAX: 100.0
```

---

## 测试检查清单

- [ ] RealSense 相机能正常连接
- [ ] `test_realsense.py` 正常运行
- [ ] `realsense_depth_publisher.py` 成功启动
- [ ] `real_bridge.py` 与机器人连接
- [ ] ZMQ 深度数据正常发布 (netstat 显示连接)
- [ ] 策略推理正常接收深度数据
- [ ] 机器人正确接收和执行命令
- [ ] 深度数据统计合理 (打印的 min/max/mean)

---

## 应急恢复

### 如果程序崩溃:
```bash
# 杀死所有 Python 进程
pkill -f "python.*realsense"
pkill -f "real_bridge"
pkill -f "rl_policy"

# 重启 RealSense 服务
sudo systemctl restart ros2_bridge  # 如果使用 ROS2

# 重新启动
# 从步骤 3 开始
```

### 重置系统:
```bash
# 清理缓存
rm -rf /home/dm/HDMI_new/depth_debug_real/*

# 重置虚拟环境
rm -rf /home/dm/HDMI_new/.venv
uv sync
```

---

## 下一步

1. **测试深度发布**: 运行 `test_realsense.py` 确保相机工作
2. **配置机器人连接**: 设置正确的网络接口和机器人类型
3. **验证通信**: 使用 ZMQ 测试工具验证数据流
4. **运行演示**: 从保存的模型开始测试
5. **参数微调**: 根据实际表现调整深度和机器人参数

