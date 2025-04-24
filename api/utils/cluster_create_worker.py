import sys
import os

# Add the grandparent dir to sys.path
grandparent_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.append(grandparent_dir)

from private_skypilot.sky import Task, AWS, Azure, Resources, launch

def parse_arguments():
    if len(sys.argv) != 7:
        print("Usage: python cluster_create_worker.py <setup_command> <workdir> <cloud> <instance_type> <region> <cluster_name>")
        sys.exit(1)
    
    setup_command = sys.argv[1]
    workdir = sys.argv[2]
    cloud = sys.argv[3]
    instance_type = sys.argv[4]
    region = sys.argv[5]
    cluster_name = sys.argv[6]
    
    return setup_command, workdir, cloud, instance_type, region, cluster_name

setup_command, workdir, cloud, instance_type, region, cluster_name = parse_arguments()
print(f"setup_command: {setup_command}")
print(f"workdir: {workdir}")
print(f"cloud: {cloud}")
print(f"instance_type: {instance_type}")
print(f"region: {region}")
print(f"cluster_name: {cluster_name}")
cloud = AWS() if cloud.lower() == "aws" else Azure()
task = Task(setup=setup_command, workdir=workdir)
print(f"task: {task}")
task.set_resources(
    Resources(cloud=cloud, instance_type=instance_type, region=region))
launch(task, cluster_name=cluster_name)