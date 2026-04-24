#!/usr/bin/env python3
"""RealSense depth camera publisher to ZMQ."""

import argparse
import time
import threading
import numpy as np
import yaml
from pathlib import Path

import sys
sys.path.append(".")

import pyrealsense2 as rs
from utils.common import DepthMessage, ZMQPublisher, PORTS
from loguru import logger


class RealSenseDepthPublisher:
    """Publish RealSense depth frames to ZMQ."""

    def __init__(self, config_path: str = None, rate_hz: float = 30.0):
        """
        Args:
            config_path: Optional path to config yaml file with depth processing parameters
            rate_hz: Publishing rate in Hz
        """
        self.rate_hz = rate_hz
        self.dt = 1.0 / rate_hz
        self.running = False

        # Load config if provided
        self.config = {}
        if config_path:
            with open(config_path) as f:
                cfg = yaml.load(f, Loader=yaml.FullLoader)
                self.config = cfg if cfg else {}
                logger.info(f"Loaded config from {config_path}")

        # Depth processing parameters (can be overridden by config)
        self.depth_width = int(self.config.get("DEPTH_WIDTH", 640))
        self.depth_height = int(self.config.get("DEPTH_HEIGHT", 480))
        self.depth_fps = int(self.config.get("DEPTH_FPS", 30))
        
        # Depth processing pipeline parameters
        self.depth_sanitize = bool(self.config.get("DEPTH_SANITIZE", True))
        self.depth_floor = float(self.config.get("DEPTH_FLOOR", 0.0))
        self.depth_invalid_fill = float(self.config.get("DEPTH_INVALID_FILL", 0.0))
        self.depth_enable_clip = bool(self.config.get("DEPTH_ENABLE_CLIP", False))
        self.depth_clip_min = float(self.config.get("DEPTH_CLIP_MIN", 0.1))
        self.depth_clip_max = float(self.config.get("DEPTH_CLIP_MAX", 4.0))
        self.depth_drop_invalid_frames = bool(self.config.get("DEPTH_DROP_INVALID_FRAMES", True))
        self.depth_invalid_abs_max = float(self.config.get("DEPTH_INVALID_ABS_MAX", 100.0))
        
        # Remap parameters (percentile-based scaling)
        self.depth_remap_to_target = bool(self.config.get("DEPTH_REMAP_TO_TARGET", False))
        self.depth_target_min = float(self.config.get("DEPTH_TARGET_MIN", 0.1))
        self.depth_target_max = float(self.config.get("DEPTH_TARGET_MAX", 4.0))
        self.depth_remap_percentile_low = float(self.config.get("DEPTH_REMAP_PERCENTILE_LOW", 1.0))
        self.depth_remap_percentile_high = float(self.config.get("DEPTH_REMAP_PERCENTILE_HIGH", 99.0))
        
        # Debug parameters
        self.depth_print_stats = bool(self.config.get("DEPTH_PRINT_STATS", False))
        self.depth_debug_values = bool(self.config.get("DEPTH_DEBUG_VALUES", False))
        self.depth_debug_stride = max(1, int(self.config.get("DEPTH_DEBUG_STRIDE", 30)))
        self.depth_debug_num_values = max(1, int(self.config.get("DEPTH_DEBUG_NUM_VALUES", 12)))
        
        # Save parameters
        self.save_depth_npy = bool(self.config.get("SAVE_DEPTH_NPY", False))
        self.depth_save_stride = max(1, int(self.config.get("DEPTH_SAVE_STRIDE", 1)))
        self.depth_save_dir = self.config.get("DEPTH_SAVE_DIR", "depth_debug_real")
        
        self.frame_count = 0
        
        # Initialize RealSense pipeline
        self._init_realsense()
        
        # Initialize ZMQ publisher
        depth_port = self.config.get("DEPTH_PORT", PORTS.get("d435_depth", 5573))
        self.pub = ZMQPublisher(depth_port)
        logger.info(f"ZMQ publisher initialized on port {depth_port}")
        
        if self.save_depth_npy:
            Path(self.depth_save_dir).mkdir(parents=True, exist_ok=True)
            logger.info(f"Depth saving enabled to {self.depth_save_dir}")

    def _init_realsense(self):
        """Initialize RealSense pipeline."""
        self.pipeline = rs.pipeline()
        config = rs.config()
        
        # Configure streams
        config.enable_stream(
            rs.stream.depth,
            self.depth_width,
            self.depth_height,
            rs.format.z16,
            self.depth_fps
        )
        config.enable_stream(
            rs.stream.color,
            self.depth_width,
            self.depth_height,
            rs.format.bgr8,
            self.depth_fps
        )
        
        # Start pipeline
        profile = self.pipeline.start(config)
        
        # Get depth sensor for calibration
        depth_sensor = profile.get_device().first_depth_sensor()
        self.depth_scale = depth_sensor.get_depth_scale()
        logger.info(f"RealSense initialized: {self.depth_width}x{self.depth_height} @ {self.depth_fps}Hz, depth scale={self.depth_scale}")
        
        # Align depth to color frame
        self.align = rs.align(rs.stream.color)
        
        # Create a context object for the colorizer
        self.colorizer = rs.colorizer()

    def _process_depth(self, depth_frame: np.ndarray) -> np.ndarray:
        """
        Apply depth processing pipeline.
        
        Args:
            depth_frame: Raw depth frame in meters (float32)
            
        Returns:
            Processed depth frame
        """
        depth = depth_frame.astype(np.float32)
        
        # Apply percentile remapping if enabled
        if self.depth_remap_to_target:
            finite_depth = depth[np.isfinite(depth)]
            if finite_depth.size > 0:
                lo = float(np.nanpercentile(depth, self.depth_remap_percentile_low))
                hi = float(np.nanpercentile(depth, self.depth_remap_percentile_high))
                if hi > lo + 1e-6:
                    depth = (depth - lo) / (hi - lo)
                    depth = depth * (self.depth_target_max - self.depth_target_min) + self.depth_target_min
        
        # Drop invalid frames if enabled
        if self.depth_drop_invalid_frames:
            if not np.all(np.isfinite(depth)):
                return None
            if float(np.max(np.abs(depth))) > self.depth_invalid_abs_max:
                return None
        
        # Sanitize (handle NaN/inf)
        if self.depth_sanitize:
            depth = np.nan_to_num(
                depth,
                nan=self.depth_invalid_fill,
                posinf=self.depth_invalid_fill,
                neginf=self.depth_floor,
            )
            depth = np.maximum(depth, self.depth_floor)
        
        # Apply hard clipping
        if self.depth_enable_clip:
            depth = np.clip(depth, self.depth_clip_min, self.depth_clip_max)
        
        return depth

    def _publish_frame(self, depth: np.ndarray, timestamp: float):
        """Publish a single depth frame."""
        raw_depth = depth.copy()
        processed_depth = self._process_depth(depth)
        
        if processed_depth is None:
            if self.depth_debug_values:
                logger.warning(f"[Frame {self.frame_count}] Dropped invalid frame")
            return
        
        # Create DepthMessage (no pose from RealSense, will use identity)
        msg = DepthMessage(
            depth=processed_depth,
            timestamp=timestamp,
            position=np.zeros(3, dtype=np.float32),
            rotation=np.eye(3, dtype=np.float32),
        )
        
        # Publish via ZMQ
        self.pub.publish_depth(
            processed_depth,
            timestamp,
            position=np.zeros(3, dtype=np.float32),
            rotation=np.eye(3, dtype=np.float32),
        )
        
        # Print stats if enabled
        if self.depth_print_stats:
            finite_depth = processed_depth[np.isfinite(processed_depth)]
            if finite_depth.size > 0:
                print(
                    f"Depth stats - min: {finite_depth.min():.3f}, "
                    f"max: {finite_depth.max():.3f}, mean: {finite_depth.mean():.3f}"
                )
        
        # Debug output
        if self.depth_debug_values and (self.frame_count % self.depth_debug_stride == 0):
            raw_finite = raw_depth[np.isfinite(raw_depth)]
            proc_finite = processed_depth[np.isfinite(processed_depth)]
            if raw_finite.size > 0 and proc_finite.size > 0:
                sample_n = min(self.depth_debug_num_values, processed_depth.size)
                raw_samples = raw_depth.reshape(-1)[:sample_n]
                proc_samples = processed_depth.reshape(-1)[:sample_n]
                cy = processed_depth.shape[0] // 2
                cx = processed_depth.shape[1] // 2
                low_clip_ratio = float(np.mean(processed_depth <= (self.depth_clip_min + 1e-6)) * 100.0)
                high_clip_ratio = float(np.mean(processed_depth >= (self.depth_clip_max - 1e-6)) * 100.0)
                p05, p50, p95 = np.percentile(proc_finite, [5, 50, 95])
                print(
                    "[DepthDebug] "
                    f"t={timestamp:.3f} "
                    f"raw[min={raw_finite.min():.4f}, max={raw_finite.max():.4f}, mean={raw_finite.mean():.4f}] "
                    f"proc[min={proc_finite.min():.4f}, max={proc_finite.max():.4f}, mean={proc_finite.mean():.4f}] "
                    f"center={processed_depth[cy, cx]:.4f}]"
                )
                print(
                    "[DepthDebug] "
                    f"proc[p05={p05:.4f}, p50={p50:.4f}, p95={p95:.4f}] "
                    f"clip_low={low_clip_ratio:.2f}% clip_high={high_clip_ratio:.2f}%"
                )
                print(f"[DepthDebug] raw_samples={np.array2string(raw_samples, precision=4, separator=', ')}")
                print(f"[DepthDebug] proc_samples={np.array2string(proc_samples, precision=4, separator=', ')}")
        
        # Save depth if enabled
        if self.save_depth_npy and (self.frame_count % self.depth_save_stride == 0):
            ts_ms = int(timestamp * 1000)
            np.save(
                Path(self.depth_save_dir) / f"depth_{ts_ms:08d}.npy",
                processed_depth,
            )
        
        self.frame_count += 1

    def run(self):
        """Main publishing loop."""
        logger.info(f"Starting RealSense depth publisher at {self.rate_hz} Hz")
        self.running = True
        
        last_publish_time = time.time()
        
        try:
            while self.running:
                # Wait for frames with timeout
                frames = self.pipeline.wait_for_frames(timeout_ms=1000)
                
                # Align depth to color
                aligned_frames = self.align.process(frames)
                depth_frame = aligned_frames.get_depth_frame()
                
                if not depth_frame:
                    continue
                
                # Convert depth frame to numpy array (in meters)
                depth_data = np.asarray(depth_frame.get_data(), dtype=np.float32) * self.depth_scale
                
                # Get frame timestamp
                timestamp = depth_frame.get_timestamp() / 1000.0  # Convert to seconds
                
                # Publish frame
                self._publish_frame(depth_data, timestamp)
                
                # Rate control
                elapsed = time.time() - last_publish_time
                sleep_time = self.dt - elapsed
                if sleep_time > 0:
                    time.sleep(sleep_time)
                    
                last_publish_time = time.time()
        
        except KeyboardInterrupt:
            logger.info("Publisher interrupted by user")
        finally:
            self.stop()

    def stop(self):
        """Stop the publisher."""
        logger.info("Stopping RealSense depth publisher")
        self.running = False
        self.pipeline.stop()


def main():
    parser = argparse.ArgumentParser(description="RealSense depth publisher to ZMQ")
    parser.add_argument(
        "--config",
        type=str,
        default=None,
        help="Path to config yaml file (optional)",
    )
    parser.add_argument(
        "--rate",
        type=float,
        default=30.0,
        help="Publishing rate in Hz",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable debug output",
    )
    
    args = parser.parse_args()
    
    # If config provided, load it and potentially override rate
    if args.config:
        with open(args.config) as f:
            cfg = yaml.load(f, Loader=yaml.FullLoader)
            if cfg and "DEPTH_FPS" in cfg:
                args.rate = float(cfg["DEPTH_FPS"])
    
    pub = RealSenseDepthPublisher(config_path=args.config, rate_hz=args.rate)
    pub.run()


if __name__ == "__main__":
    main()
