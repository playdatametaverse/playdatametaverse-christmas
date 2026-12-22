from django.db import migrations


class Migration(migrations.Migration):
    # 기존 개발 DB의 0001 적용 이력은 유지한다. 신규 DB에 임시 테이블을 만들지 않는다.
    initial = True
    dependencies = []
    operations = []
