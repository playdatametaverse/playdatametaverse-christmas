"""큰 눈덩이 보유 상한을 25개에서 100개로 올린다.

되돌릴 때 큰 눈덩이를 26개 이상 가진 보유 수량이나 이력 행이 있으면 제약을 다시 만드는 단계에서 오류로 멈춘다.
"""

from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('christmas', '0006_report_resolution'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name='inventory',
            name='event_inventory_big_range',
        ),
        migrations.RemoveConstraint(
            model_name='inventoryledger',
            name='event_ledger_after_range',
        ),
        migrations.AddConstraint(
            model_name='inventory',
            constraint=models.CheckConstraint(condition=models.Q(('big_snowball_count__gte', 0), ('big_snowball_count__lte', 100)), name='event_inventory_big_range'),
        ),
        migrations.AddConstraint(
            model_name='inventoryledger',
            constraint=models.CheckConstraint(condition=models.Q(('big_snowball_after__gte', 0), ('big_snowball_after__lte', 100), ('note_after__gte', 0), ('note_after__lte', 100), ('snowball_after__gte', 0), ('snowball_after__lte', 1000)), name='event_ledger_after_range'),
        ),
    ]
