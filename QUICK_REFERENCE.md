# HDMI RealSense 快速参考 (Quick Reference)

## 💡 快速启动 (30 秒)

```bash
# 检查系统准备
python3 check_deployment.py

# 终端 1: 启动深度发布
python scripts/realsense_depth_publisher.py --rate 30

# 终端 2: 启动机器人桥接
python scripts/real_bridge.py --robot g1_29dof

# 终端 3: 启动策略推理
python rl_policy/run.py --config config/task_config.yaml
```

---

## 🔧 常见问题解决

### Q: ImportError: No module named 'pyrealsense2'
```bash
# 解决方案
pip install pyrealsense2
# 或
uv sync --upgrade
```

### Q: ImportError: No module named 'zmq'
```bash
# 解决方案
pip install pyzmq
```

### Q: RealSense camera not found
```bash
# 检查硬件连接
lsusb | grep Intel

# 检查权限
sudo gpasswd -a $USER dialout

# 重新插拔 USB 或重启
```

### Q: Address already in use (port 5573)
```bash
# 查看占用端口的进程
lsof -i :5573

# 终止进程
kill -9 <PID>

# 或等待 30 秒后重试
```

### Q: ZMQ connection refused
```bash
# 确保发布器已启动
netstat -an | grep 5573

# 检查防火墙
sudo ufw allow 5573
```

### Q: 低帧率或延迟高
```bash
# 降低分辨率到 320x240
# 在 config/realsense_config.yaml 中修改:
DEPTH_WIDTH: 320
DEPTH_HEIGHT: 240

# 增加帧率
DEPTH_FPS: 60
```

---

## 🎯 任务特定配置

### 任务: 精密抓取 (Precision Grasping)
```yaml
DEPTH_CLIP_MIN: 0.05
DEPTH_CLIP_MAX: 1.0
DEPTH_WIDTH: 640
DEPTH_HEIGHT: 480
DEPTH_FPS: 30
DEPTH_REMAP_TO_TARGET: true
```

### 任务: 物体搬运 (Object Transport)
```yaml
DEPTH_CLIP_MIN: 0.1
DEPTH_CLIP_MAX: 3.0
DEPTH_WIDTH: 480
DEPTH_HEIGHT: 360
DEPTH_FPS: 30
```

### 任务: 导航 (Navigation)
```yaml
DEPTH_CLIP_MIN: 0.2
DEPTH_CLIP_MAX: 5.0
DEPTH_WIDTH: 320
DEPTH_HEIGHT: 240
DEPTH_FPS: 15
DEPTH_REMAP_TO_TARGET: false
```

---

## 📊 监控指标

### 检查深度发布正常
```bash
# 在另一个终端，运行:
python -c "
import zmq
import numpy as np

context = zmq.Context()
socket = context.socket(zmq.SUB)
socket.connect('tcp://127.0.0.1:5573')
socket.setsockopt(zmq.SUBSCRIBE, b'')

for i in range(5):
    msg = socket.recv()
    print(f'收到深度数据: {len(msg)} bytes')
"
```

### 监控机器人状态
```bash
# 查看低层状态
python -c "
import zmq
context = zmq.Context()
socket = context.socket(zmq.SUB)
socket.connect('tcp://127.0.0.1:5590')
socket.setsockopt(zmq.SUBSCRIBE, b'')
msg = socket.recv()
print(f'状态数据: {len(msg)} bytes')
"
```

---

## 🛠️ 调试技巧

### 启用详细日志
```bash
# 在启动脚本时添加
python scripts/realsense_depth_publisher.py \
  --config config/realsense_config.yaml \
  --debug
```

### 保存深度调试数据
```yaml
# 在 config/realsense_config.yaml 中设置:
SAVE_DEPTH_NPY: true
DEPTH_SAVE_DIR: "depth_debug_real"
DEPTH_DEBUG_VALUES: true
```

### 查看保存的深度数据
```python
import numpy as np
from pathlib import Path
import matplotlib.pyplot as plt

# 加载深度数据
depth_files = sorted(Path("depth_debug_real").glob("*.npy"))
depth = np.load(depth_files[0])

# 可视化
plt.imshow(depth, cmap='jet')
plt.colorbar()
plt.title("Depth Image")
plt.show()

# 打印统计
print(f"形状: {depth.shape}")
print(f"范围: {depth.min():.3f} - {depth.max():.3f} m")
print(f"平均: {depth.mean():.3f} m")
print(f"无效像素: {np.sum(depth == 0) / depth.size * 100:.1f}%")
```

---

## 📋 部署检查清单

- [ ] Python 3.12 已安装
- [ ] pyrealsense2 已安装
- [ ] pyzmq 已安装
- [ ] RealSense 相机已连接
- [ ] USB 权限已配置
- [ ] 配置文件已检查
- [ ] 所有三个终端已启动
- [ ] 深度数据正常发布
- [ ] 机器人已连接
- [ ] 命令正确响应

---

## 🔄 完整部署流程

```
1. 检查环境
   ↓
2. 启动深度发布服务
   ↓
3. 验证深度数据
   ↓
4. 启动机器人桥接
   ↓
5. 验证机器人连接
   ↓
6. 启动策略推理
   ↓
7. 监控和调试
   ↓
8. 运行实际任务
```

---

## 📞 支持信息

- **项目网站**: https://hdmi-humanoid.github.io/
- **论文**: https://arxiv.org/pdf/2509.16757
- **GitHub**: https://github.com/EGalahad/sim2real
- **文档**: 参见 DEPLOYMENT_GUIDE.md

---

## ✨ 性能优化提示

1. **减少延迟**: 使用较低分辨率 (320x240@60fps)
2. **提高准确性**: 使用较高分辨率 (640x480@30fps)
3. **稳定性**: 启用 DEPTH_DROP_INVALID_FRAMES 和 DEPTH_SANITIZE
4. **动态范围**: 使用 DEPTH_REMAP_TO_TARGET 自适应调整

