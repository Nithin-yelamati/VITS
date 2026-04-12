import json
import time
import base64
from pathlib import Path

import cv2
import numpy as np
from django.conf import settings


def _load_face_recognition():
    try:
        import face_recognition
    except BaseException as error:
        raise RuntimeError(
            "face_recognition runtime is unavailable. Install dependencies with: pip install face_recognition face-recognition-models setuptools"
        ) from error
    return face_recognition


def capture_face_images(roll_number, sample_count=5):
    """Capture face images from webcam and store them in media/faces/{roll_number}/."""
    face_recognition = _load_face_recognition()
    folder = Path(settings.MEDIA_ROOT) / "faces" / roll_number
    folder.mkdir(parents=True, exist_ok=True)

    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        raise RuntimeError("Unable to access webcam.")

    saved_images = []
    frame_index = 0
    try:
        while len(saved_images) < sample_count:
            ok, frame = cap.read()
            if not ok:
                continue

            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            locations = face_recognition.face_locations(rgb_frame)

            if locations and frame_index % 10 == 0:
                file_path = folder / f"face_{len(saved_images) + 1}.jpg"
                cv2.imwrite(str(file_path), frame)
                saved_images.append(str(file_path))

            frame_index += 1

            cv2.putText(
                frame,
                f"Capturing face samples: {len(saved_images)}/{sample_count}",
                (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (255, 255, 255),
                2,
            )
            cv2.imshow("Face Registration - Press q to cancel", frame)

            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()

    return saved_images


def encode_faces(image_paths):
    face_recognition = _load_face_recognition()
    encodings = []
    for image_path in image_paths:
        image = face_recognition.load_image_file(image_path)
        face_encodings = face_recognition.face_encodings(image)
        if face_encodings:
            encodings.append(face_encodings[0])
    return encodings


def recognize_face(known_encodings, labels, tolerance=0.45):
    """Capture a frame from webcam and match against known encodings."""
    face_recognition = _load_face_recognition()
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        raise RuntimeError("Unable to access webcam.")

    matched_label = None
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                continue

            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            locations = face_recognition.face_locations(rgb_frame)
            encodings = face_recognition.face_encodings(rgb_frame, locations)

            for candidate in encodings:
                matches = face_recognition.compare_faces(known_encodings, candidate, tolerance=tolerance)
                distances = face_recognition.face_distance(known_encodings, candidate)
                if len(distances) == 0:
                    continue
                best_index = int(np.argmin(distances))
                if matches[best_index]:
                    matched_label = labels[best_index]
                    break

            cv2.putText(
                frame,
                "Face Login - Look at camera (q to quit)",
                (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (255, 255, 255),
                2,
            )
            cv2.imshow("Face Login", frame)

            if matched_label is not None:
                break

            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()

    return matched_label


def recognize_faces_session(known_encodings, labels, tolerance=0.45, scan_seconds=12):
    """Capture faces for a short session and return all matched labels."""
    face_recognition = _load_face_recognition()
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        raise RuntimeError("Unable to access webcam.")

    recognized_labels = set()
    start_time = time.monotonic()
    try:
        while True:
            elapsed = time.monotonic() - start_time
            if elapsed >= scan_seconds:
                break

            ok, frame = cap.read()
            if not ok:
                continue

            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            locations = face_recognition.face_locations(rgb_frame)
            encodings = face_recognition.face_encodings(rgb_frame, locations)

            for candidate in encodings:
                matches = face_recognition.compare_faces(known_encodings, candidate, tolerance=tolerance)
                distances = face_recognition.face_distance(known_encodings, candidate)
                if len(distances) == 0:
                    continue
                best_index = int(np.argmin(distances))
                if matches[best_index]:
                    recognized_labels.add(labels[best_index])

            remaining = max(0, int(scan_seconds - elapsed))
            cv2.putText(
                frame,
                f"Face Attendance - {remaining}s left (q to stop)",
                (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (255, 255, 255),
                2,
            )
            cv2.putText(
                frame,
                f"Recognized: {len(recognized_labels)}",
                (10, 60),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (255, 255, 255),
                2,
            )
            cv2.imshow("Face Attendance", frame)

            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        cap.release()
        cv2.destroyAllWindows()

    return sorted(recognized_labels)


def store_encoding_cache(roll_number, encoding):
    file_path = Path(settings.FACE_ENCODINGS_FILE)
    file_path.parent.mkdir(parents=True, exist_ok=True)

    payload = {}
    if file_path.exists():
        with open(file_path, "r", encoding="utf-8") as stream:
            try:
                payload = json.load(stream)
            except json.JSONDecodeError:
                payload = {}

    payload[roll_number] = list(encoding)

    with open(file_path, "w", encoding="utf-8") as stream:
        json.dump(payload, stream)


def recognize_roll_number_from_base64_image(known_encodings, labels, image_data, tolerance=0.45):
    """Match a single base64 image (data URL or raw base64) to known labels."""
    face_recognition = _load_face_recognition()
    if image_data.startswith("data:"):
        _, encoded = image_data.split(",", 1)
    else:
        encoded = image_data

    raw_bytes = base64.b64decode(encoded)
    buffer = np.frombuffer(raw_bytes, dtype=np.uint8)
    frame = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
    if frame is None:
        return None

    rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    encodings = face_recognition.face_encodings(rgb_frame)
    for candidate in encodings:
        matches = face_recognition.compare_faces(known_encodings, candidate, tolerance=tolerance)
        distances = face_recognition.face_distance(known_encodings, candidate)
        if len(distances) == 0:
            continue
        best_index = int(np.argmin(distances))
        if matches[best_index]:
            return labels[best_index]
    return None


def recognize_roll_numbers_from_base64_images(known_encodings, labels, image_payloads, tolerance=0.45):
    """Match multiple uploaded images and return unique recognized roll numbers."""
    recognized = set()
    for payload in image_payloads:
        try:
            label = recognize_roll_number_from_base64_image(known_encodings, labels, payload, tolerance=tolerance)
        except Exception:
            label = None
        if label:
            recognized.add(label)
    return sorted(recognized)
