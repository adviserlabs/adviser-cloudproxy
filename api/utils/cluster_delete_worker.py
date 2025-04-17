import os
import sys

# Add the grandparent dir to sys.path
grandparent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.append(grandparent_dir)
from private_skypilot.sky import down


cluster_name = sys.argv[1]
down(cluster_name=cluster_name)