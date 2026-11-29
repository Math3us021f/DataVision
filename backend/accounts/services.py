"""Regras de negócio da gestão de usuários (só administradores): criação, busca, ativação, exclusão, senha e e-mail.

As rotas em accounts/users_api.py ficam só com a camada HTTP (validação da entrada e códigos de status) e chamam
estas funções. Cada alteração roda numa transação: se algo falhar no meio, nada fica pela metade.
"""

import logging
from typing import Literal

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from ninja.errors import HttpError

from accounts.models import Organization, User
from accounts.notifications import create_notification
from accounts.passwords import validate_new_password
from accounts.verification import InvalidEmailError, mask_email, normalize_email
from audit.models import AuditLog
from audit.services import log_action
from datasets.services import delete_dataset

logger = logging.getLogger("datavision")

MAX_USERNAME_LENGTH = 150


def public_user(user: User) -> dict:
    """O que a API mostra de um usuário: nunca o e-mail inteiro, só a versão mascarada."""
    return {
        "id": user.pk,
        "username": user.username,
        "is_admin": user.is_admin,
        "is_org_admin": user.is_org_admin,
        "organization": user.organization.name,
        "is_active": user.is_active,
        "email_masked": mask_email(user.email),
    }


def clean_email(raw: str) -> str:
    try:
        return normalize_email(raw)
    except InvalidEmailError as exc:
        raise HttpError(400, str(exc)) from exc


def ensure_email_free(email: str, except_user_id: int | None = None) -> None:
    if User.objects.filter(email__iexact=email).exclude(pk=except_user_id).exists():
        raise HttpError(409, "Este e-mail já está em uso por outra conta.")


def managed_users(actor: User):
    """Quem `actor` enxerga: o admin da plataforma, todos; o da empresa, só os dela (nunca um admin da plataforma)."""
    users = User.objects.select_related("organization")
    return users if actor.is_admin else users.filter(organization_id=actor.organization_id, is_admin=False)


def get_user_or_404(actor: User, user_id: int) -> User:
    user = managed_users(actor).filter(pk=user_id).first()
    if user is None:
        raise HttpError(404, "Usuário não encontrado")
    return user


def _ensure_seat(organization_id: int, is_org_admin: bool) -> None:
    """Chamar dentro de uma transação: a linha da organização fica travada até o fim, então duas criações
    simultâneas não passam juntas do limite. Só contas ativas ocupam vaga."""
    organization = Organization.objects.select_for_update().get(pk=organization_id)
    limit = organization.max_admins if is_org_admin else organization.max_members
    if limit is not None and organization.users.filter(is_active=True, is_org_admin=is_org_admin).count() >= limit:
        role = "administrador(es)" if is_org_admin else "usuário(s)"
        raise HttpError(409, f"Limite da organização atingido: {limit} {role} ativo(s).")


def _target_organization(actor: User, organization_id: int | None) -> Organization:
    if not actor.is_admin:
        if organization_id not in (None, actor.organization_id):
            raise HttpError(404, "Organização não encontrada")
        return actor.organization
    if organization_id is None:
        return Organization.default()
    organization = Organization.objects.filter(pk=organization_id).first()
    if organization is None:
        raise HttpError(404, "Organização não encontrada")
    return organization


def create_user(
    admin: User, username: str, password: str, is_admin: bool, email: str | None = None,
    organization_id: int | None = None, is_org_admin: bool = False,
) -> dict:
    username = username.strip()
    if not username:
        raise HttpError(400, "Informe o nome de usuário.")
    if len(username) > MAX_USERNAME_LENGTH:
        raise HttpError(400, f"O nome de usuário pode ter no máximo {MAX_USERNAME_LENGTH} caracteres.")
    validate_new_password(password)
    email = clean_email(email) if email and email.strip() else None
    if is_admin and not admin.is_admin:
        raise HttpError(403, "Só o administrador da plataforma cria outro")
    organization = _target_organization(admin, organization_id)
    if is_admin and organization != Organization.default():
        raise HttpError(400, "Administrador da plataforma só existe na organização DataVision.")

    if User.objects.filter(username=username).exists():
        raise HttpError(409, "Nome de usuário já existe")
    if email:
        ensure_email_free(email)

    try:
        with transaction.atomic():
            _ensure_seat(organization.pk, is_org_admin)
            user = User(username=username, is_admin=is_admin, email=email, organization=organization, is_org_admin=is_org_admin)
            user.set_password(password)
            user.save()
            log_action(admin, AuditLog.Action.CREATE_USER, target=user, details=f"com e-mail {mask_email(email)}" if email else None)
    except IntegrityError:  # duas criações iguais ao mesmo tempo: a restrição do banco decide
        raise HttpError(409, "Nome de usuário já existe")

    logger.info("Usuário criado: id=%s username=%r por admin_id=%s", user.pk, username, admin.pk)
    return public_user(user)


def list_users_page(actor: User, search: str, status_filter: Literal["all", "active", "inactive"], page: int, page_size: int) -> dict:
    users = managed_users(actor)
    if search.strip():
        users = users.filter(username__icontains=search.strip())  # escapa % e _: busca literal
    if status_filter == "active":
        users = users.filter(is_active=True)
    elif status_filter == "inactive":
        users = users.filter(is_active=False)

    total = users.count()
    page_users = users.order_by("id")[(page - 1) * page_size : page * page_size]
    return {"items": [public_user(u) for u in page_users], "total": total, "page": page, "page_size": page_size}


def users_summary(actor: User) -> dict:
    return managed_users(actor).aggregate(
        total=Count("id"),
        active=Count("id", filter=Q(is_active=True)),
        inactive=Count("id", filter=Q(is_active=False)),
        admins=Count("id", filter=Q(is_admin=True)),
    )


def set_user_organization(admin: User, user_id: int, organization_id: int, is_org_admin: bool) -> dict:
    """Só a plataforma. Quem tem datasets não muda de empresa: eles seguem o autor e passariam para a outra."""
    with transaction.atomic():
        user = get_user_or_404(admin, user_id)
        organization = _target_organization(admin, organization_id)
        moving = organization.pk != user.organization_id
        if moving and user.is_admin:
            raise HttpError(400, "Administrador da plataforma fica na organização DataVision.")
        if moving and user.datasets.exists():
            raise HttpError(409, "Este usuário tem datasets na organização atual. Exclua-os antes de movê-lo.")
        if not moving and is_org_admin == user.is_org_admin:
            return public_user(user)
        if user.is_active:
            _ensure_seat(organization.pk, is_org_admin)
        role = "admin da empresa" if is_org_admin else "usuário"
        details = f"{user.organization.name} → {organization.name} ({role})"
        user.organization, user.is_org_admin = organization, is_org_admin
        user.save(update_fields=["organization", "is_org_admin"])
        log_action(admin, AuditLog.Action.CHANGE_ORGANIZATION, target=user, details=details)
    return public_user(user)


def set_user_active(admin: User, user_id: int, is_active: bool) -> dict:
    if user_id == admin.pk and not is_active:
        raise HttpError(400, "Você não pode desativar a própria conta")

    with transaction.atomic():
        user = get_user_or_404(admin, user_id)
        if is_active and not user.is_active:
            _ensure_seat(user.organization_id, user.is_org_admin)
        user.is_active = is_active
        user.save(update_fields=["is_active"])
        action = AuditLog.Action.ACTIVATE_USER if is_active else AuditLog.Action.DEACTIVATE_USER
        log_action(admin, action, target=user)

    logger.info("%s: id=%s por admin_id=%s", action, user_id, admin.pk)
    return public_user(user)


def delete_user(admin: User, user_id: int, force: bool) -> None:
    if user_id == admin.pk:
        raise HttpError(400, "Você não pode excluir a própria conta")

    with transaction.atomic():
        target = get_user_or_404(admin, user_id)
        datasets = list(target.datasets.all())

        if datasets and not force:
            # Sem ?force=true, excluir fica bloqueado: apagar datasets é irreversível (o arquivo no MinIO vai
            # junto), então exige uma confirmação explícita à parte.
            raise HttpError(
                409,
                f"Este usuário possui {len(datasets)} dataset(s). Excluir também vai apagar os arquivos no MinIO, de "
                "forma irreversível. Confirme para prosseguir, ou desative a conta em vez disso.",
            )

        if datasets:
            for dataset in datasets:
                delete_dataset(dataset)
            log_action(admin, AuditLog.Action.FORCE_DELETE_USER_DATASETS, target=target, details=f"{len(datasets)} dataset(s) apagados")

        deleted_id, deleted_username = target.pk, target.username
        target.delete()  # o histórico de auditoria permanece: as referências ficam vazias (SET_NULL)
        # O usuário já não existe: id e nome vão em details.
        log_action(admin, AuditLog.Action.DELETE_USER, details=f"id={deleted_id} username={deleted_username!r}")

    logger.info("delete_user: id=%s username=%r por admin_id=%s datasets_apagados=%s", deleted_id, deleted_username, admin.pk, len(datasets))


def reset_user_password(admin: User, user_id: int, new_password: str) -> None:
    if user_id == admin.pk and not admin.is_admin:
        raise HttpError(400, 'Para trocar a sua senha use "Minha conta", que pede a senha atual.')
    validate_new_password(new_password)
    with transaction.atomic():
        user = get_user_or_404(admin, user_id)
        user.set_password(new_password)
        user.session_version += 1  # sessões abertas desse usuário deixam de valer
        user.save(update_fields=["password", "session_version"])
        log_action(admin, AuditLog.Action.RESET_PASSWORD, target=user)
    logger.info("reset_password: id=%s por admin_id=%s", user_id, admin.pk)


def set_user_email(admin: User, user_id: int, new_email: str | None) -> dict:
    """O administrador define ou remove o e-mail de outra conta, sem confirmação por e-mail. Fica na auditoria e a
    pessoa é avisada por uma notificação dentro do sistema. Remover o e-mail desliga o segundo passo dessa conta; por
    isso o administrador não pode mexer no PRÓPRIO e-mail por aqui (isso passa pela confirmação em "Minha conta")."""
    if user_id == admin.pk:
        raise HttpError(400, 'Para alterar o seu próprio e-mail use "Minha conta", que confirma o endereço por um código.')

    email = clean_email(new_email) if new_email and new_email.strip() else None
    with transaction.atomic():
        user = get_user_or_404(admin, user_id)
        if email:
            ensure_email_free(email, except_user_id=user_id)
        before = mask_email(user.email) or "sem e-mail"
        user.email = email
        user.save(update_fields=["email"])
        user.email_codes.all().delete()  # códigos pendentes eram para o e-mail antigo

        after = mask_email(email) or "removido"
        log_action(admin, AuditLog.Action.ADMIN_CHANGE_EMAIL, target=user, details=f"{before} → {after}")
        message = (
            f"Um administrador alterou o seu e-mail de verificação para {after}."
            if email
            else "Um administrador removeu o seu e-mail de verificação. Sem ele, o login volta a pedir só a senha."
        )
        create_notification(user, "email_changed_by_admin", message)

    logger.info("admin_change_email: id=%s por admin_id=%s", user_id, admin.pk)
    return public_user(user)


def _public_organization(organization: Organization) -> dict:
    return {
        "id": organization.pk, "name": organization.name, "max_admins": organization.max_admins,
        "max_members": organization.max_members, "active_users": organization.users.filter(is_active=True).count(),
    }


def list_organizations() -> list[dict]:
    return [_public_organization(o) for o in Organization.objects.all()]


def create_organization(admin: User, name: str) -> dict:
    name = name.strip()
    if not name:
        raise HttpError(400, "Informe o nome da organização.")
    if Organization.objects.filter(name__iexact=name).exists():
        raise HttpError(409, "Já existe uma organização com esse nome.")
    with transaction.atomic():
        organization = Organization.objects.create(name=name)
        log_action(admin, AuditLog.Action.CREATE_ORGANIZATION, details=name)
    return _public_organization(organization)
