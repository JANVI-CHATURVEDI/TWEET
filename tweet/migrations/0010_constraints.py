from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("tweet", "0009_backfill")]
    operations = [
        migrations.AlterUniqueTogether(
            name='like',
            unique_together={('user', 'tweet')},
        ),
        migrations.AddConstraint(
            model_name='tweet',
            constraint=models.UniqueConstraint(condition=models.Q(('kind', 'repost')), fields=('user', 'reposted_from'), name='unique_repost'),
        ),
    ]
