"""Browser end-to-end test: the 10-minute P-101 demo (docs/JUDGES-README.md §3) through the real UI.

Opt-in (needs a frontend build and a browser), so the default `pytest` run stays offline and fast:

    cd frontend && npm run build
    cd ../backend && .venv/Scripts/python -m pip install -e ".[dev,ui-test]"
    .venv/Scripts/python -m playwright install chromium   # or DSP_UI_BROWSER=<path to Chrome>
    DSP_UI_E2E=1 .venv/Scripts/python -m pytest tests/ui -q

The test starts its own server (temporary database and storage, no LLM, inline jobs) on a free
port. It checks the same expectations as tests/e2e/test_worked_example_p101.py, but as a user
sees them.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("DSP_UI_E2E") != "1", reason="browser test: set DSP_UI_E2E=1 (see module doc)"
)

BACKEND = Path(__file__).resolve().parents[2]
REPO = BACKEND.parent
DIST = REPO / "frontend" / "dist"
DATA = REPO / "datasets" / "synthetic" / "v1"
PASSWORD = "ui-e2e-pass-1"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    if not (DIST / "index.html").is_file():
        pytest.fail("No frontend build: run `npm run build` in frontend/ first.")
    tmp = tmp_path_factory.mktemp("ui")
    env = {
        **os.environ,
        "DSP_DATABASE_URL": f"sqlite:///{(tmp / 'ui.db').as_posix()}",
        "DSP_STORAGE_DIR": str(tmp / "storage"),
        "DSP_SERVE_FRONTEND": "true",
        "DSP_FRONTEND_DIST": str(DIST),
        "DSP_JOBS_INLINE": "true",
        "DSP_LLM_MODEL": "",
        "DSP_NEW_PASSWORD": PASSWORD,
    }
    subprocess.run([sys.executable, "-m", "app.cli", "setup-demo"], cwd=BACKEND, env=env,
                   check=True, capture_output=True)
    port = _free_port()
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1",
         "--port", str(port)],
        cwd=BACKEND, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    base = f"http://127.0.0.1:{port}"
    import httpx

    for _ in range(100):
        try:
            if httpx.get(base + "/api/health", timeout=1).status_code == 200:
                break
        except httpx.HTTPError:
            pass
        time.sleep(0.2)
    else:
        proc.terminate()
        pytest.fail("server did not start")
    yield base
    proc.terminate()
    proc.wait(timeout=10)


@pytest.fixture(scope="module")
def browser():
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        exe = os.environ.get("DSP_UI_BROWSER")
        b = p.chromium.launch(executable_path=exe or None, args=["--no-sandbox"])
        yield b
        b.close()


class Ui:
    def __init__(self, browser, base: str, user: str) -> None:
        self.base = base
        self.ctx = browser.new_context(
            viewport={"width": 1440, "height": 900}, accept_downloads=True
        )
        self.page = self.ctx.new_page()
        self.errors: list[str] = []
        self.page.on("pageerror", lambda e: self.errors.append(f"pageerror: {e}"))
        self.page.on(
            "console",
            lambda m: self.errors.append(f"console: {m.text}") if m.type == "error" else None,
        )
        self.login(user)

    @property
    def main(self):
        return self.page.locator("main")

    def login(self, user: str) -> None:
        pg = self.page
        pg.goto(self.base + "/login")
        pg.get_by_label("Username").fill(user)
        pg.get_by_label("Password").fill(PASSWORD)
        pg.get_by_role("button", name="Sign in").click()
        pg.wait_for_url(lambda u: "/login" not in u, timeout=15000)
        sel = pg.locator("header select")
        demo = sel.nth(0).locator("option", has_text="DSP-DEMO")
        sel.nth(0).select_option(label=demo.inner_text())
        tag = sel.nth(1).locator("option", has_text="P-101")
        tag.wait_for(state="attached")
        sel.nth(1).select_option(label=tag.inner_text())
        self.settle()

    def settle(self, ms: int = 300) -> None:
        self.page.wait_for_load_state("networkidle")
        self.page.wait_for_timeout(ms)

    def nav(self, label: str) -> None:
        self.page.get_by_role("navigation", name="Main").get_by_role("link", name=label).click()
        self.settle()

    def click(self, name: str, scope=None, exact: bool = False) -> None:
        (scope or self.main).get_by_role("button", name=name, exact=exact).first.click()
        self.settle()

    def download(self, name: str) -> Path:
        with self.page.expect_download(timeout=20000) as d:
            self.main.get_by_role("button", name=name).or_(
                self.main.get_by_role("link", name=name)
            ).first.click()
        return Path(d.value.path())

    def close(self) -> list[str]:
        self.ctx.close()
        return self.errors


def _upload(ui: Ui, path: str, role: str, tag: str | None) -> None:
    form = ui.main.locator("form")
    form.get_by_label("Document role").select_option(label=role)
    if tag:
        form.get_by_label("Equipment").select_option(label=tag)
    form.get_by_label("File").set_input_files(DATA / path)
    ui.click("Upload and extract", scope=form)


def _score_rows(main) -> dict[str, tuple[str, str]]:
    """TBE score table: vendor -> (total, rank text). The total cell may also say "Provisional"."""
    out = {}
    for row in main.locator("table").first.locator("tbody tr").all():
        cells = [c.strip() for c in row.locator("td").all_inner_texts()]
        out[cells[0]] = (cells[-2].split()[0], cells[-1])
    return out


def test_p101_demo_through_the_browser(server, browser):
    eng = Ui(browser, server, "eng1")
    main = eng.main

    # 1-3: documents and extraction (job finishes as succeeded; no AI, labelled)
    eng.nav("Document Library")
    _upload(eng, "inputs/PDS_P-101.xlsx", "Process Data Sheet (PDS)", "P-101")
    _upload(eng, "inputs/ProjectSpec_P-101.pdf", "Project specification", None)
    _upload(eng, "inputs/MaterialSpec_P-101.pdf", "Material specification", None)
    assert main.get_by_text("Succeeded").count() == 3
    assert main.get_by_text("Rule-based extraction (no AI)").count() >= 1

    eng.nav("PDS Extraction")
    assert main.get_by_text("528 USgpm").count() >= 1
    assert main.get_by_text("119.921845317 m³/h").count() >= 1
    assert main.get_by_text("Sheet1!C14").count() >= 1

    # 4-6: draft, review gate, derivation DRV-FLOW-001 → 120 m³/h, submit
    eng.nav("MDS Generation")
    eng.click("Create draft from extracted data")
    eng.nav("Engineer Review")
    assert main.get_by_text("DERIVATION_PENDING").count() == 1
    main.get_by_label("Only items needing attention").check()
    eng.click("Accept 120")
    for _ in range(10):
        buttons = main.get_by_role("button", name="Mark reviewed")
        if buttons.count() == 0:
            break
        buttons.first.click()
        eng.settle()
    assert main.get_by_text("Ready for approval").count() == 1
    eng.click("Submit for approval")
    eng.click("Submit for approval", scope=eng.page.get_by_role("dialog"))
    # Separation of duties (P6): the submitter cannot approve.
    assert main.get_by_role("button", name="Approve revision").is_disabled()

    appr = Ui(browser, server, "appr1")
    appr.nav("Engineer Review")
    appr.click("Approve revision")
    appr.click("Approve", scope=appr.page.get_by_role("dialog"), exact=True)
    assert appr.main.get_by_text("Revision 1 (Engineer Approved)").count() >= 1

    # 7-8: vendor offers and compliance (exact classes per vendor)
    eng.nav("Vendor Compliance")
    for vendor, path in [
        ("Vendor A", "offers/VendorA_Offer_P-101.pdf"),
        ("Vendor B", "offers/VendorB_Offer_P-101.xlsx"),
        ("Vendor C", "offers/VendorC_Offer_P-101.pdf"),
        ("Vendor D", "offers/VendorD_Offer_P-101.pdf"),
    ]:
        main.get_by_label("Vendor name").fill(vendor)
        main.get_by_label("Offer file (.xlsx or .pdf)").set_input_files(DATA / path)
        eng.click("Upload offer")
    for _ in range(4):
        eng.click("Run compliance", exact=True)
    rows = main.locator("table").first.locator("tbody tr")
    counts = {}
    for i in range(4):
        cells = rows.nth(i).locator("td").all_inner_texts()
        counts[cells[0].strip()] = [c.strip() for c in cells[5:9]]
    # columns: compliant, deviating, unclear, missing
    assert counts == {
        "Vendor A": ["1", "2", "1", "1"],
        "Vendor B": ["4", "1", "0", "0"],
        "Vendor C": ["3", "1", "1", "0"],
        "Vendor D": ["2", "0", "3", "0"],
    }

    eng.nav("Clarifications")
    question = "Please confirm Plan 53B can be supplied, or justify Plan 53A."
    assert main.get_by_text(question).count() == 1
    eng.nav("Deviation Register")
    assert main.get_by_text("Vendor flow is 4.17% below the required rated flow").count() == 1

    # 9-10: TBE is provisional and unranked until every result and severity is confirmed (P13)
    eng.nav("Technical Bid Evaluation")
    eng.click("Create evaluation")
    assert main.get_by_text("PROVISIONAL — scores are not ranked").count() == 1
    assert _score_rows(main) == {
        "Vendor A": ("46.80", "Not ranked"),
        "Vendor B": ("88.20", "Not ranked"),
        "Vendor C": ("74.40", "Not ranked"),
        "Vendor D": ("64.00", "Not ranked"),
    }
    assert main.get_by_text("Provisional", exact=True).count() >= 4
    eng.page.get_by_role("link", name="Confirm compliance results").click()
    eng.settle()

    confirmed = 0
    for i in range(4):
        row = main.locator("table").first.locator("tbody tr").nth(i)
        row.get_by_role("button", name="Show matrix").or_(
            row.get_by_role("button", name="Showing matrix")
        ).click()
        eng.settle()
        for _ in range(6):
            b = main.get_by_role("button", name="Confirm", exact=True)
            if b.count() == 0:
                break
            b.first.click()
            eng.settle()
            confirmed += 1
    assert confirmed == 20

    eng.nav("Deviation Register")
    for _ in range(4):
        eng.click("Confirm severity")
        eng.click("Confirm severity", scope=eng.page.get_by_role("dialog"))
    assert main.get_by_text("Confirmed · eng1").count() == 4

    eng.nav("Technical Bid Evaluation")
    eng.click("Recalculate", exact=True)
    assert main.get_by_text("PROVISIONAL — scores are not ranked").count() == 0
    assert _score_rows(main) == {
        "Vendor A": ("46.80", "Rank 4"),
        "Vendor B": ("88.20", "Rank 1"),
        "Vendor C": ("74.40", "Rank 2"),
        "Vendor D": ("64.00", "Rank 3"),
    }

    # 17: exports download as real files
    assert eng.download("PDF").read_bytes()[:4] == b"%PDF"
    assert eng.download("Excel").read_bytes()[:2] == b"PK"

    errors = eng.close() + appr.close()
    assert not errors, errors
