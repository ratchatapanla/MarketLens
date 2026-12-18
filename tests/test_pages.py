from streamlit.testing.v1 import AppTest


def test_all_pages():
    app = AppTest.from_file('../dashboard/app.py', default_timeout=90).run()
    assert not app.exception and not app.error
    assert len(app.radio[0].options) == 4
    for page in app.radio[0].options[1:]:
        app.radio[0].set_value(page).run()
        assert not app.exception and not app.error, page

