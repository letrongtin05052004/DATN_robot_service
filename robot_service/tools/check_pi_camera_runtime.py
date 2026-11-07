"""Run on Pi with vision service stopped; capture real frames and infer FER."""
from picamera2 import Picamera2
import cv2
from fer.fer import FER

camera = Picamera2()
try:
    camera.configure(camera.create_preview_configuration(
        main={'size': (640, 480), 'format': 'RGB888'}))
    camera.start()
    for _ in range(30):
        frame = camera.capture_array()
    assert frame.shape == (480, 640, 3) and frame.std() > 1, frame.shape
    detector = FER(mtcnn=False)
    detections = detector.detect_emotions(cv2.cvtColor(frame, cv2.COLOR_RGB2BGR))
    print('PASS: 30 physical frames and FER inference', frame.shape,
          'detections:', len(detections), flush=True)
finally:
    camera.stop()
    camera.close()
