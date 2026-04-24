import mujoco
import mujoco.viewer
import time
from threading import Thread
import sched
import os
import numpy as np
import threading

import sys
sys.path.append(".")
from sim_env.utils.bridge import SimulationBridge
from sim_env.utils.elastic_band import ElasticBand

class BaseSimulator:
    def __init__(self, robot_config, scene_config):
        self.robot_config = robot_config
        self.scene_config = scene_config
        self.sim_dt = self.scene_config["SIMULATE_DT"]
        self.viewer_dt = self.scene_config["VIEWER_DT"]

        self.init_scene()
        self.sim_bridge = SimulationBridge(
            self.mj_model, self.mj_data, self.robot_config, self.scene_config
        )

        # for more scenes
        self.init_subscriber()
        self.init_publisher()

        self.sim_thread = Thread(target=self.SimulationThread)
        self.sim_step_count = 0

        try:
            if os.name == 'posix':
                import ctypes
                libc = ctypes.CDLL("libc.so.6")
                # set real-time scheduling policy
                SCHED_FIFO = 1
                class sched_param(ctypes.Structure):
                    _fields_ = [("sched_priority", ctypes.c_int)]
                
                param = sched_param()
                param.sched_priority = 50
                try:
                    libc.sched_setscheduler(0, SCHED_FIFO, ctypes.byref(param))
                    print("Set real-time scheduling priority")
                except:
                    print("Could not set real-time priority (try running with sudo)")
        except:
            pass

    def init_subscriber(self):
        pass

    def init_publisher(self):
        pass
    
    def init_scene(self):
        robot_scene = self.scene_config["ROBOT_SCENE"]
        self.mj_model = mujoco.MjModel.from_xml_path(robot_scene)
        self.mj_data = mujoco.MjData(self.mj_model)
        self.mj_model.opt.timestep = self.sim_dt
        self._init_depth_camera()
        # Enable the elastic band
        if self.scene_config["ENABLE_ELASTIC_BAND"]:
            self.elastic_band = ElasticBand()
            if "h1" in self.robot_config["ROBOT_TYPE"] or "g1" in self.robot_config["ROBOT_TYPE"]:
                self.band_attached_link = self.mj_model.body("torso_link").id
            else:
                self.band_attached_link = self.mj_model.body("base_link").id
            key_callback = self.elastic_band.MujocoKeyCallback
        else:
            key_callback = None

        self.viewer = mujoco.viewer.launch_passive(
            self.mj_model,
            self.mj_data,
            key_callback=key_callback,
            show_left_ui=False,
            show_right_ui=False,
        )
        # get pelvis body id
        self.pelvis_body_id = self.mj_model.body("pelvis").id
        self.viewer.cam.type = mujoco.mjtCamera.mjCAMERA_TRACKING
        self.viewer.cam.trackbodyid = self.pelvis_body_id

    def _init_depth_camera(self):
        self.enable_depth_camera = bool(self.scene_config.get("ENABLE_DEPTH_CAMERA", False))
        self.latest_depth = None
        self.latest_depth_pose = None
        self.depth_renderer = None
        self.depth_renderer_owner_tid = None
        self.depth_cam_id = -1
        self.depth_body_id = -1

        if not self.enable_depth_camera:
            return

        self.depth_camera_name = self.scene_config.get("DEPTH_CAMERA_NAME", "front_cam")
        self.depth_link_name = self.scene_config.get("DEPTH_LINK_NAME", "d435_link")
        self.depth_width = int(self.scene_config.get("DEPTH_WIDTH", 160))
        self.depth_height = int(self.scene_config.get("DEPTH_HEIGHT", 120))
        self.depth_as_meters = bool(self.scene_config.get("DEPTH_AS_METERS", False))
        self.depth_target_min = float(self.scene_config.get("DEPTH_TARGET_MIN", 0.1))
        self.depth_target_max = float(self.scene_config.get("DEPTH_TARGET_MAX", 4.0))
        self.depth_remap_to_target = bool(self.scene_config.get("DEPTH_REMAP_TO_TARGET", False))
        self.depth_remap_percentile_low = float(self.scene_config.get("DEPTH_REMAP_PERCENTILE_LOW", 1.0))
        self.depth_remap_percentile_high = float(self.scene_config.get("DEPTH_REMAP_PERCENTILE_HIGH", 99.0))
        self.depth_enable_clip = bool(self.scene_config.get("DEPTH_ENABLE_CLIP", True))
        self.depth_sanitize = bool(self.scene_config.get("DEPTH_SANITIZE", True))
        self.depth_floor = float(self.scene_config.get("DEPTH_FLOOR", 0.0))
        self.depth_invalid_fill = float(self.scene_config.get("DEPTH_INVALID_FILL", 0.0))
        self.depth_drop_invalid_frames = bool(self.scene_config.get("DEPTH_DROP_INVALID_FRAMES", True))
        self.depth_invalid_abs_max = float(self.scene_config.get("DEPTH_INVALID_ABS_MAX", 100.0))
        self.depth_clip_min = float(self.scene_config.get("DEPTH_CLIP_MIN", 0.1))
        self.depth_clip_max = float(self.scene_config.get("DEPTH_CLIP_MAX", 4.0))
        self.save_depth_npy = bool(self.scene_config.get("SAVE_DEPTH_NPY", False))
        self.depth_save_stride = max(1, int(self.scene_config.get("DEPTH_SAVE_STRIDE", 1)))
        self.depth_save_dir = self.scene_config.get("DEPTH_SAVE_DIR", "depth_debug")
        self.depth_print_stats = bool(self.scene_config.get("DEPTH_PRINT_STATS", False))
        self.depth_debug_values = bool(self.scene_config.get("DEPTH_DEBUG_VALUES", False))
        self.depth_debug_num_values = max(1, int(self.scene_config.get("DEPTH_DEBUG_NUM_VALUES", 12)))

        self.depth_cam_id = mujoco.mj_name2id(
            self.mj_model,
            mujoco.mjtObj.mjOBJ_CAMERA,
            self.depth_camera_name,
        )
        if self.depth_cam_id == -1:
            print(f"Depth camera '{self.depth_camera_name}' not found, disabling depth capture")
            self.enable_depth_camera = False
            return

        self.depth_body_id = mujoco.mj_name2id(
            self.mj_model,
            mujoco.mjtObj.mjOBJ_BODY,
            self.depth_link_name,
        )
        if self.depth_body_id == -1:
            print(f"Depth link '{self.depth_link_name}' not found, pose publishing will be disabled")

        self.depth_renderer = None
        self.depth_renderer_owner_tid = None

        if self.save_depth_npy:
            os.makedirs(self.depth_save_dir, exist_ok=True)

        print(
            f"Depth capture enabled: camera={self.depth_camera_name}, "
            f"size=({self.depth_width}x{self.depth_height})s"
        )

    def _ensure_depth_renderer(self):
        if not self.enable_depth_camera:
            return False

        current_tid = threading.get_ident()
        if self.depth_renderer is not None and self.depth_renderer_owner_tid == current_tid:
            return True

        self.depth_renderer = mujoco.Renderer(
            self.mj_model,
            height=self.depth_height,
            width=self.depth_width,
        )
        self.depth_renderer_owner_tid = current_tid
        return True

    def _render_depth_image(self):
        if not self._ensure_depth_renderer():
            return None

        self.depth_renderer.update_scene(self.mj_data, camera=self.depth_camera_name)
        try:
            depth = self.depth_renderer.render(depth=True)
        except TypeError:
            if hasattr(self.depth_renderer, "enable_depth_rendering"):
                self.depth_renderer.enable_depth_rendering()
                depth = self.depth_renderer.render()
                self.depth_renderer.disable_depth_rendering()
            else:
                raise

        return np.asarray(depth, dtype=np.float32)

    def _depth_buffer_to_meters(self, depth_buffer: np.ndarray) -> np.ndarray:
        extent = float(self.mj_model.stat.extent)
        near = float(self.mj_model.vis.map.znear) * extent
        far = float(self.mj_model.vis.map.zfar) * extent
        if not np.isfinite(near) or not np.isfinite(far) or far <= near:
            return depth_buffer

        denom = 1.0 - depth_buffer * (1.0 - near / far)
        denom = np.maximum(denom, 1e-6)
        return near / denom

    def _update_depth(self):
        if not self.enable_depth_camera:
            return

        # Update depth at 50Hz
        if self.sim_step_count % (int(1 / (self.sim_dt * 50))) != 0:
            return

        depth = self._render_depth_image()
        if depth is None:
            return
        raw_depth = depth.copy()

        finite_depth = depth[np.isfinite(depth)]
        if finite_depth.size > 0:
            dmin = float(finite_depth.min())
            dmax = float(finite_depth.max())
            if self.depth_as_meters:
                depth = self._depth_buffer_to_meters(depth)
            elif dmin >= -1e-6 and dmax <= 1.0001:
                depth = self._depth_buffer_to_meters(depth)

        if self.depth_remap_to_target:
            finite_depth = depth[np.isfinite(depth)]
            if finite_depth.size > 0:
                lo = float(np.nanpercentile(depth, self.depth_remap_percentile_low))
                hi = float(np.nanpercentile(depth, self.depth_remap_percentile_high))
                if hi > lo + 1e-6:
                    depth = (depth - lo) / (hi - lo)
                    depth = depth * (self.depth_target_max - self.depth_target_min) + self.depth_target_min

        if self.depth_drop_invalid_frames:
            if not np.all(np.isfinite(depth)):
                return
            if float(np.max(np.abs(depth))) > self.depth_invalid_abs_max:
                return

        if self.depth_sanitize:
            depth = np.nan_to_num(
                depth,
                nan=self.depth_invalid_fill,
                posinf=self.depth_invalid_fill,
                neginf=self.depth_floor,
            )
            depth = np.maximum(depth, self.depth_floor)

        if self.depth_enable_clip:
            depth = np.clip(depth, self.depth_clip_min, self.depth_clip_max)

        self.latest_depth = depth
        if self.depth_body_id != -1:
            pos = self.mj_data.xpos[self.depth_body_id].copy()
            rot = self.mj_data.xmat[self.depth_body_id].reshape(3, 3).copy()
            self.latest_depth_pose = {
                "position": pos,
                "rotation": rot,
                "timestamp": float(self.mj_data.time),
            }

        if self.depth_print_stats:
            finite_depth = depth[np.isfinite(depth)]
            if finite_depth.size > 0:
                print(
                    f"Depth stats - min: {finite_depth.min():.3f}, "
                    f"max: {finite_depth.max():.3f}, mean: {finite_depth.mean():.3f}"
                )

        if self.depth_debug_values and (self.sim_step_count * self.sim_dt) % 1.0 < self.sim_dt:
            raw_finite = raw_depth[np.isfinite(raw_depth)]
            proc_finite = depth[np.isfinite(depth)]
            if raw_finite.size > 0 and proc_finite.size > 0:
                sample_n = min(self.depth_debug_num_values, depth.size)
                raw_samples = raw_depth.reshape(-1)[:sample_n]
                proc_samples = depth.reshape(-1)[:sample_n]
                cy = depth.shape[0] // 2
                cx = depth.shape[1] // 2
                low_clip_ratio = float(np.mean(depth <= (self.depth_clip_min + 1e-6)) * 100.0)
                high_clip_ratio = float(np.mean(depth >= (self.depth_clip_max - 1e-6)) * 100.0)
                near_far_raw_ratio = float(np.mean(raw_depth >= 15.9) * 100.0)
                p05, p50, p95 = np.percentile(proc_finite, [5, 50, 95])
                print(
                    "[DepthDebug] "
                    f"t={self.mj_data.time:.3f} "
                    f"raw[min={raw_finite.min():.4f}, max={raw_finite.max():.4f}, mean={raw_finite.mean():.4f}] "
                    f"proc[min={proc_finite.min():.4f}, max={proc_finite.max():.4f}, mean={proc_finite.mean():.4f}] "
                    f"center={depth[cy, cx]:.4f}]"
                )
                print(
                    "[DepthDebug] "
                    f"proc[p05={p05:.4f}, p50={p50:.4f}, p95={p95:.4f}] "
                    f"clip_low={low_clip_ratio:.2f}% clip_high={high_clip_ratio:.2f}% "
                    f"raw_far(>=15.9)={near_far_raw_ratio:.2f}%"
                )
                print(f"[DepthDebug] raw_samples={np.array2string(raw_samples, precision=4, separator=', ')}")
                print(f"[DepthDebug] proc_samples={np.array2string(proc_samples, precision=4, separator=', ')}")

        if self.save_depth_npy and (self.sim_step_count * self.sim_dt) % 1.0 < self.sim_dt:
            ts_ms = int(self.mj_data.time * 1000)
            np.save(
                os.path.join(self.depth_save_dir, f"depth_{ts_ms:08d}.npy"),
                depth,
            )

    def sim_step(self):
        self.sim_bridge.publish_low_state()
        if self.scene_config["ENABLE_ELASTIC_BAND"]:
            if self.elastic_band.enable:
                pos = self.mj_data.xpos[self.band_attached_link]
                lin_vel = self.mj_data.cvel[self.band_attached_link, 3:6]
                self.mj_data.xfrc_applied[self.band_attached_link, :3] = (
                    self.elastic_band.Advance(pos, lin_vel)
                )
        self.sim_bridge.compute_torques()
        self.mj_data.ctrl[:] = self.sim_bridge.torques
        mujoco.mj_step(self.mj_model, self.mj_data)
        self.sim_step_count += 1
        self._update_depth()

    def SimulationThread(self):
        sim_cnt = 0
        start_time = time.time()
        
        scheduler = sched.scheduler(time.perf_counter, time.sleep)
        next_run_time = time.perf_counter()
        
        while self.viewer.is_running():
            scheduler.enterabs(next_run_time, 1, self._sim_step_scheduled, ())
            scheduler.run()
            
            next_run_time += self.sim_dt
            sim_cnt += 1
            
            if sim_cnt % (self.viewer_dt / self.sim_dt) == 0:
                self.viewer.sync()
        
            # Get FPS
            if sim_cnt % 100 == 0:
                current_time = time.time()
                print(f"FPS: {100 / (current_time - start_time)}")
                start_time = current_time

    def _sim_step_scheduled(self):
        loop_start = time.perf_counter()
        self.sim_step()
        elapsed = time.perf_counter() - loop_start
        if elapsed > self.sim_dt:
            print(f"Sim step took {elapsed:.6f} seconds, expected {self.sim_dt}")


if __name__ == "__main__":
    import argparse
    import yaml

    parser = argparse.ArgumentParser(description="Robot")
    parser.add_argument(
        "--robot_config", type=str, default="config/robot/g1.yaml", help="robot config file"
    )
    parser.add_argument(
        "--scene_config", type=str, default="config/scene/g1_29dof_nohand.yaml", help="scene config file"
    )
    args = parser.parse_args()

    with open(args.robot_config) as file:
        robot_config = yaml.load(file, Loader=yaml.FullLoader)
    with open(args.scene_config) as file:
        scene_config = yaml.load(file, Loader=yaml.FullLoader)

    simulation = BaseSimulator(robot_config, scene_config)
    simulation.sim_thread.start()
