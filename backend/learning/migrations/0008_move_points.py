from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [('learning', '0007_generalize_point_ledger'), ('points', '0001_initial')]
    operations = [migrations.SeparateDatabaseAndState(state_operations=[
        migrations.DeleteModel('PointWallet'), migrations.DeleteModel('PointLedger')])]
