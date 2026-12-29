"""
Camera Source Benchmark & Failover Verification Script.
Benchmarks FPS (>= 25 FPS), frame read latency (< 80 ms),
and validates automated failover from primary to secondary source.
"""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.services.camera_sources.camera_manager import CameraManager
from app.services.camera_sources.laptop_webcam import LaptopWebcamSource
from app.services.camera_sources.synthetic_source import SyntheticCameraSource


def benchmark_camera_performance() -> None:
    print("\n=======================================================")
    print(" CAMERA SOURCE BENCHMARK & FAILOVER VERIFICATION")
    print("=======================================================")

    # 1. Benchmark Synthetic Camera Source (30 FPS target)
    print("\n--- 1. Benchmarking SyntheticCameraSource (30 FPS target) ---")
    synth_source = SyntheticCameraSource(
        width=1280, height=720, fps=30, embed_barcode="STUDENT-ALICE-101"
    )
    assert synth_source.open() is True, "Failed to open SyntheticCameraSource"

    latencies: list[float] = []
    frame_count = 0
    t_start = time.time()

    # Capture 60 frames (~2 seconds)
    for _ in range(60):
        t0 = time.time()
        success, frame, meta = synth_source.read_frame()
        t1 = time.time()
        assert success is True, "Frame read failed"
        assert frame is not None
        assert meta is not None
        latencies.append((t1 - t0) * 1000.0)
        frame_count += 1

    total_time = time.time() - t_start
    measured_fps = frame_count / total_time
    avg_latency = sum(latencies) / len(latencies)

    print(f"[+] Total frames acquired: {frame_count}")
    print(f"[+] Total elapsed time:    {total_time:.2f} s")
    print(f"[+] Measured FPS:          {measured_fps:.2f} FPS (Target: >= 25 FPS)")
    print(f"[+] Average Frame Latency: {avg_latency:.2f} ms (Target: < 80 ms)")
    assert measured_fps >= 25.0, f"Measured FPS {measured_fps:.2f} below target 25.0!"
    assert avg_latency < 80.0, f"Average latency {avg_latency:.2f}ms exceeds 80ms!"
    print("    [PASS] FPS and Latency performance thresholds met!")

    synth_source.release()

    # 2. Test CameraManager Failover & Auto-Recovery
    print("\n--- 2. Benchmarking CameraManager Seamless Failover ---")
    # Primary: Mock failing camera or unattached device index 999
    broken_primary = LaptopWebcamSource(device_index=999)
    fallback_synth = SyntheticCameraSource(width=1280, height=720, fps=30)

    mgr = CameraManager(
        primary_source=broken_primary, fallback_source=fallback_synth, max_consecutive_failures=2
    )
    started = mgr.start()
    assert started is True, "Manager failed to start with fallback"
    assert mgr.is_using_fallback is True
    print(
        f"[+] Manager successfully started and engaged fallback: {type(mgr.active_source).__name__}"
    )

    # Read frames through manager
    success, frame, meta = mgr.read_frame()
    assert success is True
    assert meta is not None
    print(f"[+] Manager frame read successful: {meta.source_name} ({meta.width}x{meta.height})")

    health = mgr.get_health()
    print(f"[+] Manager Health Report: {health}")
    assert health["is_using_fallback"] is True
    assert health["active_source"] == "SyntheticCameraSource"
    print("    [PASS] CameraManager failover verified cleanly!")

    mgr.stop()
    print("\n[SUCCESS] ALL CAMERA PIPELINE BENCHMARKS COMPLETED CLEANLY!\n")


if __name__ == "__main__":
    benchmark_camera_performance()
