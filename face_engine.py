import os
import pickle
import shutil
import numpy as np
from deepface import DeepFace

FACE_DB = "face_db"
MODEL = "SFace"  # <-- Facenet512 ki jagah SFace
EMBEDDING_FILE = "face_db/embeddings.pkl"

os.makedirs(FACE_DB, exist_ok=True)
os.makedirs("temp", exist_ok=True)

def load_embeddings():
    if os.path.exists(EMBEDDING_FILE):
        try:
            with open(EMBEDDING_FILE, "rb") as f:
                return pickle.load(f)
        except:
            pass
    return {}

DB_EMBEDDINGS = load_embeddings()

def get_embedding(img_path):
    try:
        reps = DeepFace.represent(img_path=img_path, model_name=MODEL, enforce_detection=False)
        if reps:
            return np.array(reps[0]["embedding"])
    except Exception as e:
        print(f"Embedding error: {e}")
    return None

def register_face(image_path, rollno):
    try:
        dest = os.path.join(FACE_DB, f"{rollno}.jpg")
        shutil.copy(image_path, dest)
        emb = get_embedding(dest)
        if emb is not None:
            DB_EMBEDDINGS[rollno] = emb
            with open(EMBEDDING_FILE, "wb") as f:
                pickle.dump(DB_EMBEDDINGS, f)
        return True
    except Exception as e:
        print(f"Register error: {e}")
        return False

def recognize_face(image_path):
    try:
        if len(DB_EMBEDDINGS) == 0 and os.path.exists(FACE_DB):
            for file in os.listdir(FACE_DB):
                if file.endswith(".jpg"):
                    r = os.path.splitext(file)[0]
                    emb = get_embedding(os.path.join(FACE_DB, file))
                    if emb is not None:
                        DB_EMBEDDINGS[r] = emb
        query_emb = get_embedding(image_path)
        if query_emb is None:
            return None
        best_rollno = None
        best_score = -1
        for rollno, db_emb in DB_EMBEDDINGS.items():
            score = np.dot(query_emb, db_emb) / (np.linalg.norm(query_emb) * np.linalg.norm(db_emb))
            if score > best_score:
                best_score = score
                best_rollno = rollno
        print(f"Match: {best_rollno} Score: {best_score:.3f}")
        if best_score > 0.40:
            return best_rollno
        return None
    except Exception as e:
        print(f"Recognize error: {e}")
        return None