from django.db import models
from django.utils import timezone


class TimeslotRequest(models.Model):
    id = models.AutoField(primary_key=True)
    telegram_id = models.BigIntegerField()
    warehouse_id = models.IntegerField(null=True, blank=True)
    warehouse_name = models.CharField(max_length=255, null=True, blank=True)
    supply_type = models.CharField(max_length=50, null=True, blank=True)
    date_choice = models.CharField(max_length=100, null=True, blank=True)
    coefficient = models.CharField(max_length=50, null=True, blank=True)
    status = models.CharField(max_length=20, default='pending')
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)
    result_info = models.TextField(null=True, blank=True)

    class Meta:
        db_table = 'timeslot_requests'
        managed = False

class AutobookRequest(models.Model):
    id = models.AutoField(primary_key=True)
    telegram_id = models.BigIntegerField()
    profile_name = models.CharField(max_length=255, null=True, blank=True)
    draft_index = models.IntegerField(null=True, blank=True)
    warehouse_id = models.IntegerField(null=True, blank=True)
    warehouse_name = models.CharField(max_length=255, null=True, blank=True)
    transit_warehouse = models.CharField(max_length=255, null=True, blank=True)
    supply_type = models.CharField(max_length=50, null=True, blank=True)
    date_choice = models.CharField(max_length=100, null=True, blank=True)
    coefficient = models.CharField(max_length=50, null=True, blank=True)
    protection_enabled = models.BooleanField(default=True)  # защита от бронирования день-в-день
    status = models.CharField(max_length=20, default='pending')
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)
    result_info = models.TextField(null=True, blank=True)

    class Meta:
        db_table = 'autobook_requests'
        managed = False

class Warehouse(models.Model):
    id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=255, unique=True)

    class Meta:
        db_table = 'warehouses'
        managed = False

class User(models.Model):
    id = models.AutoField(primary_key=True)
    telegram_id = models.BigIntegerField(unique=True)
    phone = models.CharField(max_length=20)
    wb_session = models.JSONField(null=True, blank=True)
    is_authorized = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(default=timezone.now)
    subscription_until = models.DateTimeField(null=True, blank=True)
    autobron_count = models.IntegerField(default=0)

    class Meta:
        db_table = 'users'
        managed = False

class Payment(models.Model):
    id = models.AutoField(primary_key=True)
    telegram_id = models.BigIntegerField()
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    service_type = models.CharField(max_length=50)
    status = models.CharField(max_length=20)
    date = models.DateTimeField(default=timezone.now)
    invoice_payload = models.CharField(max_length=255, null=True, blank=True)
    provider_payment_charge_id = models.CharField(max_length=255, null=True, blank=True)

    class Meta:
        db_table = 'payments'
        managed = False
