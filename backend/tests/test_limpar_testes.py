import pytest
from django.core.management import call_command

from accounts.models import Organization, User
from datasets.models import Dataset
from tests.conftest import make_user

pytestmark = pytest.mark.django_db


def test_limpa_so_o_que_e_de_teste(fake_minio):
    teste_org = Organization.objects.create(name="Empresa ds_0123abcd")
    real_org = Organization.objects.create(name="Empresa Real")
    de_teste = make_user("ds_0123abcd", organization=teste_org)
    Dataset.objects.create(owner=de_teste, original_name="a.csv", object_key="k1", format=".csv", size_bytes=1)
    for nome in ("matheus", "ana_souza"):
        make_user(nome, organization=real_org)

    call_command("limpar_testes")
    assert User.objects.count() == 3  # sem --apagar nada some
    call_command("limpar_testes", apagar=True)
    assert set(User.objects.values_list("username", flat=True)) == {"matheus", "ana_souza"}
    assert not Dataset.objects.exists() and not Organization.objects.filter(pk=teste_org.pk).exists()
    assert Organization.objects.filter(pk=real_org.pk).exists()
