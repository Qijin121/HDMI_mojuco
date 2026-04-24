#!/usr/bin/env python3
"""
HDMI RealSense 部署检查工具

此脚本执行以下检查:
1. Python 环境和依赖
2. RealSense 硬件连接
3. ZMQ 通信配置
4. 文件系统和权限
5. 配置参数验证
"""

import subprocess
import sys
import os
from pathlib import Path
from typing import Dict, List, Tuple

class Colors:
    GREEN = '\033[92m'
    RED = '\033[91m'
    YELLOW = '\033[93m'
    BLUE = '\033[94m'
    RESET = '\033[0m'
    BOLD = '\033[1m'


def print_header(text: str):
    print(f"\n{Colors.BOLD}{Colors.BLUE}{'='*50}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.BLUE}{text:^50}{Colors.RESET}")
    print(f"{Colors.BOLD}{Colors.BLUE}{'='*50}{Colors.RESET}\n")


def print_success(msg: str):
    print(f"{Colors.GREEN}✓{Colors.RESET} {msg}")


def print_error(msg: str):
    print(f"{Colors.RED}✗{Colors.RESET} {msg}")


def print_warning(msg: str):
    print(f"{Colors.YELLOW}⚠{Colors.RESET} {msg}")


def check_python_imports() -> Dict[str, bool]:
    modules = {
        'pyrealsense2': 'RealSense SDK',
        'zmq': 'ZMQ',
        'yaml': 'PyYAML',
        'torch': 'PyTorch',
        'mujoco': 'MuJoCo',
        'numpy': 'NumPy',
        'scipy': 'SciPy',
        'onnxruntime': 'ONNX Runtime',
        'loguru': 'loguru',
    }
    
    results = {}
    for module, name in modules.items():
        try:
            __import__(module)
            results[module] = True
            print_success(f'{name} (import {module})')
        except ImportError:
            results[module] = False
            print_error(f'{name} (import {module})')
    
    return results


def check_realsense_devices() -> int:
    try:
        import pyrealsense2 as rs
        context = rs.context()
        devices = context.query_devices()
        
        if len(devices) > 0:
            print_success(f'检测到 {len(devices)} 个 RealSense 设备')
            for i, dev in enumerate(devices):
                name = dev.get_info(rs.camera_info.name)
                serial = dev.get_info(rs.camera_info.serial_number)
                print(f'  [{i}] {name} (SN: {serial})')
                
                # 尝试获取深度传感器信息
                try:
                    sensors = dev.query_sensors()
                    for sensor in sensors:
                        if sensor.is_depth_sensor():
                            depth_scale = sensor.get_depth_scale()
                            print(f'      深度缩放: {depth_scale}')
                except Exception as e:
                    print_warning(f'      无法获取传感器信息: {e}')
            return len(devices)
        else:
            print_error('未检测到 RealSense 设备')
            print_warning('请检查 USB 连接和驱动程序')
            return 0
    except Exception as e:
        print_error(f'检查 RealSense 失败: {e}')
        return 0


def check_files() -> Dict[str, bool]:
    proj_root = Path(__file__).parent
    files = {
        'scripts/realsense_depth_publisher.py': 'RealSense 发布器',
        'scripts/real_bridge.py': 'Unitree 桥接器',
        'rl_policy/base_policy.py': '策略基类',
        'utils/common.py': '通用工具库',
        'config/realsense_config.yaml': 'RealSense 配置',
        'pyproject.toml': '项目配置',
    }
    
    results = {}
    for file_path, description in files.items():
        full_path = proj_root / file_path
        if full_path.exists():
            results[file_path] = True
            print_success(f'{description} ({file_path})')
        else:
            results[file_path] = False
            print_error(f'{description} ({file_path})')
    
    return results


def check_permissions() -> Dict[str, bool]:
    proj_root = Path(__file__).parent
    scripts = [
        'setup_deployment.sh',
        'diagnose.sh',
        'scripts/realsense_depth_publisher.py',
        'scripts/real_bridge.py',
    ]
    
    results = {}
    for script in scripts:
        path = proj_root / script
        if path.exists():
            is_exec = os.access(path, os.X_OK)
            if is_exec:
                print_success(f'{script} 可执行')
                results[script] = True
            else:
                print_warning(f'{script} 不可执行，正在尝试修复...')
                try:
                    os.chmod(path, 0o755)
                    print_success(f'{script} 已设置为可执行')
                    results[script] = True
                except Exception as e:
                    print_error(f'无法设置 {script} 为可执行: {e}')
                    results[script] = False
    
    return results


def check_config_file() -> bool:
    try:
        import yaml
        config_path = Path(__file__).parent / 'config/realsense_config.yaml'
        
        if not config_path.exists():
            print_error('RealSense 配置文件不存在')
            return False
        
        with open(config_path) as f:
            config = yaml.safe_load(f)
        
        required_keys = ['DEPTH_WIDTH', 'DEPTH_HEIGHT', 'DEPTH_FPS', 'DEPTH_CLIP_MIN', 'DEPTH_CLIP_MAX']
        missing = [k for k in required_keys if k not in config]
        
        if missing:
            print_error(f'配置文件缺少必要参数: {missing}')
            return False
        
        print_success('RealSense 配置文件有效')
        print(f'  • 分辨率: {config["DEPTH_WIDTH"]}x{config["DEPTH_HEIGHT"]}')
        print(f'  • 帧率: {config["DEPTH_FPS"]} FPS')
        print(f'  • 深度范围: {config["DEPTH_CLIP_MIN"]:.2f}m - {config["DEPTH_CLIP_MAX"]:.2f}m')
        
        return True
    except Exception as e:
        print_error(f'验证配置失败: {e}')
        return False


def check_network_ports() -> Dict[int, bool]:
    ports = {
        5573: '深度数据 (ZMQ)',
        5590: '低层状态 (ZMQ)',
        5591: '低层命令 (ZMQ)',
    }
    
    results = {}
    for port, description in ports.items():
        try:
            # 尝试创建 ZMQ socket
            import zmq
            context = zmq.Context()
            socket = context.socket(zmq.SUB)
            socket.bind(f'tcp://127.0.0.1:{port}')
            socket.close()
            results[port] = True
            print_success(f'端口 {port} 可用 ({description})')
        except Exception as e:
            results[port] = False
            print_warning(f'端口 {port} 可能被占用 ({description})')
    
    return results


def generate_summary(
    imports: Dict[str, bool],
    files: Dict[str, bool],
    perms: Dict[str, bool],
    ports: Dict[int, bool],
    devices: int,
    config: bool,
) -> Tuple[int, int]:
    
    print_header('检查摘要')
    
    import_status = sum(imports.values())
    import_total = len(imports)
    file_status = sum(files.values())
    file_total = len(files)
    port_status = sum(ports.values())
    port_total = len(ports)
    
    print(f'Python 包: {import_status}/{import_total} ✓')
    print(f'关键文件: {file_status}/{file_total} ✓')
    print(f'文件权限: {sum(perms.values())}/{len(perms)} ✓')
    print(f'网络端口: {port_status}/{port_total} ✓')
    print(f'RealSense 设备: {devices} ✓')
    print(f'配置文件: {"✓" if config else "✗"}')
    
    total_passed = import_status + file_status + sum(perms.values()) + port_status + (1 if config else 0)
    total_checks = import_total + file_total + len(perms) + port_total + 1
    
    print(f'\n总体: {total_passed}/{total_checks} 检查通过')
    
    if total_passed == total_checks:
        print_success('系统已完全准备就绪！')
        return 0, total_checks
    else:
        passed_percentage = (total_passed / total_checks) * 100
        print_warning(f'完成度: {passed_percentage:.1f}%')
        return total_checks - total_passed, total_checks


def main():
    print_header('HDMI RealSense 部署检查')
    
    print(f'{Colors.BOLD}Python 包检查{Colors.RESET}')
    imports = check_python_imports()
    
    print(f'\n{Colors.BOLD}文件系统检查{Colors.RESET}')
    files = check_files()
    
    print(f'\n{Colors.BOLD}文件权限检查{Colors.RESET}')
    perms = check_permissions()
    
    print(f'\n{Colors.BOLD}网络端口检查{Colors.RESET}')
    ports = check_network_ports()
    
    print(f'\n{Colors.BOLD}RealSense 硬件检查{Colors.RESET}')
    devices = check_realsense_devices()
    
    print(f'\n{Colors.BOLD}配置文件验证{Colors.RESET}')
    config = check_config_file()
    
    failed, total = generate_summary(imports, files, perms, ports, devices, config)
    
    if failed > 0:
        print(f'\n{Colors.BOLD}{Colors.YELLOW}建议:{Colors.RESET}')
        print('1. 查阅 DEPLOYMENT_GUIDE.md')
        print('2. 安装缺失的包: pip install pyrealsense2 pyzmq')
        print('3. 检查 USB 连接')
        print('4. 验证 RealSense 驱动程序')
        sys.exit(1)
    else:
        print(f'\n{Colors.BOLD}下一步:{Colors.RESET}')
        print('1. 终端1: python scripts/realsense_depth_publisher.py --rate 30')
        print('2. 终端2: python scripts/real_bridge.py --robot g1_29dof')
        print('3. 终端3: python rl_policy/run.py --config config/task_config.yaml')
        sys.exit(0)


if __name__ == '__main__':
    main()
