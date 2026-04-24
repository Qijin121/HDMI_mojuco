import numpy as np
from rl_policy.utils.motion import MotionDataset

# 数据路径（替换为你的实际路径）
data_path = "/home/dm/HDMI_new/data/motion/push_box/push_box-VID_20250423_220958-light-high-adjust_root_height-zero_waist_pitch-processed"

# 按照 motion.py 的方法加载数据集
dataset = MotionDataset.create_from_path(data_path, target_fps=50)

# 直接读取所有帧的所有身体部位位置
body_pos_w = dataset.data.body_pos_w  # shape: [总帧数, 身体部位数, 3]

# 打印 shape 和部分内容
print("body_pos_w shape:", body_pos_w.shape)
print("First frame, all bodies:", body_pos_w[0])