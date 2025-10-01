# Generated manually for container support

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('api', '0016_cluster_num_nodes_alter_cluster_instance_count'),
    ]

    operations = [
        # Rename cluster.image_id to cluster.nodeos_image_id
        migrations.RenameField(
            model_name='cluster',
            old_name='image_id',
            new_name='nodeos_image_id',
        ),
        # Add job container support field
        migrations.AddField(
            model_name='job',
            name='container_image_uri',
            field=models.CharField(blank=True, help_text='Container image URI (e.g., "docker.io/ubuntu:22.04"). If set, job will run in a container.', max_length=256, null=True),
        ),
    ]