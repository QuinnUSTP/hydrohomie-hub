import django.core.validators
import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('monitor', '0008_sensornode_use_gps'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='alertthreshold',
            name='require_approval',
            field=models.BooleanField(default=False, help_text='Ask staff to confirm before the flood alert SMS is sent.'),
        ),
        migrations.AddField(
            model_name='alertthreshold',
            name='approval_wait_minutes',
            field=models.PositiveIntegerField(default=5, help_text='If nobody answers within this many minutes, the alert SMS is sent automatically.', validators=[django.core.validators.MinValueValidator(1)]),
        ),
        migrations.AddField(
            model_name='alert',
            name='sms_state',
            field=models.CharField(choices=[('AUTO', 'Automatic (no staff step)'), ('PENDING', 'Waiting for staff'), ('APPROVED', 'Approved by staff'), ('TIMED_OUT', 'Sent after the safety timer'), ('DISMISSED', 'Dismissed by staff')], db_index=True, default='AUTO', max_length=10),
        ),
        migrations.AddField(
            model_name='alert',
            name='sms_message',
            field=models.TextField(blank=True),
        ),
        migrations.AddField(
            model_name='alert',
            name='auto_send_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='alert',
            name='reviewed_by',
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name='reviewed_alerts', to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name='alert',
            name='reviewed_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
