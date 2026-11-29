"""Apaga o que os testes de interface deixam no banco de desenvolvimento. Sem --apagar, só mostra."""

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from accounts.models import Organization, User
from datasets.models import Dataset
from datasets.services import delete_dataset

# Os testes nomeiam tudo como prefixo_<8 hexadecimais>; é o único critério, para nunca pegar conta criada por gente.
TEST_USER = r"^(ds|dash|conta|ui|tf|react|org|e2e)_[0-9a-f]{8}$"
TEST_ORGANIZATION = r"^(Empresa )?(ds|dash|conta|ui|tf|react|org|e2e)_[0-9a-f]{8}$"


class Command(BaseCommand):
    help = "Remove contas, datasets e organizações criados pelos testes (só fora de produção)."

    def add_arguments(self, parser):
        parser.add_argument("--apagar", action="store_true", help="Sem isto, nada é apagado.")

    def handle(self, *args, apagar=False, **options):
        if settings.PRODUCTION:
            raise CommandError("Não roda em produção.")
        users = User.objects.filter(username__regex=TEST_USER, is_admin=False)
        datasets = Dataset.objects.filter(owner__in=users)
        orgs = Organization.objects.filter(name__regex=TEST_ORGANIZATION).exclude(users__in=User.objects.exclude(pk__in=users))
        counts = f"{users.count()} usuário(s), {datasets.count()} dataset(s), {orgs.count()} organização(ões)"
        if not apagar:
            self.stdout.write(f"Seriam apagados: {counts}. Rode com --apagar.")
            return
        org_ids = list(orgs.values_list("pk", flat=True))
        for dataset in datasets:
            delete_dataset(dataset)  # remove também o arquivo no MinIO
        users.delete()
        Organization.objects.filter(pk__in=org_ids).delete()
        self.stdout.write(f"Apagados: {counts}.")
