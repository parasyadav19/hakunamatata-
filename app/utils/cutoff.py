from datetime import datetime

from app.config import CUTOFF_TIME


def is_before_cutoff():
    now = datetime.now().time()
    return now <= CUTOFF_TIME, now