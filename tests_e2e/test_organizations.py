"""Organizações na interface: criar empresa, menu do admin da empresa e suporte somente leitura."""

from playwright.sync_api import expect

from conftest import unique_username

PASSWORD = "senha-inicial-123"
CSV = b"cidade,valor\nSP,10\nRJ,20\nSP,30\n"


def company_admin(browser, base_url, admin_page):
    name = unique_username("org")
    admin_page.goto("/app/admin/organizations")
    admin_page.locator("#org-name").fill(name)
    admin_page.locator("#create-org").click()
    row = admin_page.locator("#orgs-table tr", has_text=name)
    expect(row).to_contain_text("1 admin + 2 usuários")
    org_id = next(o["id"] for o in admin_page.request.get("/organizations").json() if o["name"] == name)
    body = {"username": name, "password": PASSWORD, "organization_id": org_id, "is_org_admin": True}
    assert admin_page.request.post("/users", data=body).ok
    context = browser.new_context(base_url=base_url)
    assert context.request.post("/login", data={"username": name, "password": PASSWORD}).ok
    return name, org_id, context


def test_admin_da_empresa_so_ve_as_contas_dela(browser, base_url, logged_in_admin):
    name, _, context = company_admin(browser, base_url, logged_in_admin)
    try:
        page = context.new_page()
        page.set_viewport_size({"width": 1440, "height": 900})
        page.goto("/app/admin/users")
        expect(page.locator("#users-table-body tr")).to_have_count(1)
        expect(page.locator(f'tr[data-user="{name}"]')).to_contain_text("Admin da empresa")
        expect(page.locator('a[href="/admin/organizations"], a[href="/app/admin/organizations"]')).to_have_count(0)
        page.locator("#new-user-button").click()
        expect(page.locator("#new-is-admin")).to_have_count(0)
        page.goto("/app/admin/organizations")
        expect(page.locator("#orgs-table")).to_have_count(0)
    finally:
        context.close()


def test_suporte_ve_o_dataset_do_cliente_sem_poder_alterar(browser, base_url, logged_in_admin):
    name, org_id, context = company_admin(browser, base_url, logged_in_admin)
    try:
        upload = context.request.post("/datasets/upload", multipart={"file": {"name": "cliente.csv", "mimeType": "text/csv", "buffer": CSV}})
        assert upload.ok
        dataset_id = upload.json()["id"]
        assert context.request.post(f"/datasets/{dataset_id}/profile").ok

        page = logged_in_admin
        page.set_viewport_size({"width": 1440, "height": 900})
        page.goto("/app/datasets")
        page.locator("#org-filter").select_option(str(org_id))
        row = page.locator(f'tr[data-dataset-id="{dataset_id}"]')
        expect(row).to_contain_text(f"de {name}")
        expect(row.get_by_role("button", name="Excluir cliente.csv")).to_have_count(0)

        page.goto(f"/app/datasets/{dataset_id}/dashboard?org={org_id}")
        expect(page.locator("#read-only")).to_contain_text(name)
        expect(page.locator("#save-dashboard")).to_have_count(0)
        expect(page.locator("#widgets canvas").first).to_be_visible()
    finally:
        context.close()


def test_admin_da_plataforma_muda_a_organizacao_de_um_usuario(browser, base_url, logged_in_admin):
    _, org_id, context = company_admin(browser, base_url, logged_in_admin)
    context.close()
    org_name = next(o["name"] for o in logged_in_admin.request.get("/organizations").json() if o["id"] == org_id)
    username = unique_username("org")
    assert logged_in_admin.request.post("/users", data={"username": username, "password": PASSWORD}).ok

    page = logged_in_admin
    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto("/app/admin/users")
    page.locator("#users-search").fill(username)
    page.get_by_role("button", name=f"Organização de {username}").click()
    page.locator("#move-organization").select_option(str(org_id))
    page.locator("#move-submit").click()
    expect(page.locator(f'tr[data-user="{username}"]')).to_contain_text(org_name)

