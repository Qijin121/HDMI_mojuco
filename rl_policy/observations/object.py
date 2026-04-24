from .base import Observation

from typing import List, Tuple
import numpy as np
from pathlib import Path
from utils.math import quat_rotate_inverse_numpy, yaw_quat, quat_rotate_numpy, quat_mul, quat_conjugate, matrix_from_quat
from utils.common import ZMQSubscriber, PORTS

class ref_contact_pos_b(Observation):
    def __init__(self, object_name: str, root_body_name: str, contact_target_pos_offset: List[Tuple[float, float, float]], yaw_only: bool = False, **kwargs):
        super().__init__(**kwargs)
        self.object_name = object_name
        self.root_body_name = root_body_name
        self.yaw_only = yaw_only

        self.state_processor.register_subscriber(self.object_name)
        self.state_processor.register_subscriber(self.root_body_name)

        self.contact_target_pos_offset = np.array(contact_target_pos_offset)
        self.n_eef = len(contact_target_pos_offset)
        self.ref_contact_pos_b = np.zeros((self.n_eef, 3))

    def update(self, data):
        object_pos_w = self.state_processor.get_mocap_data(f"{self.object_name}_pos")
        object_quat_w = self.state_processor.get_mocap_data(f"{self.object_name}_quat")
        if object_pos_w is None or object_quat_w is None:
            raise ValueError(f"{self.object_name} position or quaternion data not available")

        object_pos_w = object_pos_w[None, :].repeat(self.n_eef, axis=0)
        object_quat_w = object_quat_w[None, :].repeat(self.n_eef, axis=0)
        contact_pos_w = object_pos_w + quat_rotate_numpy(object_quat_w, np.array(self.contact_target_pos_offset))

        pelvis_pos_w = self.state_processor.get_mocap_data(f"{self.root_body_name}_pos")
        pelvis_quat_w = self.state_processor.get_mocap_data(f"{self.root_body_name}_quat")
        if pelvis_pos_w is None or pelvis_quat_w is None:
            raise ValueError(f"{self.root_body_name} position or quaternion data not available")
        pelvis_pos_w = pelvis_pos_w[None, :].repeat(self.n_eef, axis=0)
        pelvis_quat_w = pelvis_quat_w[None, :].repeat(self.n_eef, axis=0)

        if self.yaw_only:
            pelvis_quat_w = yaw_quat(pelvis_quat_w)
        contact_pos_b = quat_rotate_inverse_numpy(pelvis_quat_w, contact_pos_w - pelvis_pos_w)
        self.ref_contact_pos_b[:] = contact_pos_b
    
    def compute(self) -> np.ndarray:
        # print(f"ref_contact_pos_b: {self.ref_contact_pos_b}")
        return self.ref_contact_pos_b.reshape(-1)

class object_xy_b(Observation):
    def __init__(self, object_name: str, root_body_name: str, **kwargs):
        super().__init__(**kwargs)
        self.object_name = object_name
        self.root_body_name = root_body_name
        
        self.state_processor.register_subscriber(self.object_name)
        self.state_processor.register_subscriber(self.root_body_name)

        self.object_xy_b = np.zeros(2)

    def update(self, data):
        object_pos_w = self.state_processor.get_mocap_data(f"{self.object_name}_pos")
        object_quat_w = self.state_processor.get_mocap_data(f"{self.object_name}_quat")
        if object_pos_w is None or object_quat_w is None:
            raise ValueError(f"{self.object_name} position or quaternion data not available")

        pelvis_pos_w = self.state_processor.get_mocap_data(f"{self.root_body_name}_pos")
        pelvis_quat_w = self.state_processor.get_mocap_data(f"{self.root_body_name}_quat")
        if pelvis_pos_w is None or pelvis_quat_w is None:
            raise ValueError(f"{self.root_body_name} position or quaternion data not available")

        pelvis_quat_w = yaw_quat(pelvis_quat_w)
        object_pos_b = quat_rotate_inverse_numpy(pelvis_quat_w, object_pos_w - pelvis_pos_w)
        self.object_xy_b[:] = object_pos_b[:2]
    
    def compute(self) -> np.ndarray:
        return self.object_xy_b

class object_heading_b(Observation):
    def __init__(self, object_name: str, root_body_name: str, offset: float=0.0, **kwargs):
        super().__init__(**kwargs)
        self.object_name = object_name
        self.root_body_name = root_body_name
        self.offset = offset

        self.state_processor.register_subscriber(self.object_name)
        self.state_processor.register_subscriber(self.root_body_name)

        self.object_heading_b = np.zeros(2)
        self.x_vec = np.array([1.0, 0.0, 0.0])


    def update(self, data):
        object_pos_w = self.state_processor.get_mocap_data(f"{self.object_name}_pos")
        object_quat_w = self.state_processor.get_mocap_data(f"{self.object_name}_quat")
        if object_pos_w is None or object_quat_w is None:
            raise ValueError(f"{self.object_name} position or quaternion data not available")

        pelvis_pos_w = self.state_processor.get_mocap_data(f"{self.root_body_name}_pos")
        pelvis_quat_w = self.state_processor.get_mocap_data(f"{self.root_body_name}_quat")
        if pelvis_pos_w is None or pelvis_quat_w is None:
            raise ValueError(f"{self.root_body_name} position or quaternion data not available")

        object_heading_w = quat_rotate_numpy(yaw_quat(object_quat_w), self.x_vec)
        object_heading_b = quat_rotate_inverse_numpy(yaw_quat(pelvis_quat_w), object_heading_w)

        self.object_heading_b[:] = object_heading_b[:2]
    
    def compute(self) -> np.ndarray:
        # print(f"object_heading_b: {self.object_heading_b}")
        return self.object_heading_b

class object_pos_b(Observation):
    def __init__(self, object_name: str, root_body_name: str, yaw_only: bool = False, **kwargs):
        super().__init__(**kwargs)
        self.object_name = object_name
        self.root_body_name = root_body_name
        self.yaw_only = yaw_only
        
        self.state_processor.register_subscriber(self.object_name)
        self.state_processor.register_subscriber(self.root_body_name)

        self.object_pos_b = np.zeros(3)

    def update(self, data):
        object_pos_w = self.state_processor.get_mocap_data(f"{self.object_name}_pos")
        object_quat_w = self.state_processor.get_mocap_data(f"{self.object_name}_quat")
        if object_pos_w is None or object_quat_w is None:
            raise ValueError(f"{self.object_name} position or quaternion data not available")

        pelvis_pos_w = self.state_processor.get_mocap_data(f"{self.root_body_name}_pos")
        pelvis_quat_w = self.state_processor.get_mocap_data(f"{self.root_body_name}_quat")
        if pelvis_pos_w is None or pelvis_quat_w is None:
            raise ValueError(f"{self.root_body_name} position or quaternion data not available")

        if self.yaw_only:
            pelvis_quat_w = yaw_quat(pelvis_quat_w)
        object_pos_b = quat_rotate_inverse_numpy(pelvis_quat_w, object_pos_w - pelvis_pos_w)
        self.object_pos_b[:] = object_pos_b
    
    def compute(self) -> np.ndarray:
        # print(f"object_pos_b: {self.object_pos_b}")
        return self.object_pos_b

class object_ori_b(Observation):
    def __init__(self, object_name: str, root_body_name: str, yaw_only: bool = False, **kwargs):
        super().__init__(**kwargs)
        self.object_name = object_name
        self.root_body_name = root_body_name
        self.yaw_only = yaw_only

        self.state_processor.register_subscriber(self.object_name)
        self.state_processor.register_subscriber(self.root_body_name)

        self.object_ori_b = np.zeros(9)

    def update(self, data):
        object_pos_w = self.state_processor.get_mocap_data(f"{self.object_name}_pos")
        object_quat_w = self.state_processor.get_mocap_data(f"{self.object_name}_quat")
        if object_pos_w is None or object_quat_w is None:
            raise ValueError(f"{self.object_name} position or quaternion data not available")

        pelvis_pos_w = self.state_processor.get_mocap_data(f"{self.root_body_name}_pos")
        pelvis_quat_w = self.state_processor.get_mocap_data(f"{self.root_body_name}_quat")
        if pelvis_pos_w is None or pelvis_quat_w is None:
            raise ValueError(f"{self.root_body_name} position or quaternion data not available")

        if self.yaw_only:
            pelvis_quat_w = yaw_quat(pelvis_quat_w)
        object_quat_b = quat_mul(quat_conjugate(pelvis_quat_w), object_quat_w)
        object_ori_b = matrix_from_quat(object_quat_b)
        self.object_ori_b[:] = object_ori_b[:3, :3].reshape(-1)
    
    def compute(self) -> np.ndarray:
        return self.object_ori_b


class depth_camera(Observation):
    def __init__(
        self,
        camera_name: str = "d435",
        max_depth: float = 4.0,
        min_depth: float = 0.1,
        nan_to_num: float = 4.0,
        image_shape: Tuple[int, int] = (120,160),
        delay_frames: int = 0,
        depth_port: int | None = None,
        save_depth: bool = False,
        save_dir: str = "depth_debug_policy",
        save_every: int = 1,
        save_png: bool = False,
        **kwargs,
    ):
        super().__init__(**kwargs)

        self.camera_name = camera_name
        self.max_depth = float(max_depth)
        self.min_depth = float(min_depth)
        self.nan_to_num = float(nan_to_num)
        self.delay_frames = int(max(0, delay_frames))
        self.save_depth = bool(save_depth)
        self.save_dir = Path(save_dir)
        self.save_every = int(max(1, save_every))
        self.save_png = bool(save_png)
        self.save_count = 0

        self.image_shape = (int(image_shape[0]), int(image_shape[1]))
        self.depth_img = np.full(self.image_shape, self.nan_to_num, dtype=np.float32)
        self.depth_img_buffer = np.repeat(
            self.depth_img[None, :, :],
            self.delay_frames + 1,
            axis=0,
        )

        if depth_port is None:
            depth_port = PORTS.get("d435_depth")
        if depth_port is None:
            raise ValueError("Depth port is not configured and PORTS['d435_depth'] is missing")

        self.depth_subscriber = ZMQSubscriber(depth_port)

        if self.save_depth:
            self.save_dir.mkdir(parents=True, exist_ok=True)

    def _depth_to_u8(self, depth_img: np.ndarray) -> np.ndarray:
        finite = depth_img[np.isfinite(depth_img)]
        if finite.size == 0:
            return np.zeros(depth_img.shape, dtype=np.uint8)
        dmin = float(finite.min())
        dmax = float(finite.max())
        if dmax <= dmin + 1e-12:
            return np.zeros(depth_img.shape, dtype=np.uint8)
        depth_norm = (depth_img - dmin) / (dmax - dmin)
        depth_norm = np.nan_to_num(depth_norm, nan=0.0, posinf=1.0, neginf=0.0)
        return (depth_norm * 255.0).astype(np.uint8)

    def _resize_nearest(self, depth_img: np.ndarray, target_h: int, target_w: int) -> np.ndarray:
        src_h, src_w = depth_img.shape
        if src_h == target_h and src_w == target_w:
            return depth_img

        y_idx = np.linspace(0, src_h - 1, target_h).astype(np.int32)
        x_idx = np.linspace(0, src_w - 1, target_w).astype(np.int32)
        return depth_img[y_idx][:, x_idx]

    def update(self, data):
        depth_msg = self.depth_subscriber.receive_depth()
        if depth_msg is None:
            return

        depth_img = np.asarray(depth_msg.depth, dtype=np.float32)
        depth_img = self._resize_nearest(depth_img, self.image_shape[0], self.image_shape[1])

        depth_img = np.nan_to_num(
            depth_img,
            nan=self.nan_to_num,
            posinf=self.max_depth,
            neginf=self.min_depth,
        )
        depth_img = np.clip(depth_img, self.min_depth, self.max_depth)
        depth_img = (depth_img - self.min_depth) / (self.max_depth - self.min_depth)

        self.depth_img_buffer = np.roll(self.depth_img_buffer, shift=1, axis=0)
        self.depth_img_buffer[0, :, :] = depth_img
        self.depth_img[:] = self.depth_img_buffer[self.delay_frames]

        if self.save_depth:
            self.save_count += 1
            if self.save_count % self.save_every == 0:
                np.save(self.save_dir / f"depth_{self.save_count:06d}.npy", self.depth_img)
                if self.save_png:
                    try:
                        import cv2
                        cv2.imwrite(str(self.save_dir / f"depth_{self.save_count:06d}.png"), self._depth_to_u8(self.depth_img))
                    except ImportError:
                        pass

    def compute(self) -> np.ndarray:
        return self.depth_img[None, :, :]