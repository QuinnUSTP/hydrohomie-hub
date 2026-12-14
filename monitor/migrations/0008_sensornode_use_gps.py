from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('monitor', '0007_sensornode_position_evacuationcenter'),
    ]

    operations = [
        migrations.AddField(
            model_name='sensornode',
            name='use_gps',
            field=models.BooleanField(default=False, help_text="Let the node's GPS update this position. Off: GPS only fills it in when empty."),
        ),
    ]
