"""Node ROS 2: ambil frame kamera, kirim ke llama-server, publikasikan hasilnya.

Hanya dipakai untuk komunikasi kamera (lihat docs/panduan/persiapan-deploy-jetson.md §0).
VLM berjalan lambat (puluhan detik per panggilan), jadi node hanya memproses
frame terbaru dan membuang frame yang datang saat panggilan sebelumnya masih jalan.

Butuh (dari instalasi ROS 2 Foxy): rclpy, sensor_msgs, std_msgs. Tidak memakai cv_bridge.

Pakai (setelah llama-server berjalan di 127.0.0.1:8080):
  source /opt/ros/foxy/setup.bash
  python3 scripts/jetson/ros2_vlm_node.py --ros-args -p image_topic:=/image_raw \
      -p prompt:="Describe the main object."
"""
from __future__ import annotations

import sys
import threading
from pathlib import Path

import numpy as np
import rclpy
from PIL import Image
from rclpy.node import Node
from sensor_msgs.msg import Image as RosImage
from std_msgs.msg import String

# Impor klien dari folder yang sama, tanpa memasang paket.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from vlm_client import VLMClient  # noqa: E402


def ros_image_to_pil(msg: RosImage) -> Image.Image:
    """Ubah sensor_msgs/Image (rgb8, bgr8, mono8) menjadi PIL RGB.

    Dibuat manual dengan numpy karena cv_bridge di ROS 2 Foxy pada perangkat ini
    gagal diinisialisasi (cv_bridge_boost).
    """
    channels = {"rgb8": 3, "bgr8": 3, "mono8": 1}.get(msg.encoding)
    if channels is None:
        raise ValueError(f"encoding tidak didukung: {msg.encoding}")
    # step = byte per baris (bisa lebih besar dari width*channels karena padding).
    row = np.frombuffer(bytes(msg.data), dtype=np.uint8).reshape(msg.height, msg.step)
    arr = row[:, : msg.width * channels].reshape(msg.height, msg.width, channels)
    if msg.encoding == "bgr8":
        arr = arr[:, :, ::-1]
    elif msg.encoding == "mono8":
        arr = np.repeat(arr, 3, axis=2)
    return Image.fromarray(np.ascontiguousarray(arr), mode="RGB")


class VLMNode(Node):
    def __init__(self) -> None:
        super().__init__("vlm_detector")
        self.declare_parameter("image_topic", "/image_raw")
        self.declare_parameter("result_topic", "/vlm/result")
        self.declare_parameter("server_url", "http://127.0.0.1:8080")
        self.declare_parameter("prompt", "Describe the main object in this image.")
        self.declare_parameter("max_tokens", 512)

        self.client = VLMClient(
            base_url=self.get_parameter("server_url").value,
            max_tokens=int(self.get_parameter("max_tokens").value),
        )
        self.prompt = self.get_parameter("prompt").value

        self.pub = self.create_publisher(String, self.get_parameter("result_topic").value, 10)
        self.sub = self.create_subscription(
            RosImage, self.get_parameter("image_topic").value, self.on_image, 1)

        self._busy = threading.Lock()
        if not self.client.health():
            self.get_logger().warn("llama-server belum merespons di /health. Jalankan serve_llama.sh dulu.")

    def on_image(self, msg: RosImage) -> None:
        # Buang frame jika inferensi sebelumnya masih berjalan.
        if not self._busy.acquire(blocking=False):
            return
        threading.Thread(target=self._infer, args=(msg,), daemon=True).start()

    def _infer(self, msg: RosImage) -> None:
        try:
            text = self.client.ask(ros_image_to_pil(msg), self.prompt)
            out = String()
            out.data = text
            self.pub.publish(out)
            self.get_logger().info(f"hasil: {text[:120]}")
        except Exception as e:  # noqa: BLE001 -- node tetap hidup walau satu panggilan gagal
            self.get_logger().error(f"inferensi gagal: {type(e).__name__}: {e}")
        finally:
            self._busy.release()


def main() -> None:
    rclpy.init()
    node = VLMNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
