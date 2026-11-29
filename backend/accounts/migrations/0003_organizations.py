"""Organizações. Quem já existia (e os seus datasets, que seguem o autor) vai para a DataVision, sem limite."""

import django.db.models.deletion
from django.db import migrations, models


def move_everyone_to_default(apps, schema_editor):
    Organization = apps.get_model("accounts", "Organization")
    User = apps.get_model("accounts", "User")
    default, _ = Organization.objects.get_or_create(name="DataVision", defaults={"max_admins": None, "max_members": None})
    User.objects.filter(organization__isnull=True).update(organization=default)


class Migration(migrations.Migration):
    atomic = False  # o Postgres não altera a tabela na mesma transação em que atualizou linhas com chave adiada

    dependencies = [("accounts", "0002_rename_date_joined_user_created_at_and_more")]

    operations = [
        migrations.CreateModel(
            name="Organization",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=100, unique=True, verbose_name="nome")),
                ("max_admins", models.PositiveIntegerField(blank=True, default=1, null=True)),
                ("max_members", models.PositiveIntegerField(blank=True, default=2, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
            ],
            options={"ordering": ["id"]},
        ),
        migrations.AddField(
            model_name="user",
            name="organization",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name="users", to="accounts.organization", verbose_name="organização"),
        ),
        migrations.AddField(
            model_name="user",
            name="is_org_admin",
            field=models.BooleanField(default=False, verbose_name="administrador da organização"),
        ),
        migrations.RunPython(move_everyone_to_default, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="user",
            name="organization",
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="users", to="accounts.organization", verbose_name="organização"),
        ),
    ]
