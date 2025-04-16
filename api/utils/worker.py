# myapp/worker.py
import os
import time

print("Worker loaded")
name = os.getenv("NAME", "default")
for i in range(5):
    print(f"[PID {os.getpid()}] {name} - step {i}", flush=True)
    time.sleep(0.5)
