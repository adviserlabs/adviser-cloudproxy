# This is an auto-generated Django model module.
# You'll have to do the following manually to clean this up:
#   * Rearrange models' order
#   * Make sure each model has one field with primary_key=True
#   * Make sure each ForeignKey and OneToOneField has `on_delete` set to the desired behavior
#   * Remove `managed = False` lines if you wish to allow Django to create, modify, and delete the table
# Feel free to rename the models, but don't rename db_table values or field names.
from django.db import models
from typing_extensions import Self


class PrismaMigrations(models.Model):
    id = models.CharField(primary_key=True, max_length=36)
    checksum = models.CharField(max_length=64)
    finished_at = models.DateTimeField(blank=True, null=True)
    migration_name = models.CharField(max_length=255)
    logs = models.TextField(blank=True, null=True)
    rolled_back_at = models.DateTimeField(blank=True, null=True)
    started_at = models.DateTimeField()
    applied_steps_count = models.PositiveIntegerField()

    class Meta:
        managed = False
        db_table = '_prisma_migrations'


class Account(models.Model):
    name = models.CharField(max_length=256, blank=True, null=True)
    org = models.ForeignKey('Organization', models.DO_NOTHING)

    class Meta:
        managed = True
        db_table = 'account'


class Cluster(models.Model):
    name = models.CharField(max_length=256)
    cloud = models.CharField(max_length=191)
    setup = models.CharField(max_length=191, blank=True, null=True) # DEPRECATED
    status = models.CharField(max_length=7)
    org_id = models.IntegerField()
    work_dir = models.CharField(max_length=191) # DEPRECATED
    instance_type = models.CharField(max_length=256)
    region = models.CharField(max_length=256)
    user_id = models.CharField(max_length=191)
    created_at = models.DateTimeField()
    deleted_at = models.DateTimeField(blank=True, null=True)
    instance_count = models.IntegerField(blank=True, null=True) # DEPRECATED
    nodeos_image_id = models.CharField(max_length=256, blank=True, null=True)
    short_name = models.CharField(max_length=24, blank=True, null=True, help_text='Short name for cluster (max 24 UTF-8 characters)')
    stores = models.CharField(max_length=2048, blank=True, null=True)
    num_nodes = models.IntegerField(blank=True, null=True)
    container_image_uri = models.CharField(max_length=255, blank=True, null=True)

    class Meta:
        managed = True
        db_table = 'cluster'

    # Only use a cluster to run a job if it is a superset of the required cluster
    def issuperset(self, required: Self) -> tuple[bool, str]:
        message = f"Cluster {self.name} has %s=%s but %s is required"

        if required.container_image_uri and self.container_image_uri != required.container_image_uri:
            return False, message.format("container_image_uri", self.container_image_uri, required.container_image_uri)
        if required.stores and not set(str(self.stores).split(",")).issuperset(set(str(required.stores).split(","))):
            return False, message.format("stores", self.stores, required.stores)
        if required.num_nodes and self.num_nodes < required.num_nodes:
            return False, message.format("num_nodes", self.num_nodes, required.num_nodes)
        if required.cloud and self.cloud != required.cloud:
            return False, message.format("cloud", self.cloud, required.cloud)
        if required.instance_type and self.instance_type != required.instance_type:
            return False, message.format("instance_type", self.instance_type, required.instance_type)
        if required.region and self.region != required.region:
            return False, message.format("region", self.region, required.region)
        if required.nodeos_image_id and self.nodeos_image_id != required.nodeos_image_id:
            return False, message.format("nodeos_image_id", self.nodeos_image_id, required.nodeos_image_id)

        return True, ""


class Job(models.Model):
    # Valid status values (all caps): PENDING, TRANSFER, DEPLOYED, STARTED, RUNNING, IDLE, SUCCESS, FAIL
    # Status transitions: PENDING -> TRANSFER -> DEPLOYED -> STARTED -> RUNNING -> (SUCCESS|FAIL)
    # IDLE can occur during RUNNING state for jobs that are temporarily inactive

    user = models.ForeignKey('User', models.DO_NOTHING)
    status = models.CharField(max_length=24, default='PENDING', help_text='Valid values: PENDING, TRANSFER, DEPLOYED, STARTED, RUNNING, IDLE, SUCCESS, FAIL')
    work_dir = models.CharField(max_length=191)
    run = models.CharField(max_length=191)
    setup = models.CharField(max_length=191, blank=True, null=True) # DEPRECATED
    mount = models.CharField(max_length=191, blank=True, null=True) # DEPRECATED
    created_at = models.DateTimeField()
    completed_at = models.DateTimeField(blank=True, null=True)
    cloud = models.CharField(max_length=191)
    azure_storage_account = models.CharField(max_length=191, blank=True, null=True)
    azure_storage_resource_group = models.CharField(max_length=191, blank=True, null=True)
    cluster = models.ForeignKey(Cluster, models.DO_NOTHING)
    bucket_name = models.CharField(max_length=191, blank=True, null=True) # DEPRECATED
    container_image_uri = models.CharField(max_length=256, blank=True, null=True, help_text='Container image URI (e.g., "docker.io/ubuntu:22.04"). If set, job will run in a container.') # DEPRECATED

    class Meta:
        managed = True
        db_table = 'job'


class Organization(models.Model):
    name = models.CharField(max_length=256)
    status = models.CharField(max_length=8)
    admin_email = models.CharField(unique=True, max_length=256)
    aws_account_id = models.CharField(unique=False, max_length=256, blank=True, null=True)
    aws_account_req_id = models.CharField(unique=False, max_length=256, blank=True, null=True)
    stripe_customer_id = models.CharField(unique=True, max_length=256, blank=True, null=True)
    azure_application_id = models.CharField(unique=False, max_length=256, blank=True, null=True)
    azure_client_secret = models.CharField(unique=False, max_length=256, blank=True, null=True)
    azure_role_assignment_id = models.CharField(unique=False, max_length=256, blank=True, null=True)
    azure_service_principal_id = models.CharField(unique=False, max_length=256, blank=True, null=True)
    azure_subscription_id = models.CharField(unique=False, max_length=256, blank=True, null=True)
    azure_subscription_req_id = models.CharField(unique=False, max_length=256, blank=True, null=True)
    # Payment bypass for organizations with separate billing arrangements (e.g., enterprise pilots)
    bypass_payment_validation = models.BooleanField(default=False, help_text="Disable payment validation for organizations with separate billing arrangements")

    class Meta:
        managed = True
        db_table = 'organization'


class User(models.Model):
    id = models.CharField(primary_key=True, max_length=256)
    email = models.CharField(unique=True, max_length=256)
    roles = models.JSONField()
    org = models.ForeignKey(Organization, models.DO_NOTHING)
    name = models.CharField(max_length=256)
    status = models.CharField(max_length=8)
    aws_user_id = models.CharField(unique=True, max_length=256, blank=True, null=True) # DEPRECATED

    class Meta:
        managed = True
        db_table = 'user'


class Store(models.Model):
    name = models.CharField(primary_key=True, max_length=255)
    url = models.URLField(max_length=2048)
    org_id = models.IntegerField()
    aws_access_key_id = models.CharField(max_length=255, blank=True, null=True)
    azure_client_id = models.CharField(max_length=255, blank=True, null=True)
    azure_tenant_id = models.CharField(max_length=255, blank=True, null=True)
    is_global = models.BooleanField(default=False, blank=True, null=True)

    class Meta:
        managed = True
        db_table = 'store'
        unique_together = ['name', 'org_id']
