"""Integration tests: DB, connectors (offline-safe), API, parser."""
from fastapi.testclient import TestClient


def _seeded_client(tmp_path):
    url = f"sqlite:///{(tmp_path / 't.db').as_posix()}"
    from nse_ipo_analyzer.scripts.seed import seed, seed_example
    seed(url)
    eid = seed_example(url)
    return url, eid


def test_valuation_ev_has_no_fabricated_cash(tmp_path):
    """Regression: service used to hardcode cash_cr=25 into EV (schema has
    no cash column). EV must equal mcap + latest debt with no cash stub."""
    url, eid = _seeded_client(tmp_path)
    from nse_ipo_analyzer.api.service import build_report
    from nse_ipo_analyzer.database import IPOFinancial, get_session_factory

    rep = build_report(eid, url)
    val = rep["valuation"]
    s = get_session_factory(url)()
    try:
        last = (s.query(IPOFinancial).filter_by(ipo_id=eid)
                .order_by(IPOFinancial.fiscal_year).all() or [None])[-1]
        debt = (last.total_debt_cr or 0) if last else 0
    finally:
        s.close()
    assert val["enterprise_value_cr"] == round(val["market_cap_cr"] + debt, 2)


def test_seed_and_report(tmp_path):
    url, eid = _seeded_client(tmp_path)
    from nse_ipo_analyzer.api.service import build_report
    rep = build_report(eid, url)
    assert "valuation" in rep and "demand" in rep and "gmp" in rep
    assert rep["gmp"]["source_kind"] == "Unofficial GMP"
    assert "assessment" in rep


def test_nse_connector_offline_safe():
    from nse_ipo_analyzer.connectors.nse import NSEConnector
    dp = NSEConnector().fetch_subscription("FAKE-SYMBOL-XYZ")
    assert dp.value is None or isinstance(dp.value, dict)
    assert dp.source  # always labelled


def test_gmp_disclaimer():
    from nse_ipo_analyzer.connectors.gmp import implied_listing, GMP_DISCLAIMER
    assert "unofficial" in GMP_DISCLAIMER.lower()
    r = implied_listing(100, 20)
    assert r["implied_listing_price"] == 120
    assert r["gmp_pct"] == 20.0


def test_pdf_parser_missing_file():
    from nse_ipo_analyzer.parser.rhp_parser import parse_pdf
    res = parse_pdf("nonexistent-xyz.pdf")
    assert res.errors  # logged, not fabricated


def test_bootstrap_seeds_empty_db(tmp_path, monkeypatch):
    import nse_ipo_analyzer.api.main as main
    import nse_ipo_analyzer.database as db
    import nse_ipo_analyzer.ml.train as train_mod
    url = f"sqlite:///{(tmp_path / 'boot.db').as_posix()}"
    monkeypatch.setattr(db, "DATABASE_URL", url)
    # Isolate model artifacts: a fresh checkout has none, and the suite must
    # not write trained pickles into the source tree.
    model_dir = tmp_path / "artifacts"
    model_dir.mkdir()
    monkeypatch.setattr(main, "MODEL_DIR", model_dir)
    monkeypatch.setattr(train_mod, "MODEL_DIR", model_dir)
    out = main.ensure_bootstrapped()
    assert out["seeded"] is True and out["trained"] is True  # nothing pre-exists
    assert (model_dir / "meta.json").exists()
    Session = db.get_session_factory(url)
    s = Session()
    try:
        from nse_ipo_analyzer.database import IPO
        assert s.query(IPO).count() >= 43
    finally:
        s.close()
    out2 = main.ensure_bootstrapped()
    assert out2["seeded"] is False and out2["trained"] is False  # idempotent


def test_api_endpoints(tmp_path, monkeypatch):
    url, eid = _seeded_client(tmp_path)
    import nse_ipo_analyzer.database as db
    monkeypatch.setattr(db, "DATABASE_URL", url)
    # build_report takes db_url param; patch _sess via DATABASE_URL is not
    # enough since get_session_factory() reads at call time -> OK.
    from nse_ipo_analyzer.api.main import app
    c = TestClient(app)
    # seed into the *default* DB too so API finds rows
    from nse_ipo_analyzer.scripts.seed import seed as _seed, seed_example as _ex
    _seed()
    _ex()
    r = c.get("/ipos")
    assert r.status_code == 200 and len(r.json()) >= 1
    rid = _ex()
    assert c.get(f"/ipos/{rid}").status_code == 200
    assert c.get(f"/ipos/{rid}/financials").status_code == 200
    assert c.get(f"/ipos/{rid}/subscription").status_code == 200
    assert c.get(f"/ipos/{rid}/gmp").status_code == 200
    assert c.get(f"/ipos/{rid}/risks").status_code == 200
    assert c.get(f"/ipos/{rid}/sources").status_code == 200
    assert c.get(f"/ipos/{rid}/history").status_code == 200
    assert c.post(f"/ipos/{rid}/analyze").status_code == 200
