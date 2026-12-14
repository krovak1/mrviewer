from mrviewer import vzhled


def test_all_themes_have_required_keys():
    need = {"bg", "side", "surface", "surface2", "hover", "border", "text", "muted", "accent",
            "accent2", "sel", "rowalt", "card", "base", "btn", "name", "label"}
    assert vzhled.THEME_ORDER == ["dark", "gray", "mussel"]
    assert vzhled.DEFAULT_THEME == "dark"
    for key in vzhled.THEME_ORDER:
        assert need <= set(vzhled.THEMES[key])


def test_stylesheet_is_complete_and_balanced():
    for key in vzhled.THEME_ORDER:
        qss = vzhled.stylesheet(vzhled.THEMES[key])
        assert qss.count("{") == qss.count("}")
        assert "None" not in qss and vzhled.THEMES[key]["accent"] in qss


def test_mussel_is_light_with_nacre():
    t = vzhled.THEMES["mussel"]
    assert t["dark"] is False and t.get("nacre")
    assert "qlineargradient" in vzhled.stylesheet(t)
