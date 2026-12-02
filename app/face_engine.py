import os
os.environ["TF_USE_LEGACY_KERAS"] = "1"

import pickle
import shutil
import threading

import numpy as np
from deepface import DeepFace

FACE_DB = "face_db"
EMBEDDING_FILE = os.path.join(FACE_DB, "embeddings.pkl")
MODEL = "SFace"
# Cosine-distance threshold DeepFace recommends for SFace. Override without
# editing code: FACE_MATCH_THRESHOLD=0.55 in .env
MATCH_THRESHOLD = float(os.getenv("FACE_MATCH_THRESHOLD", "0.593"))

os.makedirs(FACE_DB, exist_ok=True)

_lock = threading.Lock()


class FaceError(Exception):
    """Raised when a face cannot be found or embedded in an image."""


def _normalize(vec):
    vec = np.asarray(vec, dtype=np.float32)
    norm = np.linalg.norm(vec)
    return vec / norm if norm else vec


def _save_embeddings():
    # Write to a temp file, then swap it in, so a crash mid-write
    # cannot corrupt the existing file.
    tmp = EMBEDDING_FILE + ".tmp"
    with open(tmp, "wb") as f:
        pickle.dump(DB_EMBEDDINGS, f)
    os.replace(tmp, EMBEDDING_FILE)


def load_embeddings():
    if os.path.exists(EMBEDDING_FILE):
        try:
            with open(EMBEDDING_FILE, "rb") as f:
                data = pickle.load(f)
            return {rollno: _normalize(emb) for rollno, emb in data.items()}
        except Exception as e:
            print(f"Could not load embeddings file: {e}")
    return {}


DB_EMBEDDINGS = load_embeddings()


def get_embedding(img_path):
    """Return a normalized embedding for the largest face in the image.

    Raises FaceError if no face is detected.
    """
    try:
        reps = DeepFace.represent(
            img_path=img_path,
            model_name=MODEL,
            enforce_detection=True,
        )
    except ValueError as e:
        # DeepFace raises ValueError when no face is found
        raise FaceError(f"No face detected: {e}")
    except Exception as e:
        raise FaceError(f"Embedding failed: {e}")

    if not reps:
        raise FaceError("No face detected")

    # If several faces are in frame, use the largest one
    def face_area(rep):
        area = rep.get("facial_area", {})
        return area.get("w", 0) * area.get("h", 0)

    best = max(reps, key=face_area)
    return _normalize(best["embedding"])


def register_face(image_path, rollno):
    try:
        # Check for a face before copying anything into the database
        emb = get_embedding(image_path)
    except FaceError as e:
        print(f"Register error for {rollno}: {e}")
        return False

    try:
        dest = os.path.join(FACE_DB, f"{rollno}.jpg")
        with _lock:
            shutil.copy(image_path, dest)
            DB_EMBEDDINGS[rollno] = emb
            _save_embeddings()
        return True
    except Exception as e:
        print(f"Register error for {rollno}: {e}")
        return False


def _rebuild_from_folder():
    """Recompute embeddings for photos in FACE_DB that aren't indexed yet."""
    if not os.path.exists(FACE_DB):
        return
    changed = False
    for file in os.listdir(FACE_DB):
        if not file.lower().endswith(".jpg"):
            continue
        rollno = os.path.splitext(file)[0]
        if rollno in DB_EMBEDDINGS:
            continue
        try:
            DB_EMBEDDINGS[rollno] = get_embedding(os.path.join(FACE_DB, file))
            changed = True
        except FaceError as e:
            print(f"Skipping {file}: {e}")
    if changed:
        with _lock:
            _save_embeddings()


def recognize_face(image_path):
    try:
        if not DB_EMBEDDINGS:
            _rebuild_from_folder()
        if not DB_EMBEDDINGS:
            return None

        try:
            query = get_embedding(image_path)
        except FaceError as e:
            print(f"Recognize error: {e}")
            return None

        rollnos = list(DB_EMBEDDINGS.keys())
        matrix = np.stack([DB_EMBEDDINGS[r] for r in rollnos])
        # Embeddings are normalized, so a dot product is cosine similarity
        scores = matrix @ query
        idx = int(np.argmax(scores))
        best_rollno, best_score = rollnos[idx], float(scores[idx])

        print(f"Match: {best_rollno} Score: {best_score:.3f}")
        if best_score >= MATCH_THRESHOLD:
            return best_rollno
        return None
    except Exception as e:
        print(f"Recognize error: {e}")
        return None