import os
import time

def run():
    name = os.getenv("NAME", "default")
    for i in range(5):
        print(f"[PID {os.getpid()}] {name} - step {i}", flush=True)
        time.sleep(0.5)

if __name__ == "__main__":
    run()
