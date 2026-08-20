from django.db import migrations, models


def dedupe_users(apps, schema_editor):
    schema_editor.execute(
        "DELETE FROM auth_user WHERE email <> '' AND id NOT IN "
        "(SELECT MIN(id) FROM auth_user WHERE email <> '' GROUP BY email)"
    )
    schema_editor.execute(
        "DELETE FROM offers_userprofile WHERE email <> '' AND id NOT IN "
        "(SELECT MIN(id) FROM offers_userprofile WHERE email <> '' GROUP BY email)"
    )


class Migration(migrations.Migration):

    dependencies = [
        ('offers', '0005_game_started_at'),
    ]

    operations = [
        migrations.AlterField(
            model_name='userprofile',
            name='email',
            field=models.EmailField(blank=True, default=''),
        ),
        migrations.RunPython(dedupe_users, migrations.RunPython.noop),
        migrations.RunSQL(
            sql=(
                "CREATE UNIQUE INDEX auth_user_email_unique "
                "ON auth_user (email) WHERE email <> ''"
            ),
            reverse_sql="DROP INDEX auth_user_email_unique",
        ),
        migrations.RunSQL(
            sql=(
                "CREATE UNIQUE INDEX offers_userprofile_email_unique "
                "ON offers_userprofile (email) WHERE email <> ''"
            ),
            reverse_sql="DROP INDEX offers_userprofile_email_unique",
        ),
    ]