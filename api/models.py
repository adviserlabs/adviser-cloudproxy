from django.db import models
from django.utils import timezone

class Organization(models.Model):
    """Organization model for grouping users"""
    name = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.name

class User(models.Model):
    """User model for authentication and authorization"""
    id = models.CharField(max_length=255, primary_key=True)  # Auth0 user ID
    email = models.EmailField(unique=True)
    name = models.CharField(max_length=255, null=True, blank=True)
    org = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='users')
    is_admin = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return self.email

class Cluster(models.Model):
    """Cluster model for cloud computing resources"""
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('CREATING', 'Creating'),
        ('READY', 'Ready'),
        ('INUSE', 'In Use'),
        ('ERROR', 'Error'),
        ('DELETED', 'Deleted'),
    ]
    
    name = models.CharField(max_length=255)
    cloud = models.CharField(max_length=50)  # aws, azure, gcp
    org = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='clusters')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
    work_dir = models.CharField(max_length=255)
    setup = models.TextField(null=True, blank=True)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='clusters')
    instance_type = models.CharField(max_length=50)
    region = models.CharField(max_length=50)
    instance_count = models.IntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return self.name

class Job(models.Model):
    """Job model for running tasks on clusters"""
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('RUNNING', 'Running'),
        ('COMPLETED', 'Completed'),
        ('FAILED', 'Failed'),
        ('CANCELED', 'Canceled'),
    ]
    
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='jobs')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
    work_dir = models.CharField(max_length=255)
    run = models.TextField()
    setup = models.TextField(null=True, blank=True)
    mount = models.TextField(null=True, blank=True)
    cloud = models.CharField(max_length=50, default='aws')
    created_at = models.DateTimeField(auto_now_add=True)
    azure_storage_account = models.CharField(max_length=255, null=True, blank=True)
    azure_storage_resource_group = models.CharField(max_length=255, null=True, blank=True)
    cluster = models.ForeignKey(Cluster, on_delete=models.CASCADE, related_name='jobs')
    bucket_name = models.CharField(max_length=255, null=True, blank=True)

    def __str__(self):
        return f"Job {self.id} - {self.status}"

class AdviserRun(models.Model):
    """Model for adviser run logs"""
    STATUS_CHOICES = [
        ('RUNNING', 'Running'),
        ('COMPLETED', 'Completed'),
        ('FAILED', 'Failed'),
    ]
    
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name='adviser_runs')
    run_id = models.CharField(max_length=255, unique=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='RUNNING')
    start_time = models.DateTimeField(default=timezone.now)
    end_time = models.DateTimeField(null=True, blank=True)
    output_path = models.CharField(max_length=255, null=True, blank=True)
    error_message = models.TextField(null=True, blank=True)

    def __str__(self):
        return f"Run {self.run_id}"

class AzureCredential(models.Model):
    """Azure credentials model"""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='azure_credentials')
    tenant_id = models.CharField(max_length=255)
    client_id = models.CharField(max_length=255)
    client_secret = models.CharField(max_length=255)
    subscription_id = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Azure Credential for {self.user.email}"

class Invite(models.Model):
    """Invite model for organization invitations"""
    STATUS_CHOICES = [
        ('PENDING', 'Pending'),
        ('ACCEPTED', 'Accepted'),
        ('REJECTED', 'Rejected'),
        ('EXPIRED', 'Expired'),
    ]
    
    email = models.EmailField()
    name = models.CharField(max_length=255)
    org = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name='invites')
    inviter = models.ForeignKey(User, on_delete=models.CASCADE, related_name='sent_invites')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Invite for {self.email} to {self.org.name}"