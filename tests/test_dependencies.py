def test_textual_imports_on_this_interpreter() -> None:
    from textual.app import App

    assert App.__name__ == "App"
