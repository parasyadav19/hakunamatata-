import os
import pickle
import shutil
import numpy as np
from deepface import DeepFace

FACE_DB = "face_db"
MODEL = "Facenet512"
EMBEDDING_FILE = "face_db/embeddings.pkl"

os.makedirs(FACE_DB, exist_ok=True)
os.makedirs("temp", exist_ok=True)

# Ek baar embeddings memory me load kar lete hain
def load_embeddings():
    if os.path.exists(EMBEDDING_FILE):
        try:
            with open(EMBEDDING_FILE, "rb") as f:
                data = pickle.load(f)
                print(f"Loaded {len(data)} embeddings from cache")
                return data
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
            print(f"Face registered & cached: {rollno}")
        else:
            print(f"Face registered but embedding failed: {rollno}")
        return True
    except Exception as e:
        print(f"Register error: {e}")
        return False

def recognize_face(image_path):
    try:
        if len(DB_EMBEDDINGS) == 0:
            # Agar cache khali hai to pehli baar db se bana lo
            if not os.path.exists(FACE_DB) or len(os.listdir(FACE_DB)) == 0:
                print("No faces in DB")
                return None
            print("Cache empty, building from folder...")
            for file in os.listdir(FACE_DB):
                if file.endswith(".jpg"):
                    r = os.path.splitext(file)[0]
                    if r not in DB_EMBEDDINGS:
                        emb = get_embedding(os.path.join(FACE_DB, file))
                        if emb is not None:
                            DB_EMBEDDINGS[r] = emb
            if DB_EMBEDDINGS:
                with open(EMBEDDING_FILE, "wb") as f:
                    pickle.dump(DB_EMBEDDINGS, f)

        query_emb = get_embedding(image_path)
        if query_emb is None:
            print("No face in query image")
            return None

        best_rollno = None
        best_score = -1

        for rollno, db_emb in DB_EMBEDDINGS.items():
            score = np.dot(query_emb, db_emb) / (np.linalg.norm(query_emb) * np.linalg.norm(db_emb))
            if score > best_score:
                best_score = score
                best_rollno = rollno

        print(f"Match: {best_rollno} Score: {best_score:.3f}")

        if best_score > 0.45:  # Facenet512 threshold
            return best_rollno
        return None

    except Exception as e:
        print(f"Recognize error: {e}")
        return None