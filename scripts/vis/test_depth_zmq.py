#!/usr/bin/env python3
import argparse
import time
from pathlib import Path

import numpy as np

import sys
sys.path.append(".")
from utils.common import ZMQSubscriber, PORTS


def main() -> int:
    parser = argparse.ArgumentParser(description="Minimal ZMQ depth subscriber test")
    parser.add_argument("--ip", type=str, default="127.0.0.1", help="Depth publisher host")
    parser.add_argument("--port", type=int, default=PORTS["d435_depth"], help="Depth publisher port")
    parser.add_argument("--num-frames", type=int, default=30, help="Number of depth frames to receive")
    parser.add_argument("--max-wait", type=float, default=10.0, help="Max wait time in seconds")
    parser.add_argument("--save-first", type=str, default="", help="Optional path to save first depth frame as .npy")
    parser.add_argument("--save-dir", type=str, default="", help="Optional directory to save received depth images")
    parser.add_argument("--save-every", type=int, default=1, help="Save one image every N received frames")
    parser.add_argument("--save-raw-npy", action="store_true", help="Also save raw received depth as .npy")
    args = parser.parse_args()

    if args.save_dir:
        save_dir = Path(args.save_dir)
        save_dir.mkdir(parents=True, exist_ok=True)
        print(f"Saving depth images to: {save_dir}")
    else:
        save_dir = None

    if args.save_every <= 0:
        raise ValueError("--save-every must be >= 1")

    def depth_to_u8(depth: np.ndarray) -> np.ndarray:
        finite_mask = np.isfinite(depth)
        if not np.any(finite_mask):
            return np.zeros(depth.shape, dtype=np.uint8)

        finite_vals = depth[finite_mask]
        depth_min = float(finite_vals.min())
        depth_max = float(finite_vals.max())
        if depth_max <= depth_min + 1e-12:
            return np.zeros(depth.shape, dtype=np.uint8)

        depth_norm = (depth - depth_min) / (depth_max - depth_min)
        depth_norm = np.nan_to_num(depth_norm, nan=0.0, posinf=1.0, neginf=0.0)
        return (depth_norm * 255.0).astype(np.uint8)

    subscriber = ZMQSubscriber(port=args.port, ip=args.ip)
    print(f"Subscribing depth at tcp://{args.ip}:{args.port}")

    received = 0
    first_t = None
    last_t = None
    wait_start = time.time()

    while received < args.num_frames:
        msg = subscriber.receive_depth()
        if msg is None:
            if time.time() - wait_start > args.max_wait:
                print(f"Timeout: no enough depth frames within {args.max_wait:.1f}s (received {received})")
                return 1
            continue

        now = time.time()
        if first_t is None:
            first_t = now
        last_t = now
        wait_start = now

        depth = np.asarray(msg.depth, dtype=np.float32)
        finite = depth[np.isfinite(depth)]
        dmin = float(finite.min()) if finite.size > 0 else float("nan")
        dmax = float(finite.max()) if finite.size > 0 else float("nan")
        dmean = float(finite.mean()) if finite.size > 0 else float("nan")

        received += 1
        print(
            f"[{received:03d}] shape={depth.shape}, ts={msg.timestamp:.3f}, "
            f"pose=({msg.position[0]:.3f},{msg.position[1]:.3f},{msg.position[2]:.3f}), "
            f"depth[min={dmin:.3f}, max={dmax:.3f}, mean={dmean:.3f}]"
        )

        if received == 1 and args.save_first:
            out_path = Path(args.save_first)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            np.save(out_path, depth)
            print(f"Saved first depth frame to: {out_path}")

        if save_dir is not None and (received % args.save_every == 0):
            if args.save_raw_npy:
                npy_file = save_dir / f"depth_{received:06d}.npy"
                np.save(npy_file, depth)
            depth_u8 = depth_to_u8(depth)
            out_file = save_dir / f"depth_{received:06d}.png"
            try:
                import cv2
            except ImportError as exc:
                raise RuntimeError("opencv-python is required to save png images") from exc
            cv2.imwrite(str(out_file), depth_u8)

    elapsed = max(1e-6, (last_t - first_t) if (first_t is not None and last_t is not None) else 0.0)
    fps = received / elapsed if elapsed > 0 else 0.0
    print(f"Done: received {received} frames, approx fps={fps:.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
