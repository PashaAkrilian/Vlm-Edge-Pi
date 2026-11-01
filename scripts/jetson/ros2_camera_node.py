"""Node ROS 2: streaming kamera CSI (IMX219) ke topik sensor_msgs/Image.

Frame dibaca dari subproses GStreamer (nvarguscamerasrc) lewat stdout dalam bentuk
RGB mentah, lalu dipublikasikan ke `image_topic` (default /image_raw). Node VLM
(`ros2_vlm_node.py`) berlangganan topik itu.

Hanya frame terbaru yang disimpan. Frame lama dibuang, supaya latensi tidak menumpuk.

Parameter (default aman untuk Jetson Nano):
  sensor_id   : 0  (indeks Argus; hanya satu sensor terikat, yaitu 8-0010 di CSI kedua)
  width/height: 640 x 480
  fps         : 5
  image_topic : /image_raw
  pipeline_cmd: "" (kosong = pakai nvarguscamerasrc; isi untuk uji tanpa kamera)

Pakai:
  source /opt/ros/foxy/setup.bash
  export LD_LIBRARY_PATH=/opt/ros/foxy/lib:$LD_LIBRARY_PATH
  timeout 120 python3 scripts/jetson/ros2_camera_node.py   # batasi durasi saat uji pertama
"""
from __future__ import annotations

import shlex
import subprocess
import threading
import time
from typing import Optional

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image as RosImage


class CameraNode(Node):
    def __init__(self) -> None:
        super().__init__("csi_camera")
        self.declare_parameter("sensor_id", 0)
        self.declare_parameter("width", 640)
        self.declare_parameter("height", 480)
        self.declare_parameter("fps", 5)
        self.declare_parameter("image_topic", "/image_raw")
        self.declare_parameter("pipeline_cmd", "")

        self.w = int(self.get_parameter("width").value)
        self.h = int(self.get_parameter("height").value)
        self.fps = int(self.get_parameter("fps").value)
        self.frame_bytes = self.w * self.h * 3
        self.pipeline_cmd = self.get_parameter("pipeline_cmd").value or self._default_pipeline()

        self.pub = self.create_publisher(RosImage, self.get_parameter("image_topic").value, 1)
        self._latest: Optional[bytes] = None
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None

        threading.Thread(target=self._reader, daemon=True).start()
        self.create_timer(1.0 / max(self.fps, 1), self._publish)

    def _default_pipeline(self) -> str:
        sid = int(self.get_parameter("sensor_id").value)
        return (
            f"gst-launch-1.0 -q nvarguscamerasrc sensor-id={sid} ! "
            f"'video/x-raw(memory:NVMM),width={self.w},height={self.h},framerate={self.fps}/1' ! "
            "nvvidconv ! videoconvert ! 'video/x-raw,format=RGB' ! fdsink fd=1"
        )

    def _reader(self) -> None:
        """Baca frame mentah dari stdout proses; restart jika proses berhenti."""
        while rclpy.ok():
            try:
                self._proc = subprocess.Popen(
                    shlex.split(self.pipeline_cmd) if "'" not in self.pipeline_cmd
                    else ["bash", "-c", self.pipeline_cmd],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                )
                while True:
                    buf = self._proc.stdout.read(self.frame_bytes)
                    if len(buf) < self.frame_bytes:
                        break
                    with self._lock:
                        self._latest = buf
            except Exception as e:  # noqa: BLE001
                self.get_logger().error(f"pipeline gagal: {type(e).__name__}: {e}")
            finally:
                if self._proc is not None:
                    err = self._proc.stderr.read().decode(errors="replace")[-300:] if self._proc.stderr else ""
                    self._proc.kill()
                    self.get_logger().warn(f"pipeline berhenti. stderr: {err.strip()}")
            time.sleep(2.0)

    def _publish(self) -> None:
        with self._lock:
            buf = self._latest
            self._latest = None  # frame hanya dipublikasikan sekali
        if buf is None:
            return
        msg = RosImage()
        now = self.get_clock().now().to_msg()
        msg.header.stamp = now
        msg.header.frame_id = "csi_camera"
        msg.height = self.h
        msg.width = self.w
        msg.encoding = "rgb8"
        msg.is_bigendian = 0
        msg.step = self.w * 3
        msg.data = buf
        self.pub.publish(msg)


def main() -> None:
    rclpy.init()
    node = CameraNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if node._proc is not None:
            node._proc.kill()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
