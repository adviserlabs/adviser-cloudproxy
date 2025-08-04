import os
import sys

# Skip cloud identity check to allow cross-service-principal cluster operations
# This allows the API server to tear down clusters created with different Azure service principals
os.environ['SKYPILOT_SKIP_CLOUD_IDENTITY_CHECK'] = '1'

# Add the grandparent dir to sys.path
grandparent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.append(grandparent_dir)
from private_skypilot.sky import down

cluster_name = sys.argv[1]
print(f"Tearing down cluster '{cluster_name}' with identity check bypassed...", flush=True)
down(cluster_name=cluster_name)
print(f"Cluster '{cluster_name}' teardown completed.", flush=True)
